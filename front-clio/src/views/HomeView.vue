<script setup>
import { Sparkles, Search } from 'lucide-vue-next';
import { ref } from 'vue';
import { RouterLink } from 'vue-router';
import ResultCard from '@/components/ResultCard.vue';
import Loading from '@/components/Loading.vue';
</script>

<template>
  <main class="min-h-screen">
    <div class="relative min-h-screen overflow-hidden bg-linear-to-br from-slate-900 via-slate-800 to-slate-900">
      <!-- Glow blobs -->
      <div class="absolute inset-0 opacity-30 pointer-events-none">
        <div class="absolute top-1/4 left-1/4 w-96 h-96 bg-blue-500 rounded-full blur-[128px] animate-pulse"></div>
        <div
          class="absolute bottom-1/4 right-1/4 w-96 h-96 bg-indigo-500 rounded-full blur-[128px] animate-pulse delay-1000">
        </div>
      </div>

      <!-- Content -->
      <div class="relative z-10 min-h-screen flex items-center justify-center px-4 py-16">
        <div class="w-full max-w-4xl">
          <div class="flex flex-col items-center text-center gap-8 md:gap-10">
            <!-- Badge -->
            <div
              class="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/10 backdrop-blur-sm border border-white/10">
              <Sparkles class="w-4 h-4 text-blue-400" />
              <span class="text-sm text-slate-300">Search across 50+ data spaces</span>
            </div>
            <!-- Title -->
            <h1 class="text-4xl md:text-6xl font-bold text-white tracking-tight">
              <img src="@/assets/logo.png" alt="Clio Logo" class="inline-block w-3/4 h-full mr-3 -mt-2" />
            </h1>
            <h2 class="text-2xl md:text-3xl font-semibold text-white tracking-tight">
              Your Gateway to the data space universe
            </h2>

            <!-- Subtitle -->
            <p class="text-lg md:text-xl text-slate-400 max-w-2xl leading-relaxed">
              One search. Thousands of datasets. Access government, research, and public data from data spaces
              worldwide.
            </p>

            <!-- Search -->
            <form class="w-full max-w-2xl" @submit.prevent="onSubmit">
              <div class="relative group">
                <div
                  class="absolute -inset-1 bg-linear-to-r from-blue-500 to-indigo-500 rounded-2xl opacity-50 group-hover:opacity-75 blur transition duration-300">
                </div>

                <div class="relative flex items-center bg-white rounded-xl shadow-2xl h-14 md:h-16">
                  <Search class="absolute left-5 w-5 h-5 text-slate-400" />

                  <input type="text" v-model="query"
                    class="w-full h-full pl-14 pr-28 md:pr-32 text-base md:text-lg bg-transparent border-0 focus:outline-none focus:ring-0 placeholder:text-slate-400 rounded-xl"
                    placeholder="Search datasets, topics, or keywords..." />

                  <button
                    class="absolute right-2 h-10 md:h-12 px-5 md:px-6 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-medium transition hover:cursor-pointer flex items-center justify-centers"
                    :disabled="loading || !query.trim()" type="submit">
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

  <section ref="resultsSection" class="max-w-7xl mx-auto px-4 py-8">
    <div class="flex gap-8">
      <div class="hidden lg:block w-72 shrink-0">
        <div class="sticky top-8">
          <div class="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <div class="flex items-center justify-between mb-6">
              <div class="flex items-center gap-2"><svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"
                  viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
                  stroke-linejoin="round" class="lucide lucide-filter w-5 h-5 text-slate-600">
                  <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>
                </svg>
                <h3 class="font-semibold text-slate-900">Filters</h3>
              </div>
            </div>
            <div class="space-y-6">
              <div><label class="text-sm font-medium text-slate-700 mb-2 block">Sort by</label>
                <select v-model="sortBy" class="w-full border border-slate-200 rounded-md px-3 py-2 shadow-sm sm:text-sm">
                  <option class="text-sm font-medium text-slate-700 mb-2 block" value="relevance" selected>Relevance</option>
                  <option value="modified_desc">Last Modified (Newest)</option>
                  <option value="modified_asc">Last Modified (Oldest)</option>
                </select>
              
              </div>
              <div>
                <label class="text-sm font-medium text-slate-700 mb-2 block">Data spaces</label>
                <select v-model="selectedSource" class="w-full border border-slate-200 rounded-md px-3 py-2 shadow-sm sm:text-sm">
                  <option value="all" selected>All</option>
                  <option v-for="source in availableSources" :key="source" :value="source">{{ source }}</option>
                </select>
              </div>
              <div v-if="availableFormats.length > 0"><span>File Format</span>
                <div class="flex flex-wrap gap-3">
      <!-- Dynamic options -->
      <label
        v-for="format in availableFormats"
        :key="format"
        class="flex items-center gap-2 text-slate-200 text-sm cursor-pointer"
      >
        <input
          type="checkbox"
          name="source"
          :value="format"
          v-model="selectedFormats"
        />
        {{ format }}
      </label>
    </div>

              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="flex-1 min-w-0 space-y-2">
        <ResultCard v-if="!loading" :result="value" v-for="value in filteredResults"/>
        <div v-if="loading" class="text-center text-slate-500 py-20">
         <Loading />
        </div>
        <div v-if="!loading && filteredResults.length === 0" class="text-center text-slate-500 py-20">
          No results found. Try a different query.
        </div>
      </div>
    </div>
  </section>
</template>


<script>
import { ref, computed } from 'vue';
const results = ref([]);
const availableSources = ref([]);
const availableFormats = ref([]);
const query = ref("")
const loading = ref(false)
const error = ref(null)
const resultsSection = ref(null)
const selectedSource = ref("all")
const selectedFormats = ref([])
const sortBy = ref("relevance")


const filteredResults = computed(() => {
  const filtered = results.value.filter(result => {
    const sourceFilter =
      selectedSource.value === "all" ||
      result.data_space === selectedSource.value

    const formatFilter =
      selectedFormats.value.length === 0 ||
      selectedFormats.value.includes(result.content_type)

    return sourceFilter && formatFilter
  })

  if (sortBy.value === "modified_desc") {
    filtered.sort((a, b) => new Date(b.modified) - new Date(a.modified));
  } else if (sortBy.value === "modified_asc") {
    filtered.sort((a, b) => new Date(a.modified) - new Date(b.modified));
  }

  return filtered;
})


const onSubmit = async () => {

  if (!query.value.trim()) return;

  loading.value = true
  error.value = null
  results.value = []
  selectedSource.value = "all"
  selectedFormats.value = []

  resultsSection.value?.scrollIntoView({ behavior: "smooth", block: "start" })

  // Placeholder for API call
  const response = await fetch(`/api/search?q=${encodeURIComponent(query.value)}`);
  const data = await response.json();
  results.value = data['hits'];
  loading.value = false

    // Extrae valores únicos para el select
  availableSources.value = Array.from(new Set(results.value.map(r => r.data_space).filter(Boolean)));
  availableFormats.value = Array.from(new Set(results.value.map(r => r.content_type).filter(Boolean)));

};
</script>
