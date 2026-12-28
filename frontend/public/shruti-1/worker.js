// Speech to text on the tablet: Shruti (Udgam Labs) on the Cactus engine, both Apache-2.0, see NOTICE.txt.
// In:  {type:"start", hints}, then {type:"sound", data: 100 ms of 16 kHz 16-bit audio}..., {type:"stop"}
// Out: {type:"loading", part}, {type:"ready"}, {type:"text", text, final, ms}, {type:"failed", message}
// The model is downloaded once and kept by the browser. No sound or text leaves this worker except to the page.
/* global importScripts, createNeedle */
importScripts("needle.js");

const MODEL = "https://huggingface.co/udgamlabs/Shruti/resolve/29e4af5a84e9cd9361f161f6ee7f1b137e2c1072/shruti.cact";
const SHA256 = "b189e954aaed4a9fd41acbad3ac05e486381e96325b22a4c695b9ea5153d7065";
const BYTES = 29546527;
const CACHE = "shruti-1";

const FRAME = 1600; // 100 ms
const QUIET = 6; // frames of silence that end a sentence
const LONGEST = 120; // frames; a sentence is cut here
const SLOW = 900; // ms; a tablet slower than this gets finished sentences only

let engine = null;
let hints = "";

async function sha256(bytes) {
  const sum = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(sum), (b) => b.toString(16).padStart(2, "0")).join("");
}

async function model() {
  const cache = await caches.open(CACHE).catch(() => null);
  const kept = await cache?.match(MODEL);
  if (kept) {
    const bytes = new Uint8Array(await kept.arrayBuffer());
    if (bytes.length === BYTES) return bytes;
    await cache.delete(MODEL);
  }
  const res = await fetch(MODEL, { credentials: "omit" }).catch(() => null);
  if (!res?.ok) throw new Error("The speech model could not be downloaded. It needs internet the first time.");
  const bytes = new Uint8Array(BYTES);
  const reader = res.body.getReader();
  let at = 0;
  for (let told = 0; ; ) {
    const { done, value } = await reader.read();
    if (done) break;
    if (at + value.length > BYTES) throw new Error("The speech model is not the expected one.");
    bytes.set(value, at);
    at += value.length;
    if (at - told > 500000) postMessage({ type: "loading", part: (told = at) / BYTES });
  }
  if (at !== BYTES || (await sha256(bytes)) !== SHA256) throw new Error("The speech model did not arrive whole. Try again.");
  await cache?.put(MODEL, new Response(bytes)).catch(() => {}); // storage full: downloaded again next time
  return bytes;
}

function put(bytes) {
  const at = engine._malloc(Math.max(4, bytes.length));
  engine.HEAPU8.set(bytes, at);
  return at;
}

async function load() {
  if (engine) return;
  const [bytes, wasm] = await Promise.all([model(), fetch("needle.wasm").then((r) => r.arrayBuffer())]);
  const made = await createNeedle({ wasmBinary: wasm, print() {}, printErr() {} });
  engine = made;
  const at = put(bytes);
  const failed = made._needle_load(at, BigInt(bytes.length)) < 0;
  made._free(at);
  if (failed) {
    engine = null;
    throw new Error("The speech model could not start on this device.");
  }
}

function transcribe(frames) {
  const pcm = new Float32Array(frames.length * FRAME);
  let peak = 0;
  frames.forEach((frame, i) => {
    for (let j = 0; j < FRAME; j++) {
      const v = (pcm[i * FRAME + j] = frame[j] / 32768);
      if (Math.abs(v) > peak) peak = Math.abs(v);
    }
  });
  // The model does badly on quiet recordings.
  const gain = peak > 0 && peak < 0.3 ? Math.min(8, 0.3 / peak) : 1;
  if (gain > 1) for (let i = 0; i < pcm.length; i++) pcm[i] *= gain;
  const size = 1 << 16;
  const sound = put(new Uint8Array(pcm.buffer));
  const words = put(new TextEncoder().encode(hints + "\0"));
  const out = engine._malloc(size);
  try {
    const n = engine._needle_transcribe(sound, pcm.length, 0, words, 0, out, size);
    return n < 0 ? "" : JSON.parse(engine.UTF8ToString(out)).text || "";
  } finally {
    for (const at of [sound, words, out]) engine._free(at);
  }
}

// ---- sentences: sound louder than the room, up to a pause
let queue = [];
let planned = false;
let floor = 0.01;
let before = []; // the last moments before speech
let sentence = [];
let loud = 0;
let quiet = 0;
let asked = 0; // frames at the last look
let took = 0;

function finish() {
  if (loud >= 3) say(true);
  sentence = [];
  loud = quiet = asked = 0;
}
function say(final) {
  const start = performance.now();
  const text = transcribe(final ? sentence.slice(0, sentence.length - Math.max(0, quiet - 2)) : sentence);
  took = performance.now() - start;
  asked = sentence.length;
  if (text) postMessage({ type: "text", text, final, ms: Math.round(took) });
}
function hear(frame) {
  let sum = 0;
  for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
  const level = Math.sqrt(sum / frame.length) / 32768;
  const speech = level > Math.max(floor * 2.5, 0.006);
  // Follow the room: down at once, up slowly, and hardly at all during speech.
  floor = level < floor ? floor * 0.7 + level * 0.3 : Math.min(floor * (speech ? 1.003 : 1.03), 0.05);
  if (!sentence.length && !speech) {
    before.push(frame);
    if (before.length > 4) before.shift();
    return;
  }
  if (!sentence.length) {
    sentence = before;
    before = [];
  }
  sentence.push(frame);
  if (speech) {
    loud++;
    quiet = 0;
  } else quiet++;
  if (quiet >= QUIET || sentence.length >= LONGEST) finish();
}
function work() {
  planned = false;
  const frames = queue;
  queue = [];
  if (engine) frames.forEach(hear);
  // A look at an unfinished sentence, as often as this device can afford.
  const wait = Math.max(4, Math.ceil(took / 50));
  if (loud >= 4 && quiet < 3 && took < SLOW && sentence.length - asked >= wait) say(false);
}

onmessage = async ({ data }) => {
  if (data.type === "sound") {
    queue.push(new Int16Array(data.data));
    // Sound that came in while the model was busy is taken together.
    if (!planned) {
      planned = true;
      setTimeout(work);
    }
  } else if (data.type === "stop") {
    work();
    finish();
    postMessage({ type: "stopped" });
  } else if (data.type === "start") {
    hints = data.hints.join("\n");
    queue = [];
    before = [];
    sentence = [];
    loud = quiet = asked = took = 0;
    try {
      await load();
      queue = [];
      postMessage({ type: "ready" });
    } catch (e) {
      postMessage({ type: "failed", message: e.message });
    }
  }
};
