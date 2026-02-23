<script setup>
import { computed } from "vue";
import { X } from "lucide-vue-next";

const props = defineProps({
  show: {
    type: Boolean,
    default: false,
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
  "update:show",
  "update:sortBy",
  "update:selectedSource",
  "update:selectedFormats",
  "clear",
]);

const localShow = computed({
  get: () => props.show,
  set: (value) => emit("update:show", value),
});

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
  <div
    v-if="localShow"
    class="fixed inset-0 z-50 bg-slate-900/40 lg:hidden"
    @click.self="localShow = false"
  >
    <div class="absolute bottom-0 left-0 right-0 rounded-t-2xl bg-white p-5 shadow-2xl">
      <div class="mb-4 flex items-center justify-between">
        <h3 class="text-base font-semibold text-slate-900">Filters</h3>
        <button
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 text-slate-600"
          @click="localShow = false"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
      <div class="space-y-4">
        <div>
          <label class="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Sort by</label>
          <select
            v-model="localSortBy"
            class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 shadow-sm outline-none"
          >
            <option value="relevance">Relevance</option>
            <option value="modified_desc">Modified date (newest first)</option>
            <option value="modified_asc">Modified date (oldest first)</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Data space</label>
          <select
            v-model="localSelectedSource"
            class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 shadow-sm outline-none"
          >
            <option value="all">All data spaces</option>
            <option v-for="source in availableSources" :key="source" :value="source">{{ source }}</option>
          </select>
        </div>
        <div v-if="availableFormats.length > 0">
          <p class="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">File format</p>
          <div class="flex flex-wrap gap-2">
            <label
              v-for="format in availableFormats"
              :key="`mobile-${format}`"
              class="group cursor-pointer"
            >
              <input
                type="checkbox"
                name="mobile-format"
                :value="format"
                v-model="localSelectedFormats"
                class="peer sr-only"
              />
              <span
                class="inline-flex items-center rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 transition peer-checked:border-blue-500 peer-checked:bg-blue-50 peer-checked:text-blue-700"
              >
                {{ format }}
              </span>
            </label>
          </div>
        </div>
      </div>
      <div class="mt-5 flex items-center gap-2">
        <button
          type="button"
          class="flex-1 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700"
          @click="emit('clear')"
        >
          Clear
        </button>
        <button
          type="button"
          class="flex-1 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
          @click="localShow = false"
        >
          Apply
        </button>
      </div>
    </div>
  </div>
</template>
