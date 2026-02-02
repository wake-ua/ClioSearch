<script setup>
import { RouterLink, RouterView } from 'vue-router'
import { Search, LibraryBig } from 'lucide-vue-next'
</script>
<template>
  <header class="bg-slate-800 flex justify-center">
    <nav class="flex text-white space-x-4 text-sm font-medium items-center ">
      <RouterLink to="/" class="flex flex-inline" active-class="underline"> <Search class="w-4 h-4 mr-2" />Search</RouterLink>
      <RouterLink to="/data-spaces" class="flex flex-inline" active-class="underline"> <LibraryBig class="w-4 h-4 mr-2" />Data spaces</RouterLink>
    </nav>
  </header>
  
  <RouterView />

  <footer class="bg-slate-100 text-slate-500 text-center text-xs py-4 mt-8 gap-2 flex flex-col items-center">
    <p>Copyright © 2026 CLIO. All rights reserved.</p>
   <img src="@/assets/banner-nextgeneration.png" alt="InferIA Logo" class="inline-block h-10 mb-1" />
   <p>Powered by <a class="underline" href="https://inferia.io" target="_blank" rel="noopener noreferrer">InferIA</a></p>
  </footer>
</template>

<style scoped>
header {
  padding: 1rem;

  top: 0;
  z-index: 70;
}
nav {
  display: flex;
  gap: 1rem;
}
</style>
