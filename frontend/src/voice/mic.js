// The microphone, as 100 ms pieces of 16 kHz, 16-bit sound.
const RATE = 16000;
const WORKLET = `registerProcessor("oms-mic", class extends AudioWorkletProcessor {
  constructor() { super(); this.out = new Int16Array(${RATE / 10}); this.n = 0; this.at = 0; }
  process([input]) {
    const sound = input[0];
    if (!sound) return true;
    const step = sampleRate / ${RATE};
    for (; this.at < sound.length; this.at += step) {
      const v = Math.max(-1, Math.min(1, sound[Math.floor(this.at)]));
      this.out[this.n++] = v * 32767;
      if (this.n === this.out.length) { this.port.postMessage(this.out.slice().buffer); this.n = 0; }
    }
    this.at -= sound.length;
    return true;
  }
});`;


// Echo cancelling needs Android's MODIFY_AUDIO_SETTINGS, which some kiosk browsers (Headwind 1.29) do not have:
// the microphone then fails with NotReadableError, though it is allowed. Plain sound works without it.
async function record() {
  const ask = (on) =>
    navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: on, noiseSuppression: on, autoGainControl: on },
    });
  try {
    return await ask(true);
  } catch (e) {
    if (e.name !== "NotReadableError" && e.name !== "AbortError") throw e;
    await new Promise((done) => setTimeout(done, 300)); // the failed start lets go of the microphone
    return ask(false);
  }
}

export async function openMic(onSound, onLost) {
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode)
    throw new Error("The microphone needs a secure (https) address.");
  let mic;
  let context;
  let over = false;
  const close = () => {
    over = true;
    mic?.getTracks().forEach((track) => track.stop());
    context?.close().catch(() => {});
  };
  try {
    // Made during the tap: Safari keeps sound shut otherwise.
    context = new AudioContext({ sampleRate: RATE });
    try {
      mic = await record();
    } catch (e) {
      if (e.name === "NotAllowedError") throw new Error("Allow the microphone for this page, then tap Speak again.");
      if (e.name === "NotFoundError") throw new Error("No microphone was found on this device.");
      throw new Error(`The microphone did not start (${e.name}). Check that the browser app has the microphone permission in Android, then reopen it.`);
    }
    const code = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    await context.audioWorklet.addModule(code);
    URL.revokeObjectURL(code);
    const node = new AudioWorkletNode(context, "oms-mic", { numberOfOutputs: 0 });
    node.port.onmessage = ({ data }) => !over && onSound(data);
    context.createMediaStreamSource(mic).connect(node);
    await context.resume();
    mic.getTracks()[0].onended = onLost;
    return close;
  } catch (e) {
    close();
    throw e;
  }
}
