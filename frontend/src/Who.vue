<script setup>
import { onMounted, ref } from "vue";
import { call, endLogin } from "./api";
import { initials } from "./format";
import Icon from "./Icon.vue";
import Login from "./Login.vue";
import PinPad from "./PinPad.vue";
import { enter, fullLogin, locked, quick, readPeople, withLogin } from "./session";

const person = ref(null);
const password = ref(!quick.people.length);
const hint = ref("");
const message = ref("");
const wrong = ref(false);
const busy = ref(false);
const round = ref(0);

// Here without the lock when the login ended by itself.
onMounted(async () => {
  if (locked.value || quick.people.length) return;
  await readPeople();
  password.value = !quick.people.length;
});

function choose(p) {
  message.value = "Enter your PIN";
  wrong.value = false;
  if (p.ready) person.value = p;
  else askPassword(p);
}
function askPassword(p) {
  person.value = null;
  hint.value = p ? `${p.name}, log in ${withLogin} once. Your PIN works again after that.` : "";
  password.value = true;
}
async function check(pin) {
  busy.value = true;
  try {
    await endLogin();
    const res = await call("sales_oms.quick.login", { person: person.value.id, pin });
    if (res.ok) return enter();
    if (!res.left) {
      person.value.ready = false;
      askPassword(person.value);
    } else {
      wrong.value = true;
      message.value = `Wrong PIN. ${res.left} ${res.left === 1 ? "try" : "tries"} left`;
    }
  } catch (e) {
    wrong.value = true;
    message.value = e.offline ? "No internet. Logging in needs a connection." : e.message;
  }
  busy.value = false;
  round.value++;
}
</script>

<template>
  <div class="front">
    <Login v-if="password" :hint="hint" :back="quick.people.length > 0" @back="password = false" />
    <section v-else-if="person" class="panel">
      <button class="quiet corner" aria-label="Back to names" @click="person = null"><Icon name="back" /></button>
      <span class="avatar big">{{ initials(person.name) }}</span>
      <h1>{{ person.name }}</h1>
      <PinPad :message="message" :wrong="wrong" :busy="busy" :round="round" @done="check" />
      <button class="quiet" @click="askPassword(person)">Forgot PIN? Use {{ fullLogin }}</button>
    </section>
    <section v-else class="panel wide">
      <h1>Who is taking orders?</h1>
      <div class="people">
        <button v-for="p in quick.people" :key="p.id" class="person" @click="choose(p)">
          <span class="avatar big">{{ initials(p.name) }}</span>
          <b>{{ p.name }}</b>
          <small v-if="!p.ready">Login needed</small>
        </button>
      </div>
      <button class="quiet" @click="askPassword(null)">Someone else? Log in with {{ fullLogin }}</button>
    </section>
  </div>
</template>
