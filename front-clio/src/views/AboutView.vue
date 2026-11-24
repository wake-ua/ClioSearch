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
            The data spaces indexed by Clio, with thousands of datasets to explore.
          </p>
        </div>
      </div>

      <section class="max-w-7xl mx-auto px-4 py-8">
        <div class="flex items-center justify-between mb-6"><p class="text-slate-600">Showing <span class="font-semibold text-slate-900">{{ DSList.length }}</span> data spaces</p>
        </div>

        <div class="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          <DSCard :result="ds" v-for="ds in DSList" :key="ds.name" />
        </div>
      </section>
    </main>
  </div>
</template>


<script setup>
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
  img_path: 'https://forestds.ctfc.cat/landing/assets/0734bc572bee9c74ce5d0f27d76618ebece4d9ed-CDkJ7zvA.png',
  categories: ['Environment', 'Biodiversity']
},
  {
    name: 'bitDS',
    founder: 'Balearic Islands Tourism Data Space',
    description: 'Tourism data space for the Balearic Islands, bringing together open and shared data on tourism, mobility, airports, ports, weather and the economy from public and private providers.',
    url: 'https://www.bitds.eu/',
    tech: 'Eclipse EDC',
    n_datasets: '750+',
    img_path: 'https://www.bitds.eu/LOGO-BITDS-BAL_COLOR.png',
    categories: ['Tourism', 'Mobility', 'Open Data']
  },
  {
    name: 'NEREIDAS',
    founder: 'University of Murcia',
    description: 'NEREIDAS shows how data spaces drive marine research and innovation in real-world scenarios, fostering public-private collaboration. It tests, validates and demonstrates how data ecosystems work in real conditions, using the infrastructures, standards and technologies shared by European data spaces.',
    url: 'https://nereidas.um.es/',
    tech: 'Eclipse EDC',
    n_datasets: '90+',
    img_path: 'https://nereidas.um.es/assets/apple-touch-icon-Cjf4EtKq.png',
    categories: ['Marine', 'Environment', 'Research']
  }
]
</script>