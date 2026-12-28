<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { call } from "./api";
import { mine, net, unsent } from "./store";

defineEmits(["open", "pending"]);
const server = ref(JSON.parse(localStorage.getItem("oms-list") || "[]"));
const txt = ref("");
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
      status: o.error ? `Refused: ${o.error}` : "Waiting to sync", local: true, docstatus: 0,
    }));
  const taken = new Set(local.map((o) => o.name).filter(Boolean));
  const rest = server.value
    .filter((o) => !taken.has(o.name))
    .map((o) => ({
      key: o.name, name: o.name, customer_name: o.customer_name, date: o.transaction_date,
      qty: o.total_qty, status: STATUS[o.docstatus], docstatus: o.docstatus,
    }));
  return [...local, ...rest].filter((o) => !q || o.customer_name.toLowerCase().includes(q));
});
const waiting = computed(() => mine().filter(unsent).length);

async function logout() {
  if (waiting.value && !confirm(`${waiting.value} order(s) are not on the server yet. Logout anyway?`)) return;
  try {
    await call("logout");
  } catch {
    return alert("Logout needs a connection.");
  }
  localStorage.removeItem("oms-list");
  localStorage.removeItem("oms-customers");
  localStorage.removeItem("oms-usual");
  if (window.caches) for (const key of await caches.keys()) await caches.delete(key);
  location.reload();
}
const printUrl = (name) =>
  `/api/method/frappe.utils.print_format.download_pdf?doctype=Sales%20Order&name=${encodeURIComponent(name)}`;
</script>

<template>
  <div class="screen">
    <header class="bar">
      <button class="primary" @click="$emit('open', {})">+ New Order</button>
      <button @click="$emit('pending')">Pending Sheet</button>
      <input v-model="txt" class="grow" placeholder="Search party" />
      <span v-if="waiting" class="status pending">{{ waiting }} waiting to sync</span>
      <button @click="logout">Logout</button>
    </header>
    <p v-if="!net.online" class="banner warn">No internet. Orders are kept on this tablet and sent when it returns.</p>
    <div class="scroll">
      <table class="orders">
        <thead><tr><th>Order</th><th>Party</th><th>Date</th><th class="num">Qty</th><th>Status</th><th></th></tr></thead>
        <tbody>
          <tr v-for="o in rows" :key="o.key" @click="o.docstatus === 0 && $emit('open', { uuid: o.uuid, name: o.name })">
            <td>{{ o.name || "New" }}</td><td>{{ o.customer_name }}</td><td>{{ o.date }}</td>
            <td class="num">{{ o.qty }}</td><td :class="{ error: o.local }">{{ o.status }}</td>
            <td><a v-if="o.name && !o.local && net.online" class="btn" :href="printUrl(o.name)" target="_blank" @click.stop>PDF</a></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!rows.length" class="hint">No orders yet.</p>
    </div>
  </div>
</template>
