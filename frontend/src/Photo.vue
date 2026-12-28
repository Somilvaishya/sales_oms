<script>
import { reactive } from "vue";
const broken = reactive({}); // files that did not load, for every place they are shown in
</script>

<script setup>
import { computed, ref } from "vue";
import { catalogue } from "./catalogue";
import Icon from "./Icon.vue";

const props = defineProps({ code: String, zoom: Boolean });
const item = computed(() => catalogue.items[props.code]);
const src = computed(() => (item.value?.image && !broken[item.value.image] ? item.value.image : ""));
const open = ref(false);
</script>

<template>
  <component :is="zoom ? 'button' : 'span'" class="photo" :type="zoom ? 'button' : undefined" :disabled="zoom && !src ? true : undefined" :aria-label="zoom ? `Photo of ${item?.name || code}` : undefined" @click="zoom && (open = true)">
    <img v-if="src" :src="src" loading="lazy" decoding="async" draggable="false" alt="" @error="broken[src] = true" />
    <span v-else class="nophoto"><Icon name="photo" /><small>No photo</small></span>
    <Teleport v-if="open" to="body">
      <div class="cover" @click.stop="open = false">
        <figure class="zoomed">
          <img :src="src" alt="" />
          <figcaption><b>{{ item.name }}</b><small>{{ code }}</small></figcaption>
          <button>Close</button>
        </figure>
      </div>
    </Teleport>
  </component>
</template>
