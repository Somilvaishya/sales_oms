<script setup>
// The bar with Speak and the note stays above the order. What was understood opens as cards over the item tiles, so
// that the order is in view while they are checked. Nothing gets into the order without a tap on a card.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { call } from "../api";
import { catalogue } from "../catalogue";
import Icon from "../Icon.vue";
import { active } from "../session";
import { net } from "../store";
import { actionOf, qtyOf, remarksOf, targetOf, uomOf, validQty } from "./card";
import Card from "./Card.vue";
import { canListenHere, listenHere } from "./device";
import { listenCloud } from "./listen";
import { continues, indexItems, joined, likely, match } from "./match";
import "./speak.css";

const props = defineProps({ order: Object, items: Array });
const emit = defineEmits(["changed"]);

const MOST = 40;
const WAIT = 15000; // ms a quantity or remark may come after its item
const STAY = 6000; // ms a tapped card shows what was done, with Undo
const CALM = 2500; // ms without a touch before cards move up
const SETTLE = 350; // ms a card must have stood still to take a tap
const KEEP = "oms-voice"; // so Speak is there without internet too
const config = ref(JSON.parse(localStorage.getItem(KEEP) || "null"));
const state = ref("off"); // off, choosing, starting, on
const where = ref(""); // device, cloud
const loading = ref(0);
const live = ref(""); // words of the sentence being spoken
const problem = ref("");
const note = ref("");
const last = ref(null); // the sentence before it: { text, found }
const panel = ref(false);
const cards = ref([]); // in the order they were said, so that a new one never moves the others
const index = computed(() => indexItems(props.items));
let stop = null;
let gone = false;
let sentence = 1;
let taken = []; // cards tapped in: their sentence may go on after the tap
let nextId = 1;
let open = null; // the sentence that still lacks its quantity or remark: { text, id, note, at }
let began = 0; // when the sentence being spoken started
let joining = false; // it is being read as the rest of `open`
let refused = []; // cards dismissed: a sentence that goes on does not bring them back

// ---- nothing moves or changes under a finger
let holding = false;
let touched = 0;
let moved = 0;
let held = []; // what was heard meanwhile
function calmly(kind, run) {
  if (!holding) return run();
  if (held.at(-1)?.kind === "live") held.pop(); // only the newest version of a sentence counts
  held.push({ kind, run });
}
function press() {
  holding = true;
  touched = Date.now();
}
function release() {
  if (!holding) return;
  touched = Date.now();
  // After the click that belongs to this touch.
  setTimeout(() => {
    holding = false;
    const later = held;
    held = [];
    later.forEach(({ run }) => run());
  }, 60);
}
const settled = (card) => Date.now() - Math.max(card.since, moved) >= SETTLE;
const sweeper = setInterval(() => {
  const now = Date.now();
  if (holding || now - touched < CALM) return;
  const left = cards.value.filter((c) => !c.done || now - c.done.at < STAY);
  if (left.length === cards.value.length) return;
  cards.value = left;
  moved = now;
}, 1000);

onMounted(async () => {
  window.addEventListener("pointerup", release);
  window.addEventListener("pointercancel", release);
  try {
    config.value = await call("sales_oms.voice.api.get_config");
    localStorage.setItem(KEEP, JSON.stringify(config.value));
  } catch (e) {
    if (!e.offline) config.value = null;
  }
});
onBeforeUnmount(() => {
  gone = true;
  clearInterval(sweeper);
  window.removeEventListener("pointerup", release);
  window.removeEventListener("pointercancel", release);
  stop?.();
});

const holds = (text, part) => ` ${text || ""} `.toLowerCase().includes(` ${part.toLowerCase()} `);
function joinRemarks(old, more) {
  if (!more || holds(old, more)) return old || "";
  // "blue" was accepted while "blue colour only" was still being said.
  const kept = (old || "").split(", ").filter((part) => part && !holds(more, part));
  return [...kept, more].join(", ").slice(0, 500);
}

const same = (card, codes) => card.options.some((o) => codes.includes(o.code));

const sign = (c) => JSON.stringify([c.action, c.options.map((o) => o.code), c.qty, c.uom]);

