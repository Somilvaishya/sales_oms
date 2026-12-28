<script setup>
import { computed } from "vue";
import { isFirst } from "../catalogue";
import Icon from "../Icon.vue";
import Photo from "../Photo.vue";
import { money, priceOf, showsPrices } from "../prices";
import { actionOf, qtyOf, remarksOf, uomOf, validQty } from "./card";

const props = defineProps({ card: Object, order: Object });
defineEmits(["accept", "dismiss"]);

const KIND = { add: "New item", set: "Change quantity", remark: "Remark", remove: "Take out" };
const only = computed(() => (props.card.options.length === 1 ? props.card.options[0] : null));
const action = computed(() => actionOf(props.card, props.order));
const counts = computed(() => action.value === "add" || action.value === "set");
const valid = computed(() => validQty(props.card, props.order));
const units = computed(() => [...new Set(props.card.options.flatMap((o) => Object.keys(o.uoms)))]);
const uom = (item) => uomOf(props.card, item, props.order);
const price = (item) => priceOf(props.order.customer, item.code, uom(item));
const inOrder = computed(() => props.order.items.filter((l) => l.code === only.value?.code).map((l) => `${l.qty} ${l.uom}`).join(" + "));
const doing = (item) => {
  const amount = `${qtyOf(props.card)} ${uom(item)}`;
  return { add: `Add ${amount}`, set: `Change to ${amount}`, remark: "Add this remark", remove: "Remove from order" }[action.value];
};
const edit = (values) => (props.card.edit = { ...props.card.edit, ...values });
const step = (by) => edit({ qty: Math.max(1, (Number(qtyOf(props.card)) || 0) + by) });
const typed = (event) => edit({ qty: event.target.value === "" ? "" : Number(event.target.value) });
</script>

<template>
  <article class="card" :class="[card.done ? 'done' : action, { choice: !only }]" :style="card.done ? { minHeight: `${card.height}px` } : null">
    <div v-if="card.done" class="card-done"><Icon :name="card.done.left ? 'close' : 'check'" /><b class="grow">{{ card.done.text }}</b><button @click="card.done.undo()">Undo</button></div>
    <template v-else>
      <div class="card-top">
        <Photo v-if="only" :code="only.code" zoom />
        <div class="grow">
          <span class="kind">{{ only ? KIND[action] : "Which one?" }}</span>
          <template v-if="only">
            <b class="card-name">{{ only.name }}</b>
            <small>{{ only.code }}<template v-if="price(only)"> · {{ money(price(only)) }} / {{ uom(only) }}</template><template v-else-if="showsPrices(order.customer)"> · No price</template> <span v-if="isFirst(order.customer, only.code)" class="first">First time buy</span></small>
            <small v-if="inOrder" class="already">In the order now: {{ inOrder }}</small>
          </template>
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
        <button v-if="only" class="go" :disabled="!valid" @click="$emit('accept', only)">{{ doing(only) }}</button>
      </div>
      <div v-if="!only" class="options">
        <div v-for="item in card.options" :key="item.code" class="option">
          <Photo :code="item.code" zoom />
          <b>{{ item.name }}</b>
          <small>{{ price(item) ? `${money(price(item))} / ${uom(item)}` : item.code }}</small>
          <button class="go" :disabled="!valid" @click="$emit('accept', item)">{{ doing(item) }}</button>
        </div>
      </div>
      <small class="heard">Heard: {{ card.heard }}</small>
    </template>
  </article>
</template>
