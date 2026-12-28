<script setup>
import { icons } from "./icons";
defineProps({ name: String });
</script>

<template>
  <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path :d="icons[name]" /></svg>
</template>
