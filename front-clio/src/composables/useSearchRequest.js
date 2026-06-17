export function useSearchRequest({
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
}) {
  // Parsea el formato plano de facetas Solr [k, v, k, v, ...] → array de strings
  const parseFacetKeys = (flat) => {
    const keys = [];
    for (let i = 0; i < (flat || []).length; i += 2) {
      if (flat[i] != null) keys.push(String(flat[i]));
    }
    return keys;
  };

  const runSearch = async (page = 1) => {
    const normalizedQuery = normalizeWhitespace(query.value);
    if (!normalizedQuery) return;
    query.value = normalizedQuery;

    const t0 = performance.now();
    loading.value = true;
    error.value = null;
    results.value = [];
    intentGroups.value = [];
    queryClassification.value = "keywords";
    expandedIntentGroup.value = "";
    responseTimeMs.value = null;
    assistantIntro.value = "";
    assistantAdditional.value = "";
    showGuidanceDetails.value = false;

    resultsSection.value?.scrollIntoView({ behavior: "smooth", block: "start" });

    try {
      const params = new URLSearchParams();
      params.set("q", query.value);
      params.set("page", page);

      if (selectedSource.value && selectedSource.value !== "all") {
        params.set("data_space", selectedSource.value);
      }
      if (selectedFormats.value && selectedFormats.value.length > 0) {
        selectedFormats.value.forEach((f) => params.append("content_type", f));
      }

      const response = await fetch(`/api/search?${params.toString()}`);
      const data = await response.json();

      results.value = data?.response?.docs || [];
      totalCount.value = data?.response?.numFound ?? 0;
      intentGroups.value = Array.isArray(data?.intent_groups) ? data.intent_groups : [];
      queryClassification.value = data?.responseHeader?.params?.query_classification || "keywords";
      assistantIntro.value = data?.responseHeader?.params?.intro || "";
      assistantAdditional.value = data?.responseHeader?.params?.additional || "";
      expandedIntentGroup.value =
        intentGroups.value.length > 0 ? getIntentGroupKey(intentGroups.value[0], 0) : "";

      // Actualizar opciones de filtro desde las facetas del backend.
      // Solo cuando no hay filtros activos, para que los dropdowns no
      // se reduzcan a la selección actual al filtrar.
      const hasActiveFilters =
        (selectedSource.value && selectedSource.value !== "all") ||
        (selectedFormats.value && selectedFormats.value.length > 0);

      if (!hasActiveFilters) {
        const facetFields = data?.facet_counts?.facet_fields || {};
        const sourcesFromFacets = parseFacetKeys(facetFields.data_space);
        const formatsFromFacets = parseFacetKeys(facetFields.content_type);
        if (sourcesFromFacets.length > 0) availableSources.value = sourcesFromFacets;
        if (formatsFromFacets.length > 0) availableFormats.value = formatsFromFacets;
      }

      responseTimeMs.value = Math.round(performance.now() - t0);
    } catch (e) {
      error.value = "Could not retrieve search results.";
      results.value = [];
      totalCount.value = 0;
      intentGroups.value = [];
    } finally {
      loading.value = false;
    }
  };

  return { runSearch };
}

