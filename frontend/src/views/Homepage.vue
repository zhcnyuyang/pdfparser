<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import CleanProgressBar from '../components/CleanProgressBar.vue'
import SectionTitle from '../components/SectionTitle.vue'
import { useConfigStore } from '../stores/configstore'
import { createTask } from '../api/taskapi'
import { filterSupportedFiles } from '../api/ApiFormat'

type LocalFile = File & { path?: string; pywebviewFullPath?: string }

const configStore = useConfigStore()
const busy = ref(false)
const dragDepth = ref(0)
const error = ref('')
const waitingForPaths = ref(false)
let dropTimeout: number | undefined

async function addTask(paths: string[] = []) {
  if (busy.value || waitingForPaths.value) return
  busy.value = true
  error.value = ''
  try { await createTask(paths) }
  catch (cause) { error.value = cause instanceof Error ? cause.message : String(cause) }
  finally { busy.value = false }
}

function dragEnter(event: DragEvent) {
  if (event.dataTransfer?.types.includes('Files')) dragDepth.value++
}

function dragOver(event: DragEvent) {
  if (event.dataTransfer) event.dataTransfer.dropEffect = busy.value || waitingForPaths.value ? 'none' : 'copy'
}

function dropFiles(event: DragEvent) {
  dragDepth.value = 0
  if (busy.value || waitingForPaths.value) return
  error.value = ''
  const files = Array.from(event.dataTransfer?.files ?? []) as LocalFile[]
  if (!files.length) return
  const supported = files.filter(file => filterSupportedFiles([file.name]).length > 0)
  if (!supported.length) {
    error.value = '请拖入 PDF 文件。'
    return
  }
  const paths = supported.map(file => file.pywebviewFullPath || file.path || '')
  if (paths.every(path => /^(?:[a-zA-Z]:[\\/]|\\\\|\/)/.test(path))) {
    void addTask(paths)
    return
  }
  if (!window.pywebview?.api) {
    error.value = '请在 PDF Parser 桌面程序中拖入文件，以获取完整路径。'
    return
  }
  waitingForPaths.value = true
  dropTimeout = window.setTimeout(() => {
    waitingForPaths.value = false
    error.value = '无法读取拖入文件的完整路径，请重试或点击“添加任务”选择文件。'
  }, 5000)
}

function receivePaths(event: Event) {
  if (!waitingForPaths.value) return
  window.clearTimeout(dropTimeout)
  waitingForPaths.value = false
  const detail: unknown = (event as CustomEvent).detail
  const paths = Array.isArray(detail) ? filterSupportedFiles(detail.filter((path): path is string => typeof path === 'string')) : []
  if (!paths.length) {
    error.value = '无法读取拖入文件的完整路径，请重新选择文件。'
    return
  }
  void addTask(paths)
}

onMounted(() => window.addEventListener('pdfparser-files-dropped', receivePaths))
onUnmounted(() => {
  window.removeEventListener('pdfparser-files-dropped', receivePaths)
  window.clearTimeout(dropTimeout)
})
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
      @dragleave.prevent="dragDepth = Math.max(0, dragDepth - 1)"
      @drop.prevent="dropFiles"
    >
      <i class="bi bi-plus-lg add-task-icon" aria-hidden="true"></i>
      <span class="add-task-label">添加任务</span>
      <span class="text-secondary mt-2">{{ waitingForPaths ? '正在读取文件路径…' : '点击添加，或将 PDF 文件拖放到这里' }}</span>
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