// The cards of a sentence are replaced, each in its own place, as more of it is heard.
function show(text, id, suggestions, note = "") {
  const old = cards.value.filter((c) => c.sentence === id && !c.done);
  const earlier = cards.value.filter((c) => c.sentence < id && c.action !== "remove" && !c.done).reverse(); // newest first
  for (const c of cards.value) if (c.later) delete c.later[id];
  const attach = (card, remarks) => (card.later = { ...card.later, [id]: remarks });
  const asked = [];
  for (const s of suggestions) {
    // Said again with a remark while its card still waits: the remark goes on that card.
    const card = s.remarks && s.options.length === 1 && (s.guessed || s.action === "remark") && earlier.find((c) => c.options.length === 1 && same(c, [s.options[0].code]));
    if (card) attach(card, s.remarks);
    else asked.push(s);
  }
  if (note && !suggestions.length) {
    const line = lastLine();
    // About the item said last, whether its card still waits or was tapped in already.
    const newest = Math.max(0, ...taken.filter((t) => props.order.items.includes(t.line)).map((t) => t.sentence));
    if (earlier.length && earlier[0].sentence >= newest) attach(earlier[0], note);
    else if (line && catalogue.items[line.code]) asked.push({ action: "remark", options: [catalogue.items[line.code]], qty: line.qty, uom: line.uom, noUnit: "", remarks: note, line });
  }
  const noted = (s) => s.action === "remark" && props.order.items.some((l) => l.code === s.options[0].code && holds(l.remarks, s.remarks));
  const now = Date.now();
  const fresh = asked
    .filter((s) => !noted(s) && !refused.some((r) => r.sentence === id && same(s, r.codes)))
    .map((s) => {
      const done = taken.findLast((t) => t.sentence === id && same(s, [t.code]));
      if (!done) return s;
      if (s.guessed) s = { ...s, qty: done.qty, uom: done.uom };
      // Tapped while the number was still being spoken: "do" ... "do sau". Compared with what was heard then, not
      // with a quantity corrected on the card.
      const equal = s.qty === done.qty && (s.uom || done.uom) === done.uom;
      if (equal && s.remarks === done.remarks) return null;
      return { ...s, action: equal ? "remark" : "set", options: s.options.filter((o) => o.code === done.code), line: done.line, uom: s.uom || done.uom };
    })
    .filter(Boolean)
    .map((s) => {
      const before = old.find((c) => same(c, s.options.map((o) => o.code)));
      const card = { ...s, sentence: id, heard: text, later: before?.later, edit: before?.edit, id: before?.id || nextId++ };
      return { ...card, since: before && sign(before) === sign(card) ? before.since : now };
    });
  const kept = new Map(fresh.filter((c) => old.some((o) => o.id === c.id)).map((c) => [c.id, c]));
  const added = fresh.filter((c) => !kept.has(c.id));
  const places = cards.value.map((c) => (c.sentence !== id || c.done ? c : kept.get(c.id) || added.shift() || null));
  if (places.includes(null)) moved = now;
  cards.value = [...places.filter(Boolean), ...added].slice(-MOST);
}

// The line a loose remark is about: the one accepted last, unless one was tapped in after it.
function lastLine() {
  const lines = props.order.items;
  const accepted = taken.map((t) => t.line).filter((l) => lines.includes(l));
  const end = lines.at(-1);
  return accepted.length && accepted.includes(end) ? accepted.at(-1) : end;
}

function look(text, id, whole, final) {
  const read = match(index.value, text, props.order.items);
  // "water gun ..." is mostly followed by which one, and a remark by its item: wait for the end of the sentence.
  show(text, id, whole ? read.suggestions : read.suggestions.filter((s) => s.options.length === 1), final ? read.note : "");
  return read;
}

const understood = (id) => cards.value.some((c) => c.sentence === id || c.later?.[id]);

// Returns the sentence it was taken as.
function hear(text, final) {
  live.value = final ? "" : text;
  if (!text.trim()) return 0;
  active(); // talking is using the tablet
  began ||= Date.now();
  // The listener ends a sentence at a short pause: "gulal pink" ... "teen box" is one order all the same.
  const more = open && began - open.at < WAIT && (open.note || continues(index.value, text) || (!final && joining && continues(index.value, text.replace(/\s*\S+$/, "")))); // its last word may be half said
  if (joining && !more) look(open.text, open.id, true, true); // "do" was the start of something else
  joining = Boolean(more);
  if (more) show("", sentence, []);
  const whole = more ? joined(open.text, text, open.note) : text;
  const id = more ? open.id : sentence;
  const read = look(whole, id, final || joining, final);
  if (!final) return id;
  last.value = { text, found: understood(id), named: read.named };
  if (more || read.named || read.open) open = read.open ? { text: whole, id, note: read.open === "note", at: Date.now() } : null;
  began = 0;
  joining = false;
  sentence++;
  // Speech understood on the device stays there.
  if (read.unclear && config.value.ai && net.online && where.value !== "device") askModel(whole, id);
  taken = taken.slice(-20);
  return id;
}

