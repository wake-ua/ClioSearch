import { ref } from 'vue'

const MAX_FILE_SIZE = 1 * 1024 * 1024 // 1 MB

export function useDatasetTools() {
  const loading = ref(false)
  const error = ref('')
  const sampleFile = ref(null)
  const dictFile = ref(null)

  const generate = async (file) => {
    loading.value = true
    error.value = ''
    sampleFile.value = null
    dictFile.value = null

    if (file.size > MAX_FILE_SIZE) {
      error.value = 'The file exceeds the 1 MB limit.'
      loading.value = false
      return
    }

    try {
      const formData = new FormData()
      formData.append('file', file)

      const response = await fetch('/metadata/generate', {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        if (response.status === 413) {
          error.value = 'The file exceeds the 1 MB limit.'
        } else if (response.status === 400) {
          error.value = 'Only CSV files are accepted.'
        } else {
          error.value = 'Something went wrong while processing your file. Please try again.'
        }
        return
      }

      const data = await response.json()

      sampleFile.value = {
        filename: data.sample.filename,
        blob: base64ToBlob(data.sample.content, 'text/csv'),
      }
      dictFile.value = {
        filename: data.dictionary.filename,
        blob: base64ToBlob(data.dictionary.content, 'text/csv'),
      }
    } catch (e) {
      error.value = 'Could not connect to the processing engine.'
    } finally {
      loading.value = false
    }
  }

  const reset = () => {
    error.value = ''
    sampleFile.value = null
    dictFile.value = null
  }

  const downloadFile = ({ filename, blob }) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  }

  return {
    loading,
    error,
    sampleFile,
    dictFile,
    generate,
    downloadFile,
    reset,
  }
}

function base64ToBlob(base64, mimeType) {
  const bytes = atob(base64)
  const buffer = new Uint8Array(bytes.length)
  for (let i = 0; i < bytes.length; i++) {
    buffer[i] = bytes.charCodeAt(i)
  }
  return new Blob([buffer], { type: mimeType })
}