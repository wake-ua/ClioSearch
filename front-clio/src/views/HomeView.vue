<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { Bot, ChevronDown, ChevronRight, ChevronLeft, SlidersHorizontal } from "lucide-vue-next";
import ResultCard from "@/components/ResultCard.vue";
import SearchHero from "@/components/SearchHero.vue";
import SearchFiltersPanel from "@/components/SearchFiltersPanel.vue";
import MobileFiltersDrawer from "@/components/MobileFiltersDrawer.vue";
import { useSearchResults } from "@/composables/useSearchResults";
import { useSearchRequest } from "@/composables/useSearchRequest";
import { useSafeHtml } from "@/composables/useSafeHtml";

const PAGE_SIZE = 20;

const results = ref([]);
const totalCount = ref(0);
const intentGroups = ref([]);
const queryClassification = ref("keywords");
const availableSources = ref([]);
const availableFormats = ref([]);
const query = ref("");
const loading = ref(false);
const error = ref(null);
const resultsSection = ref(null);
const selectedSource = ref("all");
const selectedFormats = ref([]);
const sortBy = ref("relevance");
const expandedIntentGroup = ref("");
const showMobileFilters = ref(false);
const responseTimeMs = ref(null);
const currentPage = ref(1);
// Query "confirmada": solo se actualiza cuando se ejecuta una búsqueda real,
// para que el texto de "X results for ..." no cambie mientras escribimos.
const lastSearchedQuery = ref("");

const assistantIntro = ref("");
const assistantAdditional = ref("");
const showGuidanceDetails = ref(false);
const hasSearched = ref(false);

const {
  normalizeWhitespace,
  preparedResults,
  filteredResults,
  filteredIntentGroups,
  resultCount,
  hasAnyResults,
  assistantResponseText,
  showAssistantResponse,
  getIntentGroupKey,
} = useSearchResults({
  results,
  totalCount,
  intentGroups,
  query,
  selectedSource,
  selectedFormats,
  sortBy,
  queryClassification,
  loading,
  error,
  assistantIntro,
  hasSearched,
});

const { runSearch } = useSearchRequest({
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
  assistantAdditional,
  showGuidanceDetails,
  availableSources,
  availableFormats,
  selectedSource,
  selectedFormats,
  preparedResults,
  resultsSection,
  getIntentGroupKey,
  normalizeWhitespace,
  lastSearchedQuery,
});

const safeAssistantAdditional = useSafeHtml(assistantAdditional);
const hasAssistantAdditional = computed(() => Boolean((safeAssistantAdditional.value || "").trim()));

const totalPages = computed(() => Math.ceil(totalCount.value / PAGE_SIZE));

const paginationPages = computed(() => {
  const total = totalPages.value;
  const current = currentPage.value;
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);

  const pages = new Set([1, total, current]);
  if (current > 1) pages.add(current - 1);
  if (current < total) pages.add(current + 1);

  const sorted = Array.from(pages).sort((a, b) => a - b);
  const withEllipsis = [];
  for (let i = 0; i < sorted.length; i++) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) withEllipsis.push("...");
    withEllipsis.push(sorted[i]);
  }
  return withEllipsis;
});

const activeFiltersCount = computed(() => {
  let count = 0;
  if (selectedSource.value !== "all") count += 1;
  count += selectedFormats.value.length;
  if (sortBy.value !== "relevance") count += 1;
  return count;
});

const clearFilters = () => {
  selectedSource.value = "all";
  selectedFormats.value = [];
  sortBy.value = "relevance";
};

const activeFilterChips = computed(() => {
  const sortLabelMap = {
    relevance: "Relevance",
    modified_desc: "Date (newest first)",
    modified_asc: "Date (oldest first)",
  };

  const chips = [];
  if (selectedSource.value !== "all") chips.push({ key: "source", label: `Source: ${selectedSource.value}` });
  selectedFormats.value.forEach((f) => chips.push({ key: `format-${f}`, label: `Format: ${f}` }));
  if (sortBy.value !== "relevance") {
    chips.push({ key: "sort", label: `Sort: ${sortLabelMap[sortBy.value] || sortBy.value}` });
  }
  return chips;
});

