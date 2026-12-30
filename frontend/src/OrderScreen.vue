<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, toRaw, watch } from "vue";
import { call } from "./api";
import { ask } from "./ask";
import { catalogue, customers, isFirst, usualOf } from "./catalogue";
import { dateChoices, percent, perUnit, when } from "./format";
import Icon from "./Icon.vue";
import Ledger from "./Ledger.vue";
import Photo from "./Photo.vue";
import { money, priceOf, rateOf, showsPrices } from "./prices";
import { advice, adviceFor, switchesFor } from "./recommend";
import { offers, openSend } from "./send";
import { keepOpen } from "./session";
import UserMenu from "./UserMenu.vue";
import { blankOrder, cancel as cancelOrder, draftFor, fromServer, mine, missing, net, orders, persist as persistAll, push, touch, unsent } from "./store";
import { viewOrder } from "./view";

const Speak = defineAsyncComponent(() => import("./voice/Speak.vue")); // voice

const props = defineProps({ target: Object });
const emit = defineEmits(["close", "pin"]);

const known = mine().find((o) =>
  props.target.uuid ? o.client_uuid === props.target.uuid : props.target.name && o.name === props.target.name,
);
const order = ref(known || reactive(blankOrder()));
watch(() => [order.value.client_uuid, order.value.name], () => keepOpen(order.value), { immediate: true });
const loadError = ref("");
const loading = ref(Boolean(props.target.name));
let timer = null;

// ---- catalogue
const search = ref("");
const group = ref("");
// What is recommended to the party first, then its usual items, then the rest A to Z.
const features = window.oms_features || {};
const loadedItems = computed(() => Boolean(catalogue.since));
const suggested = computed(() => adviceFor(order.value.customer));
const rank = computed(() => {
  const usual = usualOf(order.value.customer);
  const { rank: first, lately } = suggested.value;
  const codes = new Set([...first.keys(), ...usual.filter((c) => !lately.has(c)), ...usual]);
  return new Map([...codes].map((code, i) => [code, i]));
});
const place = (item) => rank.value.get(item.code) ?? Number.MAX_SAFE_INTEGER;
const all = computed(() =>
  Object.values(catalogue.items)
    .map((i) => ({ ...i, find: `${i.code} ${i.name}`.toLowerCase() }))
    .sort((a, b) => place(a) - place(b) || a.name.localeCompare(b.name)),
);
const groups = computed(() => [...new Set(all.value.map((i) => i.group))].sort());
const shown = computed(() => {
  const q = search.value.trim().toLowerCase();
  return all.value.filter(
    (i) => (!group.value || i.group === group.value) && (!q || i.find.includes(q)),
  );
});
// The badge on a tile adds up all the lines of that item.
const inOrder = computed(() => {
  const sum = {};
  for (const l of order.value.items) sum[l.code] = (sum[l.code] || 0) + (Number(l.qty) || 0);
  return sum;
});
const total = computed(() => perUnit(order.value.items));
const priced = computed(() => showsPrices(order.value.customer));
const amount = (line) => rateOf(order.value.customer, line) * (Number(line.qty) || 0);
const value = computed(() => order.value.items.reduce((sum, line) => sum + amount(line), 0));
const unpriced = computed(() => order.value.items.filter((l) => !rateOf(order.value.customer, l)).length);
// "1 Box = 24 Nos", for a unit that holds more than one.
const holds = (line) => {
  const item = catalogue.items[line.code];
  const count = item?.uoms[line.uom] || 1;
  return count === 1 ? "" : ` · 1 ${line.uom} = ${count} ${item.stock_uom}`;
};
const uomsOf = (line) => Object.keys(catalogue.items[line.code]?.uoms || { [line.uom]: 1 });

