<script setup>
// One PDF over the whole screen: pages below each other, drawn as they come into view. See view.js.
import { nextTick, onBeforeUnmount, onMounted, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import { openPdf, viewer } from "./view";

const { title, url } = viewer.open;
const STEPS = [1, 1.5, 2, 3];
const step = ref(0);
const error = ref("");
const pages = shallowRef([]); // [{ n, ratio }]
const box = ref(null);
const width = ref(0);
const file = ref("");
const stop = new AbortController();
let task = null;
let doc = null;
let watcher = null;
let name = "";
const drawn = new Map(); // canvas: its render task

const pageWidth = () => Math.round(width.value * STEPS[step.value]);

async function start() {
  error.value = "";
  try {
    const found = await openPdf(url, stop.signal);
    if (stop.signal.aborted) return found.task.destroy();
    task = found.task;
    file.value = URL.createObjectURL(found.file);
    name = `${title}.pdf`.replace(/[\\/:*?"<>|]/g, "-");
    doc = await task.promise;
    // Every page is as large as the first until it is drawn: hundreds need not be read to show one.
    const { width: w, height: h } = (await doc.getPage(1)).getViewport({ scale: 1 });
    pages.value = Array.from({ length: doc.numPages }, (_, i) => ({ n: i + 1, ratio: h / w }));
    await nextTick();
    watch();
  } catch (e) {
    if (stop.signal.aborted) return;
    error.value = e.offline || e.auth || e.told ? e.message : "This PDF could not be shown.";
  }
}
function measure() {
  if (box.value) width.value = box.value.clientWidth - 24;
}
function watch() {
  watcher?.disconnect();
  watcher = new IntersectionObserver((seen) => seen.forEach((s) => (s.isIntersecting ? draw(s.target) : clear(s.target))), { root: box.value, rootMargin: "800px 0px" });
  for (const canvas of box.value.querySelectorAll("canvas")) watcher.observe(canvas);
}
async function draw(canvas) {
  if (drawn.has(canvas) || !doc) return;
  drawn.set(canvas, null);
  try {
    const page = await doc.getPage(Number(canvas.dataset.page));
    if (!drawn.has(canvas)) return;
    const plain = page.getViewport({ scale: 1 });
    const sharp = Math.min(2, window.devicePixelRatio || 1);
    // Tablets refuse a canvas that is too large and show nothing.
    const scale = Math.min((pageWidth() / plain.width) * sharp, Math.sqrt(12e6 / (plain.width * plain.height)));
    const viewport = page.getViewport({ scale });
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    canvas.style.aspectRatio = `${plain.width} / ${plain.height}`;
    const render = page.render({ canvasContext: canvas.getContext("2d"), viewport });
    drawn.set(canvas, render);
    await render.promise;
    canvas.dataset.ready = "1";
  } catch (e) {
    if (e?.name !== "RenderingCancelledException") drawn.delete(canvas);
  }
}
function clear(canvas) {
  if (!drawn.has(canvas)) return;
  drawn.get(canvas)?.cancel();
  drawn.delete(canvas);
  delete canvas.dataset.ready;
  canvas.width = canvas.height = 0;
}
async function redraw(change) {
  const { scrollTop = 0, scrollHeight = 1 } = box.value || {};
  for (const canvas of [...drawn.keys()]) clear(canvas);
  change();
  await nextTick();
  if (!box.value) return;
  box.value.scrollTop = (scrollTop / scrollHeight) * box.value.scrollHeight;
  if (doc) watch();
}
const zoom = (by) => redraw(() => (step.value = Math.min(STEPS.length - 1, Math.max(0, step.value + by))));
let turned = null;
function resized() {
  clearTimeout(turned);
  turned = setTimeout(() => box.value && box.value.clientWidth - 24 !== width.value && redraw(measure), 200);
}
const close = () => (viewer.open = null);
const key = (e) => e.key === "Escape" && close();

onMounted(() => {
  measure();
  start();
  window.addEventListener("resize", resized);
  window.addEventListener("keydown", key);
});
onBeforeUnmount(() => {
  stop.abort();
  clearTimeout(turned);
  watcher?.disconnect();
  for (const canvas of [...drawn.keys()]) clear(canvas);
  task?.destroy();
  if (file.value) URL.revokeObjectURL(file.value);
  window.removeEventListener("resize", resized);
  window.removeEventListener("keydown", key);
});
</script>

<template>
  <div class="viewer" role="dialog" aria-modal="true" :aria-label="title">
    <header class="bar">
      <button class="square" aria-label="Back" @click="close"><Icon name="back" /></button>
      <strong class="grow viewer-title">{{ title }}</strong>
      <span v-if="pages.length" class="muted">{{ pages.length }} {{ pages.length === 1 ? "page" : "pages" }}</span>
      <button class="square zoom" aria-label="Smaller" :disabled="!pages.length || !step" @click="zoom(-1)">−</button>
      <button class="square zoom" aria-label="Larger" :disabled="!pages.length || step === STEPS.length - 1" @click="zoom(1)">+</button>
      <a v-if="file" class="btn" :href="file" :download="name">Download</a>
    </header>
    <div ref="box" class="viewer-pages">
      <p v-if="error" class="hint">{{ error }}<br /><button @click="start">Try again</button></p>
      <p v-else-if="!pages.length" class="hint">Opening...</p>
      <canvas v-for="p in pages" :key="p.n" :data-page="p.n" width="0" height="0" :style="{ width: `${pageWidth()}px`, aspectRatio: `1 / ${p.ratio}` }"></canvas>
    </div>
  </div>
</template>
