<script setup>
import { ref } from "vue";
import { call } from "./api";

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
  <form class="login" @submit.prevent="login">
    <h1>Sales Orders</h1>
    <input v-model="usr" placeholder="Username or email" autocapitalize="none" autocomplete="username" required />
    <input v-model="pwd" type="password" placeholder="Password" autocomplete="current-password" required />
    <button class="primary">Login</button>
    <p class="error">{{ error }}</p>
  </form>
</template>