// ---- saving: on the tablet at once, to the server 3 seconds after the last change and on leaving
function changed() {
  touch(order.value);
  clearTimeout(timer);
  timer = setTimeout(save, 3000);
}
function save() {
  clearTimeout(timer);
  if (missing(order.value)) offerSwitches(); // else once it is sent
  return push(order.value);
}
// Rows are told apart by the line itself: with an id that changes on saving, a remark being typed lost its box.
const keys = new WeakMap();
let lastKey = 0;
function keyOf(thing) {
  const raw = toRaw(thing);
  if (!keys.has(raw)) keys.set(raw, ++lastKey);
  return keys.get(raw);
}
const status = computed(() => {
  const o = order.value;
  if (!o.rev && !o.name) return "";
  if (net.sending === o.client_uuid) return "saving";
  if (!unsent(o)) return "saved";
  if (o.error) return "error";
  if (missing(o)) return "held";
  return net.online ? "pending" : "local";
});

const cancelling = ref(false);
async function drop() {
  const o = order.value;
  const text = `${o.customer_name || "No party"}, ${o.items.length} ${o.items.length === 1 ? "item" : "items"}.${o.name ? " It is removed from ERPNext too." : ""}`;
  const buttons = [{ label: "Remove order", value: true, kind: "danger" }, { label: "Keep order", value: false }];
  if (!(await ask({ title: "Remove this order?", text, buttons }))) return;
  clearTimeout(timer);
  cancelling.value = true;
  try {
    await cancelOrder(o);
    emit("close");
  } catch (e) {
    if (e.offline) {
      net.online = false;
      ask({ title: "The order is not removed", text: "Removing it needs internet." });
    } else if (e.auth) net.auth = true;
    else o.error = e.message;
  }
  cancelling.value = false;
}

// ---- delivery date: always the sales person's choice
const otherDate = ref(false); // choosing another one
const lacks = computed(() => (order.value.name && !order.value.items.length ? "" : missing(order.value)));
const NEED = { party: "Select a party to send this order", qty: "Enter the quantity marked red to send this order", date: "Choose a delivery date to send this order" };
const need = computed(() => (order.value.items.length && !finding.value && NEED[lacks.value]) || "");
function setDate(date) {
  if (!date) return;
  order.value.delivery_date = date;
  otherDate.value = false;
  changed();
}
const openCalendar = (event) => {
  try {
    event.target.showPicker();
  } catch {} // the field itself opens it
};

// Asks for what is still missing: "ready" to send, "leave" as it is, or "" to stay here.
async function settle(stay) {
  const lack = missing(order.value);
  if (!lack) return "ready";
  const later = { label: stay, small: stay && "Not sent until this is filled in", value: "leave" };
  const dates = lack === "date" ? dateChoices().map((c) => ({ label: c.label, small: when(c.date), value: c.date, kind: "primary" })) : [];
  const buttons = [...dates, { label: lack === "date" ? "Another date" : "Go back", value: "", kind: dates.length ? "" : "primary" }, ...(stay ? [later] : [])];
  const answer = await ask({ title: NEED[lack], buttons });
  if (!answer || answer === "leave") return answer || "";
  setDate(answer);
  return "ready";
}

async function leave() {
  const o = order.value;
  if (!o.items.length && !o.name) {
    clearTimeout(timer);
    delete orders[o.client_uuid]; // nothing in it
    persistAll();
  } else if (!o.items.length && unsent(o)) {
    const buttons = [{ label: "Go back", value: "", kind: "primary" }, { label: "Leave it as it is in ERPNext", value: "leave" }];
    if (!(await ask({ title: "This order has no items now", text: "ERPNext still has it with its items. To remove it, go back and tap Cancel order.", buttons }))) return;
    clearTimeout(timer);
    delete orders[o.client_uuid];
    persistAll();
  } else {
    if (unsent(o) && !(await settle("Leave it on this tablet"))) return;
    await Promise.race([save(), new Promise((r) => setTimeout(r, 1500))]);
  }
  emit("close");
}
async function whatsapp() {
  if (!(await settle(""))) return;
  if ((await save()) && order.value.name) openSend("order", order.value.name, order.value.customer_name);
}
async function print() {
  if (!(await settle(""))) return;
  if (!(await save()) || !order.value.name) return;
  viewOrder(order.value.name);
}

