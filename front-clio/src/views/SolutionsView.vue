<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { Search, SlidersHorizontal, X, ChevronLeft, ChevronRight, ChevronDown, Bot } from 'lucide-vue-next'
import SolutionCard from '@/components/SolutionCard.vue'
import { useSolucionesSearchRequest } from '@/composables/useSearchRequest'
import { useSearchResults } from '@/composables/useSearchResults'

const PAGE_SIZE = 20

// ── Estado de búsqueda ───────────────────────────────────────────────────────
const query         = ref('')
const inputQuery    = ref('')
const loading       = ref(false)
const error         = ref(null)
const results       = ref([])
const totalCount    = ref(0)
const intentGroups  = ref([])
const queryClassification = ref('keywords')
const expandedIntentGroup = ref('')
const responseTimeMs = ref(null)
const assistantIntro = ref('')
const hasSearched   = ref(false)
const currentPage   = ref(1)
const resultsSection = ref(null)
const showMobileFilters = ref(false)

// ── Filtros ──────────────────────────────────────────────────────────────────
const selectedCategoria = ref('all')
const selectedSector    = ref('all')
const availableCategorias = ref([])
const availableSectores   = ref([])

// ── useSearchResults (reutiliza la lógica de dedup, sort, intent groups) ─────
// Adaptamos los campos: para soluciones "title" viene en "nombre",
// así que antes de pasar a useSearchResults normalizamos el campo.
// useSearchResults espera `item.title`, que en soluciones es `item.nombre`.
// Lo mapeamos en prepareForResults computed.
const resultsForComposable = computed(() =>
  results.value.map((s) => ({
    ...s,
    // useSearchResults usa .title y .description internamente
    title: s.nombre || s.title || '',
    description: s.descripcion || s.description || '',
  }))
)

const {
  normalizeWhitespace,
  filteredResults,
  filteredIntentGroups,
  resultCount,
  hasAnyResults,
  getIntentGroupKey,
} = useSearchResults({
  results: resultsForComposable,
  totalCount,
  intentGroups,
  query,
  selectedSource: ref('all'),
  selectedFormats: ref([]),
  sortBy: ref('relevance'),
  queryClassification,
  loading,
  error,
  assistantIntro,
  hasSearched,
})

// ── Composable de petición ───────────────────────────────────────────────────
const { runSolucionesSearch, runSolucionesFilter } = useSolucionesSearchRequest({
  query,
  loading,
  error,
  results,
  totalCount,
  intentGroups,
  queryClassification,
  expandedIntentGroup,
  responseTimeMs,
  assistantIntro,
  availableCategorias,
  availableSectores,
  selectedCategoria,
  selectedSector,
  resultsSection,
  getIntentGroupKey,
  normalizeWhitespace,
})

// ── Paginación ───────────────────────────────────────────────────────────────
const totalPages = computed(() => Math.ceil(totalCount.value / PAGE_SIZE))

const paginationPages = computed(() => {
  const total = totalPages.value
  const current = currentPage.value
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)

  const pages = new Set([1, total, current])
  if (current > 1) pages.add(current - 1)
  if (current < total) pages.add(current + 1)

  const sorted = Array.from(pages).sort((a, b) => a - b)
  const withEllipsis = []
  for (let i = 0; i < sorted.length; i++) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) withEllipsis.push('...')
    withEllipsis.push(sorted[i])
  }
  return withEllipsis
})

