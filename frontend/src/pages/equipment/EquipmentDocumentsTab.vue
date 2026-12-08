<script setup lang="ts">
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import equipmentApi, { type EquipmentDocument } from '@/api/equipment'

const props = defineProps<{
  equipmentId: string
  canEdit: boolean
}>()

const { t, locale } = useI18n()
const $q = useQuasar()

const documents = ref<EquipmentDocument[]>([])
const loading = ref(false)
const uploading = ref(false)
const dialog = ref(false)

const form = ref<{
  title: string
  document_type: EquipmentDocument['document_type']
  file: File | null
}>({
  title: '',
  document_type: 'MANUAL',
  file: null,
})

const typeOptions: Array<{ label: string; value: EquipmentDocument['document_type'] }> = [
  { label: 'Manual', value: 'MANUAL' },
  { label: 'Datasheet', value: 'DATASHEET' },
  { label: 'Plano', value: 'DRAWING' },
  { label: 'Foto', value: 'PHOTO' },
  { label: 'Certificado', value: 'CERTIFICATE' },
  { label: 'Otro', value: 'OTHER' },
]

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return 'Error inesperado'
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const entries = Object.entries(detail as Record<string, unknown>)
    if (entries.length) {
      const [field, value] = entries[0]
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return 'Error inesperado'
}

function formatSize(bytes?: number | null): string {
  if (!bytes) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(value: string): string {
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleString(localeCode)
}

async function load() {
  loading.value = true
  try {
    const { data } = await equipmentApi.listDocuments(props.equipmentId)
    documents.value = Array.isArray(data) ? data : []
  } catch {
    documents.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

function openDialog() {
  form.value = { title: '', document_type: 'MANUAL', file: null }
  dialog.value = true
}

async function upload() {
  if (!form.value.title || !form.value.file) {
    $q.notify({ type: 'warning', message: t('equipment.documents.fillRequired') })
    return
  }
  uploading.value = true
  try {
    const payload = new FormData()
    payload.append('title', form.value.title)
    payload.append('document_type', form.value.document_type)
    payload.append('file', form.value.file)
    await equipmentApi.uploadDocument(props.equipmentId, payload)
    $q.notify({ type: 'positive', message: t('equipment.documents.uploaded') })
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  } finally {
    uploading.value = false
  }
}

function deleteDoc(doc: EquipmentDocument) {
  $q.dialog({
    title: t('equipment.documents.deleteTitle'),
    message: t('equipment.documents.deleteConfirm', { title: doc.title }),
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await equipmentApi.deleteDocument(doc.id)
      $q.notify({ type: 'positive', message: t('equipment.documents.deleted') })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <div class="text-caption text-grey-7">
        {{ t('equipment.documents.hint') }}
      </div>
      <q-space />
      <q-btn
        v-if="canEdit"
        color="primary" icon="upload_file" no-caps
        :label="t('equipment.documents.upload')"
        @click="openDialog"
      />
    </div>

    <q-inner-loading :showing="loading">
      <q-spinner-orbit color="primary" size="48px" />
    </q-inner-loading>

    <q-list bordered separator v-if="documents.length">
      <q-item
        v-for="doc in documents"
        :key="doc.id"
        clickable
        tag="a"
        :href="doc.file"
        target="_blank"
      >
        <q-item-section avatar>
          <q-icon
            :name="doc.document_type === 'PHOTO' ? 'photo' : doc.document_type === 'DRAWING' ? 'architecture' : 'description'"
            color="primary" size="28px"
          />
        </q-item-section>
        <q-item-section>
          <q-item-label class="text-weight-medium">{{ doc.title }}</q-item-label>
          <q-item-label caption>
            {{ doc.document_type }} · {{ formatSize(doc.file_size) }} · {{ formatDate(doc.uploaded_at) }}
            <span v-if="doc.uploaded_by_name"> · {{ doc.uploaded_by_name }}</span>
          </q-item-label>
        </q-item-section>
        <q-item-section side>
          <q-btn
            v-if="canEdit"
            flat dense round icon="delete" color="negative"
            @click.stop.prevent="deleteDoc(doc)"
          >
            <q-tooltip>{{ t('common.delete') }}</q-tooltip>
          </q-btn>
        </q-item-section>
      </q-item>
    </q-list>
    <q-banner v-else-if="!loading" class="bg-grey-2 text-grey-7 q-mt-sm" dense rounded>
      {{ t('equipment.documents.empty') }}
    </q-banner>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 480px">
        <q-card-section>
          <div class="text-h6">{{ t('equipment.documents.dialogTitle') }}</div>
          <div class="text-caption text-grey-6">{{ t('equipment.documents.dialogHint') }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input
            v-model="form.title"
            :label="`${t('equipment.documents.fields.title')} *`"
            outlined dense
          />
          <q-select
            v-model="form.document_type"
            :options="typeOptions" emit-value map-options
            :label="`${t('equipment.documents.fields.type')} *`"
            outlined dense
          />
          <q-file
            v-model="form.file"
            :label="`${t('equipment.documents.fields.file')} *`"
            accept=".pdf,.png,.jpg,.jpeg,.webp,.dwg,.dxf,.doc,.docx,.xls,.xlsx"
            outlined dense counter
          />
          <div class="text-caption text-grey-7">{{ t('equipment.documents.fields.maxSizeHint') }}</div>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup />
          <q-btn
            color="primary"
            :label="t('common.upload')"
            :loading="uploading"
            @click="upload"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