// ---- lines
// What was just added or changed comes into view and is marked for a moment.
const list = ref(null);
const lit = ref(0);
let litTimer = null;
function changedLine(line) {
  changed();
  if (!line) return;
  lit.value = keyOf(line);
  clearTimeout(litTimer);
  litTimer = setTimeout(() => (lit.value = 0), 1800);
  nextTick(() => list.value?.querySelector(".line.lit")?.scrollIntoView({ block: "nearest" }));
}
// Tapping an item again raises its latest line.
function add(code) {
  const line = order.value.items.findLast((l) => l.code === code);
  if (line) line.qty = Number(line.qty) + 1;
  else {
    const item = catalogue.items[code];
    order.value.items.push({ code, name: item.name, qty: 1, uom: item.default_uom, remarks: "" });
  }
  changedLine(line || order.value.items.at(-1));
}
// An item there is not enough of: another one to offer. Asked of the server each time the order is saved, and
// while it still waits for its date or a quantity.
const switches = ref({});
async function offerSwitches() {
  const o = order.value;
  if (!advice.on || !o.customer || !o.items.length || !net.online) return;
  const rev = o.rev;
  const found = await switchesFor(o).catch(() => null);
  if (found && order.value === o && o.rev === rev) switches.value = found;
}
watch(() => [order.value.client_uuid, order.value.synced, advice.on], () => order.value.name && !unsent(order.value) && offerSwitches());
const insteadOf = (line) => {
  const item = catalogue.items[switches.value[line.code]];
  return item && !inOrder.value[item.code] ? item : null;
};
function change(line, item) {
  const before = { ...line };
  canUndo(`${line.name} switched to ${item.name}`, () => Object.assign(line, before));
  const old = catalogue.items[line.code]?.uoms[line.uom] || 1;
  if (!(line.uom in item.uoms)) {
    line.qty = Math.ceil(((Number(line.qty) || 1) * old) / item.uoms[item.default_uom]);
    line.uom = item.default_uom;
  }
  Object.assign(line, { code: item.code, name: item.name, rate: 0 });
  changed();
}
// Another line of the same item, for a second colour.
function addLine(index) {
  const { code, name, uom, discount } = order.value.items[index];
  order.value.items.splice(index + 1, 0, { code, name, qty: 1, uom, discount, remarks: "" });
  changedLine(order.value.items[index + 1]);
}
function step(line, by) {
  line.qty = Math.max(1, (Number(line.qty) || 0) + by);
  changed();
}
// A wrong tap on delete or Switch can be taken back.
const back = ref(null);
let backTimer = null;
function canUndo(text, undo) {
  back.value = { text, undo };
  clearTimeout(backTimer);
  backTimer = setTimeout(() => (back.value = null), 8000);
}
function remove(index) {
  const { items } = order.value;
  const [line] = items.splice(index, 1);
  canUndo(`${line.name} removed`, () => items.splice(index, 0, line));
  changed();
}
function undo() {
  back.value.undo();
  back.value = null;
  changed();
}
// An accountant approves discounts in ERPNext before the order is submitted.
const discounted = computed(() => order.value.items.some((l) => Number(l.discount) > 0));
const approval = computed(() => {
  if (order.value.discount_status === "Rejected" && !discounted.value) return "Discount rejected by accounts";
  if (!discounted.value) return "";
  return order.value.discount_status === "Approved" && !unsent(order.value) ? "Discount approved" : "Discount needs approval";
});
function setDiscount(line, event) {
  const value = percent(event.target.value);
  line.discount = value;
  if (Number(event.target.value) !== value) event.target.value = value;
  changed();
}

// The server refused this copy; drop it and take the office one.
async function takeOffice() {
  const buttons = [{ label: "Load office copy", value: true, kind: "primary" }, { label: "Keep mine for now", value: false }];
  if (!(await ask({ title: "Take the office copy?", text: "Your unsent changes to this order will be removed.", buttons }))) return;
  try {
    order.value = fromServer(await call("sales_oms.api.get_order", { name: order.value.name }));
  } catch (e) {
    loadError.value = e.message;
  }
}

