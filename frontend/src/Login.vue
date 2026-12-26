<script setup>
import { ref } from "vue";
import { call } from "./api";

// The ways the ERP's own login page offers (sales_oms/login.py): social buttons, the password form, or both.
const props = defineProps({ options: { type: Object, default: () => window.oms_login } });
const password = props.options?.password ?? true;
const providers = props.options?.providers ?? [];
const socialUrl = (name) => `/api/method/sales_oms.login.social?provider=${encodeURIComponent(name)}`;

const usr = ref("");
const pwd = ref("");
const error = ref("");

async function login() {
  error.value = "";
  try {
    await call("login", { usr: usr.value, pwd: pwd.value });
    location.reload(); // the page reload brings the new CSRF token
  } catch {
    error.value = "Wrong username or password";
  }
}
</script>

<template>
  <div class="login">
    <h1>Sales Orders</h1>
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
  </div>
</template>
