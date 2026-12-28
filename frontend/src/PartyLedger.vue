<script setup>
// Every party the user may see, with its statement of account. No order is needed. Server side: sales_oms/ledger.py.
import { computed, ref, watch } from "vue";
import { call } from "./api";
import { customers } from "./catalogue";
import Icon from "./Icon.vue";
import { offers, openSend } from "./send";
import { net } from "./store";

defineEmits(["close"]);
const STEP = 60;
const text = ref("");
const limit = ref(STEP);
const years = ref([]); // the same for every party
const error = ref("");

const found = computed(() => {
  const words = text.value.trim().toLowerCase().split(/\s+/);
  return customers.list.filter((c) => {
    const all = `${c.name} ${c.customer_name} ${c.territory || ""}`.toLowerCase();
    return words.every((w) => all.includes(w));
  });
});
const shown = computed(() => found.value.slice(0, limit.value));
watch(text, () => (limit.value = STEP));
function onScroll({ target }) {
  if (found.value.length > limit.value && target.scrollTop + target.clientHeight > target.scrollHeight - 400) limit.value += STEP;
}

const LABEL = { current: "This year", previous: "Last year" };
const url = (customer, year) => `/api/method/sales_oms.ledger.download?${new URLSearchParams({ customer, year })}`;
async function load() {
  const first = customers.list[0];
  if (!first || years.value.length || !net.online) return;
  try {
    years.value = await call("sales_oms.ledger.get_years", { customer: first.name });
    error.value = years.value.length ? "" : "No fiscal year is set up in ERPNext.";
  } catch (e) {
    error.value = e.offline ? "" : e.message;
  }
}
watch([() => customers.list.length, () => net.online], load, { immediate: true });
</script>

<template>
  <div class="screen">
    <header class="bar">
      <button class="square" aria-label="Back" @click="$emit('close')"><Icon name="back" /></button>
      <strong>Party Ledger</strong>
      <label class="search grow"><Icon name="search" /><input v-model="text" placeholder="Search party" /></label>
    </header>
    <p v-if="!net.online" class="banner warn">The ledger needs internet.</p>
    <p v-else-if="error" class="banner">{{ error }}</p>
    <div class="scroll page" @scroll.passive="onScroll">
      <table v-if="shown.length" class="orders parties">
        <tbody>
          <tr v-for="p in shown" :key="p.name">
            <td><b>{{ p.customer_name }}</b><small>{{ p.territory }}</small></td>
            <td class="num">
              <template v-if="net.online"><a v-for="y in years" :key="y.year" class="btn" :href="url(p.name, y.year)" target="_blank">{{ LABEL[y.year] }}</a><button v-if="offers.ledger && years.length" @click="openSend('ledger', p.name, p.customer_name)">WhatsApp</button></template>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">{{ customers.list.length ? "No party found." : "Your parties are being loaded..." }}</p>
    </div>
  </div>
</template>
