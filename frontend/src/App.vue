<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import Ask from "./Ask.vue";
import OrderList from "./OrderList.vue";
import OrderScreen from "./OrderScreen.vue";
import PartyLedger from "./PartyLedger.vue";
import PendingSheet from "./PendingSheet.vue";
import PinSetup from "./PinSetup.vue";
import Send from "./Send.vue";
import Viewer from "./Viewer.vue";
import { sheet as sendSheet } from "./send";
import Who from "./Who.vue";
import { catalogue, syncItems } from "./catalogue";
import { keepOpen, locked, locking, loggedIn, quick, reopen, watchIdle } from "./session";
import { net, syncOrders } from "./store";
import { viewer } from "./view";

const open = ref(loggedIn ? reopen() : null); // null = list, {} = new order, {uuid} or {name} = existing order
const sheet = ref(false);
const ledger = ref(false);
function close() {
  keepOpen(null);
  open.value = null;
}

// Offered once after a login with password; "Not now" is remembered on this tablet.
const NO_PIN = `oms-no-pin:${window.oms_user}`;
const setup = ref(quick.can_set && !quick.mine && !localStorage.getItem(NO_PIN));
function endSetup() {
  if (!quick.mine) localStorage.setItem(NO_PIN, "1");
  setup.value = false;
}

let timer = null;
let running = false;
let stopped = false;
// One loop only: the "online" event may arrive while a round is already going.
async function tick() {
  if (running || locked.value || locking.value) return again();
  running = true;
  clearTimeout(timer);
  try {
    await syncOrders();
    await syncItems();
  } finally {
    running = false;
    again();
  }
}
function again() {
  clearTimeout(timer);
  if (!stopped && !locked.value) timer = setTimeout(tick, Math.max(5, catalogue.interval || 10) * 1000);
}
const wentOffline = () => (net.online = false);
onMounted(() => {
  if (!loggedIn) return;
  watchIdle();
  window.addEventListener("online", tick);
  window.addEventListener("offline", wentOffline);
  tick();
});
onBeforeUnmount(() => {
  stopped = true;
  clearTimeout(timer);
  window.removeEventListener("online", tick);
  window.removeEventListener("offline", wentOffline);
});
</script>

<template>
  <Who v-if="locked || (net.auth && open === null)" />
  <PinSetup v-else-if="setup" @close="endSetup" />
  <PendingSheet v-else-if="sheet" @close="sheet = false" />
  <PartyLedger v-else-if="ledger" @close="ledger = false" />
  <OrderList v-else-if="open === null" @open="open = $event" @pending="sheet = true" @ledger="ledger = true" @pin="setup = true" />
  <OrderScreen v-else :target="open" @close="close" @pin="setup = true" />
  <Send v-if="sendSheet.open && !locked" />
  <Viewer v-if="viewer.open && !locked" />
  <Ask />
</template>
