<script setup lang="ts">
import ToastHost from './components/ToastHost.vue'
</script>

<template>
  <RouterView :key="$route.name === 'agent' ? $route.fullPath : String($route.name)" />
  <ToastHost />
</template>
