<template>
  <article class="group rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-slate-300 hover:shadow-md">
    <div class="mb-2 flex items-center gap-2">
      <button
        v-if="result.data_space && catalogsUrls[result.data_space]"
        type="button"
        class="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-200"
        @click="openUrl(catalogsUrls[result.data_space])"
      >
        <Database class="h-3 w-3" />
        {{ result.data_space }}
      </button>
      <span
        v-else-if="result.data_space"
        class="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600"
      >
        <Database class="h-3 w-3" />
        {{ result.data_space }}
      </span>
    </div>

    <h3
      v-if="result.title"
      class="cursor-pointer text-lg font-semibold text-slate-900 transition-colors hover:text-blue-700"
      @click="openResultUrl(result)"
    >
      {{ result.title }}
    </h3>

    <p class="mt-2 line-clamp-3 text-sm leading-relaxed text-slate-600">
      <span v-if="result.description">{{ result.description }}</span>
      <span v-else>No description available.</span>
    </p>

    <div class="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm text-slate-500">
      <div v-if="result.participant" class="inline-flex items-center gap-1.5">
        <Building2 class="h-4 w-4" />
        <span class="max-w-44 truncate">{{ result.participant }}</span>
      </div>
      <div v-if="result.modified" class="inline-flex items-center gap-1.5">
        <Calendar class="h-4 w-4" />
        <span>{{ formatDate(result.modified) }}</span>
      </div>
    </div>

    <div v-if="result.content_type || keywordsToShow.length > 0" class="mt-4 flex flex-wrap gap-2">
      <span
        v-if="result.content_type"
        class="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700"
      >
        <FileSpreadsheet class="mr-1.5 h-3 w-3" />
        {{ result.content_type }}
      </span>
      <span
        v-for="tag in keywordsToShow"
        :key="tag"
        class="rounded bg-slate-50 px-2 py-0.5 text-xs text-slate-500"
      >
        {{ tag }}
      </span>
    </div>

    <div class="mt-4 flex items-center gap-2 border-t border-slate-100 pt-4">
      <button
        type="button"
        class="inline-flex h-8 flex-1 items-center justify-center gap-2 rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 transition hover:border-blue-300 hover:text-blue-700"
        @click="openResultUrl(result)"
      >
        View dataset
        <SquareArrowOutUpRight class="h-4 w-4" />
      </button>
      <button
        v-if="result.data_space && catalogsUrls[result.data_space]"
        type="button"
        class="inline-flex h-8 items-center justify-center rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
        @click="openUrl(catalogsUrls[result.data_space])"
      >
        Source
      </button>
    </div>
  </article>
</template>

<script setup>
import { computed, defineProps } from "vue";
import { Building2, Calendar, Database, FileSpreadsheet, SquareArrowOutUpRight } from "lucide-vue-next";

const catalogsUrls = {
  Heleade: "https://dataspace.heleade.iuii.ua.es/",
  VegDS: "https://vegds.celtiberian.es/",
  AgrospAI: "https://portal.agrospai.udl.cat/",
  datos_gob: "https://datos.gob.es/es/catalogo",
  NEREIDAS: "https://nereidas.um.es/catalogo",
  ForestDS: "https://forestds-ctfc.hub.arcgis.com",
  EPData: "https://www.epdata.es",
  bitDS: "https://www.bitds.eu/",
  RAISE: "https://portal.raise-science.eu/dataset-marketplace",
  EOSC4Cancer: "https://molgeniscatalogue.org/EOSC4Cancer",
  LDS: "https://language-data-space.eu/catalogue/",
  CEADS: "https://ceads.eu/explore/datasets",
  Europeana: "https://www.europeana.eu/",
};

const props = defineProps({
  result: {
    type: Object,
    required: true,
  },
});

const formatDate = (dateString) => {
  const options = { year: "numeric", month: "short", day: "numeric" };
  return new Date(dateString).toLocaleDateString(undefined, options);
};

const getResourceUrl = (result) => {
  const resource = result?.resource_paths;
  if (typeof resource === "string") return resource;
  if (Array.isArray(resource) && resource.length > 0) return resource[0];
  return "";
};

const openResultUrl = (result) => {
  const url = getResourceUrl(result);
  if (!url) return;
  openUrl(url);
};

const keywordsToShow = computed(() => (props.result?.keywords || []).slice(0, 4));

const openUrl = (url) => {
  if (!url) return;
  window.open(url, "_blank");
};
</script>
