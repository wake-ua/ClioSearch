<script setup>
import { computed } from "vue";
import { Search, Sparkles } from "lucide-vue-next";

const props = defineProps({
  modelValue: {
    type: String,
    required: true,
  },
  loading: {
    type: Boolean,
    default: false,
  },
});

const emit = defineEmits(["update:modelValue", "submit"]);

const localQuery = computed({
  get: () => props.modelValue,
  set: (value) => emit("update:modelValue", value),
});
</script>

<template>
  <main class="min-h-screen">
    <div class="relative min-h-screen overflow-hidden bg-linear-to-br from-slate-900 via-slate-800 to-slate-900">
      <div class="absolute inset-0 pointer-events-none opacity-30">
        <div class="absolute top-1/4 left-1/4 h-96 w-96 rounded-full bg-blue-500 blur-[128px] animate-pulse"></div>
        <div
          class="absolute right-1/4 bottom-1/4 h-96 w-96 rounded-full bg-indigo-500 blur-[128px] animate-pulse delay-1000"
        ></div>
      </div>

      <div class="relative z-10 flex min-h-screen items-center justify-center px-4 py-16">
        <div class="w-full max-w-4xl">
          <div class="flex flex-col items-center gap-8 text-center md:gap-10">
            <div
              class="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/10 px-4 py-2 backdrop-blur-sm"
            >
              <Sparkles class="h-4 w-4 text-blue-400" />
              <span class="text-sm text-slate-300">Search across data spaces</span>
            </div>

            <h1 class="text-4xl font-bold tracking-tight text-white md:text-6xl">
              <img src="@/assets/logo.png" alt="Clio Logo" class="mr-3 -mt-2 inline-block h-full w-3/4" />
            </h1>
            <h2 class="text-2xl font-semibold tracking-tight text-white md:text-3xl">
              Your Gateway to the data space universe
            </h2>

            <p class="max-w-2xl text-lg leading-relaxed text-slate-400 md:text-xl">
              One place for dataset discovery across multiple data spaces. Find, explore, and access datasets from
              various sources with ease.
            </p>

            <form class="w-full max-w-2xl" @submit.prevent="emit('submit')">
              <div class="group relative">
                <div
                  class="absolute -inset-1 rounded-2xl bg-linear-to-r from-blue-500 to-indigo-500 opacity-50 blur transition duration-300 group-hover:opacity-75"
                ></div>

                <div class="relative flex h-14 items-center rounded-xl bg-white shadow-2xl md:h-16">
                  <Search class="absolute left-5 h-5 w-5 text-slate-400" />

                  <input
                    v-model="localQuery"
                    type="text"
                    class="h-full w-full rounded-xl border-0 bg-transparent pr-28 pl-14 text-base placeholder:text-slate-400 focus:outline-none focus:ring-0 md:pr-32 md:text-lg"
                    placeholder="Search datasets, topics, or keywords..."
                  />

                  <button
                    class="absolute right-2 flex h-10 items-center justify-center rounded-lg bg-slate-900 px-5 font-medium text-white transition hover:cursor-pointer hover:bg-slate-800 md:h-12 md:px-6"
                    :disabled="loading || !localQuery.trim()"
                    type="submit"
                  >
                    Search
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  </main>
</template>