const goToPage = async (page) => {
  if (page < 1 || page > totalPages.value || page === currentPage.value) return
  currentPage.value = page
  if (query.value.trim()) {
    await runSolucionesSearch(page)
  } else {
    await runSolucionesFilter(page)
  }
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

// ── Acciones ─────────────────────────────────────────────────────────────────
const onSearch = async () => {
  query.value = inputQuery.value
  hasSearched.value = true
  currentPage.value = 1
  if (query.value.trim()) {
    await runSolucionesSearch(1)
  } else {
    await runSolucionesFilter(1)
  }
}

const clearFilters = () => {
  selectedCategoria.value = 'all'
  selectedSector.value = 'all'
  query.value = ''
  inputQuery.value = ''
  currentPage.value = 1
  runSolucionesFilter(1)
}

// Relanzar cuando cambian los filtros
watch([selectedCategoria, selectedSector], () => {
  currentPage.value = 1
  if (query.value.trim()) {
    runSolucionesSearch(1)
  } else {
    runSolucionesFilter(1)
  }
})

// Intent groups
const isIntentGroupOpen = (groupKey) => expandedIntentGroup.value === groupKey
const toggleIntentGroup = (groupKey) => {
  expandedIntentGroup.value = expandedIntentGroup.value === groupKey ? '' : groupKey
}

const applyIntentSuggestion = async (suggestedQuery) => {
  const next = (suggestedQuery || '').trim()
  if (!next) return
  inputQuery.value = next
  query.value = next
  hasSearched.value = true
  currentPage.value = 1
  await runSolucionesSearch(1)
}

// ── Filtros activos ───────────────────────────────────────────────────────────
const activeFiltersCount = computed(() => {
  let count = 0
  if (selectedCategoria.value !== 'all') count++
  if (selectedSector.value !== 'all') count++
  return count
})

// ── Carga inicial: traer todas las soluciones para poblar filtros ─────────────
onMounted(async () => {
  await runSolucionesFilter(1)
})
</script>

<template>
  <!-- HERO -->
  <div class="relative overflow-hidden bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 px-4 py-16">
    <div class="absolute inset-0 pointer-events-none opacity-30">
      <div class="absolute top-1/4 left-1/4 h-96 w-96 rounded-full bg-blue-500 blur-[128px] animate-pulse"></div>
      <div class="absolute right-1/4 bottom-1/4 h-96 w-96 rounded-full bg-indigo-500 blur-[128px] animate-pulse delay-1000"></div>
    </div>
    <div class="relative z-10 mx-auto max-w-4xl text-center">
      <h1 class="text-3xl font-bold tracking-tight text-white md:text-5xl">
        Tools & Solutions
      </h1>
      <p class="mt-4 text-lg text-slate-400">
        Explore data space solutions indexed by CRED.
      </p>

      <!-- Buscador -->
      <div class="mt-8 w-full max-w-2xl mx-auto">
        <div class="group relative">
          <div class="absolute -inset-1 rounded-2xl bg-gradient-to-r from-blue-500 to-indigo-500 opacity-50 blur transition duration-300 group-hover:opacity-75"></div>
          <div class="relative flex h-14 items-center rounded-xl bg-white shadow-2xl">
            <Search class="absolute left-5 h-5 w-5 text-slate-400" />
            <input
              v-model="inputQuery"
              type="text"
              class="h-full w-full rounded-xl border-0 bg-transparent pl-14 pr-28 text-base placeholder:text-slate-400 focus:outline-none focus:ring-0"
              placeholder="Search tools, entities..."
              @keyup.enter="onSearch"
            />
            <div class="absolute right-2 flex items-center gap-1">
              <button
                v-if="inputQuery"
                type="button"
                class="p-1.5 text-slate-400 hover:text-slate-600"
                @click="inputQuery = ''; query = ''; currentPage = 1; runSolucionesFilter(1)"
              >
                <X class="h-4 w-4" />
              </button>
              <button
                type="button"
                class="rounded-lg bg-blue-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-blue-700"
                @click="onSearch"
              >
                Search
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- CONTENIDO -->
  <section ref="resultsSection" class="max-w-7xl mx-auto px-4 py-8">

    <!-- Botón filtros mobile -->
    <div class="mb-4 flex items-center justify-between gap-3 lg:hidden">
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        @click="showMobileFilters = true"
      >
        <SlidersHorizontal class="h-4 w-4" />
        Filters
        <span v-if="activeFiltersCount > 0" class="rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700">
          {{ activeFiltersCount }}
        </span>
      </button>
      <button
        v-if="activeFiltersCount > 0"
        type="button"
        class="text-xs font-medium text-blue-600 hover:text-blue-700"
        @click="clearFilters"
      >
        Clear filters
      </button>
    </div>

    <div class="flex gap-8">
      <!-- PANEL FILTROS DESKTOP -->
      <div class="hidden lg:block w-72 shrink-0">
        <div class="sticky top-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-6">
          <div class="flex items-center justify-between">
            <h2 class="text-sm font-semibold text-slate-900">Filters</h2>
            <button
              v-if="activeFiltersCount > 0"
              type="button"
              class="text-xs font-medium text-blue-600 hover:text-blue-700"
              @click="clearFilters"
            >
              Clear
            </button>
          </div>

          <!-- Categoría -->
          <div>
            <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Category</p>
            <div class="space-y-1">
              <label class="flex items-center gap-2 cursor-pointer">
                <input type="radio" v-model="selectedCategoria" value="all" class="accent-blue-600" />
                <span class="text-sm text-slate-700">All</span>
              </label>
              <label
                v-for="cat in availableCategorias"
                :key="cat"
                class="flex items-center gap-2 cursor-pointer"
              >
                <input type="radio" v-model="selectedCategoria" :value="cat" class="accent-blue-600" />
                <span class="text-sm text-slate-700">{{ cat }}</span>
              </label>
            </div>
          </div>

          <!-- Sector -->
          <div>
            <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Sector</p>
            <div class="space-y-1">
              <label class="flex items-center gap-2 cursor-pointer">
                <input type="radio" v-model="selectedSector" value="all" class="accent-blue-600" />
                <span class="text-sm text-slate-700">All</span>
              </label>
              <label
                v-for="sec in availableSectores"
                :key="sec"
                class="flex items-center gap-2 cursor-pointer"
              >
                <input type="radio" v-model="selectedSector" :value="sec" class="accent-blue-600" />
                <span class="text-sm text-slate-700">{{ sec }}</span>
              </label>
            </div>
          </div>
        </div>
      </div>

      <!-- RESULTADOS -->
      <div class="flex-1 min-w-0 space-y-2">

        <!-- Assistant intro (cuando hay query y la API devuelve intro) -->
        <div
          v-if="hasSearched && assistantIntro"
          class="mb-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm"
        >
          <div class="flex items-center gap-3">
            <span class="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
              <Bot class="h-5 w-5" />
            </span>
            <h3 class="text-xl font-semibold text-slate-900">Assistant Response</h3>
          </div>
          <p class="mt-4 text-base leading-7 text-slate-700" v-html="assistantIntro"></p>
        </div>

        <!-- Contador -->
        <div class="mb-4 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
          <p class="text-sm text-slate-700">
            <span class="font-semibold text-slate-900">{{ totalCount }}</span>
            {{ totalCount === 1 ? 'solution found' : 'solutions found' }}
            <span v-if="query" class="text-slate-500">
              for <span class="font-semibold text-blue-700">"{{ query }}"</span>
            </span>
            <span v-if="responseTimeMs" class="text-slate-500"> in {{ responseTimeMs }} ms</span>
            <span v-if="totalPages > 1" class="text-slate-500"> · page {{ currentPage }} of {{ totalPages }}</span>
          </p>
        </div>

        <!-- Skeletons -->
        <div v-if="loading" class="space-y-3">
          <div
            v-for="n in 6"
            :key="n"
            class="animate-pulse rounded-2xl border border-slate-200 bg-white p-5"
          >
            <div class="mb-3 h-4 w-24 rounded bg-slate-200"></div>
            <div class="mb-2 h-5 w-3/4 rounded bg-slate-200"></div>
            <div class="mb-2 h-4 w-full rounded bg-slate-100"></div>
            <div class="h-4 w-2/3 rounded bg-slate-100"></div>
          </div>
        </div>

        <!-- Intent groups -->
        <template v-else-if="queryClassification === 'intent'">
          <div
            v-for="group in filteredIntentGroups"
            :key="group._groupKey"
            class="mb-4 rounded-xl border border-slate-200 bg-white"
          >
            <button
              type="button"
              class="w-full flex items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-50 hover:cursor-pointer rounded-xl"
              @click="toggleIntentGroup(group._groupKey)"
            >
              <div class="min-w-0">
                <h3 class="text-base font-semibold text-slate-900">{{ group.title || group.query }}</h3>
                <p v-if="group.description" class="text-sm text-slate-600 truncate">{{ group.description }}</p>
              </div>
              <div class="shrink-0 flex items-center gap-2">
                <button
                  type="button"
                  class="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100"
                  @click.stop="applyIntentSuggestion(group.query)"
                >
                  Use this query
                </button>
                <span class="inline-flex items-center rounded-full bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700">
                  {{ group.resultados.hits.length }} results
                </span>
                <ChevronDown
                  :class="['w-4 h-4 text-slate-500 transition-transform', isIntentGroupOpen(group._groupKey) ? 'rotate-180' : '']"
                />
              </div>
            </button>
            <div v-if="isIntentGroupOpen(group._groupKey)" class="space-y-2 px-4 pb-4">
              <SolutionCard
                v-for="solucion in group.resultados.hits"
                :key="solucion.id"
                :solucion="solucion"
              />
            </div>
          </div>
        </template>

        <!-- Keyword results -->
        <template v-else-if="!loading && filteredResults.length > 0">
          <SolutionCard
            v-for="solucion in filteredResults"
            :key="solucion.id"
            :solucion="solucion"
          />
        </template>

        <!-- Sin resultados -->
        <div
          v-else-if="!loading && hasSearched && !hasAnyResults"
          class="rounded-2xl border border-slate-200 bg-white px-6 py-8 text-center"
        >
          <p class="text-lg font-semibold text-slate-900">No solutions found</p>
          <p class="mt-2 text-sm text-slate-600">Try different terms or clear the filters.</p>
          <button
            type="button"
            class="mt-4 rounded-full border border-slate-200 bg-slate-50 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
            @click="clearFilters"
          >
            Clear filters
          </button>
        </div>

        <!-- Error -->
        <div v-if="error && !loading" class="text-center text-red-500 py-6">
          {{ error }}
        </div>

        <!-- Paginación (solo en modo keyword) -->
        <div
          v-if="!loading && totalPages > 1 && queryClassification !== 'intent'"
          class="mt-6 flex items-center justify-center gap-1"
        >
          <button
            type="button"
            :disabled="currentPage === 1"
            class="inline-flex items-center justify-center h-9 w-9 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
            @click="goToPage(currentPage - 1)"
          >
            <ChevronLeft class="h-4 w-4" />
          </button>

          <template v-for="page in paginationPages" :key="page">
            <span
              v-if="page === '...'"
              class="inline-flex items-center justify-center h-9 w-9 text-sm text-slate-400 select-none"
            >
              …
            </span>
            <button
              v-else
              type="button"
              :class="[
                'inline-flex items-center justify-center h-9 w-9 rounded-lg border text-sm font-medium transition-colors',
                page === currentPage
                  ? 'border-blue-600 bg-blue-600 text-white'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50',
              ]"
              @click="goToPage(page)"
            >
              {{ page }}
            </button>
          </template>

          <button
            type="button"
            :disabled="currentPage === totalPages"
            class="inline-flex items-center justify-center h-9 w-9 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
            @click="goToPage(currentPage + 1)"
          >
            <ChevronRight class="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  </section>

  <!-- DRAWER FILTROS MOBILE -->
  <Teleport to="body">
    <div v-if="showMobileFilters" class="fixed inset-0 z-50 flex">
      <div class="absolute inset-0 bg-black/40" @click="showMobileFilters = false"></div>
      <div class="relative ml-auto h-full w-80 overflow-y-auto bg-white p-6 shadow-xl space-y-6">
        <div class="flex items-center justify-between">
          <h2 class="text-base font-semibold text-slate-900">Filters</h2>
          <button @click="showMobileFilters = false">
            <X class="h-5 w-5 text-slate-500" />
          </button>
        </div>

        <div>
          <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Category</p>
          <div class="space-y-1">
            <label class="flex items-center gap-2 cursor-pointer">
              <input type="radio" v-model="selectedCategoria" value="all" class="accent-blue-600" />
              <span class="text-sm text-slate-700">All</span>
            </label>
            <label v-for="cat in availableCategorias" :key="cat" class="flex items-center gap-2 cursor-pointer">
              <input type="radio" v-model="selectedCategoria" :value="cat" class="accent-blue-600" />
              <span class="text-sm text-slate-700">{{ cat }}</span>
            </label>
          </div>
        </div>

        <div>
          <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Sector</p>
          <div class="space-y-1">
            <label class="flex items-center gap-2 cursor-pointer">
              <input type="radio" v-model="selectedSector" value="all" class="accent-blue-600" />
              <span class="text-sm text-slate-700">All</span>
            </label>
            <label v-for="sec in availableSectores" :key="sec" class="flex items-center gap-2 cursor-pointer">
              <input type="radio" v-model="selectedSector" :value="sec" class="accent-blue-600" />
              <span class="text-sm text-slate-700">{{ sec }}</span>
            </label>
          </div>
        </div>

        <button
          type="button"
          class="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
          @click="showMobileFilters = false"
        >
          View {{ totalCount }} results
        </button>
      </div>
    </div>
  </Teleport>
</template>