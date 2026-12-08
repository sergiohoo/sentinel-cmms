<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  modelValue?: Blob | string | null
  label?: string
  existingUrl?: string | null
  maxSizeKb?: number
  maxDimension?: number
  quality?: number
}>(), {
  modelValue: null,
  label: 'Foto',
  existingUrl: null,
  maxSizeKb: 1024,
  maxDimension: 1600,
  quality: 0.75,
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: Blob | null): void
}>()

const fileInput = ref<HTMLInputElement | null>(null)
const previewUrl = ref<string | null>(null)
const sizeKb = ref<number>(0)
const processing = ref(false)

watch(() => props.existingUrl, url => {
  if (url && !previewUrl.value) previewUrl.value = url
}, { immediate: true })

const helper = computed(() => {
  if (processing.value) return 'Procesando imagen...'
  if (sizeKb.value) return `${sizeKb.value} KB (comprimido)`
  if (previewUrl.value) return 'Imagen cargada'
  return 'Toca para tomar o elegir una foto'
})

function triggerPicker() {
  fileInput.value?.click()
}

async function onFilePicked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  processing.value = true
  try {
    const blob = await compressImage(file, props.maxDimension, props.quality)
    const url = URL.createObjectURL(blob)
    if (previewUrl.value && previewUrl.value.startsWith('blob:')) {
      URL.revokeObjectURL(previewUrl.value)
    }
    previewUrl.value = url
    sizeKb.value = Math.round(blob.size / 1024)
    emit('update:modelValue', blob)
  } catch (err) {
    console.error('compress failed', err)
    emit('update:modelValue', file)
    sizeKb.value = Math.round(file.size / 1024)
  } finally {
    processing.value = false
    input.value = ''
  }
}

function clear() {
  if (previewUrl.value && previewUrl.value.startsWith('blob:')) {
    URL.revokeObjectURL(previewUrl.value)
  }
  previewUrl.value = null
  sizeKb.value = 0
  emit('update:modelValue', null)
}

async function compressImage(file: File, maxDim: number, quality: number): Promise<Blob> {
  const bitmap = await createImageBitmap(file)
  let { width, height } = bitmap
  if (width > maxDim || height > maxDim) {
    const ratio = Math.min(maxDim / width, maxDim / height)
    width = Math.round(width * ratio)
    height = Math.round(height * ratio)
  }
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas context unavailable')
  ctx.drawImage(bitmap, 0, 0, width, height)
  return await new Promise((resolve, reject) => {
    canvas.toBlob(
      blob => (blob ? resolve(blob) : reject(new Error('toBlob returned null'))),
      'image/jpeg',
      quality,
    )
  })
}
</script>

<template>
  <div>
    <div class="text-caption text-grey-7 q-mb-xs">{{ label }}</div>
    <q-card flat bordered class="q-pa-sm" style="cursor: pointer;" @click="triggerPicker">
      <div v-if="previewUrl" class="text-center">
        <img :src="previewUrl" alt="preview" style="max-width: 100%; max-height: 240px; border-radius: 4px;" />
      </div>
      <div v-else class="flex flex-center q-pa-lg column text-grey-6">
        <q-icon name="add_a_photo" size="48px" />
        <div class="text-caption q-mt-sm">{{ helper }}</div>
      </div>
      <q-inner-loading :showing="processing" />
    </q-card>
    <div v-if="previewUrl" class="row q-gutter-sm q-mt-xs">
      <q-btn flat dense no-caps icon="refresh" label="Cambiar" @click="triggerPicker" />
      <q-btn flat dense no-caps color="negative" icon="delete" label="Quitar" @click="clear" />
      <q-space />
      <div class="text-caption text-grey-7 self-center">{{ helper }}</div>
    </div>
    <input
      ref="fileInput"
      type="file"
      accept="image/*"
      capture="environment"
      class="hidden"
      style="display: none;"
      @change="onFilePicked"
    />
  </div>
</template>
