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
  preparedResults,
  resultsSection,
  getIntentGroupKey,
  normalizeWhitespace,
}) {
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
      const response = await fetch(
        `/api/search?q=${encodeURIComponent(query.value)}&page=${page}`
      );
      const data = await response.json();

      results.value = data?.response?.docs || [];
      totalCount.value = data?.response?.numFound ?? 0;
      intentGroups.value = Array.isArray(data?.intent_groups) ? data.intent_groups : [];
      queryClassification.value = data?.responseHeader?.params?.query_classification || "keywords";
      assistantIntro.value = data?.responseHeader?.params?.intro || "";
      assistantAdditional.value = data?.responseHeader?.params?.additional || "";
      expandedIntentGroup.value =
        intentGroups.value.length > 0 ? getIntentGroupKey(intentGroups.value[0], 0) : "";

      availableSources.value = Array.from(
        new Set(preparedResults.value.map((r) => r.data_space).filter(Boolean))
      );
      availableFormats.value = Array.from(
        new Set(preparedResults.value.map((r) => r.content_type).filter(Boolean))
      );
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