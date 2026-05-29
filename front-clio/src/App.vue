<script setup>
import { RouterLink, RouterView } from 'vue-router'
import { Search, LibraryBig, SquarePlus, Menu, X, LayoutDashboard, Wrench, FlaskConical } from 'lucide-vue-next'
import ModalRequestInclusion from '@/components/ModalRequestInclusion.vue';

import { ref } from 'vue';
const open = ref(false);
const loading = ref(false);
const success = ref(false);
const mobileNavOpen = ref(false);

function closeMobileNav() {
  mobileNavOpen.value = false;
}

function openRequestModal() {
  open.value = true;
  mobileNavOpen.value = false;
}

async function handleSubmit(payload) {
  loading.value = true;
  try {
    const response = await fetch("api/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (response.ok) {
      success.value = true;
    } else {
      const errorData = await response.json();
      console.error("Error submitting request:", errorData);
    }

  } finally {
    loading.value = false;
  }
}

</script>
<template>
<header class="bg-slate-800">
  <nav class="mx-auto max-w-7xl px-4 text-white sm:px-6">
    <div class="flex h-14 items-center justify-between md:hidden">
      <RouterLink to="/" class="inline-flex items-center gap-2 text-sm font-semibold tracking-wide" @click="closeMobileNav">
        <Search class="h-4 w-4" />
        CLIO
      </RouterLink>

      <button
        type="button"
        class="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-white/20 text-white/90 hover:bg-white/10"
        :aria-expanded="mobileNavOpen"
        aria-label="Toggle navigation menu"
        @click="mobileNavOpen = !mobileNavOpen"
      >
        <X v-if="mobileNavOpen" class="h-5 w-5" />
        <Menu v-else class="h-5 w-5" />
      </button>
    </div>

    <!-- MOBILE MENU -->
    <div v-if="mobileNavOpen" class="space-y-2 pb-4 md:hidden">
      <RouterLink
        to="/"
        class="flex items-center rounded-lg px-3 py-2 text-sm font-medium text-white/90 transition hover:bg-white/10 hover:text-white"
        active-class="bg-white/10 text-white"
        @click="closeMobileNav"
      >
        <Search class="mr-2 h-4 w-4" />
        Search
      </RouterLink>

      <RouterLink
        to="/data-spaces"
        class="flex items-center rounded-lg px-3 py-2 text-sm font-medium text-white/90 transition hover:bg-white/10 hover:text-white"
        active-class="bg-white/10 text-white"
        @click="closeMobileNav"
      >
        <LibraryBig class="mr-2 h-4 w-4" />
        Data spaces
      </RouterLink>

      <RouterLink
        to="/dashboard"
        class="flex items-center rounded-lg px-3 py-2 text-sm font-medium text-white/90 transition hover:bg-white/10 hover:text-white"
        active-class="bg-white/10 text-white"
        @click="closeMobileNav"
      >
        <LayoutDashboard class="mr-2 h-4 w-4" />
        Dashboard
      </RouterLink>

      <RouterLink
        to="/solutions"
        class="flex items-center rounded-lg px-3 py-2 text-sm font-medium text-white/90 transition hover:bg-white/10 hover:text-white"
        active-class="bg-white/10 text-white"
        @click="closeMobileNav"
      >
        <Wrench class="mr-2 h-4 w-4" />
        Solutions
      </RouterLink>

      <RouterLink
        to="/dataset-tools"
        class="flex items-center rounded-lg px-3 py-2 text-sm font-medium text-white/90 transition hover:bg-white/10 hover:text-white"
        active-class="bg-white/10 text-white"
        @click="closeMobileNav"
      >
        <FlaskConical class="mr-2 h-4 w-4" />
        Dataset Tools
      </RouterLink>

      <button
        @click="openRequestModal"
        class="mt-1 flex w-full items-center justify-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-slate-900 shadow-sm ring-1 ring-black/5 hover:bg-slate-100"
      >
        <SquarePlus class="h-4 w-4" />
        Add new data space
      </button>
    </div>

    <!-- DESKTOP MENU -->
    <div class="hidden grid-cols-[1fr_auto_1fr] items-center py-2 text-sm font-medium md:grid">

      <!-- LEFT -->
      <div class="flex items-center">
        <!-- optional logo -->
      </div>

      <!-- CENTER -->
      <div class="flex justify-center items-center gap-6">
        <RouterLink to="/" class="flex items-center opacity-90 hover:opacity-100 transition" active-class="underline">
          <Search class="w-4 h-4 mr-2" />
          Search
        </RouterLink>

        <RouterLink to="/data-spaces" class="flex items-center opacity-90 hover:opacity-100 transition" active-class="underline">
          <LibraryBig class="w-4 h-4 mr-2" />
          Data spaces
        </RouterLink>

        <RouterLink to="/dashboard" class="flex items-center opacity-90 hover:opacity-100 transition" active-class="underline">
          <LayoutDashboard class="w-4 h-4 mr-2" />
          Dashboard
        </RouterLink>

        <RouterLink to="/solutions" class="flex items-center opacity-90 hover:opacity-100 transition" active-class="underline">
          <Wrench class="w-4 h-4 mr-2" />
          Solutions
        </RouterLink>

        <RouterLink to="/dataset-tools" class="flex items-center opacity-90 hover:opacity-100 transition" active-class="underline">
          <FlaskConical class="w-4 h-4 mr-2" />
          Dataset Tools
        </RouterLink>
      </div>

      <!-- RIGHT -->
      <div class="flex justify-end">
        <button
        @click="openRequestModal"
        class="flex items-center gap-2 rounded-xl bg-white text-slate-900
               px-4 py-2 text-sm font-semibold shadow-sm ring-1 ring-black/5
               hover:bg-slate-100 hover:shadow active:scale-[0.98]
               transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/70"
        >
          <SquarePlus class="w-4 h-4" />
          Add new data space
        </button>
      </div>
    </div>
  </nav>
</header>

  <RouterView />
  <ModalRequestInclusion v-model="open" :loading="loading" v-model:success="success" @submit="handleSubmit">
  </ModalRequestInclusion>

  <footer class="bg-slate-100 text-slate-500 text-center text-xs py-4 mt-8 gap-2 flex flex-col items-center">
    <p>Copyright © {{ new Date().getFullYear() }} CLIO. All rights reserved.</p>
    <img src="@/assets/banner-nextgeneration.png" alt="InferIA Logo" class="inline-block h-10 mb-1" />
    <p>Powered by <a class="underline" href="https://inferia.io" target="_blank" rel="noopener noreferrer">InferIA</a>
    </p>
  </footer>
</template>