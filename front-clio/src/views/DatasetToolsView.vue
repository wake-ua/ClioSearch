<script setup>
import { ref } from 'vue'
import { UploadCloud, FileText, FlaskConical, Download, CheckCircle, X, ShieldCheck, Loader2 } from 'lucide-vue-next'
import { useDatasetTools } from '../composables/useDatasetTools'

const dragOver = ref(false)
const file = ref(null)
const fileError = ref('')

const { loading, error, sampleFile, dictFile, generate, downloadFile, reset } = useDatasetTools()

function onDrop(e) {
  dragOver.value = false
  const dropped = e.dataTransfer.files[0]
  handleFile(dropped)
}

function onFileInput(e) {
  handleFile(e.target.files[0])
}

function handleFile(f) {
  fileError.value = ''
  if (!f) return
  if (!f.name.endsWith('.csv')) {
    fileError.value = 'Only CSV files are accepted.'
    file.value = null
    return
  }
  if (f.size > 1 * 1024 * 1024) {
    fileError.value = 'The file exceeds the 1 MB limit.'
    file.value = null
    return
  }
  file.value = f
}

function removeFile() {
  file.value = null
  fileError.value = ''
  reset()
}

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

async function handleGenerate() {
  if (!file.value) return
  await generate(file.value)
}
</script>

<template>
  <main class="min-h-screen bg-slate-50">
  <!-- HERO -->
  <div class="relative overflow-hidden bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 px-4 py-16">
    <div class="absolute inset-0 pointer-events-none opacity-30">
      <div class="absolute top-1/4 left-1/4 h-96 w-96 rounded-full bg-blue-500 blur-[128px] animate-pulse"></div>
      <div class="absolute right-1/4 bottom-1/4 h-96 w-96 rounded-full bg-indigo-500 blur-[128px] animate-pulse delay-1000"></div>
    </div>
    <div class="relative z-10 mx-auto max-w-4xl text-center">
      <h1 class="text-3xl font-bold tracking-tight text-white md:text-5xl">
        Dataset Tools
      </h1>
      <p class="mt-4 text-lg text-slate-400 max-w-2xl mx-auto">
        Upload your dataset and we'll automatically generate a data sample and a data dictionary — ready to integrate into your data space.
      </p>
      <p class="mt-4 inline-flex items-center gap-2 rounded-full border border-green-500/30 bg-green-500/10 px-4 py-1.5 text-sm text-green-300">
        <ShieldCheck class="h-4 w-4 shrink-0" />
        Your data never leaves your hands — we do not store or retain any uploaded file.
      </p>
    </div>
  </div>

  <!-- CONTENT -->
  <section class="max-w-4xl mx-auto px-4 py-12 space-y-10">

    <!-- HOW IT WORKS -->
    <div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col gap-3">
        <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
          <UploadCloud class="h-5 w-5" />
        </div>
        <div>
          <p class="text-sm font-semibold text-slate-900">1. Upload your dataset</p>
          <p class="mt-1 text-sm text-slate-500">Provide a CSV file with your original data.</p>
        </div>
      </div>

      <div class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col gap-3">
        <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
          <FlaskConical class="h-5 w-5" />
        </div>
        <div>
          <p class="text-sm font-semibold text-slate-900">2. We process it</p>
          <p class="mt-1 text-sm text-slate-500">Our algorithm generates a data sample and a structured data dictionary.</p>
        </div>
      </div>

      <div class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col gap-3">
        <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
          <Download class="h-5 w-5" />
        </div>
        <div>
          <p class="text-sm font-semibold text-slate-900">3. Download the results</p>
          <p class="mt-1 text-sm text-slate-500">Get two CSV files ready to publish in your data space.</p>
        </div>
      </div>
    </div>

    <!-- UPLOAD AREA -->
    <div class="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
      <div>
        <h2 class="text-base font-semibold text-slate-900">Upload your dataset</h2>
        <p class="mt-1 text-sm text-slate-500">Accepted format: <span class="font-medium text-slate-700">.csv</span> · Max size: <span class="font-medium text-slate-700">1 MB</span></p>
      </div>

      <!-- Dropzone -->
      <div
        v-if="!file"
        class="relative flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed px-6 py-12 transition-colors cursor-pointer"
        :class="dragOver ? 'border-teal-400 bg-teal-50' : 'border-slate-200 bg-slate-50 hover:border-slate-300 hover:bg-slate-100'"
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop"
        @click="$refs.fileInput.click()"
      >
        <input ref="fileInput" type="file" accept=".csv" class="hidden" @change="onFileInput" />
        <div class="flex h-12 w-12 items-center justify-center rounded-full bg-white shadow-sm">
          <UploadCloud class="h-6 w-6 text-slate-400" />
        </div>
        <div class="text-center">
          <p class="text-sm font-medium text-slate-700">Drag & drop your file here or <span class="text-teal-600 underline underline-offset-2">browse</span></p>
          <p class="mt-1 text-xs text-slate-400">CSV files only · Max 1 MB</p>
        </div>
      </div>

      <!-- File selected -->
      <div
        v-else
        class="flex items-center gap-4 rounded-xl border border-teal-200 bg-teal-50 px-4 py-3"
      >
        <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white shadow-sm">
          <FileText class="h-5 w-5 text-teal-600" />
        </div>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-medium text-slate-900">{{ file.name }}</p>
          <p class="text-xs text-slate-500">{{ formatSize(file.size) }}</p>
        </div>
        <button
          type="button"
          class="shrink-0 text-slate-400 hover:text-slate-600 transition"
          @click="removeFile"
          aria-label="Remove file"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <!-- Error de archivo o de API -->
      <p v-if="fileError" class="text-sm text-red-600">{{ fileError }}</p>
      <p v-if="error" class="text-sm text-red-600">{{ error }}</p>

      <!-- Submit -->
      <button
        type="button"
        class="flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-semibold shadow-sm transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
        :class="file && !loading
          ? 'bg-slate-900 text-white hover:bg-slate-700 active:scale-[0.98]'
          : 'bg-slate-100 text-slate-400 cursor-not-allowed'"
        :disabled="!file || loading"
        @click="handleGenerate"
      >
        <Loader2 v-if="loading" class="h-4 w-4 animate-spin" />
        <CheckCircle v-else class="h-4 w-4" />
        {{ loading ? 'Processing...' : 'Generate sample & dictionary' }}
      </button>
    </div>

    <!-- RESULTADOS -->
    <div
      v-if="sampleFile || dictFile"
      class="rounded-2xl border border-green-200 bg-green-50 p-6 shadow-sm space-y-4"
    >
      <h2 class="text-base font-semibold text-slate-900">Your files are ready</h2>
      <div class="flex flex-col gap-3 sm:flex-row">
        <button
          v-if="sampleFile"
          type="button"
          class="flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-slate-700 active:scale-[0.98] transition-all duration-150"
          @click="downloadFile(sampleFile)"
        >
          <Download class="h-4 w-4" />
          Download sample
        </button>
        <button
          v-if="dictFile"
          type="button"
          class="flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-slate-700 active:scale-[0.98] transition-all duration-150"
          @click="downloadFile(dictFile)"
        >
          <Download class="h-4 w-4" />
          Download dictionary
        </button>
      </div>
    </div>

  </section>
  </main>
</template>