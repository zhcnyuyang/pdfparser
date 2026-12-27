<script setup lang="ts">
import { useTaskDrop } from '../composables/useTaskDrop'
import { useTranslateTaskStore } from '../stores/translatetaskstore'

const store = useTranslateTaskStore()
const { dragDepth, busy, waitingForPaths, dragEnter, dragLeave, dragOver, dropFiles, error } = useTaskDrop(true)
</script>

<template>
  <div id="maincontent" class="container-fluid" :class="{ 'task-drop-active': dragDepth > 0 }"
       :aria-busy="busy || waitingForPaths" @dragenter.prevent="dragEnter" @dragover.prevent="dragOver"
       @dragleave.prevent="dragLeave" @drop.prevent="dropFiles">
    <div class="small text-secondary mb-2" role="status">
      {{ waitingForPaths ? '正在读取文件路径…' : dragDepth ? '松开鼠标以添加翻译任务' : '可拖入 PDF、Markdown、DOCX 或 EPUB 文件添加翻译任务。' }}
    </div>
    <div v-if="error || store.error" class="alert alert-danger w-100" role="alert">
      {{ error || store.error }}
      <button v-if="store.error" class="btn btn-sm btn-outline-primary" @click="store.refresh">重试</button>
    </div>
    <slot />
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
#maincontent.task-drop-active { box-shadow: inset 0 0 0 2px var(--bs-primary); }
</style>
