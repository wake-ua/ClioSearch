import { computed } from "vue";

export function useSearchResults({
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
}) {
  const stripHtml = (value) => (value || "").replace(/<[^>]*>/g, " ");

  const normalizeWhitespace = (value) => stripHtml(value).replace(/\s+/g, " ").trim();

  const dedupeSentences = (value) => {
    const pieces = value
      .split(/(?<=[.!?])\s+/)
      .map((p) => p.trim())
      .filter(Boolean);
    const seen = new Set();
    const out = [];
    for (const piece of pieces) {
      const key = piece.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(piece);
    }
    return out.join(" ");
  };

  const normalizeDescription = (description, title) => {
    const desc = dedupeSentences(normalizeWhitespace(description));
    const titleText = normalizeWhitespace(title);
    if (!desc) return "";
    if (!titleText) return desc;
    const lowerDesc = desc.toLowerCase();
    const lowerTitle = titleText.toLowerCase();
    if (lowerDesc.startsWith(lowerTitle)) {
      return desc.slice(titleText.length).replace(/^[\s\-:,.]+/, "").trim();
    }
    return desc;
  };

  // El backend debería devolver siempre un array, pero algunos datasets
  // llegan con `keywords` como string suelto (u otros formatos). Esto
  // normaliza cualquier valor a un array para que no rompa .join()/iteración.
  const toKeywordsArray = (value) => {
    if (Array.isArray(value)) return value;
    if (typeof value === "string") return value.trim() ? [value] : [];
    return [];
  };

  const uniqueKeywords = (keywords) => {
    const out = [];
    const seen = new Set();
    for (const keyword of toKeywordsArray(keywords)) {
      const cleaned = normalizeWhitespace(keyword);
      if (!cleaned) continue;
      const key = cleaned.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(cleaned);
      if (out.length >= 6) break;
    }
    return out;
  };

  const resultDedupKey = (item) =>
    item?.identifier ||
    item?.asset_id ||
    item?.id ||
    (item?.resource_paths && item.resource_paths[0]) ||
    `${item?.title || ""}|${item?.participant || ""}|${item?.data_space || ""}`;

  const prepareResult = (item, idx) => {
    const title = normalizeWhitespace(item?.title);
    const qTokens = normalizeWhitespace(query.value).toLowerCase().split(/\s+/).filter(Boolean);
    const titleText = (title || "").toLowerCase();
    const descText = normalizeDescription(item?.description, title).toLowerCase();
    const kwText = toKeywordsArray(item?.keywords).join(" ").toLowerCase();
    const matchedOn = [];
    if (qTokens.some((t) => titleText.includes(t))) matchedOn.push("title");
    if (qTokens.some((t) => descText.includes(t))) matchedOn.push("description");
    if (qTokens.some((t) => kwText.includes(t))) matchedOn.push("keywords");
    return {
      ...item,
      id: item?.id || `${resultDedupKey(item)}::${idx}`,
      title,
      description: normalizeDescription(item?.description, title),
      keywords: uniqueKeywords(item?.keywords),
      matched_on: matchedOn,
    };
  };

  const dedupeResults = (items) => {
    const bestByKey = new Map();
    items.forEach((item, idx) => {
      const prepared = prepareResult(item, idx);
      const key = resultDedupKey(prepared);
      const current = bestByKey.get(key);
      if (!current) {
        bestByKey.set(key, prepared);
        return;
      }
      const currentScore = Number(current?.score || 0);
      const nextScore = Number(prepared?.score || 0);
      if (nextScore > currentScore) {
        bestByKey.set(key, prepared);
      }
    });
    return Array.from(bestByKey.values());
  };

  const applyFiltersAndSort = (items) => {
    // source y format ya los filtra el backend; aquí solo aplicamos sort local
    const filtered = [...items];

    if (sortBy.value === "modified_desc") {
      filtered.sort((a, b) => new Date(b.modified) - new Date(a.modified));
    } else if (sortBy.value === "modified_asc") {
      filtered.sort((a, b) => new Date(a.modified) - new Date(b.modified));
    }

    return filtered;
  };

  const getIntentGroupKey = (group, index) => `${group.query || "query"}::${group.title || "title"}::${index}`;

  const preparedResults = computed(() => dedupeResults(results.value));
  const filteredResults = computed(() => applyFiltersAndSort(preparedResults.value));

  const filteredIntentGroups = computed(() =>
    intentGroups.value
      .map((group, index) => ({
        ...group,
        _groupKey: getIntentGroupKey(group, index),
        description: normalizeDescription(group.description, group.title || group.query),
        resultados: {
          hits: applyFiltersAndSort(dedupeResults((group.resultados || {}).hits || [])),
        },
      }))
      .filter((group) => group.resultados.hits.length > 0)
  );

  // resultCount: count of results on current page (after local filters)
  const resultCount = computed(() => {
    if (queryClassification.value === "intent") {
      return filteredIntentGroups.value.reduce((acc, group) => acc + group.resultados.hits.length, 0);
    }
    return filteredResults.value.length;
  });

  const hasAnyResults = computed(() => {
    if (queryClassification.value === "intent") {
      return filteredIntentGroups.value.length > 0;
    }
    return filteredResults.value.length > 0;
  });

  const topAssistantResults = computed(() => {
    const baseHits =
      queryClassification.value === "intent"
        ? filteredIntentGroups.value.flatMap((group) => (group.resultados || {}).hits || [])
        : filteredResults.value;

    return baseHits
      .map((hit) => normalizeWhitespace(hit?.title))
      .filter(Boolean)
      .slice(0, 3);
  });

  const assistantResponseText = computed(() => {
    const currentQuery = normalizeWhitespace(query.value);
    if (!currentQuery) return "Type what data you need and I will show the most relevant datasets.";

    if (loading.value) {
      return `Searching datasets for "${currentQuery}"...`;
    }

    if (error.value) {
      return "I could not retrieve results right now. Please try again in a few seconds.";
    }

    const introMessage = normalizeWhitespace(assistantIntro.value);
    if (introMessage) return introMessage;

    if (!hasAnyResults.value) {
      return `I could not find datasets for "${currentQuery}". Try broader terms or fewer filters.`;
    }

    const total = totalCount.value || resultCount.value;
    const sampleText = topAssistantResults.value.length
      ? ` Some highlights: ${topAssistantResults.value.join(" · ")}.`
      : "";
    return `I found ${total} datasets related to "${currentQuery}".${sampleText} You can narrow them down with source, format, and date filters.`;
  });

  const showAssistantResponse = computed(
    () => hasSearched.value && (Boolean(query.value.trim()) || loading.value || Boolean(error.value))
  );

  return {
    normalizeWhitespace,
    preparedResults,
    filteredResults,
    filteredIntentGroups,
    resultCount,
    hasAnyResults,
    assistantResponseText,
    showAssistantResponse,
    getIntentGroupKey,
  };
}