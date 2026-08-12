<template>
    <div
        class="group bg-white rounded-2xl border border-slate-200 p-6 hover:border-slate-300 hover:shadow-xl transition-all duration-300">
        <div class="flex items-start gap-4 mb-4">
            <div
                class="w-14 h-14 rounded-xl bg-linear-to-br from-slate-100 to-slate-50 flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                <img :src="result.img_path" alt="" class="w-10 h-10 object-contain" />
            </div>
            <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2 mb-1">
                    <h3 class="text-lg font-semibold text-slate-900 truncate">{{ result.name }}</h3>
                </div>
                <p class="text-sm text-slate-500">{{ result.founder }}</p>
            </div>
        </div>
        <p class="text-slate-600 text-sm leading-relaxed mb-4 line-clamp-2">{{ result.description }}</p>
        <div class="flex flex-wrap gap-3 mb-4">
            <div class="flex items-center gap-1.5 text-sm text-slate-500">
                <Database class="w-4 h-4" />
                <span class="font-medium text-slate-700">{{ result.n_datasets }}</span><span>datasets</span>
            </div>
            <div class="flex items-center gap-1.5 text-sm text-slate-500">
                <Code class="w-4 h-4" />
                <span class="capitalize">{{ result.tech }}</span>
            </div>
        </div>
        <div class="flex flex-wrap gap-1.5 mb-4">
            <span v-for="c in result.categories" :key="c"
                class="text-xs text-slate-500 bg-slate-50 px-2 py-1 rounded-md">{{ c }}</span>
        </div>
        <div class="pt-4 border-t border-slate-100">
            <button
                class="inline-flex items-center justify-center gap-2 whitespace-nowrap font-medium transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 [&amp;_svg]:pointer-events-none [&amp;_svg]:size-4 [&amp;_svg]:shrink-0 border border-input bg-background shadow-sm hover:bg-accent hover:text-accent-foreground h-8 rounded-md px-3 text-xs w-full group-hover:border-blue-300 group-hover:text-blue-600 hover:cursor-pointer"
                @click="openUrl(result.url)">Visit
                data space
                <SquareArrowOutUpRight class="w-4 h-4" />
            </button>
        </div>
    </div>
</template>

<script setup>

import { SquareArrowOutUpRight, Code, Database } from 'lucide-vue-next'

defineProps({
    result: {
        type: Object,
        required: true
    }
})

const openUrl = (url) => {
    window.open(url, '_blank');
}
</script>