// A quantity for something the tablet does not recognise: a small model has a look. It only adds suggestions;
// a choice between items stays with the salesperson.
async function askModel(text, id) {
  const lines = props.order.items.map(({ code, qty, uom }) => ({ code, qty, uom }));
  const codes = [...new Set([...lines.map((l) => l.code), ...likely(index.value, text)])];
  const found = await call("sales_oms.voice.api.understand", { text, codes, lines }).catch(() => []);
  if (gone || !found?.length) return;
  calmly("more", () => {
    const shown = cards.value.filter((c) => c.sentence === id && !c.done);
    const extra = found
      .filter((f) => catalogue.items[f.code] && !shown.some((c) => same(c, [f.code])))
      .map((f) => ({ action: f.action, options: [catalogue.items[f.code]], qty: f.qty || 1, uom: f.uom, noUnit: "", remarks: f.remarks }));
    if (!extra.length) return;
    show(text, id, [...shown, ...extra]);
    panel.value = true;
  });
}

function toggle() {
  problem.value = "";
  if (state.value === "on") stop();
  else if (state.value !== "starting") state.value = state.value === "off" ? "choosing" : "off";
}
async function begin(place) {
  where.value = place;
  loading.value = 0;
  state.value = "starting";
  last.value = null;
  panel.value = true;
  const events = {
    onText: (text, final) => !gone && calmly(final ? "final" : "live", () => hear(text, final)),
    onLoading: (part) => (loading.value = part),
    onStop: (why) => {
      state.value = "off";
      live.value = "";
      problem.value = why;
      stop = null;
    },
  };
  try {
    // The party's usual items come first in the names the listener is told to expect.
    const ended = await (place === "device" ? listenHere(props.items, events) : listenCloud(config.value, props.items, events));
    if (gone) return ended();
    stop = ended;
    state.value = "on";
  } catch (e) {
    state.value = "off";
    problem.value = e.message;
    panel.value = waiting.value.length > 0;
  }
}

function readNote() {
  const text = note.value.trim();
  if (!text) return;
  problem.value = "";
  where.value = "";
  const parts = text.split(/\n+/).filter((part) => part.trim());
  const found = parts.map((part) => hear(part, true)).some(understood);
  if (!found && !config.value.ai) return (problem.value = "No item of the list found in this note.");
  last.value = { text: parts.join(", "), found: true };
  note.value = "";
  panel.value ||= found;
}

// ---- one card. Dealt with, it stays in its place for a moment, as high as it was: the next one must not slip under
// the finger.
const waiting = computed(() => cards.value.filter((c) => !c.done));
const element = (card) => document.getElementById(`oms-card-${card.id}`);
function finish(card, text, undo, left = false) {
  card.height = element(card)?.offsetHeight;
  const takeBack = () => {
    undo();
    card.done = null;
    card.since = Date.now();
  };
  card.done = { text, left, undo: takeBack, at: Date.now() };
}
function dismiss(card) {
  if (!settled(card)) return;
  const entry = { sentence: card.sentence, codes: card.options.map((o) => o.code) };
  refused = [...refused, entry].slice(-20);
  finish(card, `Left out: ${card.options.map((o) => o.name).join(", ")}`, () => (refused = refused.filter((r) => r !== entry)), true);
}
function takeOut(card, item) {
  const lines = props.order.items;
  const at = lines.findLastIndex((l) => l.code === item.code);
  if (at < 0) return finish(card, `${item.name} is not in the order`, () => {}, true);
  const [line] = lines.splice(at, 1);
  finish(card, `Removed ${item.name}`, () => {
    lines.splice(at, 0, line);
    emit("changed", line);
  });
  emit("changed");
}
function accept(card, item) {
  if (!settled(card) || !validQty(card, props.order)) return;
  const action = actionOf(card, props.order);
  if (action === "remove") return takeOut(card, item);
  const lines = props.order.items;
  const uom = uomOf(card, item, props.order);
  const qty = Number(qtyOf(card));
  const remarks = remarksOf(card);
  let line = action === "add" ? lines.find((l) => l.code === item.code && l.uom === uom && (l.remarks || "") === remarks) : targetOf(card, props.order);
  let text = `Added ${qty} ${uom} ${item.name}`;
  let undo;
  if (line) {
    const changed = line;
    const before = { qty: line.qty, uom: line.uom, remarks: line.remarks };
    undo = () => Object.assign(changed, before);
    if (action === "add") {
      line.qty = Number(line.qty) + qty;
      text += `, now ${line.qty}`;
    } else {
      if (action === "set") Object.assign(line, { qty, uom });
      line.remarks = joinRemarks(line.remarks, remarks);
      text = action === "set" ? `${item.name} is now ${qty} ${uom}` : `Remark added to ${item.name}`;
    }
  } else {
    lines.push({ code: item.code, name: item.name, qty, uom, remarks });
    const added = (line = lines.at(-1));
    undo = () => lines.includes(added) && lines.splice(lines.indexOf(added), 1);
  }
  const entry = { sentence: card.sentence, code: item.code, qty: card.qty, uom: card.uom || uom, remarks: card.remarks, line };
  taken.push(entry);
  finish(card, text, () => {
    undo();
    taken = taken.filter((t) => t !== entry);
    emit("changed");
  });
  emit("changed", line);
}

