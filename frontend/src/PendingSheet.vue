<script setup>
import { computed, onMounted, ref, shallowRef, watch } from "vue";
import { call } from "./api";
import { customers } from "./catalogue";
import Icon from "./Icon.vue";
import { net } from "./store";

defineEmits(["close"]);
const text = ref("");
const listOpen = ref(false);
const party = ref(null); // null = all parties
const lines = shallowRef([]); // thousands of read-only rows
const STEP = 100;
const limit = ref(STEP);
const drafts = ref(false);
const busy = ref(true);
const error = ref("");

const parties = computed(() => {
  if (!listOpen.value) return [];
  const q = text.value.trim().toLowerCase();
  return customers.list.filter((c) => !q || `${c.name} ${c.customer_name}`.toLowerCase().includes(q)).slice(0, 20);
});

// One row per Sales Order, party by party; its items open on tap.
const orders = computed(() => {
  const byOrder = new Map();
  for (const l of lines.value) {
    if ((!drafts.value && l.docstatus === 0) || (party.value && l.customer !== party.value.name)) continue;
    let o = byOrder.get(l.parent);
    if (!o) {
      o = { name: l.parent, date: l.date, customer_name: l.customer_name, draft: l.docstatus === 0, lines: [], units: {} };
      byOrder.set(l.parent, o);
    }
    o.lines.push(l);
    if (l.pending) o.units[l.uom] = Math.round(((o.units[l.uom] || 0) + l.pending) * 1000) / 1000;
  }
  // Quantities are added per unit: cartons and bags must not become one number.
  for (const o of byOrder.values()) o.total = Object.entries(o.units).map(([uom, qty]) => `${qty} ${uom}`).join(", ");
  return [...byOrder.values()].sort((a, b) => a.customer_name.localeCompare(b.customer_name));
});
const visible = computed(() => orders.value.slice(0, limit.value));
const hidden = computed(() => orders.value.length - visible.value.length);

const opened = ref(new Set());
function toggle(name) {
  const next = new Set(opened.value);
  if (!next.delete(name)) next.add(name);
  opened.value = next;
}
watch([party, drafts], () => (limit.value = STEP));
function onScroll(event) {
  const el = event.target;
  if (hidden.value && el.scrollTop + el.clientHeight > el.scrollHeight - 400) limit.value += STEP;
}

function pick(p) {
  party.value = p;
  listOpen.value = false;
  text.value = "";
}

onMounted(async () => {
  try {
    lines.value = await call("sales_oms.pending.get_lines");
  } catch (e) {
    error.value = e.offline ? "The pending sheet needs an internet connection." : e.message;
  }
  busy.value = false;
});

// The sheet of one order, from its row.
const orderPdfUrl = (o) =>
  `/api/method/sales_oms.pending.download?${new URLSearchParams({ order: o.name, include_drafts: o.draft ? 1 : 0 })}`;
const pdfUrl = computed(() => {
  const query = new URLSearchParams({ include_drafts: drafts.value ? 1 : 0 });
  if (party.value) query.set("customer", party.value.name);
  return `/api/method/sales_oms.pending.download?${query}`;
});
</script>

<template>
  <div class="screen">
    <header class="bar">
      <button class="square" aria-label="Back" @click="$emit('close')"><Icon name="back" /></button>
      <strong>Pending Sheet</strong>
      <label class="check"><input type="checkbox" v-model="drafts" /> Include drafts</label>
      <div class="party grow">
        <input v-model="text" :placeholder="party?.customer_name || 'All parties - tap to filter'" @focus="listOpen = true" @input="listOpen = true" />
        <div v-if="listOpen" class="shade" @click="((listOpen = false), (text = ''))"></div>
        <ul v-if="listOpen && !parties.length"><li class="none">No party found</li></ul>
        <ul v-if="parties.length">
          <li v-for="p in parties" :key="p.name" @click="pick(p)">{{ p.customer_name }} <small>{{ p.territory }}</small></li>
        </ul>
      </div>
      <button v-if="party || listOpen" @click="pick(null)">All parties</button>
      <a v-if="orders.length && net.online" class="btn primary download" :href="pdfUrl" target="_blank">Download PDF</a>
      <button v-else class="primary download" disabled>Download PDF</button>
    </header>
    <p v-if="error" class="banner">{{ error }}</p>
    <div class="scroll page" @scroll.passive="onScroll">
      <p v-if="busy" class="hint">Loading...</p>
      <table v-else-if="orders.length" class="orders">
        <thead><tr><th>Party</th><th>Date</th><th class="num">Items</th><th class="num">Pending</th><th></th><th></th></tr></thead>
        <tbody v-for="o in visible" :key="o.name">
          <tr class="so" :class="{ on: opened.has(o.name) }" tabindex="0" :aria-expanded="opened.has(o.name)" @click="toggle(o.name)" @keydown.enter.prevent="toggle(o.name)">
            <td><b>{{ o.customer_name }}</b><small>{{ o.name }}</small></td>
            <td>{{ o.date }} <span v-if="o.draft" class="status draft">Draft</span></td>
            <td class="num">{{ o.lines.length }}</td>
            <td class="num">{{ o.total }}</td>
            <td class="num"><a v-if="net.online" class="btn" :href="orderPdfUrl(o)" target="_blank" @click.stop @keydown.enter.stop>PDF</a></td>
            <td class="num arrow"><Icon name="down" /></td>
          </tr>
          <tr v-if="opened.has(o.name)" class="detail">
            <td colspan="6">
              <table>
                <thead><tr><th>Item</th><th>Remarks</th><th class="num">Ordered</th><th class="num">Delivered</th><th class="num">Pending</th><th>Unit</th></tr></thead>
                <tbody>
                  <tr v-for="l in o.lines" :key="l.row" :class="{ delivered: !l.pending }">
                    <td>{{ l.item_name }}<small>{{ l.item_code }}</small></td>
                    <td>{{ l.oms_delivery_remarks }}</td>
                    <td class="num">{{ l.qty }}</td>
                    <td class="num">{{ l.delivered_qty }}</td>
                    <td class="num">{{ l.pending || "Delivered" }}</td>
                    <td>{{ l.uom }}</td>
                  </tr>
                </tbody>
              </table>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-if="hidden && !busy" class="hint"><button @click="limit += STEP">Show more ({{ hidden }} left)</button></p>
      <p v-else-if="!busy && !error && !orders.length" class="hint">
        No pending {{ drafts ? "" : "submitted " }}orders{{ party ? " for this party" : "" }}.
      </p>
    </div>
  </div>
</template>
