<script setup lang="ts">
import { computed, onMounted, type Component } from 'vue'
import { useRoute } from 'vue-router'

import AuthLayout from '@/layouts/AuthLayout.vue'
import MainLayout from '@/layouts/MainLayout.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const authStore = useAuthStore()

const layout = computed<Component>(() => (
  route.meta.layout === 'auth' ? AuthLayout : MainLayout
))

onMounted(() => {
  if (authStore.isAuthenticated && !authStore.user) {
    void authStore.fetchUser()
  }
})
</script>

<template>
  <component :is="layout">
    <router-view />
  </component>
</template>

<style>
body {
  font-family: 'Inter', 'Roboto', sans-serif;
  background-color: #FAFAFA;
  color: #263238;
}
</style>
