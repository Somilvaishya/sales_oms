import { createApp } from "vue";
import App from "./App.vue";
import "./style.css";

createApp(App).mount("#app");

// Browsers allow this only over HTTPS or on localhost.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker
    .register("/api/method/sales_oms.pwa.service_worker", { scope: "/oms" })
    .catch((error) => console.warn("Service worker not registered", error));
}
