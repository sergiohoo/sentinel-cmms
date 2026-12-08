<script setup lang="ts">
import { useQuasar } from 'quasar'
import { nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'
import { useOnlineStatus } from '@/composables/useOnlineStatus'
import { processCommand, type AiAction, type AiResponse } from '@/offline/aiEngine'
import { useOfflineStore } from '@/stores/offline'

type ChatMessage = {
  role: 'assistant' | 'user'
  text: string
  actions: AiAction[]
  source?: 'claude' | 'local' | 'offline'
}

interface SpeechRecognitionAlternativeLike {
  transcript: string
}

interface SpeechRecognitionResultLike {
  [index: number]: SpeechRecognitionAlternativeLike
}

interface SpeechRecognitionEventLike {
  results: SpeechRecognitionResultLike[]
}

interface SpeechRecognitionLike {
  lang: string
  interimResults: boolean
  maxAlternatives: number
  onstart: (() => void) | null
  onend: (() => void) | null
  onerror: (() => void) | null
  onresult: ((event: SpeechRecognitionEventLike) => void) | null
  start: () => void
  stop: () => void
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike

const { t, locale } = useI18n()
const $q = useQuasar()
const router = useRouter()
const { isOnline } = useOnlineStatus()
const offlineStore = useOfflineStore()

const open = ref(false)
const input = ref('')
const listening = ref(false)
const processing = ref(false)
const messages = ref<ChatMessage[]>([
  { role: 'assistant', text: String(t('ai.welcome')), actions: [] },
])
const chatContainer = ref<HTMLElement | null>(null)

function pushAssistantMessage(text: string, actions: AiAction[] = [], source?: 'claude' | 'local' | 'offline') {
  messages.value.push({ role: 'assistant', text, actions, source })
}

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

watch(messages, scrollToBottom, { deep: true })

async function sendMessage() {
  const text = input.value.trim()
  if (!text || processing.value) return

  messages.value.push({ role: 'user', text, actions: [] })
  input.value = ''
  processing.value = true

  try {
    let response: AiResponse

    let source: 'claude' | 'local' | 'offline' = 'offline'

    if (isOnline.value) {
      try {
        const { data } = await apiClient.post<AiResponse & { source?: string }>('/ai/process-command/', { text })
        response = data
        source = (data.source as typeof source) || 'local'
      } catch {
        response = await processCommand(text)
        source = 'offline'
      }
    } else {
      response = await processCommand(text)
      source = 'offline'
    }

    pushAssistantMessage(response.text, response.actions || [], source)
  } catch {
    pushAssistantMessage(String(t('ai.genericError')))
  } finally {
    processing.value = false
  }
}

async function promptFeedback() {
  const lastUserMessage = [...messages.value].reverse().find(msg => msg.role === 'user')?.text || ''
  const lastAssistantMessage = [...messages.value].reverse().find(msg => msg.role === 'assistant')?.text || ''

  $q.dialog({
    title: t('ai.feedback'),
    message: t('ai.feedbackPrompt'),
    prompt: { model: '', type: 'text' },
    cancel: true,
  }).onOk(async (correction: string) => {
    await offlineStore.recordAiFeedback({
      user_message: lastUserMessage,
      assistant_message: lastAssistantMessage,
      correction,
      is_online: isOnline.value,
      locale: String(locale.value),
    })
    pushAssistantMessage(String(t('ai.feedbackSaved')))
  })
}

async function handleAction(action: AiAction) {
  if (action.route) {
    await router.push(action.route)
    open.value = false
    return
  }

  if (action.action === 'show_help') {
    const helpPrompt = locale.value === 'en' ? 'help' : locale.value === 'pt' ? 'ajuda' : 'ayuda'
    const response = await processCommand(helpPrompt)
    pushAssistantMessage(response.text, response.actions)
    return
  }

  if (action.action === 'start_wo' && action.data?.workOrderId) {
    try {
      await offlineStore.saveWorkOrderStatus(String(action.data.workOrderId), 'start')
      pushAssistantMessage(String(t('ai.taskStarted')))
    } catch {
      pushAssistantMessage(String(t('ai.taskStartError')))
    }
    return
  }

  if (action.action === 'pause_wo' && action.data?.workOrderId) {
    try {
      await offlineStore.saveWorkOrderStatus(String(action.data.workOrderId), 'pause', { reason: action.data.reason })
      pushAssistantMessage(String(t('ai.taskPaused', { reason: action.data.reason })))
    } catch {
      pushAssistantMessage(String(t('ai.taskPauseError')))
    }
    return
  }

  if (action.action === 'complete_wo' && action.data?.workOrderId) {
    try {
      await offlineStore.saveWorkOrderStatus(String(action.data.workOrderId), 'complete')
      pushAssistantMessage(String(t('ai.taskCompleted')))
    } catch {
      pushAssistantMessage(String(t('ai.taskCompleteError')))
    }
    return
  }

  if (action.action === 'complete_check' && action.data?.workOrderId) {
    try {
      await offlineStore.saveChecklistResponse(String(action.data.workOrderId), {
        template_id: action.data.templateId,
        value_check: true,
      })
      pushAssistantMessage(String(t('ai.checklistCompleted')))
    } catch {
      pushAssistantMessage(String(t('ai.checklistError')))
    }
    return
  }

  if (action.action === 'record_reading' && action.data?.equipmentId) {
    try {
      await offlineStore.saveMeterReading(String(action.data.equipmentId), {
        value: action.data.value,
        reading_date: new Date().toISOString(),
      })
      pushAssistantMessage(String(t('ai.readingRecorded', { value: action.data.value })))
    } catch {
      pushAssistantMessage(String(t('ai.readingError')))
    }
    return
  }

  if (action.action === 'report_issue') {
    pushAssistantMessage(String(t('ai.reportRegistered')))
  }
}

let recognition: SpeechRecognitionLike | null = null

function startListening() {
  const speechWindow = window as Window & typeof globalThis & {
    SpeechRecognition?: SpeechRecognitionConstructor
    webkitSpeechRecognition?: SpeechRecognitionConstructor
  }
  const SpeechRecognition = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition

  if (!SpeechRecognition) {
    $q.notify({ type: 'warning', message: t('ai.voiceUnsupported') })
    return
  }

  recognition = new SpeechRecognition()
  recognition.lang = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  recognition.interimResults = false
  recognition.maxAlternatives = 1

  recognition.onstart = () => { listening.value = true }
  recognition.onend = () => { listening.value = false }
  recognition.onerror = () => { listening.value = false }

  recognition.onresult = (event: SpeechRecognitionEventLike) => {
    const transcript = event.results[0]?.[0]?.transcript || ''
    if (!transcript) return
    input.value = transcript
    void sendMessage()
  }

  recognition.start()
}

function stopListening() {
  if (recognition) {
    recognition.stop()
    listening.value = false
  }
}
</script>

<template>
  <!-- FAB Button -->
  <q-btn
    fab
    icon="smart_toy"
    color="primary"
    class="ai-fab"
    @click="open = !open"
  >
    <q-tooltip>{{ t('ai.assistant') }}</q-tooltip>
  </q-btn>

  <!-- Chat Panel -->
  <q-dialog v-model="open" position="bottom" :maximized="$q.screen.lt.sm">
    <q-card style="width: 420px; max-width: 100vw; height: 70vh; max-height: 600px;" class="column">
      <!-- Header -->
      <q-card-section class="row items-center q-py-sm bg-primary text-white">
        <q-icon name="smart_toy" size="24px" class="q-mr-sm" />
        <span class="text-subtitle1 text-weight-bold">{{ t('ai.assistant') }}</span>
        <q-space />
        <q-badge :color="isOnline ? 'positive' : 'warning'" :label="isOnline ? t('sync.online') : t('sync.offline')" class="q-mr-sm" />
        <q-btn flat round dense icon="close" color="white" @click="open = false" />
      </q-card-section>

      <!-- Messages -->
      <q-card-section ref="chatContainer" class="col scroll q-pa-sm" style="overflow-y: auto;">
        <div
          v-for="(msg, idx) in messages"
          :key="idx"
          class="q-mb-sm"
          :class="msg.role === 'user' ? 'row justify-end' : 'row justify-start'"
        >
          <div>
            <div
              :class="msg.role === 'user' ? 'bg-primary text-white' : 'bg-grey-2'"
              class="q-pa-sm rounded-borders"
              style="max-width: 85%; white-space: pre-wrap; word-break: break-word; font-size: 14px; line-height: 1.4;"
            >
              <!-- Render markdown bold -->
              <span v-html="msg.text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')" />
            </div>
            <!-- Source indicator for assistant messages -->
            <div v-if="msg.role === 'assistant' && msg.source" class="text-caption q-mt-xs" style="opacity: 0.6;">
              <q-icon
                :name="msg.source === 'claude' ? 'auto_awesome' : msg.source === 'local' ? 'dns' : 'cloud_off'"
                size="12px"
                class="q-mr-xs"
              />
              <span v-if="msg.source === 'claude'">Claude AI</span>
              <span v-else-if="msg.source === 'local'">{{ t('sync.online') }}</span>
              <span v-else>{{ t('sync.offline') }}</span>
            </div>
          </div>
        </div>

        <!-- Action buttons for last assistant message -->
        <div
          v-if="messages.length && messages[messages.length - 1].role === 'assistant'"
          class="row q-gutter-xs q-mt-xs flex-wrap"
        >
          <q-btn
            v-for="(action, idx) in messages[messages.length - 1].actions || []"
            :key="idx"
            :label="action.label"
            color="primary"
            outline dense no-caps
            size="sm"
            style="min-height: 36px;"
            @click="handleAction(action)"
          />
          <q-btn
            flat dense no-caps icon="feedback"
            :label="t('ai.feedback')"
            size="sm"
            style="min-height: 36px;"
            @click="promptFeedback"
          />
        </div>

        <!-- Typing indicator -->
        <div v-if="processing" class="row justify-start q-mt-sm">
          <div class="bg-grey-2 q-pa-sm rounded-borders">
            <q-spinner-dots color="primary" size="20px" />
          </div>
        </div>
      </q-card-section>

      <!-- Input -->
      <q-card-section class="q-pa-sm" style="border-top: 1px solid #E0E0E0;">
        <div class="row q-gutter-xs items-center">
          <q-input
            v-model="input"
            :placeholder="listening ? t('ai.listening') : t('ai.placeholder')"
            dense outlined
            class="col"
            @keyup.enter="sendMessage"
            :disable="processing"
            style="min-height: 40px;"
          />
          <q-btn
            round dense
            :icon="listening ? 'mic_off' : 'mic'"
            :color="listening ? 'negative' : 'grey-7'"
            @click="listening ? stopListening() : startListening()"
            style="min-width: 40px; min-height: 40px;"
          />
          <q-btn
            round dense
            icon="send"
            color="primary"
            @click="sendMessage"
            :disable="!input.trim() || processing"
            style="min-width: 40px; min-height: 40px;"
          />
        </div>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.ai-fab {
  position: fixed;
  bottom: 24px;
  right: 24px;
  z-index: 2000;
}
</style>
