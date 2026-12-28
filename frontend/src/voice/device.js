// On device: a small model in a worker of this page. Works without internet once it is downloaded.
import { names } from "./match";
import { openMic } from "./mic";

const QUIET_MS = 2 * 60 * 1000;
let worker = null; // kept, so the model is loaded once

export const canListenHere = () => typeof WebAssembly === "object" && typeof Worker === "function";

export async function listenHere(items, { onText, onStop, onLoading }) {
  let close;
  let ready = false;
  let over = false;
  let quiet;
  worker ||= new Worker(`${import.meta.env.BASE_URL}shruti-1/worker.js`);
  const mine = worker;
  function stop(why = "") {
    if (over) return;
    over = true;
    clearTimeout(quiet);
    close?.();
    mine.postMessage({ type: "stop" }); // the last words still come
    onStop(why);
  }
  const heard = () => {
    clearTimeout(quiet);
    quiet = setTimeout(() => stop("Stopped: nobody spoke for 2 minutes."), QUIET_MS);
  };
  try {
    const loaded = new Promise((resolve, reject) => {
      const fail = (message) => {
        worker = null;
        mine.terminate();
        reject(new Error(message));
        if (ready) stop(message);
      };
      mine.onerror = () => fail("Speech on this device stopped working. Try Cloud.");
      mine.onmessage = ({ data }) => {
        if (data.type === "ready") resolve();
        else if (data.type === "failed") fail(data.message);
        else if (data.type === "loading") onLoading(data.part);
        else if (data.type === "text") {
          if (!over) heard();
          onText(data.text, data.final);
        }
      };
    });
    loaded.catch(() => {});
    mine.postMessage({ type: "start", hints: [...names(items), "box", "piece"] });
    close = await openMic(
      (sound) => ready && !over && mine.postMessage({ type: "sound", data: sound }, [sound]),
      () => stop("The microphone was closed."),
    );
    await loaded;
    ready = true;
    heard();
    return stop;
  } catch (e) {
    over = true;
    close?.();
    throw e;
  }
}