// ---- party: searched on the tablet, so it works without a connection
const partyText = ref("");
const partyOpen = ref(!props.target.name && !props.target.uuid); // the first thing to choose
const parties = computed(() => {
  if (!partyOpen.value) return [];
  const q = partyText.value.trim().toLowerCase();
  return customers.list.filter((c) => !q || `${c.name} ${c.customer_name}`.toLowerCase().includes(q)).slice(0, 20);
});
function closeParty() {
  partyOpen.value = false;
  partyText.value = ""; // half a name looked like a chosen party
}
const joined = ref("");
// The server put the lines into the party's open draft: this order is that one now.
watch(() => [order.value, order.value.client_uuid], ([now, id], [old, before]) => now === old && id !== before && (joined.value = now.name));
const finding = ref(false);
// A party has one open draft: choosing it opens that draft, with anything added so far.
async function pickParty(p) {
  partyOpen.value = false;
  partyText.value = "";
  finding.value = true;
  // Without a party nothing is sent while we look.
  order.value.customer = "";
  order.value.customer_name = p.customer_name;
  const draft = await draftFor(p.name, order.value);
  finding.value = false;
  if (draft) {
    const added = order.value.items.map(({ row, ...line }) => line);
    delete orders[order.value.client_uuid];
    persistAll();
    order.value = draft;
    joined.value = draft.name || "on this tablet";
    if (!added.length) return;
    draft.items.push(...added);
  } else {
    order.value.customer = p.name;
    order.value.customer_name = p.customer_name;
    if (!order.value.items.length) return;
  }
  changed();
}

// ---- drag: long-press a tile, then drop it on the order (HTML drag events do not work on touch)
const ghost = ref(null);
let press = null;
let dragged = false;

function down(event, code) {
  dragged = false;
  const { clientX: x, clientY: y } = event;
  press = { x, y, code, timer: setTimeout(() => (ghost.value = { code, x, y }), 250) };
}
function move(event) {
  if (ghost.value) Object.assign(ghost.value, { x: event.clientX, y: event.clientY });
  else if (press && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 10) cancel();
}
function up(event) {
  if (ghost.value) {
    dragged = true;
    if (document.elementFromPoint(event.clientX, event.clientY)?.closest(".order")) add(ghost.value.code);
  }
  cancel();
}
function cancel() {
  clearTimeout(press?.timer);
  press = null;
  ghost.value = null;
}
const tap = (code) => (dragged ? (dragged = false) : add(code));
const holdScroll = (event) => ghost.value && event.preventDefault();
const onHide = () => document.hidden && save();

onMounted(async () => {
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
  window.addEventListener("pointercancel", cancel);
  window.addEventListener("touchmove", holdScroll, { passive: false });
  document.addEventListener("visibilitychange", onHide);
  // The server copy is newer unless the tablet still holds unsent changes.
  if (props.target.name && !(known && unsent(known))) {
    try {
      order.value = fromServer(await call("sales_oms.api.get_order", { name: props.target.name }));
    } catch (e) {
      if (!known) loadError.value = e.offline ? "This order is not on the tablet. It opens when the internet returns." : e.message;
    }
  }
  loading.value = false;
});
onBeforeUnmount(() => {
  clearTimeout(timer);
  clearTimeout(backTimer);
  clearTimeout(litTimer);
  window.removeEventListener("pointermove", move);
  window.removeEventListener("pointerup", up);
  window.removeEventListener("pointercancel", cancel);
  window.removeEventListener("touchmove", holdScroll);
  document.removeEventListener("visibilitychange", onHide);
});
</script>

