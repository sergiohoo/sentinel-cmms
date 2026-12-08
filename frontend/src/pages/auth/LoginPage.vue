<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const loading = ref(false)
const error = ref('')

const canSubmit = computed(() => (
  username.value.trim().length > 0 && password.value.length > 0 && !loading.value
))

function getLoginErrorMessage(rawError: unknown) {
  if (typeof rawError === 'object' && rawError !== null) {
    const responseDetail = (rawError as { response?: { data?: { detail?: string } } }).response?.data?.detail
    if (responseDetail) return responseDetail
  }

  if (rawError instanceof Error && rawError.message) {
    return rawError.message
  }

  return t('auth.loginError')
}

function resolveRedirectTarget(rawRedirect: unknown) {
  if (typeof rawRedirect === 'string' && rawRedirect.startsWith('/') && !rawRedirect.startsWith('//')) {
    return rawRedirect
  }
  return '/dashboard'
}

async function handleLogin() {
  if (!canSubmit.value) return

  loading.value = true
  error.value = ''

  try {
    await authStore.login(username.value.trim(), password.value)
    const redirectTarget = resolveRedirectTarget(route.query.redirect)
    await router.push(redirectTarget)
  } catch (rawError) {
    error.value = getLoginErrorMessage(rawError)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <q-card style="width: 400px; max-width: 90vw;">
    <q-card-section class="text-center q-pb-none">
      <div class="text-h4 text-weight-bold text-primary">{{ t('app.name') }}</div>
      <div class="text-subtitle1 text-grey-7 q-mt-sm">{{ t('app.subtitle') }}</div>
      <div class="text-caption text-grey-6 q-mt-sm">{{ t('auth.secureAccess') }}</div>
      <div class="text-caption text-primary q-mt-xs">{{ t('demo.loginHint') }}</div>
      <div class="row justify-center q-gutter-xs q-mt-md">
        <q-chip dense color="blue-1" text-color="primary">{{ t('demo.tags.offline') }}</q-chip>
        <q-chip dense color="blue-1" text-color="primary">{{ t('demo.tags.predictive') }}</q-chip>
        <q-chip dense color="blue-1" text-color="primary">{{ t('demo.tags.shutdowns') }}</q-chip>
      </div>
    </q-card-section>

    <q-card-section>
      <q-form @submit.prevent="handleLogin" class="q-gutter-y-md">
        <q-input
          v-model="username"
          :label="t('auth.username')"
          outlined
          autofocus
          autocomplete="username"
          :rules="[(val: string | null | undefined) => !!val || t('common.noData')]"
        >
          <template #prepend><q-icon name="person" /></template>
        </q-input>

        <q-input
          v-model="password"
          :label="t('auth.password')"
          :type="showPassword ? 'text' : 'password'"
          outlined
          autocomplete="current-password"
          :rules="[(val: string | null | undefined) => !!val || t('common.noData')]"
        >
          <template #prepend><q-icon name="lock" /></template>
          <template #append>
            <q-btn
              flat
              round
              dense
              :icon="showPassword ? 'visibility_off' : 'visibility'"
              :aria-label="showPassword ? t('auth.hidePassword') : t('auth.showPassword')"
              @click="showPassword = !showPassword"
            />
          </template>
        </q-input>

        <q-banner v-if="error" dense class="text-negative bg-red-1 q-mb-md">
          {{ error }}
        </q-banner>

        <q-btn
          :label="t('auth.login')"
          type="submit"
          color="primary"
          class="full-width"
          size="lg"
          :loading="loading"
          :disable="!canSubmit"
          style="min-height: 48px;"
        />
      </q-form>
    </q-card-section>
  </q-card>
</template>
