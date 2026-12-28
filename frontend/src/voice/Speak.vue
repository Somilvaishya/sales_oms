<script setup>
// Speak and the note, and under them, right above the lines of the order, what was understood as cards. The item tiles
// stay in view. Nothing gets into the order without a tap on a card.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { call } from "../api";
import { catalogue } from "../catalogue";
import Icon from "../Icon.vue";
import { active } from "../session";
import { net } from "../store";
import { actionOf, discountOf, offOf, qtyOf, remarksOf, saidOff, targetOf, toChange, uomOf, validQty } from "./card";
import Card from "./Card.vue";
import { canListenHere, listenHere } from "./device";
import { listenCloud } from "./listen";
import { clearer, completes, continues, indexItems, joined, likely, match } from "./match";
import "./speak.css";

const props = defineProps({ order: Object, items: Array });
const emit = defineEmits(["changed"]);

const MOST = 40;
const WAIT = 15000; // ms a quantity, remark or discount may come after its item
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
const cards = ref([]); // in the order they were said, so that a new one never moves the others
const index = computed(() => indexItems(props.items));
let stop = null;
let gone = false;
let sentence = 1;
let taken = []; // cards tapped in: their sentence may go on after the tap
let nextId = 1;
let open = null; // the sentence that still lacks something: { text, id, count, note, tail, at }, as match() says it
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

// What a card is about: its items, or the whole order.
const codesOf = (card) => (card.action === "all" ? ["*"] : card.options.map((o) => o.code));
const same = (card, codes) => codesOf(card).some((code) => codes.includes(code));

const sign = (c) => JSON.stringify([c.action, codesOf(c), c.qty, c.uom, saidOff(c)]);