const isIntentGroupOpen = (groupKey) => expandedIntentGroup.value === groupKey;

const toggleIntentGroup = (groupKey) => {
  expandedIntentGroup.value = expandedIntentGroup.value === groupKey ? "" : groupKey;
};

watch(filteredIntentGroups, (groups) => {
  if (queryClassification.value !== "intent") return;
  const exists = groups.some((group) => group._groupKey === expandedIntentGroup.value);
  if (!exists) {
    expandedIntentGroup.value = groups.length > 0 ? groups[0]._groupKey : "";
  }
});

// Relanzar búsqueda al cambiar filtros que van al backend
watch([selectedSource, selectedFormats], () => {
  if (!query.value) return;
  currentPage.value = 1;
  runSearch(1);
});

const onSubmit = async () => {
  hasSearched.value = true;
  currentPage.value = 1;
  await runSearch(1);
};

const goToPage = async (page) => {
  if (page < 1 || page > totalPages.value || page === currentPage.value) return;
  currentPage.value = page;
  await runSearch(page);
};

const applyIntentSuggestion = async (suggestedQuery) => {
  const next = (suggestedQuery || "").trim();
  if (!next) return;
  query.value = next;
  await onSubmit();
};

const applyExampleQuery = async (value) => {
  query.value = value;
  await onSubmit();
};

watch([query, selectedSource, selectedFormats, sortBy], () => {
  const params = new URLSearchParams(window.location.search);
  if (query.value) params.set("q", query.value);
  else params.delete("q");
  if (selectedSource.value !== "all") params.set("source", selectedSource.value);
  else params.delete("source");
  if (selectedFormats.value.length > 0) params.set("formats", selectedFormats.value.join(","));
  else params.delete("formats");
  if (sortBy.value !== "relevance") params.set("sort", sortBy.value);
  else params.delete("sort");
  const next = `${window.location.pathname}${params.toString() ? `?${params.toString()}` : ""}`;
  window.history.replaceState({}, "", next);
});

onMounted(async () => {
  const params = new URLSearchParams(window.location.search);
  query.value = params.get("q") || "";
  selectedSource.value = params.get("source") || "all";
  selectedFormats.value = (params.get("formats") || "")
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
  sortBy.value = params.get("sort") || "relevance";
  if (query.value) await onSubmit();
});
</script>

