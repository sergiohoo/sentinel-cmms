<script setup lang="ts">
import PlatformShowcase from '@/components/common/PlatformShowcase.vue';
</script>

<template>
  <q-layout view="hHh lpR fFf">
    <q-page-container>
      <q-page class="auth-page q-pa-md" style="background: linear-gradient(135deg, #0D47A1 0%, #1565C0 100%);">
        <div class="row items-center justify-center q-col-gutter-xl full-width auth-shell">
          <div class="col-12 col-lg-5 flex flex-center">
            <slot />
          </div>
          <div class="col-12 col-lg-6">
            <PlatformShowcase />
          </div>
        </div>
      </q-page>
    </q-page-container>
  </q-layout>
</template>

<style scoped>
.auth-shell {
  width: min(1240px, 100%);
}
</style>
