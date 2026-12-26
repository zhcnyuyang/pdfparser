<script setup lang="ts">
import CleanProgressBar from '../components/CleanProgressBar.vue'
import SectionTitle from '../components/SectionTitle.vue'
import { useConfigStore } from '../stores/configstore'
import { useTaskDrop } from '../composables/useTaskDrop'

const configStore = useConfigStore()
const { busy, dragDepth, error, waitingForPaths, addTask, dragEnter, dragOver, dragLeave, dropFiles } = useTaskDrop()
</script>

<template>
  <div class="container-fluid" id="maincontent">
    <SectionTitle text="欢迎使用PDF Parser" color="#007bff" />
    <CleanProgressBar v-if="configStore.getCleanStatus.cleaning === true" />
    <button
      id="homepagemaincard"
      type="button"
      class="maincard container-fluid rounded-0 shadow-sm border bg-white add-task"
      :class="{ dragging: dragDepth > 0 }"
      :disabled="busy || waitingForPaths"
      :aria-busy="busy || waitingForPaths"
      aria-label="添加任务"
      @click="addTask()"
      @dragenter.prevent="dragEnter"
      @dragover.prevent="dragOver"
      @dragleave.prevent="dragLeave"
      @drop.prevent="dropFiles"
    >
      <i class="bi bi-plus-lg add-task-icon" aria-hidden="true"></i>
      <span class="add-task-label">添加任务</span>
      <span class="text-secondary mt-2">{{ waitingForPaths ? '正在读取文件路径…' : '点击添加，或将 PDF、Markdown、DOCX、EPUB 文件拖放到这里' }}</span>
    </button>
    <div v-if="error" class="alert alert-danger w-100 mt-3 mb-0" role="alert">{{ error }}</div>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";

#maincontent {
  height: 100%;
  min-height: 0;
}

.add-task {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 280px;
  padding: 32px;
  color: var(--bs-primary);
  transition: border-color 0.15s, box-shadow 0.15s;
}

.add-task:hover,
.add-task:focus-visible,
.add-task.dragging {
  border-color: var(--bs-primary) !important;
  outline: 2px solid var(--bs-primary);
  outline-offset: -2px;
}

.add-task:disabled { cursor: wait; }
.add-task-icon { font-size: 5rem; line-height: 1; }
.add-task-label { font-size: 2rem; font-weight: 600; }
</style>