<template>
  <SearchHero
    v-model="query"
    :loading="loading"
    @submit="onSubmit"
  />

  <section ref="resultsSection" class="max-w-7xl mx-auto px-4 py-8">
    <div v-if="hasSearched" class="mb-4 flex items-center justify-between gap-3 lg:hidden">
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

    <div v-if="hasSearched" class="flex gap-8">
      <div class="hidden lg:block w-72 shrink-0">
        <div class="sticky top-8">
          <SearchFiltersPanel
            :active-filters-count="activeFiltersCount"
            :sort-by="sortBy"
            :selected-source="selectedSource"
            :selected-formats="selectedFormats"
            :available-sources="availableSources"
            :available-formats="availableFormats"
            @update:sort-by="sortBy = $event"
            @update:selected-source="selectedSource = $event"
            @update:selected-formats="selectedFormats = $event"
            @clear="clearFilters"
          />
        </div>
      </div>

      <div class="flex-1 min-w-0 space-y-2">
        <!-- Assistant response -->
        <!--
        <div
          v-if="showAssistantResponse"
          class="mb-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm md:px-6"
        >
          <div class="flex items-center gap-3">
            <span class="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
              <Bot class="h-5 w-5" />
            </span>
            <h3 class="text-xl font-semibold text-slate-900">Assistant Response</h3>
          </div>
          <p class="mt-4 text-base leading-7 text-slate-700">
            {{ assistantResponseText }}
          </p>

          <button
            v-if="hasAssistantAdditional"
            type="button"
            class="mt-3 text-xs font-medium text-blue-700 hover:text-blue-800"
            @click="showGuidanceDetails = !showGuidanceDetails"
          >
            {{ showGuidanceDetails ? "Hide details" : "Show details" }}
          </button>
          <div
            v-if="hasAssistantAdditional && showGuidanceDetails"
            class="mt-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700"
            v-html="safeAssistantAdditional"
          ></div>
        </div>
        -->

        <!-- Result count bar -->
        <div
          v-if="hasSearched && !loading && !error && lastSearchedQuery"
          class="mb-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm"
        >
          <p class="text-sm text-slate-700">
            <span class="font-semibold text-slate-900">{{ totalCount }}</span> results for
            <span class="font-semibold text-blue-700">"{{ lastSearchedQuery }}"</span>
            <span v-if="responseTimeMs" class="text-slate-500"> in {{ responseTimeMs }} ms</span>
            <span v-if="totalPages > 1" class="text-slate-500"> · page {{ currentPage }} of {{ totalPages }}</span>
          </p>
          <div v-if="activeFilterChips.length > 0" class="mt-3 flex flex-wrap gap-2">
            <span
              v-for="chip in activeFilterChips"
              :key="chip.key"
              class="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700"
            >
              {{ chip.label }}
            </span>
          </div>
        </div>

        <!-- Intent groups -->
        <template v-if="!loading && queryClassification === 'intent'">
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
                <ChevronDown v-if="isIntentGroupOpen(group._groupKey)" class="w-4 h-4 text-slate-500" />
                <ChevronRight v-else class="w-4 h-4 text-slate-500" />
              </div>
            </button>
            <div v-if="isIntentGroupOpen(group._groupKey)" class="space-y-2 px-4 pb-4">
              <ResultCard
                v-for="value in group.resultados.hits"
                :key="value.id"
                :result="value"
              />
            </div>
          </div>
        </template>

        <!-- Keyword results -->
        <template v-else-if="!loading">
          <ResultCard
            v-for="value in filteredResults"
            :key="value.id"
            :result="value"
          />
        </template>

        <!-- Pagination -->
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

        <!-- Loading skeletons -->
        <div v-if="loading" class="space-y-3 py-4">
          <div
            v-for="n in 4"
            :key="`skeleton-${n}`"
            class="animate-pulse rounded-2xl border border-slate-200 bg-white p-5"
          >
            <div class="mb-3 h-4 w-24 rounded bg-slate-200"></div>
            <div class="mb-2 h-5 w-3/4 rounded bg-slate-200"></div>
            <div class="mb-2 h-4 w-full rounded bg-slate-100"></div>
            <div class="h-4 w-2/3 rounded bg-slate-100"></div>
          </div>
        </div>

        <div v-if="error && !loading" class="text-center text-red-500 py-6">
          {{ error }}
        </div>

        <div v-if="hasSearched && !loading && query && !hasAnyResults" class="rounded-2xl border border-slate-200 bg-white px-6 py-8 text-center">
          <p class="text-lg font-semibold text-slate-900">No matching datasets found</p>
          <p class="mt-2 text-sm text-slate-600">
            Try broader terms, fewer filters, or one of these example queries.
          </p>
          <div class="mt-4 flex flex-wrap justify-center gap-2">
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              @click="applyExampleQuery('soil quality by region')"
            >
              soil quality by region
            </button>
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              @click="applyExampleQuery('crop production trends')"
            >
              crop production trends
            </button>
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              @click="applyExampleQuery('water consumption datasets')"
            >
              water consumption datasets
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>

  <MobileFiltersDrawer
    v-model:show="showMobileFilters"
    :sort-by="sortBy"
    :selected-source="selectedSource"
    :selected-formats="selectedFormats"
    :available-sources="availableSources"
    :available-formats="availableFormats"
    @update:sort-by="sortBy = $event"
    @update:selected-source="selectedSource = $event"
    @update:selected-formats="selectedFormats = $event"
    @clear="clearFilters"
  />
</template>