<script setup>
import { computed } from "vue";

const props = defineProps({
  activeFiltersCount: {
    type: Number,
    default: 0,
  },
  sortBy: {
    type: String,
    required: true,
  },
  selectedSource: {
    type: String,
    required: true,
  },
  selectedFormats: {
    type: Array,
    default: () => [],
  },
  availableSources: {
    type: Array,
    default: () => [],
  },
  availableFormats: {
    type: Array,
    default: () => [],
  },
});

const emit = defineEmits([
  "update:sortBy",
  "update:selectedSource",
  "update:selectedFormats",
  "clear",
]);

const localSortBy = computed({
  get: () => props.sortBy,
  set: (value) => emit("update:sortBy", value),
});

const localSelectedSource = computed({
  get: () => props.selectedSource,
  set: (value) => emit("update:selectedSource", value),
});

const localSelectedFormats = computed({
  get: () => props.selectedFormats,
  set: (value) => emit("update:selectedFormats", value),
});
</script>

<template>
  <div class="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
    <div class="mb-6 flex items-center justify-between">
      <div class="flex items-center gap-2">
        <span class="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            class="lucide lucide-filter"
          >
            <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>
          </svg>
        </span>
        <div>
          <h3 class="font-semibold text-slate-900">Filters</h3>
          <p class="text-xs text-slate-500">{{ activeFiltersCount }} active</p>
        </div>
      </div>
      <button
        type="button"
        class="text-xs font-medium text-blue-600 hover:text-blue-700 hover:underline disabled:text-slate-400 disabled:no-underline"
        :disabled="activeFiltersCount === 0"
        @click="emit('clear')"
      >
        Clear
      </button>
    </div>

    <div class="space-y-5">
      <div class="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
        <label class="mb-2 block text-xs font-semibold uppercase tracking-wide text-slate-500">Sort by</label>
        <select
          v-model="localSortBy"
          class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 shadow-sm outline-none transition focus:border-blue-400 focus:ring-2 focus:ring-blue-100"
        >
          <option value="relevance">Relevance</option>
          <option value="modified_desc">Modified date (newest first)</option>
          <option value="modified_asc">Modified date (oldest first)</option>
        </select>
      </div>

      <div class="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
        <label class="mb-2 block text-xs font-semibold uppercase tracking-wide text-slate-500">Data space</label>
        <select
          v-model="localSelectedSource"
          class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 shadow-sm outline-none transition focus:border-blue-400 focus:ring-2 focus:ring-blue-100"
        >
          <option value="all">All data spaces</option>
          <option v-for="source in availableSources" :key="source" :value="source">{{ source }}</option>
        </select>
      </div>

      <div v-if="availableFormats.length > 0" class="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
        <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">File format</p>
        <div class="flex flex-wrap gap-2">
          <label
            v-for="format in availableFormats"
            :key="format"
            class="group cursor-pointer"
          >
            <input
              type="checkbox"
              name="format"
              :value="format"
              v-model="localSelectedFormats"
              class="peer sr-only"
            />
            <span
              class="inline-flex items-center rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 transition peer-checked:border-blue-500 peer-checked:bg-blue-50 peer-checked:text-blue-700 group-hover:border-slate-300"
            >
              {{ format }}
            </span>
          </label>
        </div>
      </div>
    </div>
  </div>
</template>
