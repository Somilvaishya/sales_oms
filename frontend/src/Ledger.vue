<script setup>
// The party's statement of account, for this fiscal year or the one before. Server side: sales_oms/ledger.py.
import { ref } from "vue";
import { call } from "./api";
import { day } from "./format";
import { offers, openSend } from "./send";
import { net } from "./store";

const props = defineProps({ customer: String, name: String });
const open = ref(false);
const years = ref([]);
const message = ref("");

async function show() {
  open.value = !open.value;
  if (!open.value) return;
  years.value = [];
  if (!props.customer) return (message.value = "Select a party first.");
  if (!net.online) return (message.value = "The ledger needs internet.");
  message.value = "One moment...";
  try {
    years.value = await call("sales_oms.ledger.get_years", { customer: props.customer });
    message.value = years.value.length ? "" : "No fiscal year is set up in ERPNext for today.";
  } catch (e) {
    message.value = e.offline ? "The ledger needs internet." : e.message;
  }
}
const url = (year) => `/api/method/sales_oms.ledger.download?${new URLSearchParams({ customer: props.customer, year })}`;
</script>

<template>
  <div class="user">
    <button :aria-expanded="open" @click="show">Ledger</button>
    <div v-if="open" class="shade" @click="open = false"></div>
    <div v-if="open" class="menu ledger">
      <p><b>{{ customer ? `Ledger of ${name}` : "Party ledger" }}</b></p>
      <p v-if="message" class="muted">{{ message }}</p>
      <div v-for="y in years" :key="y.year" class="ledger-year">
        <a class="btn grow" :href="url(y.year)" target="_blank" @click="open = false"><span><b>{{ y.year === "current" ? "This year" : "Last year" }}</b><small>{{ day(y.from) }} to {{ day(y.to) }}</small></span></a>
      </div>
      <button v-if="offers.ledger && years.length" @click="((open = false), openSend('ledger', customer, name))">Send on WhatsApp</button>
    </div>
  </div>
</template>
