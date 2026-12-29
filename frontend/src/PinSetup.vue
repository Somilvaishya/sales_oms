<script setup>
import { ref } from "vue";
import { call } from "./api";
import PinPad from "./PinPad.vue";
import { quick } from "./session";

const emit = defineEmits(["close"]);
const ASK = "Choose 4 digits only you know";
const first = ref("");
const message = ref(ASK);
const wrong = ref(false);
const busy = ref(false);
const round = ref(0);

async function next(pin) {
  wrong.value = false;
  if (!first.value) {
    first.value = pin;
    message.value = "Enter it once more";
  } else if (first.value !== pin) again("The two PINs are not the same. Start again.");
  else {
    busy.value = true;
    try {
      await call("sales_oms.quick.set_pin", { pin });
      quick.mine = true;
      return emit("close");
    } catch (e) {
      again(e.message);
    }
    busy.value = false;
  }
  round.value++;
}
function again(why) {
  first.value = "";
  wrong.value = true;
  message.value = why;
}
</script>

<template>
  <div class="front">
    <section class="panel">
      <h1>Set your PIN</h1>
      <p class="muted">Next time on this tablet, tap your name and enter the PIN. No other login needed.</p>
      <PinPad :message="message" :wrong="wrong" :busy="busy" :round="round" @done="next" />
      <button class="quiet" @click="$emit('close')">Not now</button>
    </section>
  </div>
</template>
