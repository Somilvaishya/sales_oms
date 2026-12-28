<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { call } from "./api";
import { catalogue, customers, usualOf } from "./catalogue";
import { blankOrder, cancel as cancelOrder, complete, draftFor, fromServer, mine, net, orders, persist as persistAll, push, touch, unsent } from "./store";

const props = defineProps({ target: Object });
const emit = defineEmits(["close"]);

const known = mine().find((o) =>
  props.target.uuid ? o.client_uuid === props.target.uuid : props.target.name && o.name === props.target.name,
);
const order = ref(known || reactive(blankOrder()));
const loadError = ref("");
const loading = ref(Boolean(props.target.name));
let timer = null;

// ---- catalogue
const broken = reactive({});
const search = ref("");
const group = ref("");
// The party's usual items first, then the rest A to Z.
const rank = computed(() => new Map(usualOf(order.value.customer).map((code, i) => [code, i])));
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
const total = computed(() => order.value.items.reduce((sum, l) => sum + (Number(l.qty) || 0), 0));
const uomsOf = (line) => Object.keys(catalogue.items[line.code]?.uoms || { [line.uom]: 1 });

// ---- saving: on the tablet at once, to the server 3 seconds after the last change and on leaving
function changed() {
  touch(order.value);
  clearTimeout(timer);
  timer = setTimeout(save, 3000);
}
function save() {
  clearTimeout(timer);
  return push(order.value);
}
const status = computed(() => {
  const o = order.value;
  if (!o.rev && !o.name) return "";
  if (net.sending === o.client_uuid) return "saving";
  if (!unsent(o)) return "saved";
  if (o.error) return "error";
  return net.online ? "pending" : "local";
});

const cancelling = ref(false);
async function drop() {
  const o = order.value;
  const what = `${o.customer_name || "no party"}, ${o.items.length} items`;
  if (!confirm(`Remove this order (${what})?${o.name ? " It is removed from ERPNext too." : ""}`)) return;
  clearTimeout(timer);
  cancelling.value = true;
  try {
    await cancelOrder(o);
    emit("close");
  } catch (e) {
    if (e.offline) {
      net.online = false;
      alert("The order is not cancelled. Cancelling needs a connection.");
    } else if (e.auth) net.auth = true;
    else o.error = e.message;
  }
  cancelling.value = false;
}

async function leave() {
  await Promise.race([save(), new Promise((r) => setTimeout(r, 1500))]);
  const o = order.value;
  if (unsent(o) && !complete(o)) {
    if (!confirm("This order needs a party and items before it can be sent. Keep it on the tablet?")) delete orders[o.client_uuid];
    persistAll();
  }
  emit("close");
}
async function print() {
  if (!(await save()) || !order.value.name) return;
  window.open(
    `/api/method/frappe.utils.print_format.download_pdf?doctype=Sales%20Order&name=${encodeURIComponent(order.value.name)}`,
  );
}

// ---- lines
// Tapping an item again raises its latest line.
function add(code) {
  const line = order.value.items.findLast((l) => l.code === code);
  if (line) line.qty = Number(line.qty) + 1;
  else {
    const item = catalogue.items[code];
    order.value.items.push({ code, name: item.name, qty: 1, uom: item.default_uom, remarks: "" });
  }
  changed();
}
// Another line of the same item, for a second colour.
function addLine(index) {
  const { code, name, uom } = order.value.items[index];
  order.value.items.splice(index + 1, 0, { code, name, qty: 1, uom, remarks: "" });
  changed();
}
function step(line, by) {
  line.qty = Math.max(1, (Number(line.qty) || 0) + by);
  changed();
}
// A wrong tap on delete can be taken back.
const removed = ref(null);
let removedTimer = null;
function remove(index) {
  const [line] = order.value.items.splice(index, 1);
  removed.value = { line, index };
  clearTimeout(removedTimer);
  removedTimer = setTimeout(() => (removed.value = null), 6000);
  changed();
}
function undo() {
  const { line, index } = removed.value;
  order.value.items.splice(index, 0, line);
  removed.value = null;
  changed();
}
const missingQty = computed(() => order.value.items.some((l) => !(Number(l.qty) > 0)));

// The server refused this copy; drop it and take the office one.
async function takeOffice() {
  if (!confirm("Your unsent changes to this order will be removed. Continue?")) return;
  try {
    order.value = fromServer(await call("sales_oms.api.get_order", { name: order.value.name }));
  } catch (e) {
    loadError.value = e.message;
  }
}

