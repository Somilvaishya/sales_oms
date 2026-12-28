<script setup>
import { computed } from "vue";
import { isFirst } from "../catalogue";
import Icon from "../Icon.vue";
import Photo from "../Photo.vue";
import { money, priceOf, showsPrices } from "../prices";
import { percent } from "../format";
import { actionOf, discountOf, offOf, qtyOf, remarksOf, targetOf, toChange, uomOf, validQty } from "./card";

const props = defineProps({ card: Object, order: Object });
defineEmits(["accept", "dismiss"]);

const KIND = { add: "New item", set: "Change quantity", remark: "Remark", discount: "Discount", remove: "Take out", all: "Whole order" };
const only = computed(() => (props.card.options.length === 1 ? props.card.options[0] : null));
const action = computed(() => actionOf(props.card, props.order));
const counts = computed(() => action.value === "add" || action.value === "set");
const all = computed(() => props.card.action === "all");
const changing = computed(() => (all.value ? toChange(props.card, props.order).length : 0));
const valid = computed(() => (all.value ? changing.value > 0 : validQty(props.card, props.order)));
const units = computed(() => [...new Set(props.card.options.flatMap((o) => Object.keys(o.uoms)))]);
const uom = (item) => uomOf(props.card, item, props.order);
const price = (item) => priceOf(props.order.customer, item.code, uom(item));
const less = (l) => (discountOf(l) ? ` at ${discountOf(l)}% off` : "");
const lines = computed(() => props.order.items.filter((l) => l.code === only.value?.code));
const inOrder = computed(() => lines.value.map((l) => `${l.qty} ${l.uom}${less(l)}`).join(" + "));
// ---- discount: what was said or typed here, else what the line has already
const off = computed(() => offOf(props.card));
const had = computed(() => (only.value && action.value !== "add" ? discountOf(targetOf(props.card, props.order)) : 0));
const offShown = computed(() => props.card.edit?.off ?? off.value ?? (had.value || ""));
const offNow = computed(() => off.value ?? had.value);
const after = (item) => (offNow.value ? `, ${offNow.value}% off: ${money(price(item) * (1 - offNow.value / 100))}` : "");
const doing = (item) => {
  const amount = `${qtyOf(props.card)} ${uom(item)}`;
  const also = off.value ? ` at ${off.value}% off` : "";
  if (action.value === "discount") return off.value ? `Change discount to ${off.value}%` : "Take the discount off";
  return { add: `Add ${amount}${also}`, set: `Change to ${amount}${also}`, remark: `Add this remark${off.value ? ` and ${off.value}% off` : ""}`, remove: "Remove from order" }[action.value];
};
const doingAll = computed(() => {
  const count = `${changing.value} ${changing.value === 1 ? "line" : "lines"}`;
  if (!changing.value) return "Nothing to change";
  return off.value ? `Give ${off.value}% off on ${count}` : `Take the discount off ${count}`;
});
const edit = (values) => (props.card.edit = { ...props.card.edit, ...values });
const step = (by) => edit({ qty: Math.max(1, (Number(qtyOf(props.card)) || 0) + by) });
const typedOff = (event) => edit({ off: event.target.value });
const tidyOff = (event) => edit({ off: percent(event.target.value) });
const typed = (event) => edit({ qty: event.target.value === "" ? "" : Number(event.target.value) });
</script>

<template>
  <article class="card" :class="[card.done ? 'done' : action, { choice: !only && !all }]" :style="card.done ? { minHeight: `${card.height}px` } : null">
    <div v-if="card.done" class="card-done"><Icon :name="card.done.left ? 'close' : 'check'" /><b class="grow">{{ card.done.text }}</b><button @click="card.done.undo()">Undo</button></div>
    <template v-else>
      <div class="card-top">
        <Photo v-if="only" :code="only.code" zoom />
        <div class="grow">
          <span class="kind">{{ only || all ? KIND[action] : "Which one?" }}</span>
          <template v-if="only">
            <b class="card-name">{{ only.name }}</b>
            <small>{{ only.code }}<template v-if="price(only)"> · {{ money(price(only)) }} / {{ uom(only) }}<b v-if="action !== 'remove' && offNow">{{ after(only) }}</b></template><template v-else-if="showsPrices(order.customer)"> · No price</template> <span v-if="isFirst(order.customer, only.code)" class="first">First time buy</span></small>
            <small v-if="inOrder" class="already">In the order now: {{ inOrder }}<template v-if="lines.length > 1 && action !== 'add'">. This is about the last of them.</template></small>
          </template>
          <small v-if="all">Every line of this order gets the same discount.</small>
          <small v-if="remarksOf(card)" class="said-remark">Remark: <b>{{ remarksOf(card) }}</b></small>
          <small v-if="card.guessed && card.edit?.qty === undefined && action === 'add'" class="unsure">Quantity not heard. Say it now or set it here.</small>
          <small v-if="card.noUnit && !card.edit?.uom" class="unsure">"{{ card.noUnit }}" is not a unit of this item. Check the quantity.</small>
        </div>
        <button class="no" aria-label="Leave out" @click="$emit('dismiss')"><Icon name="close" /></button>
      </div>
      <div class="card-amount">
        <template v-if="counts">
          <div class="stepper">
            <button aria-label="Less" @click="step(-1)"><Icon name="minus" /></button>
            <input class="qty" :class="{ bad: !valid }" type="number" inputmode="decimal" min="0" aria-label="Quantity" :value="qtyOf(card)" @input="typed" @focus="$event.target.select()" />
            <button aria-label="More" @click="step(1)"><Icon name="plus" /></button>
          </div>
          <div v-if="units.length < 4" class="units">
            <button v-for="u in units" :key="u" :class="{ on: uom(card.options[0]) === u }" :aria-pressed="uom(card.options[0]) === u" @click="edit({ uom: u })">{{ u }}</button>
          </div>
          <select v-else :value="uom(card.options[0])" aria-label="Unit" @change="edit({ uom: $event.target.value })"><option v-for="u in units" :key="u">{{ u }}</option></select>
        </template>
        <label v-if="action !== 'remove'" class="off"><input type="number" inputmode="decimal" min="0" max="99" placeholder="Disc" aria-label="Discount percent" :value="offShown" @input="typedOff" @change="tidyOff" @focus="$event.target.select()" /><span>%</span></label>
        <button v-if="all" class="go" :disabled="!valid" @click="$emit('accept', null)">{{ doingAll }}</button>
        <button v-if="only" class="go" :disabled="!valid" @click="$emit('accept', only)">{{ doing(only) }}</button>
      </div>
      <div v-if="!only && !all" class="options">
        <div v-for="item in card.options" :key="item.code" class="option">
          <Photo :code="item.code" zoom />
          <b>{{ item.name }}</b>
          <small>{{ price(item) ? `${money(price(item))} / ${uom(item)}${after(item)}` : item.code }}</small>
          <button class="go" :disabled="!valid" @click="$emit('accept', item)">{{ doing(item) }}</button>
        </div>
      </div>
      <small class="heard">Heard: {{ card.heard }}</small>
    </template>
  </article>
</template>
