<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import Login from "./Login.vue";
import OrderList from "./OrderList.vue";
import OrderScreen from "./OrderScreen.vue";
import PendingSheet from "./PendingSheet.vue";
import { catalogue, syncItems } from "./catalogue";
import { net, syncOrders } from "./store";

const loggedIn = window.oms_user && window.oms_user !== "Guest";
const open = ref(null); // null = list, {} = new order, {uuid} or {name} = existing order
const sheet = ref(false);

let timer = null;
let running = false;
let stopped = false;
// One loop only: the "online" event may arrive while a round is already going.
async function tick() {
  if (running) return;
  running = true;
  clearTimeout(timer);
  try {
    await syncOrders();
    await syncItems();
  } finally {
    running = false;
    if (!stopped) timer = setTimeout(tick, Math.max(5, catalogue.interval || 10) * 1000);
  }
}
const wentOffline = () => (net.online = false);
onMounted(() => {
  if (!loggedIn) return;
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
  <Login v-if="!loggedIn || (net.auth && open === null)" />
  <PendingSheet v-else-if="sheet" @close="sheet = false" />
  <OrderList v-else-if="open === null" @open="open = $event" @pending="sheet = true" />
  <OrderScreen v-else :target="open" @close="open = null" />
</template>