// ─────────────────────────────────────────────────────────────────────────────
// Composable independiente para la búsqueda de soluciones CRED (/api/soluciones)
// No comparte estado con useSearchRequest para no interferir con /search.
// ─────────────────────────────────────────────────────────────────────────────
export function useSolucionesSearchRequest({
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
}) {
  // Parsea el formato plano de facetas Solr [k, v, k, v, ...] → array de strings
  const parseFacetKeys = (flat) => {
    const keys = [];
    for (let i = 0; i < (flat || []).length; i += 2) {
      if (flat[i] != null) keys.push(String(flat[i]));
    }
    return keys;
  };

  const runSolucionesSearch = async (page = 1) => {
    const t0 = performance.now();
    loading.value = true;
    error.value = null;
    results.value = [];
    intentGroups.value = [];
    queryClassification.value = "keywords";
    expandedIntentGroup.value = "";
    responseTimeMs.value = null;
    assistantIntro.value = "";

    resultsSection.value?.scrollIntoView({ behavior: "smooth", block: "start" });

    try {
      const params = new URLSearchParams();

      const normalizedQuery = normalizeWhitespace(query.value);
      if (normalizedQuery) params.set("q", normalizedQuery);
      params.set("page", page);
      params.set("rows", 20);

      if (selectedCategoria.value && selectedCategoria.value !== "all") {
        params.set("categoria", selectedCategoria.value);
      }
      if (selectedSector.value && selectedSector.value !== "all") {
        params.set("sector", selectedSector.value);
      }

      const response = await fetch(`/api/soluciones?${params.toString()}`);
      const data = await response.json();

      results.value = data?.response?.docs || [];
      totalCount.value = data?.response?.numFound ?? 0;
      intentGroups.value = Array.isArray(data?.intent_groups) ? data.intent_groups : [];
      queryClassification.value = data?.responseHeader?.params?.query_classification || "keywords";
      assistantIntro.value = data?.responseHeader?.params?.intro || "";
      expandedIntentGroup.value =
        intentGroups.value.length > 0 ? getIntentGroupKey(intentGroups.value[0], 0) : "";

      // Actualizar opciones de filtro desde facetas solo si no hay filtros activos
      const hasActiveFilters =
        (selectedCategoria.value && selectedCategoria.value !== "all") ||
        (selectedSector.value && selectedSector.value !== "all");

      if (!hasActiveFilters) {
        const facetFields = data?.facet_counts?.facet_fields || {};
        const categoriasFromFacets = parseFacetKeys(facetFields.categoria);
        const sectoresFromFacets = parseFacetKeys(facetFields.sector);
        if (categoriasFromFacets.length > 0) availableCategorias.value = categoriasFromFacets;
        if (sectoresFromFacets.length > 0) availableSectores.value = sectoresFromFacets;
      }

      responseTimeMs.value = Math.round(performance.now() - t0);
    } catch (e) {
      error.value = "Could not retrieve solutions.";
      results.value = [];
      totalCount.value = 0;
      intentGroups.value = [];
    } finally {
      loading.value = false;
    }
  };

  // Búsqueda solo con filtros (sin query), para cuando el usuario
  // cambia categoria/sector sin haber escrito nada en el buscador.
  const runSolucionesFilter = async (page = 1) => {
    loading.value = true;
    error.value = null;
    results.value = [];
    intentGroups.value = [];
    queryClassification.value = "keywords";
    expandedIntentGroup.value = "";

    try {
      const params = new URLSearchParams();
      params.set("page", page);
      params.set("rows", 20);

      if (selectedCategoria.value && selectedCategoria.value !== "all") {
        params.set("categoria", selectedCategoria.value);
      }
      if (selectedSector.value && selectedSector.value !== "all") {
        params.set("sector", selectedSector.value);
      }

      const response = await fetch(`/api/soluciones?${params.toString()}`);
      const data = await response.json();

      results.value = data?.response?.docs || [];
      totalCount.value = data?.response?.numFound ?? 0;
      intentGroups.value = [];
      queryClassification.value = "keywords";

      // Actualizar facetas solo si no hay filtros activos
      const hasActiveFilters =
        (selectedCategoria.value && selectedCategoria.value !== "all") ||
        (selectedSector.value && selectedSector.value !== "all");

      if (!hasActiveFilters) {
        const facetFields = data?.facet_counts?.facet_fields || {};
        const categoriasFromFacets = parseFacetKeys(facetFields.categoria);
        const sectoresFromFacets = parseFacetKeys(facetFields.sector);
        if (categoriasFromFacets.length > 0) availableCategorias.value = categoriasFromFacets;
        if (sectoresFromFacets.length > 0) availableSectores.value = sectoresFromFacets;
      }
    } catch (e) {
      error.value = "Could not retrieve solutions.";
      results.value = [];
      totalCount.value = 0;
    } finally {
      loading.value = false;
    }
  };

  return { runSolucionesSearch, runSolucionesFilter };
}