// ---- cards below the edge: told, never scrolled to by itself
const scroller = ref(null);
const below = ref(0);
function measure() {
  const el = scroller.value;
  if (!el) return (below.value = 0);
  const edge = el.scrollTop + el.clientHeight - 60;
  below.value = waiting.value.filter((c) => (element(c)?.offsetTop ?? 0) > edge).length;
}
watch([cards, panel], () => nextTick(measure), { deep: true });
</script>

<template>
  <div v-if="config?.enabled" class="speak">
    <div class="speak-bar">
      <button class="mic" :class="`is-${state}`" :disabled="state === 'starting' || (state === 'off' && !order.customer)" @click="toggle">
        <Icon v-if="state === 'off' || state === 'on'" :name="state === 'on' ? 'stop' : 'mic'" />
        {{ { off: "Speak", choosing: "Back", starting: "Starting...", on: "Stop listening" }[state] }}
      </button>
      <template v-if="state === 'choosing'">
        <button class="place" :disabled="!canListenHere()" @click="begin('device')"><b>On device</b><small>Works offline, less exact</small></button>
        <button class="place" :disabled="!config.speech || !net.online" @click="begin('cloud')"><b>Cloud</b><small>{{ config.speech ? "Sarvam, more exact" : "No Sarvam key set" }}</small></button>
      </template>
      <span v-else-if="state === 'off' && !order.customer" class="speak-live grow">Select a party first, then speak the order</span>
      <form v-else-if="state === 'off'" class="speak-note grow" @submit.prevent="readNote">
        <textarea v-model="note" rows="1" class="grow" placeholder="Or type / paste a note" @keydown.enter.exact.prevent="readNote"></textarea>
        <button v-if="note.trim()" class="primary">Read</button>
      </form>
      <span v-else class="speak-live grow">{{ panel ? "" : live }}</span>
      <button v-if="!panel && waiting.length" class="to-check" @click="panel = true">{{ waiting.length }} to check</button>
    </div>
    <p v-if="problem" class="speak-problem">{{ problem }}</p>

    <Teleport v-if="panel" to=".panes > .items">
      <section class="heard-panel" aria-label="What was heard" @pointerdown.capture="press">
        <header class="heard-state" :class="`is-${state}`">
          <span class="lamp"><Icon :name="state === 'on' || state === 'starting' ? 'mic' : 'check'" /></span>
          <div class="grow" aria-live="polite">
            <template v-if="state === 'starting'">
              <b>Wait, not listening yet</b>
              <small>{{ loading ? `Downloading the speech model once: ${Math.round(loading * 100)}%` : "Getting the microphone ready" }}</small>
            </template>
            <template v-else>
              <b v-if="state === 'on'" :class="{ live }">{{ live || "Speak now: item and quantity" }}</b>
              <b v-else>{{ waiting.length ? `${waiting.length} to check. Tap Add to put it in the order.` : "All done" }}</b>
              <small v-if="last" :class="{ unsure: !last.found }">{{ last.found ? "Heard" : last.named ? "Not clear" : "No item in" }}: {{ last.text }}</small>
              <small v-else-if="state === 'on'">{{ where === "device" ? "Understood on this tablet" : "Understood by Sarvam" }}</small>
            </template>
          </div>
          <button :class="{ primary: !waiting.length && state === 'off' }" @click="panel = false">Back to items</button>
        </header>
        <div ref="scroller" class="cards" @scroll.passive="measure">
          <p v-if="!cards.length && state === 'on'" class="hint">For example: "Gulal pink 2 box, Water gun large 20 piece blue colour only"</p>
          <Card v-for="card in cards" :id="`oms-card-${card.id}`" :key="card.id" :card="card" :order="order" @accept="accept(card, $event)" @dismiss="dismiss(card)" />
        </div>
        <button v-if="below" class="more-below" @click="scroller.scrollBy({ top: scroller.clientHeight * 0.8, behavior: 'smooth' })">{{ below }} more below <Icon name="down" /></button>
      </section>
    </Teleport>
  </div>
</template>
