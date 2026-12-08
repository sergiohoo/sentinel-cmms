<script setup lang="ts">
import QrScannerLib from 'qr-scanner'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'decoded', value: string): void
}>()

const videoRef = ref<HTMLVideoElement | null>(null)
let scanner: QrScannerLib | null = null
const error = ref<string | null>(null)
const starting = ref(false)

async function start() {
  if (!videoRef.value || scanner) return
  starting.value = true
  error.value = null
  try {
    scanner = new QrScannerLib(
      videoRef.value,
      result => {
        emit('decoded', result.data)
        stop()
        emit('update:modelValue', false)
      },
      {
        highlightScanRegion: true,
        highlightCodeOutline: true,
        preferredCamera: 'environment',
      },
    )
    await scanner.start()
  } catch (err: any) {
    error.value = err?.message || 'No se pudo acceder a la cámara.'
  } finally {
    starting.value = false
  }
}

function stop() {
  if (scanner) {
    scanner.stop()
    scanner.destroy()
    scanner = null
  }
}

watch(() => props.modelValue, open => {
  if (open) {
    setTimeout(start, 100)
  } else {
    stop()
  }
})

onMounted(() => {
  if (props.modelValue) setTimeout(start, 100)
})

onBeforeUnmount(stop)
</script>

<template>
  <q-dialog
    :model-value="modelValue"
    @update:model-value="val => emit('update:modelValue', val)"
    persistent
  >
    <q-card style="min-width: 360px; max-width: 90vw;">
      <q-card-section class="row items-center">
        <div class="text-h6">
          <q-icon name="qr_code_scanner" class="q-mr-sm" />
          Escanear QR
        </div>
        <q-space />
        <q-btn flat round dense icon="close" v-close-popup @click="stop" />
      </q-card-section>

      <q-card-section class="q-pa-none" style="position: relative;">
        <video
          ref="videoRef"
          style="width: 100%; max-height: 60vh; background: #000;"
          playsinline
        />
        <q-inner-loading :showing="starting">
          <q-spinner color="primary" size="3em" />
        </q-inner-loading>
      </q-card-section>

      <q-card-section v-if="error" class="text-negative q-pt-sm">
        <q-icon name="error" class="q-mr-sm" />
        {{ error }}
      </q-card-section>

      <q-card-section class="text-caption text-grey-7">
        Apunta la cámara al código QR del equipo. Se abrirá su detalle al reconocerlo.
      </q-card-section>
    </q-card>
  </q-dialog>
</template>