// ---- party: searched on the tablet, so it works without a connection
const partyText = ref("");
const partyOpen = ref(false);
const parties = computed(() => {
  if (!partyOpen.value) return [];
  const q = partyText.value.trim().toLowerCase();
  return customers.list.filter((c) => !q || `${c.name} ${c.customer_name}`.toLowerCase().includes(q)).slice(0, 20);
});
const joined = ref("");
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
  clearTimeout(removedTimer);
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
      <button @click="leave" aria-label="Back">&#8592;</button>
      <strong class="no">{{ order.name || "New order" }}</strong>
      <div class="party grow">
        <span v-if="order.name" class="fixed">{{ order.customer_name }}</span>
        <input v-else v-model="partyText" :placeholder="order.customer_name || 'Select party'" @focus="partyOpen = true" @input="partyOpen = true" />
        <ul v-if="parties.length">
          <li v-for="p in parties" :key="p.name" @click="pickParty(p)">{{ p.customer_name }} <small>{{ p.territory }}</small></li>
        </ul>
      </div>
      <label>Delivery <input type="date" v-model="order.delivery_date" :min="order.order_date || order.transaction_date" @change="changed" /></label>
      <span class="status" :class="status">
        {{ { pending: "Not sent yet", saving: "Sending...", saved: "Saved", error: "Refused", local: "Saved on tablet" }[status] }}
      </span>
      <button v-if="status === 'error' || status === 'local'" @click="save">Retry</button>
      <button class="primary" :disabled="!order.items.length || !net.online" @click="print">Print / PDF</button>
    </header>
    <p v-if="loadError || order.error" class="banner">
      {{ loadError || order.error }}
      <button v-if="order.error && order.name" @click="takeOffice">Load office copy</button>
    </p>
    <p v-else-if="net.auth" class="banner">Your login has ended. Go back and login again; this order is kept.</p>
    <p v-else-if="!net.online" class="banner warn">No internet. This order is kept on the tablet and sent when it returns.</p>
    <p v-else-if="order.name && !order.items.length && !loading" class="banner warn">ERPNext still has this order. Add an item, or tap Cancel order to remove it.</p>
    <p v-else-if="order.items.length && !order.customer && !finding" class="banner warn">Select a party to save this order.</p>
    <p v-else-if="joined" class="banner">This party already has an open order ({{ joined }}). Items are added to it.</p>
    <p v-else-if="missingQty" class="banner warn">Enter a quantity for every item to save this order.</p>

    <main v-if="!loading && !(loadError && !order.name)" class="panes">
      <section class="items">
        <input v-model="search" placeholder="Search item name or code" />
        <nav class="chips">
          <button :class="{ on: !group }" @click="group = ''">All</button>
          <button v-for="g in groups" :key="g" :class="{ on: group === g }" @click="group = g">{{ g }}</button>
        </nav>
        <div class="grid scroll">
          <div v-for="i in shown" :key="i.code" class="tile" role="button" tabindex="0" @keydown.enter.prevent="add(i.code)" @pointerdown="down($event, i.code)" @click="tap(i.code)" @contextmenu.prevent>
            <img v-if="i.image && !broken[i.code]" @error="broken[i.code] = true" :src="i.image" loading="lazy" draggable="false" alt="" />
            <div v-else class="noimg">No photo</div>
            <b>{{ i.name }}</b>
            <small>{{ i.code }} &middot; {{ i.default_uom }}</small>
            <span v-if="inOrder[i.code]" class="badge">{{ inOrder[i.code] }}</span>
          </div>
          <p v-if="!shown.length" class="hint">No items. Add them in OMS Settings.</p>
        </div>
      </section>

      <section class="order" :class="{ dropping: ghost }">
        <div class="scroll grow">
          <p v-if="!order.items.length" class="hint">Tap an item, or hold and drag it here.</p>
          <div v-for="(line, index) in order.items" :key="line.row || line.code + index" class="line">
            <div class="row">
              <div class="grow"><b>{{ line.name }}</b><small>{{ line.code }}</small></div>
              <button aria-label="Less" @click="step(line, -1)">&minus;</button>
              <input class="qty" type="number" inputmode="decimal" min="0" v-model.number="line.qty" @input="changed" @focus="$event.target.select()" />
              <button aria-label="More" @click="step(line, 1)">+</button>
              <select v-model="line.uom" aria-label="Unit" @change="changed">
                <option v-for="u in uomsOf(line)" :key="u">{{ u }}</option>
              </select>
              <button class="del" aria-label="Remove item" @click="remove(index)">&#10005;</button>
            </div>
            <div class="remarks">
              <input v-model="line.remarks" class="grow" maxlength="500" placeholder="Delivery remarks (colour etc.)" @input="changed" />
              <button aria-label="Add another line of this item" @click="addLine(index)">+ Colour</button>
            </div>
          </div>
        </div>
        <p v-if="removed" class="undo">{{ removed.line.name }} removed <button @click="undo">Undo</button></p>
        <footer>
          <span>{{ order.items.length }} items</span>
          <button v-if="order.name || order.items.length" class="cancel" :disabled="cancelling || finding" @click="drop">Cancel order</button>
          <span>Total qty: {{ total }}</span>
        </footer>
      </section>
    </main>
    <div v-if="ghost" class="ghost" :style="{ left: ghost.x + 'px', top: ghost.y + 'px' }">{{ catalogue.items[ghost.code]?.name }}</div>
  </div>
</template>
