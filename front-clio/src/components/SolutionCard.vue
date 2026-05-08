<template>
  <article class="group rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-slate-300 hover:shadow-md">

    <div class="mb-2 flex flex-wrap items-center gap-2">
      <span
        v-if="solucion.categoria"
        class="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600"
      >
        <Layers class="h-3 w-3" />
        {{ solucion.categoria }}
      </span>
      <span
        v-if="solucion.sector"
        class="inline-flex items-center rounded-full bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 border border-blue-200"
      >
        {{ solucion.sector }}
      </span>
    </div>

    <h3 class="text-lg font-semibold text-slate-900 transition-colors group-hover:text-blue-700">
      {{ solucion.nombre }}
    </h3>

    <div v-if="solucion.entidad" class="mt-1 inline-flex items-center gap-1.5 text-sm text-slate-500">
      <Building2 class="h-4 w-4 shrink-0" />
      <span>{{ solucion.entidad }}</span>
    </div>

    <p class="mt-2 line-clamp-3 text-sm leading-relaxed text-slate-600">
      {{ solucion.descripcion || 'Sin descripción disponible.' }}
    </p>

    <div v-if="solucion.propuesta_de_valor" class="mt-3">
      <p class="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Value proposition</p>
      <ul class="space-y-0.5">
        <li
          v-for="(item, i) in propuestaItems"
          :key="i"
          class="flex items-start gap-1.5 text-xs text-slate-600"
        >
          <span class="mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full bg-blue-400"></span>
          {{ item }}
        </li>
      </ul>
    </div>

    <div class="mt-4 flex items-center gap-2 border-t border-slate-100 pt-4">
      <button
        v-if="solucion.url_herramienta"
        type="button"
        class="inline-flex h-8 flex-1 items-center justify-center gap-2 rounded-md border border-slate-300 bg-white px-3 text-xs font-medium text-slate-700 transition hover:border-blue-300 hover:text-blue-700"
        @click="openUrl(solucion.url_herramienta)"
      >
        Visit tool
        <SquareArrowOutUpRight class="h-4 w-4" />
      </button>
      <button
        type="button"
        class="inline-flex h-8 items-center justify-center rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
        @click="openUrl(solucion.url_detalle)"
      >
        View on CRED
      </button>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { Building2, Layers, SquareArrowOutUpRight } from 'lucide-vue-next'

const props = defineProps({
  solucion: {
    type: Object,
    required: true,
  },
})

const propuestaItems = computed(() =>
  (props.solucion.propuesta_de_valor || '')
    .split('|')
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 4)
)

const openUrl = (url) => {
  if (!url) return
  window.open(url, '_blank')
}
</script>
