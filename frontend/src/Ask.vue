<script setup>
import { question } from "./ask";
import Icon from "./Icon.vue";
</script>

<template>
  <div v-if="question.open" class="cover" @click.self="question.open.done()">
    <section class="ask-box" role="dialog" aria-modal="true">
      <button class="quiet square ask-close" aria-label="Go back" @click="question.open.done()"><Icon name="close" /></button>
      <h2>{{ question.open.title }}</h2>
      <p v-if="question.open.text">{{ question.open.text }}</p>
      <div class="ask-buttons">
        <button v-for="b in question.open.buttons" :key="b.label" :class="b.kind" @click="question.open.done(b.value)">{{ b.label }}<small v-if="b.small">{{ b.small }}</small></button>
      </div>
    </section>
  </div>
</template>