<template>
  <div class="screen">
    <header class="bar">
      <button class="square" @click="leave" aria-label="Back"><Icon name="back" /></button>
      <div class="party grow">
        <span v-if="order.name" class="fixed"><b>{{ order.customer_name }}</b><small class="no">{{ order.name }}</small></span>
        <input v-else v-model="partyText" :class="order.customer_name ? 'chosen' : 'ask'" :placeholder="order.customer_name || 'Select party'" @focus="partyOpen = true" @input="partyOpen = true" />
        <div v-if="partyOpen" class="shade" @click="closeParty"></div>
        <ul v-if="partyOpen && !parties.length"><li class="none">{{ customers.list.length ? "No party found" : "Your parties are being loaded..." }}</li></ul>
        <ul v-if="parties.length">
          <li v-for="p in parties" :key="p.name" @click="pickParty(p)">{{ p.customer_name }} <small>{{ p.territory }}</small></li>
        </ul>
      </div>
      <span v-if="status" class="status" :class="status">
        {{ { pending: "Not sent yet", saving: "Sending...", saved: "Saved", error: "Refused", local: "Saved on tablet", held: "Not sent" }[status] }}
      </span>
      <button v-if="status === 'error' || status === 'local'" @click="save">Retry</button>
      <button :disabled="!order.items.length || !net.online" @click="print">PDF</button>
      <button v-if="offers.order" :disabled="!order.items.length || !order.customer || !net.online" @click="whatsapp">WhatsApp</button>
      <Ledger v-if="features.ledger" :customer="order.customer" :name="order.customer_name" />
      <UserMenu @pin="$emit('pin')" />
    </header>
    <p v-if="loadError || order.error" class="banner">
      {{ loadError || order.error }}
      <button v-if="order.error && order.name" @click="takeOffice">Load office copy</button>
    </p>
    <p v-else-if="net.auth" class="banner">Your login has ended. Go back and login again; this order is kept.</p>
    <p v-else-if="!net.online" class="banner warn">No internet. This order is kept on the tablet and sent when it returns.</p>
    <p v-else-if="order.name && !order.items.length && !loading" class="banner warn">ERPNext still has this order. Add an item, or tap Cancel order to remove it.</p>
    <p v-else-if="joined" class="banner warn">This party already has an open order ({{ joined }}). Items are added to it{{ order.delivery_date ? `, for delivery on ${when(order.delivery_date)}` : "" }}.</p>

    <main v-if="!loading && !(loadError && !order.name)" class="panes">
      <section class="items">
        <label class="search"><Icon name="search" /><input v-model="search" placeholder="Search item name or code" /><button v-if="search" class="quiet square clear" aria-label="Clear search" @click.prevent="search = ''"><Icon name="close" /></button></label>
        <nav class="chips">
          <button :class="{ on: !group }" @click="group = ''">All</button>
          <button v-for="g in groups" :key="g" :class="{ on: group === g }" @click="group = g">{{ g }}</button>
        </nav>
        <div class="grid scroll">
          <div v-for="i in shown" :key="i.code" class="tile" :class="{ on: inOrder[i.code] }" role="button" tabindex="0" @keydown.enter.prevent="add(i.code)" @pointerdown="down($event, i.code)" @click="tap(i.code)" @contextmenu.prevent>
            <Photo :code="i.code" />
            <b>{{ i.name }}</b>
            <small>{{ i.code }}</small>
            <span v-if="suggested.tags[i.code]" class="why" :class="suggested.tags[i.code].kind">{{ suggested.tags[i.code].text }}</span>
            <span v-if="priced" class="price"><template v-if="priceOf(order.customer, i.code, i.default_uom)">{{ money(priceOf(order.customer, i.code, i.default_uom)) }} <small>/ {{ i.default_uom }}</small></template><small v-else>No price</small></span>
            <span v-if="inOrder[i.code]" class="badge">{{ inOrder[i.code] }}</span>
          </div>
          <p v-if="!shown.length" class="hint">
            <template v-if="!loadedItems">Loading the items...</template>
            <template v-else-if="!all.length">No items. The office adds them in OMS Settings.</template>
            <template v-else>No item found{{ search.trim() ? ` for "${search.trim()}"` : "" }}{{ group ? ` in ${group}` : "" }}.<br /><button @click="((search = ''), (group = ''))">Show all items</button></template>
          </p>
        </div>
      </section>

      <section class="order" :class="{ dropping: ghost }">
        <Speak :key="keyOf(order)" :order="order" :items="all" @changed="changedLine" @undoable="canUndo" /><!-- voice -->
        <div ref="list" class="scroll grow lines">
          <p v-if="!order.items.length" class="hint">{{ order.customer ? "Tap items, or speak the order." : "Select a party to start." }}</p>
          <div v-for="(line, index) in order.items" :key="keyOf(line)" class="line" :class="{ lit: lit === keyOf(line) }">
            <Photo :code="line.code" zoom />
            <div class="row">
              <div class="grow"><b>{{ line.name }}</b><small>{{ line.code }}{{ holds(line) }} <span v-if="isFirst(order.customer, line.code)" class="first">First time buy</span></small>
                <small v-if="priced" class="price"><template v-if="rateOf(order.customer, line)">{{ money(rateOf(order.customer, line)) }} / {{ line.uom }} = <b>{{ money(amount(line)) }}</b></template><template v-else>No price</template></small></div>
              <div class="stepper">
              <button aria-label="Less" @click="step(line, -1)"><Icon name="minus" /></button>
              <input class="qty" :class="{ bad: !(Number(line.qty) > 0) }" type="number" inputmode="decimal" min="0" aria-label="Quantity" v-model.number="line.qty" @input="changed" @focus="$event.target.select()" />
              <button aria-label="More" @click="step(line, 1)"><Icon name="plus" /></button>
              </div>
              <select v-model="line.uom" aria-label="Unit" @change="changed">
                <option v-for="u in uomsOf(line)" :key="u">{{ u }}</option>
              </select>
              <button class="del" aria-label="Remove item" @click="remove(index)"><Icon name="close" /></button>
            </div>
            <p v-if="insteadOf(line)" class="instead"><span class="grow">Offer instead: <b>{{ insteadOf(line).name }}</b></span><button @click="change(line, insteadOf(line))">Switch</button></p>
            <div class="remarks">
              <label class="off"><input type="number" inputmode="decimal" min="0" max="99" :value="line.discount || ''" placeholder="Disc" aria-label="Discount percent" @change="setDiscount(line, $event)" @focus="$event.target.select()" /><span>%</span></label>
              <input v-model="line.remarks" class="grow" maxlength="500" placeholder="Remark: colour, packing..." @input="changed" />
              <button aria-label="Add another line of this item" @click="addLine(index)">+ Colour</button>
            </div>
          </div>
        </div>
        <p v-if="approval && !priced" class="hint">{{ approval }}</p>
        <p v-if="back" class="undo">{{ back.text }} <button @click="undo">Undo</button></p>
        <div v-if="order.customer || order.items.length" class="when" :class="{ need }">
          <p v-if="need || !order.delivery_date || otherDate">{{ need || "Delivery date" }}</p>
          <div v-if="!order.delivery_date || otherDate" class="dates">
            <button v-for="c in dateChoices()" :key="c.date" :class="{ on: order.delivery_date === c.date }" @click="setDate(c.date)">{{ c.label }}<small>{{ when(c.date) }}</small></button>
            <label class="btn">Other<small>Calendar</small><input type="date" aria-label="Another delivery date" :value="order.delivery_date" :min="order.order_date || order.transaction_date" @click="openCalendar" @change="setDate($event.target.value)" /></label>
          </div>
          <div v-else class="date-set"><span class="grow">Delivery <b>{{ when(order.delivery_date) }}</b></span><button @click="otherDate = true">Change</button></div>
        </div>
        <footer>
          <button v-if="order.name || order.items.length" class="cancel" :disabled="cancelling || finding" @click="drop">Cancel order</button>
          <span class="total grow"><b>{{ order.items.length }} {{ order.items.length === 1 ? "item" : "items" }}</b><small>{{ total }}</small></span>
          <span v-if="priced && order.items.length" class="total"><b>{{ money(value) }}</b><small>{{ approval || (unpriced ? `${unpriced} without price` : "Goods value") }}</small></span>
          <button class="primary done" @click="leave">Done</button>
        </footer>
      </section>
    </main>
    <div v-if="ghost" class="ghost" :style="{ left: ghost.x + 'px', top: ghost.y + 'px' }">{{ catalogue.items[ghost.code]?.name }}</div>
  </div>
</template>
