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
    n_datasets: '250+',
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
  },
  {
    name: 'RAISE',
    founder: 'RAISE project (EU Horizon Europe)',
    description: 'Research and Innovation Data Space with a public dataset marketplace where researchers share datasets, mainly in health, physical, social and life sciences. Browsing is open; downloading requires a free account, and some datasets also need the owner\'s approval.',
    url: 'https://portal.raise-science.eu/dataset-marketplace',
    tech: 'RAISE Portal',
    n_datasets: '150+',
    img_path: 'https://portal.raise-science.eu/favicon-32x32.png',
    categories: ['Research', 'Health', 'Open Science']
  },
  {
    name: 'EOSC4Cancer',
    founder: 'EOSC4Cancer project (EU Horizon Europe)',
    description: 'European Open Science Cloud for Cancer. Its MOLGENIS catalogue describes cancer-related biobanks, registries, cohorts and clinical trials across Europe. These are data resources rather than downloadable files: access to samples and data must be requested from each resource.',
    url: 'https://molgeniscatalogue.org/EOSC4Cancer',
    tech: 'MOLGENIS',
    n_datasets: '160',
    img_path: 'https://i0.wp.com/eosc4cancer.eu/wp-content/uploads/favicon-new.png?fit=192%2C192&ssl=1',
    categories: ['Health', 'Cancer', 'Biobanks', 'Research']
  },
  {
    name: 'LDS',
    founder: 'European Commission — European Language Data Space',
    description: 'The European marketplace for language data. Clio indexes its corpora (text and speech collections such as social media posts, news or transcribed recordings) and lexical resources (terminologies and glossaries) in many European languages, mainly used to train and evaluate language technologies and AI.',
    url: 'https://language-data-space.eu/catalogue/',
    tech: 'Eclipse EDC',
    n_datasets: '100+',
    img_path: 'https://language-data-space.eu/catalogue/logo192.png',
    categories: ['Language', 'AI', 'Open Data']
  },
  {
    name: 'CEADS',
    founder: 'Common European Agricultural Data Space (EU project)',
    description: 'The common European data space for agriculture. It makes agricultural datasets discoverable (crop production, livestock, land cover) without moving them to a central platform: data stays with its holder, and CEADS puts you in touch with the provider or data-sharing initiative.',
    url: 'https://ceads.eu/explore/datasets',
    tech: 'DCAT-AP',
    n_datasets: '19',
    img_path: '/ceads-logo.png', // local copy: ceads.eu blocks cross-site images (CORP same-site)
    categories: ['Agriculture', 'Livestock', 'Land cover']
  },
  {
    name: 'Europeana',
    founder: 'Europeana Foundation (European Commission)',
    description: 'The European platform for digital cultural heritage, part of the common European data space for cultural heritage. It brings together millions of digitised objects (paintings, photos, books, newspapers, recordings) from museums, libraries and archives. Clio indexes it by institution. Each result summarises what one museum, library or archive holds and opens its page on Europeana.',
    url: 'https://www.europeana.eu/',
    tech: 'Europeana API',
    n_datasets: '2,000+',
    img_path: '/europeana-icon.ico', // local copy: the site serves its icons under hashed paths
    categories: ['Cultural Heritage', 'Museums', 'Libraries', 'Archives']
  }
]
</script>