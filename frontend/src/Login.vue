<script setup>
import { ref } from "vue";
import { call, endLogin } from "./api";
import Icon from "./Icon.vue";
import { enter } from "./session";

// The ways the ERP's own login page offers (sales_oms/login.py): social buttons, the password form, or both.
const props = defineProps({ options: { type: Object, default: () => window.oms_login }, hint: String, back: Boolean });
defineEmits(["back"]);
const password = props.options?.password ?? true;
const providers = props.options?.providers ?? [];
const socialUrl = (name) => `/api/method/sales_oms.login.social?provider=${encodeURIComponent(name)}`;

const usr = ref("");
const pwd = ref("");
const error = ref("");

async function login() {
  error.value = "";
  try {
    await endLogin();
    await call("login", { usr: usr.value, pwd: pwd.value });
    enter();
  } catch (e) {
    error.value = e.offline ? "No internet. Logging in needs a connection." : "Wrong username or password";
  }
}
</script>

<template>
  <section class="panel login">
    <button v-if="back" class="quiet corner" aria-label="Back to names" @click="$emit('back')"><Icon name="back" /></button>
    <h1>Sales Orders</h1>
    <p class="muted">{{ hint || (password ? "Log in with your ERP username and password" : "Log in to take orders") }}</p>
    <a v-for="p in providers" :key="p.name" class="btn social" :href="socialUrl(p.name)">
      <img v-if="p.icon" :src="p.icon" alt="" />
      Login with {{ p.label }}
    </a>
    <p v-if="password && providers.length" class="or">or</p>
    <form v-if="password" class="login-form" @submit.prevent="login">
      <input v-model="usr" placeholder="Username or email" autocapitalize="none" autocomplete="username" required />
      <input v-model="pwd" type="password" placeholder="Password" autocomplete="current-password" required />
      <button class="primary">Login</button>
      <p class="error">{{ error }}</p>
    </form>
    <p v-if="!password && !providers.length" class="error">
      Login is turned off on this ERP. Ask your administrator.
    </p>
  </section>
</template>
