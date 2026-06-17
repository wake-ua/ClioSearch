<template>
  <div class="about">
    <main class="min-h-screen bg-slate-50">
      <!-- HERO -->
      <div class="relative overflow-hidden bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 px-4 py-16">
        <div class="absolute inset-0 pointer-events-none opacity-30">
          <div class="absolute top-1/4 left-1/4 h-96 w-96 rounded-full bg-blue-500 blur-[128px] animate-pulse"></div>
          <div class="absolute right-1/4 bottom-1/4 h-96 w-96 rounded-full bg-indigo-500 blur-[128px] animate-pulse delay-1000"></div>
        </div>
        <div class="relative z-10 mx-auto max-w-4xl text-center">
          <h1 class="text-3xl font-bold tracking-tight text-white md:text-5xl">
            Data Space Directory
          </h1>
          <p class="mt-4 text-lg text-slate-400 max-w-2xl mx-auto">
            Explore our federation of data space catalogues and access thousands of datasets across various domains.
          </p>
          <p class="mt-4 inline-flex items-center gap-2 rounded-full border border-green-500/30 bg-green-500/10 px-4 py-1.5 text-sm text-green-300">
            <Globe class="h-4 w-4 shrink-0" />
            Federated Data Network
          </p>
        </div>
      </div>

      <section class="max-w-7xl mx-auto px-4 py-8">
        <div class="flex items-center justify-between mb-6"><p class="text-slate-600">Showing <span class="font-semibold text-slate-900">3</span> data spaces</p>
        </div>

        <div class="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          <DSCard :result="ds" v-for="ds in DSList" :key="ds.name" />
        </div>
      </section>
    </main>
  </div>
</template>


<script setup>
import { Globe } from 'lucide-vue-next'
import DSCard from '@/components/DSCard.vue'

const DSList = [
  {
    name: 'Heleade',
    founder: 'University of Alicante',
    description: 'Heleade Data Space for protected natural areas (with emphasis on the wetlands of southern Alicante), including intelligent data analysis services that promote sustainability and socioeconomic innovation.',
    url: 'https://dataspace.heleade.iuii.ua.es/',
    tech: 'Eclipse',
    n_datasets: '150+',
    img_path: 'https://heleade.iuii.ua.es/wp-content/uploads/2025/09/HELEADE-Logo-sin-letras-1024x749.png',
    categories: ['Environment', 'Research']
  },
  {
    name: 'VegDS',
    founder: 'CELTIBERIAN SOLUTIONS, S.L.',
    description: 'VegDS is a data-sharing ecosystem geared towards the agricultural sector. It allows farmers, cooperatives, agritech companies, and research centers to share and utilize agricultural data in a sovereign and secure manner.',
    url: 'https://vegds.celtiberian.es/',
    tech: 'Pontus-X',
    n_datasets: '200+',
    img_path: 'https://vegds.celtiberian.es/vegDsLogo.png',
    categories: ['Agriculture', 'Research']
  },
  {
    name: 'AgrospAI',
    founder: 'University of Lleida',
    description: 'Agrifood Data Space Demonstrator for Sovereign Data-Sharing and Artificial Intelligence Services.',
    url: 'https://portal.agrospai.udl.cat/',
    tech: 'Pontus-X',
    n_datasets: '50+',
    img_path: 'https://agrospai.udl.cat/en/img/logo.svg',
    categories: ['Agriculture', 'AI', 'Research', 'Open Data']
  },
  {
  name: 'ForestDS',
  founder: 'Forest Science and Technology Centre of Catalonia (CTFC)',
  description: 'An ecosystem that promotes interoperability and data accessibility, facilitating the exchange of information for strategic sectors such as forestry, bioeconomy, water management, energy, environment, and fire prevention.',
  url: 'https://forestds.ctfc.cat/landing',
  tech: 'Gaia-X',
  n_datasets: '30+',
  img_path: 'https://ctfc-imagenes.s3.eu-west-1.amazonaws.com/logos/logoForestDS.png',
  categories: ['Environment', 'Biodiversity']
}
]
</script>