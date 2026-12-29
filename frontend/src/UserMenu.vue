<script setup>
import { ref } from "vue";
import { call } from "./api";
import { ask } from "./ask";
import { initials } from "./format";
import Icon from "./Icon.vue";
import { leave, locking, quick, withLogin } from "./session";

const emit = defineEmits(["pin"]);
const open = ref(false);
async function out() {
  open.value = false;
  await leave();
}
async function forget() {
  open.value = false;
  const buttons = [{ label: "Remove my PIN", value: true, kind: "danger" }, { label: "Keep it", value: false }];
  if (!(await ask({ title: "Remove your PIN from this tablet?", text: `Next time you log in ${withLogin}.`, buttons }))) return;
  try {
    await call("sales_oms.quick.forget");
  } catch (e) {
    return ask({ title: "The PIN is not removed", text: e.message });
  }
  quick.mine = false;
  await leave();
  location.reload();
}
</script>

<template>
  <div class="user">
    <button class="who" :aria-expanded="open" :disabled="locking" @click="open = !open">
      <span class="avatar">{{ initials(quick.name) }}</span>
      <span class="who-name">{{ quick.name.split(" ")[0] }}</span>
      <Icon name="down" />
    </button>
    <div v-if="open" class="shade" @click="open = false"></div>
    <div v-if="open" class="menu">
      <p><b>{{ quick.name }}</b></p>
      <button class="primary" @click="out">{{ quick.mine || quick.people.length ? "Switch user" : "Log out" }}</button>
      <button v-if="quick.can_set" @click="((open = false), emit('pin'))">{{ quick.mine ? "Change PIN" : "Set a PIN for this tablet" }}</button>
      <small v-else-if="quick.why">{{ quick.why }}</small>
      <small v-else-if="quick.allowed && !quick.mine">To set a PIN, log out and log in here {{ withLogin }}.</small>
      <button v-if="quick.mine" class="quiet" @click="forget">Remove my PIN from this tablet</button>
    </div>
  </div>
</template>
