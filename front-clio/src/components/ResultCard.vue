<template>
    <div
        class="group bg-white rounded-2xl border border-slate-200 p-6 hover:border-slate-300 hover:shadow-lg transition-all duration-300">
        <div class="flex flex-col h-full">
            <div class="flex items-start justify-between gap-4 mb-4">
                <div class="flex-1 min-w-0">
                    <div v-if="result.data_space" class="flex items-center gap-2 mb-2 " @click="openUrl(catalogs_urls[result.data_space])">
                        <span
                            class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 text-xs font-medium text-slate-600 hover:bg-blue-600 hover:text-white hover:cursor-pointer">
                            <Database class="w-3 h-3" />
                            {{ result.data_space }}
                        </span>
                    </div>
                    <h3 v-if="result.title"
                        @click="openUrl(result.resource_paths[0])"
                        class="text-lg font-semibold text-slate-900 group-hover:text-blue-600 transition-colors line-clamp-2 hover:underline hover:cursor-pointer">
                        {{ result.title }}
                    </h3>
                </div>
            </div>
            <p class="text-slate-600 text-sm leading-relaxed mb-4 line-clamp-3 grow"> {{ result.description }}</p>
            <div class="flex flex-wrap gap-x-4 gap-y-2 text-sm text-slate-500 mb-4">
                <div class="flex items-center gap-1.5">
                    <Building2 class="w-4 h-4" />
                    <span class="truncate max-w-37.5"> {{ result.participant }}</span>
                </div>
                <div class="flex items-center gap-1.5">
                    <Calendar class="w-4 h-4" />
                    <span>{{ formatDate(result.modified) }}</span>
                </div>
            </div>
            <div v-if="result.content_type" class="flex flex-wrap gap-2 mb-4">
                <div
                    class="inline-flex items-center rounded-md border px-2.5 py-0.5 transition-colors focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 text-xs font-medium bg-emerald-50 text-emerald-700 border-emerald-200">
                    <FileSpreadsheet class="w-3 h-3 mr-1.5" />
                    {{ result.content_type }}
                </div>


            </div>
            <div class="flex flex-wrap gap-1.5 mb-4">
                <span v-for="tag in result.keywords" :key="tag"
                    class="text-xs text-slate-500 bg-slate-50 px-2 py-0.5 rounded">{{ tag }}</span>
            </div>
            <div class="flex items-center gap-3 pt-4 border-t border-slate-100 mt-auto"><button
                    v-on:click="openUrl(result.resource_paths[0])"
                    class="inline-flex items-center justify-center gap-2 whitespace-nowrap font-medium transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 [&amp;_svg]:pointer-events-none [&amp;_svg]:size-4 [&amp;_svg]:shrink-0 border border-input bg-background shadow-sm hover:bg-accent hover:text-accent-foreground h-8 rounded-md px-3 text-xs flex-1 group-hover:border-blue-300 group-hover:text-blue-600 hover:cursor-pointer">View
                    Dataset
                    <SquareArrowOutUpRight class="w-4 h-4 ml-2" />
                </button>
            </div>
        </div>
    </div>
</template>

<script setup>

const catalogs_urls = {
  "Heleade": "https://dataspace.heleade.iuii.ua.es/",
  "VegDS": "https://vegds.celtiberian.es/",
  "AgrospAI": "https://portal.agrospai.udl.cat/"
};


import { defineProps } from 'vue';
import { Database, Building2, Calendar, FileSpreadsheet, SquareArrowOutUpRight } from 'lucide-vue-next';
defineProps({
    result: {
        type: Object,
        required: true
    }
})

// format date function (if needed) 2025-05-21T07:40:07.000Z -> 21 May 2025
const formatDate = (dateString) => {
    const options = { year: 'numeric', month: 'short', day: 'numeric' };
    return new Date(dateString).toLocaleDateString(undefined, options);
};

const openUrl = (url) => {
    window.open(url, '_blank');
};
</script>