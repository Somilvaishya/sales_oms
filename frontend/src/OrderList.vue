<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { call } from "./api";
import { day } from "./format";
import Icon from "./Icon.vue";
import { mine, missing, net, unsent } from "./store";
import UserMenu from "./UserMenu.vue";

defineEmits(["open", "pending", "ledger", "pin"]);
const features = window.oms_features || {};
const server = ref(JSON.parse(localStorage.getItem("oms-list") || "[]"));
const txt = ref("");
const NEEDS = { items: "No items left", party: "Needs a party", qty: "Needs a quantity", date: "Needs a delivery date" };
const STATUS = ["Draft", "Submitted", "Cancelled"];

let asked = 0;
let typing = null;
async function load() {
  const mineNow = ++asked;
  const q = txt.value;
  try {
    const res = await call("sales_oms.api.list_orders", { txt: q });
    if (mineNow !== asked) return; // an older, slower answer
    server.value = res;
    if (!q) localStorage.setItem("oms-list", JSON.stringify(res));
    net.online = true;
  } catch (e) {
    if (e.offline) net.online = false;
  }
}
onMounted(load);
watch(txt, () => {
  clearTimeout(typing);
  typing = setTimeout(load, 300);
});

// Orders still on the tablet come first, then what the server has.
const rows = computed(() => {
  const q = txt.value.trim().toLowerCase();
  const local = mine()
    .filter(unsent)
    .sort((a, b) => b.updated - a.updated)
    .map((o) => ({
      key: o.client_uuid, uuid: o.client_uuid, name: o.name, customer_name: o.customer_name || "(no party)",
      date: o.order_date, qty: o.items.reduce((s, l) => s + (Number(l.qty) || 0), 0),
      status: o.error ? `Refused: ${o.error}` : NEEDS[missing(o)] || "Waiting to sync", error: Boolean(o.error), local: true, docstatus: 0,
    }));
  const taken = new Set(local.map((o) => o.name).filter(Boolean));
  const rest = server.value
    .filter((o) => !taken.has(o.name))
    .map((o) => ({
      key: o.name, name: o.name, customer_name: o.customer_name, date: o.transaction_date,
      qty: o.total_qty, status: STATUS[o.docstatus], docstatus: o.docstatus, discount: o.docstatus === 0 ? o.oms_discount_status : "",
    }));
  return [...local, ...rest].filter((o) => !q || o.customer_name.toLowerCase().includes(q));
});
const waiting = computed(() => mine().filter(unsent).length);
const todo = computed(() => mine().filter((o) => unsent(o) && missing(o)).length);
const printUrl = (name) =>
  `/api/method/sales_oms.prints.order?name=${encodeURIComponent(name)}`;
</script>

<template>
  <div class="screen">
    <header class="bar">
      <button class="primary" @click="$emit('open', {})"><Icon name="plus" /> New Order</button>
      <button @click="$emit('pending')"><Icon name="sheet" /> Pending Sheet</button>
      <button v-if="features.ledger" @click="$emit('ledger')"><Icon name="sheet" /> Party Ledger</button>
      <label class="search grow"><Icon name="search" /><input v-model="txt" placeholder="Search party" /></label>
      <span v-if="waiting" class="status pending">{{ todo ? `${todo} not finished` : `${waiting} waiting to sync` }}</span>
      <UserMenu @pin="$emit('pin')" />
    </header>
    <p v-if="!net.online" class="banner warn">No internet. Orders are kept on this tablet and sent when it returns.</p>
    <div class="scroll page">
      <table v-if="rows.length" class="orders">
        <thead><tr><th>Party</th><th>Date</th><th class="num">Qty</th><th>Status</th><th></th></tr></thead>
        <tbody>
          <tr v-for="o in rows" :key="o.key" :class="{ so: o.docstatus === 0 }" @click="o.docstatus === 0 && $emit('open', { uuid: o.uuid, name: o.name })">
            <td><b>{{ o.customer_name }}</b><small>{{ o.name || "Not sent yet" }}</small></td><td>{{ day(o.date) }}</td>
            <td class="num">{{ o.qty }}</td><td><span class="status" :class="o.local ? (o.error ? 'error' : 'pending') : o.status.toLowerCase()">{{ o.status }}</span><small v-if="o.discount">Discount: {{ o.discount.toLowerCase() }}</small></td>
            <td class="num"><a v-if="o.name && !o.local && net.online" class="btn" :href="printUrl(o.name)" target="_blank" @click.stop>PDF</a></td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">{{ txt ? "No order for this party." : "No orders yet. Tap New Order to take the first one." }}</p>
    </div>
  </div>
</template>
