<template>
  <div class="about">
    <main class="min-h-screen bg-slate-50">
      <section class="">
        <div class="bg-white border-b border-slate-200">
          <div class="max-w-7xl mx-auto px-4 py-16">
            <div class="text-center">
              <div class="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-slate-100 mb-6"><svg
                  xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none"
                  stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
                  class="lucide lucide-globe w-4 h-4 text-slate-600">
                  <circle cx="12" cy="12" r="10"></circle>
                  <path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"></path>
                  <path d="M2 12h20"></path>
                </svg><span class="text-sm text-slate-600">Federated Data Network</span></div>
              <h1 class="text-4xl md:text-5xl font-bold text-slate-900 mb-4">Data space directory</h1>
              <p class="text-lg text-slate-600 max-w-2xl mx-auto">Explore our federation of data space catalogues and access thounsands of datasets across various domains.</p>
            </div>
          </div>
        </div>
      </section>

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