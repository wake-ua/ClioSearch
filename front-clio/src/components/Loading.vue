<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

const messages = [
  "Searching across available datasets...",
  "Analyzing relevance matches...",
  "Looking for related suggestions...",
  "Sorting the best results for you...",
];

const messageIndex = ref(0);
let timerId = null;

onMounted(() => {
  timerId = setInterval(() => {
    messageIndex.value = (messageIndex.value + 1) % messages.length;
  }, 1600);
});

onBeforeUnmount(() => {
  if (timerId) clearInterval(timerId);
});

const currentMessage = computed(() => messages[messageIndex.value]);
</script>

<template>
  <div class="flex items-center justify-center py-10">
    <div
      class="w-full max-w-xl rounded-2xl border border-slate-200 bg-white/90 px-6 py-7 shadow-sm"
      role="status"
      aria-live="polite"
    >
      <div class="flex items-center gap-4">
        <div class="relative shrink-0">
          <div class="h-12 w-12 rounded-full border-4 border-slate-200 border-t-blue-600 animate-spin"></div>
          <div class="absolute inset-2 rounded-full bg-blue-50"></div>
        </div>
        <div class="min-w-0 text-left">
          <p class="text-sm font-semibold text-slate-900">Processing search</p>
          <Transition name="fade" mode="out-in">
            <p :key="currentMessage" class="mt-1 text-sm text-slate-600">
              {{ currentMessage }}
            </p>
          </Transition>
        </div>
      </div>
      <div class="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div class="h-full w-1/3 rounded-full bg-blue-500 animate-[loadingBar_1.2s_ease-in-out_infinite]"></div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.25s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

@keyframes loadingBar {
  0% {
    transform: translateX(-120%);
  }
  100% {
    transform: translateX(360%);
  }
}
</style>
