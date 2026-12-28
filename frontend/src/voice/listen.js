// Cloud: sound goes out over the live connection to Sarvam, words come back.
import { io } from "socket.io-client";
import { call } from "../api";
import { hints } from "./match";
import { openMic } from "./mic";

const WHY = {
  key: "Sarvam did not accept the API key. Check OMS Voice Settings.",
  quiet: "Stopped: nobody spoke for 2 minutes.",
  limit: "Stopped after 30 minutes. Tap Speak to go on.",
  error: "The voice service stopped. Tap Speak to try again.",
};

export async function listenCloud(config, items, { onText, onStop }) {
  let close;
  let socket;
  let live = false;
  let over = false;
  function stop(reason) {
    if (over) return;
    over = true;
    close?.();
    socket?.emit("oms_voice:stop");
    // Leave time for the words still on their way.
    setTimeout(() => socket?.disconnect(), reason ? 0 : 2000);
    onStop(reason ? WHY[reason] || WHY.error : "");
  }

  try {
    const ticket = call("sales_oms.voice.api.start", { keyterms: hints(items) });
    ticket.catch(() => {});
    close = await openMic((sound) => live && socket.emit("oms_voice:audio", sound), () => stop("error"));

    // The development port has no https; behind https the proxy passes /socket.io on.
    const direct = config.port && location.protocol === "http:";
    const host = direct ? `http://${location.hostname}:${config.port}` : location.origin;
    socket = io(`${host}/${config.site}`, { withCredentials: true, reconnection: false, forceNew: true, timeout: 8000 });
    await new Promise((resolve, reject) => {
      socket.once("connect", resolve);
      socket.once("connect_error", () => reject(new Error("The live connection could not be opened.")));
    });
    socket.on("oms_voice:event", (event) => {
      if (event.type === "stopped") stop(event.reason);
      else if (event.type !== "ready") onText(event.text, event.type === "final");
    });
    socket.on("disconnect", () => stop("error"));
    const key = await ticket;
    const started = await socket.timeout(10000).emitWithAck("oms_voice:start", key).catch(() => false);
    if (!started) throw new Error(WHY.error);
    live = true;
    return stop;
  } catch (e) {
    over = true;
    close?.();
    socket?.disconnect();
    throw e;
  }
}
