<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { Search, SlidersHorizontal, X, ChevronLeft, ChevronRight } from 'lucide-vue-next'
import SolutionCard from '@/components/SolutionCard.vue'

const PAGE_SIZE = 20

const allSoluciones = ref([])
const inputQuery = ref('')   // lo que escribe el usuario en el input
const query = ref('')        // el que realmente filtra (se aplica al buscar)
const selectedCategoria = ref('all')
const selectedSector = ref('all')
const loading = ref(true)
const currentPage = ref(1)

// ── Cargar y parsear CSV ─────────────────────────────────────────────────────
function parseCSV(text) {
  const lines = text.split('\n')
  const headers = parseCSVLine(lines[0])
  return lines
    .slice(1)
    .filter((l) => l.trim())
    .map((line) => {
      const values = parseCSVLine(line)
      return Object.fromEntries(headers.map((h, i) => [h.trim(), (values[i] || '').trim()]))
    })
}

function parseCSVLine(line) {
  const result = []
  let current = ''
  let inQuotes = false
  for (let i = 0; i < line.length; i++) {
    const char = line[i]
    if (char === '"') {
      if (inQuotes && line[i + 1] === '"') { current += '"'; i++ }
      else inQuotes = !inQuotes
    } else if (char === ',' && !inQuotes) {
      result.push(current)
      current = ''
    } else {
      current += char
    }
  }
  result.push(current)
  return result
}

onMounted(async () => {
  try {
    const res = await fetch('/soluciones_cred.csv')
    const text = await res.text()
    allSoluciones.value = parseCSV(text)
  } catch (e) {
    console.error('Error cargando CSV:', e)
  } finally {
    loading.value = false
  }
})

// ── Opciones de filtros ──────────────────────────────────────────────────────
const categorias = computed(() => {
  const set = new Set(allSoluciones.value.map((s) => s.categoria).filter(Boolean))
  return [...set].sort()
})

const sectores = computed(() => {
  const set = new Set(allSoluciones.value.map((s) => s.sector).filter(Boolean))
  return [...set].sort()
})

// ── Filtrado ─────────────────────────────────────────────────────────────────
const filtered = computed(() => {
  const q = query.value.toLowerCase().trim()
  return allSoluciones.value.filter((s) => {
    const matchesQuery =
      !q ||
      (s.nombre || '').toLowerCase().includes(q) ||
      (s.descripcion || '').toLowerCase().includes(q) ||
      (s.entidad || '').toLowerCase().includes(q) ||
      (s.propuesta_de_valor || '').toLowerCase().includes(q)
    const matchesCategoria = selectedCategoria.value === 'all' || s.categoria === selectedCategoria.value
    const matchesSector = selectedSector.value === 'all' || s.sector === selectedSector.value
    return matchesQuery && matchesCategoria && matchesSector
  })
})

// ── Paginación ───────────────────────────────────────────────────────────────

// Resetear a página 1 cuando cambian los filtros o la búsqueda
watch([query, selectedCategoria, selectedSector], () => {
  currentPage.value = 1
})

const onSearch = () => {
  query.value = inputQuery.value
}

const totalPages = computed(() => Math.ceil(filtered.value.length / PAGE_SIZE))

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

const paginatedResults = computed(() => {
  const start = (currentPage.value - 1) * PAGE_SIZE
  return filtered.value.slice(start, start + PAGE_SIZE)
})

const goToPage = (page) => {
  if (page < 1 || page > totalPages.value || page === currentPage.value) return
  currentPage.value = page
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

// ── Filtros ──────────────────────────────────────────────────────────────────
const activeFiltersCount = computed(() => {
  let count = 0
  if (selectedCategoria.value !== 'all') count++
  if (selectedSector.value !== 'all') count++
  return count
})

const clearFilters = () => {
  selectedCategoria.value = 'all'
  selectedSector.value = 'all'
  query.value = ''
  inputQuery.value = ''
}

const showMobileFilters = ref(false)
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
                @click="inputQuery = ''; query = ''"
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
  <section class="max-w-7xl mx-auto px-4 py-8">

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
        class="text-sm font-medium text-blue-600 hover:text-blue-700"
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
                v-for="cat in categorias"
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
                v-for="sec in sectores"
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
      <div class="flex-1 min-w-0">
        <!-- Contador -->
        <div class="mb-4 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
          <p class="text-sm text-slate-700">
            <span class="font-semibold text-slate-900">{{ filtered.length }}</span>
            {{ filtered.length === 1 ? 'solution found' : 'solutions found' }}
            <span v-if="query" class="text-slate-500"> for <span class="font-semibold text-blue-700">"{{ query }}"</span></span>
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

        <!-- Grid de cards -->
        <div v-else-if="paginatedResults.length > 0" class="space-y-4">
          <SolutionCard
            v-for="(solucion, i) in paginatedResults"
            :key="i"
            :solucion="solucion"
          />
        </div>

        <!-- Sin resultados -->
        <div v-else class="rounded-2xl border border-slate-200 bg-white px-6 py-8 text-center">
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

        <!-- Paginación -->
        <div
          v-if="!loading && totalPages > 1"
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
    <div
      v-if="showMobileFilters"
      class="fixed inset-0 z-50 flex"
    >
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
            <label v-for="cat in categorias" :key="cat" class="flex items-center gap-2 cursor-pointer">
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
            <label v-for="sec in sectores" :key="sec" class="flex items-center gap-2 cursor-pointer">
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
          View {{ filtered.length }} results
        </button>
      </div>
    </div>
  </Teleport>
</template>