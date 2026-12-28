// Voice ordering: passes the tablet's audio to Sarvam and the words back. Frappe's live server loads this file
// for every logged-in user of a site with the app. The Sarvam key is read here, from a one-time ticket, so it
// never reaches the tablet. Nothing is stored or logged.
const path = require("path");
const { createRequire } = require("module");
const { get_redis_subscriber } = require("../../frappe/node_utils");

const URL_BASE = process.env.OMS_VOICE_URL || "wss://api.sarvam.ai/speech-to-text-realtime/ws";
const TICKET = /^[\w-]{20,64}$/;
const MAX_FRAME = 8000; // 250 ms of 16 kHz, 16-bit audio
const MAX_BYTES = 30 * 60 * 32000; // 30 minutes
const QUIET_MS = 2 * 60 * 1000; // nobody spoke

// The WebSocket client Frappe's own socket.io uses.
function load_ws() {
	let from = createRequire(path.resolve(__dirname, "../../frappe/package.json"));
	for (const name of ["socket.io", "engine.io"]) from = createRequire(from.resolve(name));
	return from("ws");
}

let redis = null;
async function take_ticket(ticket) {
	if (!redis) {
		redis = get_redis_subscriber("redis_queue");
		redis.on("error", (err) => console.warn("oms voice: redis error", err.message));
	}
	if (!redis.isOpen) await redis.connect();
	const [value] = await redis.multi().get(`oms_voice:${ticket}`).del(`oms_voice:${ticket}`).exec();
	return value ? JSON.parse(value) : null;
}

module.exports = function voice_handlers(socket) {
	let live = null; // { ws, bytes, waiting, quiet }

	function stop(reason) {
		if (!live) return;
		const { ws, quiet } = live;
		live = null;
		clearTimeout(quiet);
		if (ws.readyState === ws.OPEN) ws.send(JSON.stringify({ event: "end" }));
		// The last words may still be on their way.
		setTimeout(() => ws.terminate(), 2000);
		if (reason) socket.emit("oms_voice:event", { type: "stopped", reason });
	}

	function heard() {
		if (!live) return;
		clearTimeout(live.quiet);
		live.quiet = setTimeout(() => stop("quiet"), QUIET_MS);
	}

	async function start(ticket) {
		if (typeof ticket !== "string" || !TICKET.test(ticket)) return false;
		const session = await take_ticket(ticket);
		const site = socket.nsp.name.slice(1);
		if (!session || session.site !== site || session.user !== socket.user || !socket.connected) return false;
		stop();

		const query = new URLSearchParams({
			language_code: session.language,
			model: "saaras:v4",
			stream_type: "fast",
			mode: "codemix",
			silence_duration_ms: "500",
			sample_rate: "16000",
		});
		if (session.keyterms.length) query.set("keyterms", JSON.stringify(session.keyterms));
		const ws = new (load_ws())(`${URL_BASE}?${query}`, {
			headers: { "api-subscription-key": session.key },
			handshakeTimeout: 8000,
		});
		const mine = { ws, bytes: 0, waiting: [], quiet: null };
		live = mine;
		heard();

		ws.on("open", () => {
			for (const frame of mine.waiting) ws.send(frame);
			mine.waiting = [];
		});
		ws.on("message", (data) => {
			let event;
			try {
				event = JSON.parse(data);
			} catch {
				return;
			}
			if (event.event === "transcript.partial" || event.event === "transcript.final") {
				if (live === mine) heard();
				const type = event.event === "transcript.final" ? "final" : "partial";
				socket.emit("oms_voice:event", { type, text: String(event.text || "") });
			} else if (event.event === "session.begin") {
				socket.emit("oms_voice:event", { type: "ready" });
			} else if (event.event === "error" && event.is_fatal !== false && live === mine) {
				stop(event.code === "invalid_subscription_key" ? "key" : "error");
			}
		});
		ws.on("error", () => live === mine && stop("error"));
		ws.on("close", () => live === mine && stop("error"));
		return true;
	}

	socket.on("oms_voice:start", (ticket, ack) => {
		start(ticket)
			.catch((err) => {
				console.warn("oms voice: start failed", err.name);
				return false;
			})
			.then((ok) => typeof ack === "function" && ack(ok));
	});
	socket.on("oms_voice:audio", (frame) => {
		if (!live || !Buffer.isBuffer(frame) || !frame.length || frame.length > MAX_FRAME) return;
		live.bytes += frame.length;
		if (live.bytes > MAX_BYTES) return stop("limit");
		if (live.ws.readyState === live.ws.OPEN) live.ws.send(frame);
		else if (live.waiting.length < 100) live.waiting.push(frame);
	});
	socket.on("oms_voice:stop", () => stop());
	socket.on("disconnect", () => stop());
};
