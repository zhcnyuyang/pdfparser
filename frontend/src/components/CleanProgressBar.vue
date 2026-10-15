<script setup lang="ts">
import { computed } from 'vue'
import { useConfigStore } from '../stores/configstore'

const configStore = useConfigStore()
const progress = computed(() => Math.round((configStore.cleanStatus.progress ?? 0) * 100))

</script>

<template>
  <div class="clean-progress-bar container-fluid rounded-0 shadow-sm border bg-white m-0">
    <div class="small mb-1">当前正在清理中，清理进度：</div>
    <div class="d-flex align-items-center gap-2">
      <div
        class="progress flex-grow-1 rounded-0"
        role="progressbar"
        aria-label="清理进度"
        :aria-valuenow="progress"
        aria-valuemin="0"
        aria-valuemax="100"
      >
        <div class="progress-bar" :style="{ width: `${progress}%` }"></div>
      </div>
      <span class="small flex-shrink-0">{{ progress }}%</span>
    </div>
  </div>
</template>

<style scoped>
.clean-progress-bar {
  padding: 5px;
}
</style>
