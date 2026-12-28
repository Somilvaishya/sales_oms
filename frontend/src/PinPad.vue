<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import Icon from "./Icon.vue";

const props = defineProps({ message: String, wrong: Boolean, busy: Boolean, round: Number });
const emit = defineEmits(["done"]);
const pin = ref("");
watch(() => props.round, () => (pin.value = ""));

function press(key) {
  if (props.busy || pin.value.length >= 4) return;
  pin.value += key;
  if (pin.value.length === 4) emit("done", pin.value);
}
const erase = () => !props.busy && (pin.value = pin.value.slice(0, -1));
function typed(event) {
  if (/^[0-9]$/.test(event.key)) press(event.key);
  else if (event.key === "Backspace") erase();
}
onMounted(() => window.addEventListener("keydown", typed));
onBeforeUnmount(() => window.removeEventListener("keydown", typed));
</script>

<template>
  <div class="pinpad">
    <p class="dots" :class="{ wrong }" :aria-label="`${pin.length} of 4 digits`"><i v-for="n in 4" :key="n" :class="{ full: pin.length >= n }"></i></p>
    <p class="pin-message" :class="{ error: wrong }" role="status">{{ busy ? "Checking..." : message }}</p>
    <div class="keys">
      <button v-for="n in 9" :key="n" @click="press(String(n))">{{ n }}</button>
      <span></span>
      <button @click="press('0')">0</button>
      <button aria-label="Erase" class="quiet" @click="erase"><Icon name="erase" /></button>
    </div>
  </div>
</template>