// The cards of a sentence are replaced, each in its own place, as more of it is heard.
// `note` and `off` were said without an item.
function show(text, id, suggestions, { note = "", off = null, more = false } = {}) {
  const old = cards.value.filter((c) => c.sentence === id && !c.done);
  const earlier = cards.value.filter((c) => c.sentence < id && !["remove", "all"].includes(c.action) && !c.done).reverse(); // newest first
  for (const c of more ? [] : cards.value) {
    delete c.later?.[id];
    delete c.laterOff?.[id];
  }
  const attach = (card, remarks, percent) => {
    if (remarks) card.later = { ...card.later, [id]: remarks };
    if (percent || (percent === 0 && offOf(card))) card.laterOff = { ...card.laterOff, [id]: percent };
  };
  const asked = [];
  for (const s of suggestions) {
    // Said again with a remark or a discount while its card still waits: it goes on that card.
    const card = (s.remarks || s.off !== undefined) && s.options.length === 1 && (s.guessed || ["remark", "discount"].includes(s.action)) && earlier.find((c) => c.options.length === 1 && same(c, [s.options[0].code]));
    if (card) attach(card, s.remarks, s.off);
    else asked.push(s);
  }
  const percent = off && !off.all ? off.off : undefined;
  if (off?.all) {
    // Cards that wait show it, the lines get it from one card that says how many they are.
    for (const c of [...earlier, ...asked]) c.sentence ? attach(c, "", off.off) : c.action !== "remove" && (c.off ??= off.off || undefined);
    if (props.order.items.length) asked.push({ action: "all", options: [], qty: 0, uom: "", noUnit: "", remarks: "", off: off.off });
  } else if ((note || percent !== undefined) && !suggestions.length) {
    const line = lastLine();
    // About the item said last, whether its card still waits or was tapped in already.
    const newest = Math.max(0, ...taken.filter((t) => props.order.items.includes(t.line)).map((t) => t.sentence));
    if (earlier.length && earlier[0].sentence >= newest) attach(earlier[0], note, percent);
    else if (line && catalogue.items[line.code]) asked.push({ action: note ? "remark" : "discount", off: percent, options: [catalogue.items[line.code]], qty: line.qty, uom: line.uom, noUnit: "", remarks: note, line });
  }
  const given = (s, line) => s.off === undefined || discountOf(line) === s.off;
  const noted = (s) => {
    if (s.action === "discount") return given(s, targetOf(s, props.order));
    return s.action === "remark" && props.order.items.some((l) => l.code === s.options[0].code && holds(l.remarks, s.remarks) && given(s, l));
  };
  const now = Date.now();
  const fresh = asked
    .filter((s) => !noted(s) && !refused.some((r) => r.sentence === id && same(s, r.codes)))
    .map((s) => {
      const done = taken.findLast((t) => t.sentence === id && same(s, [t.code]));
      if (!done) return s;
      const off = s.off === done.off ? undefined : s.off;
      if (s.action === "all") return off === undefined ? null : s;
      if (s.guessed) s = { ...s, qty: done.qty, uom: done.uom };
      // Tapped while the number was still being spoken: "do" ... "do sau". Compared with what was heard then, not
      // with a quantity corrected on the card.
      const equal = s.qty === done.qty && (s.uom || done.uom) === done.uom;
      const noted = s.remarks === done.remarks;
      if (equal && noted && off === undefined) return null;
      return { ...s, off, action: !equal ? "set" : noted ? "discount" : "remark", options: s.options.filter((o) => o.code === done.code), line: done.line, uom: s.uom || done.uom };
    })
    .filter(Boolean)
    .map((s) => {
      const before = old.find((c) => same(c, codesOf(s)));
      const card = { ...s, sentence: id, heard: text, later: before?.later, laterOff: before?.laterOff, edit: before?.edit, id: before?.id || nextId++ };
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
  show(text, id, whole ? read.suggestions : read.suggestions.filter((s) => s.options.length === 1), final ? { note: read.note, off: read.off } : {});
  return read;
}

const understood = (id) => cards.value.some((c) => c.sentence === id || c.later?.[id] || c.laterOff?.[id] !== undefined);

// Returns the sentence it was taken as.
function hear(text, final) {
  live.value = final ? "" : text;
  if (!text.trim()) return 0;
  active(); // talking is using the tablet
  began ||= Date.now();
  // The listener ends a sentence at a short pause: "gulal pink" ... "teen box" is one order all the same.
  const recent = open && began - open.at < WAIT;
  // "gulal pink do box discount" ... "paanch"
  const ends = recent && !open.note && completes(open.tail, text);
  const more = ends || (recent && (open.note || (open.count && (continues(index.value, text) || (!final && joining && continues(index.value, text.replace(/\s*\S+$/, ""))))))); // its last word may be half said
  if (joining && !more) look(open.text, open.id, true, true); // "do" was the start of something else
  joining = Boolean(more);
  if (more) show("", sentence, []);
  const whole = more ? joined(open.text, text, open.note || ends) : text;
  const id = more ? open.id : sentence;
  const read = look(whole, id, final || joining, final);
  if (!final) return id;
  last.value = { text, found: understood(id), named: read.named };
  if (more || read.named || read.open || read.tail) {
    open = read.open || read.tail ? { text: whole, id, count: read.open === "count", note: read.open === "note", tail: read.tail, at: Date.now() } : null;
  }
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
      .map((f) => ({ action: f.action, options: [catalogue.items[f.code]], qty: f.qty || 1, uom: f.uom, noUnit: "", remarks: f.remarks, ...(f.discount && { off: f.discount }) }));
    if (!extra.length) return;
    show(text, id, [...shown, ...extra], { more: true });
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
  let newest = ""; // live text of this sentence
  const events = {
    onText: (text, final) => {
      if (gone) return;
      const said = final && place === "device" ? clearer(index.value, newest, text) : text;
      newest = final ? "" : text;
      calmly(final ? "final" : "live", () => hear(said, final));
    },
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
  const entry = { sentence: card.sentence, codes: codesOf(card) };
  refused = [...refused, entry].slice(-20);
  finish(card, `Left out: ${card.action === "all" ? "discount on the whole order" : card.options.map((o) => o.name).join(", ")}`, () => (refused = refused.filter((r) => r !== entry)), true);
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
function giveAll(card) {
  const off = offOf(card);
  const before = toChange(card, props.order).map((line) => [line, line.discount]);
  if (!before.length) return;
  for (const [line] of before) line.discount = off;
  const entry = { sentence: card.sentence, code: "*", off: saidOff(card) };
  taken.push(entry);
  const lines = `${before.length} ${before.length === 1 ? "line" : "lines"}`;
  finish(card, off ? `${off}% off on ${lines}` : `Discount taken off ${lines}`, () => {
    for (const [line, discount] of before) line.discount = discount;
    taken = taken.filter((t) => t !== entry);
    emit("changed");
  });
  emit("changed");
}
function accept(card, item) {
  if (!settled(card)) return;
  if (card.action === "all") return giveAll(card);
  if (!validQty(card, props.order)) return;
  const action = actionOf(card, props.order);
  if (action === "remove") return takeOut(card, item);
  const lines = props.order.items;
  const uom = uomOf(card, item, props.order);
  const qty = Number(qtyOf(card));
  const remarks = remarksOf(card);
  const off = offOf(card);
  const at = off ? ` at ${off}% off` : "";
  const fits = (l) => l.code === item.code && l.uom === uom && (l.remarks || "") === remarks && (off === undefined || discountOf(l) === off);
  let line = action === "add" ? lines.find(fits) : targetOf(card, props.order);
  let text = `Added ${qty} ${uom} ${item.name}${at}`;
  let undo;
  if (line) {
    const changed = line;
    const before = { qty: line.qty, uom: line.uom, remarks: line.remarks, discount: line.discount };
    undo = () => Object.assign(changed, before);
    if (action === "add") {
      line.qty = Number(line.qty) + qty;
      text += `, now ${line.qty}`;
    } else {
      if (action === "set") Object.assign(line, { qty, uom });
      if (off !== undefined) line.discount = off;
      line.remarks = joinRemarks(line.remarks, remarks);
      text = `${item.name} is now ${qty} ${uom}${at}`;
      if (action === "remark") text = `Remark added to ${item.name}${at && ","}${at}`;
      if (action === "discount") text = off ? `${item.name}: ${off}% off` : `Discount taken off ${item.name}`;
    }
  } else {
    lines.push({ code: item.code, name: item.name, qty, uom, remarks, discount: off || 0 });
    const added = (line = lines.at(-1));
    undo = () => lines.includes(added) && lines.splice(lines.indexOf(added), 1);
  }
  const entry = { sentence: card.sentence, code: item.code, qty: card.qty, uom: card.uom || uom, remarks: card.remarks, off: card.off, line };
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
watch(cards, () => nextTick(measure), { deep: true });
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
      <span v-else class="speak-live grow" aria-live="polite">
        <template v-if="state === 'starting'"><b>Wait, not listening yet</b><small>{{ loading ? `Downloading the speech model once: ${Math.round(loading * 100)}%` : "Getting the microphone ready" }}</small></template>
        <template v-else><b :class="{ live }">{{ live || "Speak now: item and quantity" }}</b><small v-if="!last">{{ where === "device" ? "Understood on this tablet" : "Understood by Sarvam" }}</small></template>
      </span>
    </div>
    <p v-if="last && state === 'on'" class="speak-last" :class="{ unsure: !last.found }">{{ last.found ? "Heard" : last.named ? "Not clear" : "No item in" }}: {{ last.text }}</p>
    <p v-if="problem" class="speak-problem">{{ problem }}</p>

    <section v-if="cards.length" class="suggested" aria-label="What was understood" @pointerdown.capture="press">
      <div ref="scroller" class="cards" @scroll.passive="measure">
        <Card v-for="card in cards" :id="`oms-card-${card.id}`" :key="card.id" :card="card" :order="order" @accept="accept(card, $event)" @dismiss="dismiss(card)" />
      </div>
      <button v-if="below" class="more-below" @click="scroller.scrollBy({ top: scroller.clientHeight * 0.8, behavior: 'smooth' })">{{ below }} more below <Icon name="down" /></button>
    </section>
  </div>
</template>
