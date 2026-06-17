import { computed } from "vue";

export function useSolutionsResults({
  results,
  totalCount,
  intentGroups,
  query,
  selectedCategoria,
  selectedSector,
  queryClassification,
  loading,
  error,
  assistantIntro,
  hasSearched,
}) {
  // ── Helpers ────────────────────────────────────────────────────────────────
  const stripHtml = (value) => (value || "").replace(/<[^>]*>/g, " ");
  const normalizeWhitespace = (value) =>
    stripHtml(value).replace(/\s+/g, " ").trim();

  // Clave única estable para deduplicar soluciones
  const solucionDedupKey = (item) =>
    item?.url_detalle || item?.solucion_uid || item?.id || item?.nombre || "";

  // Deduplicar por url_detalle, quedándonos con el de mayor score
  const dedupeResults = (items) => {
    const bestByKey = new Map();
    items.forEach((item) => {
      const key = solucionDedupKey(item);
      const current = bestByKey.get(key);
      if (!current) {
        bestByKey.set(key, item);
        return;
      }
      if (Number(item?.score || 0) > Number(current?.score || 0)) {
        bestByKey.set(key, item);
      }
    });
    return Array.from(bestByKey.values());
  };

  const getIntentGroupKey = (group, index) =>
    `${group.query || "query"}::${group.title || "title"}::${index}`;

  // ── Resultados procesados ──────────────────────────────────────────────────
  // No transformamos los campos — SolutionCard los consume directamente.
  // Solo deduplicamos.
  const preparedResults = computed(() => dedupeResults(results.value));

  const filteredIntentGroups = computed(() =>
    intentGroups.value
      .map((group, index) => ({
        ...group,
        _groupKey: getIntentGroupKey(group, index),
        resultados: {
          hits: dedupeResults((group.resultados || {}).hits || []),
        },
      }))
      .filter((group) => group.resultados.hits.length > 0)
  );

  const resultCount = computed(() => {
    if (queryClassification.value === "intent") {
      return filteredIntentGroups.value.reduce(
        (acc, group) => acc + group.resultados.hits.length,
        0
      );
    }
    return preparedResults.value.length;
  });

  const hasAnyResults = computed(() => {
    if (queryClassification.value === "intent") {
      return filteredIntentGroups.value.length > 0;
    }
    return preparedResults.value.length > 0;
  });

  // ── Texto del asistente ───────────────────────────────────────────────────
  const assistantResponseText = computed(() => {
    const currentQuery = normalizeWhitespace(query.value);

    if (loading.value) {
      return currentQuery
        ? `Searching solutions for "${currentQuery}"...`
        : "Loading solutions...";
    }

    if (error.value) {
      return "Could not retrieve results right now. Please try again.";
    }

    const introMessage = normalizeWhitespace(assistantIntro.value);
    if (introMessage) return introMessage;

    if (!hasSearched.value) return "";

    if (!hasAnyResults.value) {
      return currentQuery
        ? `No solutions found for "${currentQuery}". Try different terms or clear the filters.`
        : "No solutions found for the selected filters.";
    }

    const total = totalCount.value || resultCount.value;
    return currentQuery
      ? `Found ${total} solution${total === 1 ? "" : "s"} for "${currentQuery}".`
      : `Showing ${total} solution${total === 1 ? "" : "s"}.`;
  });

  const showAssistantResponse = computed(
    () =>
      hasSearched.value &&
      (Boolean(query.value.trim()) || loading.value || Boolean(error.value))
  );

  return {
    normalizeWhitespace,
    preparedResults,
    filteredIntentGroups,
    resultCount,
    hasAnyResults,
    assistantResponseText,
    showAssistantResponse,
    getIntentGroupKey,
  };
}
