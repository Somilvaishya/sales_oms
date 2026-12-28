<script setup>
// What goes to whom, before anything leaves. One send has one id: asked again, the server answers with the first one.
import { computed, onBeforeUnmount, ref } from "vue";
import { call } from "./api";
import Icon from "./Icon.vue";
import { sheet } from "./send";
import { net, newId } from "./store";

const { document: kind, key, name } = sheet.open;
const year = ref(kind === "ledger" ? "current" : "");
const options = ref(null);
const error = ref("");
const chosen = ref("");
const sending = ref(false);
const lost = ref(false); // no answer to a send: it may have left
const result = ref(null);
let id = newId();
let timer = null;
let closed = false;
let asked = 0;

async function load() {
  const mine = ++asked;
  options.value = null;
  error.value = "";
  chosen.value = "";
  if (!net.online) return (error.value = "Sending needs internet.");
  try {
    const found = await call("sales_oms.whatsapp.get_options", { document: kind, key, year: year.value });
    if (mine === asked) options.value = found;
  } catch (e) {
    if (mine === asked) error.value = e.offline ? "Sending needs internet." : e.message;
  }
}
load();
function choose(value) {
  if (year.value === value) return;
  year.value = value;
  load();
}

const people = computed(() => {
  const { recipients = [], me } = options.value || {};
  const own = me ? [{ value: "me", title: "Send to me", shown: me.shown }] : [];
  return [...recipients.map((r) => ({ value: r.number, title: [r.name, r.role].filter(Boolean).join(", ") || options.value.party, shown: r.shown })), ...own];
});
const to = computed(() => people.value.find((p) => p.value === chosen.value));
const pdf = computed(() =>
  kind === "order"
    ? `/api/method/sales_oms.prints.order?name=${encodeURIComponent(key)}`
    : `/api/method/sales_oms.ledger.download?${new URLSearchParams({ customer: key, year: year.value })}`,
);
const WORD = { Sending: "On its way...", Sent: "Sent", Delivered: "Delivered", Read: "Read", Failed: "Not sent", Unclear: "Not sure if it was sent" };
const at = (text) => new Date(text.replace(" ", "T").slice(0, 19)).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

async function send() {
  if (sending.value || !to.value) return;
  sending.value = true;
  error.value = "";
  try {
    result.value = await call("sales_oms.whatsapp.send", { document: kind, key, year: year.value, recipient: chosen.value, request_id: id, modified: options.value.modified || "" });
    lost.value = false;
    follow(10);
  } catch (e) {
    if (e.offline) {
      lost.value = true;
      follow(10);
    } else {
      // Refused before it was sent, unless there is a record of it.
      const found = await call("sales_oms.whatsapp.get_status", { request_id: id }).catch(() => undefined);
      if (found) result.value = found;
      else if (found === undefined) lost.value = true;
      else {
        error.value = e.message;
        id = newId();
      }
    }
  }
  sending.value = false;
}
// Delivered or read comes a little later; and the answer to a send that got none.
function follow(times) {
  clearTimeout(timer);
  if (closed || !times || ["Read", "Failed", "Unclear"].includes(result.value?.status)) return;
  timer = setTimeout(async () => {
    const found = await call("sales_oms.whatsapp.get_status", { request_id: id }).catch(() => null);
    if (closed) return;
    if (found) {
      result.value = found;
      lost.value = false;
    }
    follow(times - 1);
  }, 4000);
}
function another() {
  id = newId();
  result.value = null;
  clearTimeout(timer);
  load();
}
const close = () => !sending.value && (sheet.open = null);
onBeforeUnmount(() => {
  closed = true;
  clearTimeout(timer);
});
</script>

<template>
  <div class="cover" @click.self="close">
    <section class="ask-box send" role="dialog" aria-modal="true" aria-label="Send on WhatsApp">
      <button class="quiet square ask-close" aria-label="Close" :disabled="sending" @click="close"><Icon name="close" /></button>
      <h2>Send on WhatsApp</h2>

      <template v-if="result">
        <div class="send-result" :class="result.status.toLowerCase()">
          <b>{{ WORD[result.status] }}</b>
          <span>{{ options?.title }}</span>
          <span>{{ result.recipient }}, {{ result.number }}</span>
          <span v-if="result.reason">{{ result.reason }}</span>
        </div>
        <div class="ask-buttons"><button @click="another">Send to someone else</button><button class="primary" @click="close">Done</button></div>
      </template>

      <template v-else>
        <div v-if="kind === 'ledger'" class="send-years">
          <button v-for="y in options?.years || ['current', 'previous']" :key="y" :class="{ on: year === y }" :disabled="sending || lost" @click="choose(y)">{{ y === "current" ? "This year" : "Last year" }}</button>
        </div>
        <div class="send-what">
          <div class="grow"><b>{{ options?.party || name }}</b><small>{{ options?.title }}</small></div>
          <a v-if="options" class="btn" :href="pdf" target="_blank">See PDF</a>
        </div>
        <p v-if="!options && !error" class="send-note">One moment...</p>
        <p v-if="error" class="send-note bad">{{ error }}</p>
        <template v-if="options">
          <p v-if="options.blocked" class="send-note warn">{{ options.blocked }}</p>
          <template v-else>
            <p v-if="!options.recipients.length" class="send-note warn">No mobile number is saved for this party{{ options.unusable.length ? ` (${options.unusable.join(", ")} is not one)` : "" }}. Ask the office to add a number to the customer in ERPNext.</p>
            <div class="send-to" role="radiogroup" aria-label="Send to">
              <button v-for="p in people" :key="p.value" role="radio" :aria-checked="chosen === p.value" :class="{ on: chosen === p.value }" :disabled="sending || lost" @click="chosen = p.value"><span class="grow">{{ p.title }}<b>{{ p.shown }}</b></span><Icon v-if="chosen === p.value" name="check" /></button>
            </div>
            <p v-if="!options.me" class="send-note">"Send to me" needs your own mobile number. The office adds it to your Employee or User in ERPNext.</p>
            <p class="send-text"><small>Message with the PDF</small>{{ options.message }}</p>
          </template>
          <p v-for="s in options.sent" :key="s.on" class="send-note">{{ WORD[s.status] }} {{ at(s.on) }} to {{ s.recipient }}, {{ s.number }} by {{ s.by }}</p>
          <p v-if="lost" class="send-note warn">No answer yet. It may have been sent. Tapping again does not send it twice.</p>
          <button v-if="!options.blocked && people.length" class="primary send-go" :disabled="!to || sending" @click="send">{{ sending ? "Sending..." : lost ? "Check again" : to ? `Send to ${to.shown}` : "Choose who gets it" }}</button>
        </template>
      </template>
    </section>
  </div>
</template>
