<script setup lang="ts">
import { computed, ref } from 'vue'
import { useParseTaskStore } from '../stores/taskstore'
import { createTask, parseTaskDelete, parseTaskModify, parseTaskStop } from '../api/taskapi'
import { getBridge } from '../api/bridge'
import ParseTaskInfo from './ParseTaskInfo.vue'
import pdfIcon from '../assets/pdf.svg'
import mdIcon from '../assets/md.svg'
import epubIcon from '../assets/epub.svg'
import docxIcon from '../assets/docx.svg'
import texIcon from '../assets/tex.svg'
import fileIcon from '../assets/file.svg'

const outputIcons: Record<string, string> = { MD: mdIcon, EPUB: epubIcon, DOCX: docxIcon, TEX: texIcon }

const props = defineProps<{ ParseTaskStatus: string; ParseTaskId: number }>()
const store = useParseTaskStore()
const status = computed(() => props.ParseTaskStatus.toLowerCase())
const task = computed(() => {
  const tasks = status.value === 'waiting' ? store.taskWaiting : status.value === 'doing' ? store.taskDoing : store.taskDone
  return tasks.find(item => item.id === props.ParseTaskId)
})
const showSource = computed(() => status.value === 'waiting' || status.value === 'doing')
const path = computed(() => (showSource.value ? task.value?.sourcePath : task.value?.targetPath) ?? '')
const filename = computed(() => path.value.split(/[\\/]/).pop())
const targetFormat = computed(() => task.value?.targetPath.match(/\.([^./\\]+)$/)?.[1].toUpperCase() ?? '')
const icon = computed(() => showSource.value ? pdfIcon : (outputIcons[targetFormat.value] ?? fileIcon))
const progress = computed(() => Math.round(Math.min(1, Math.max(0, task.value?.progress ?? 0)) * 100))
const stageLabels: Record<string, string> = {
  prepare: '加载解析模型',
  rasterize: '渲染 PDF 页面',
  layout: '识别页面版面',
  extract: '提取页面内容',
  postprocess: '整理解析结果',
  export: '生成输出文件',
  cpu_recovery: 'CPU 兼容解析',
}
const stageLabel = computed(() => stageLabels[task.value?.stage ?? ''] ?? '解析中')
const showInfo = ref(false)
const busy = ref(false)
const stopping = ref(false)
const error = ref('')

async function run(action: () => Promise<void>) {
  busy.value = true
  error.value = ''
  try { await action() } catch (cause) { error.value = String(cause) }
  finally { busy.value = false }
}

function changeOption(option: string) {
  const current = task.value
  if (!current || busy.value) return
  void run(() => parseTaskModify({ id: current.id, sourcefile: current.sourcePath, targetfile: current.targetPath, option }))
}

function openDirectory() {
  if (task.value) return getBridge().open_target_directory(task.value.targetPath)
  return Promise.resolve()
}

function openFile() {
  if (task.value) return getBridge().open_target_file(task.value.targetPath)
  return Promise.resolve()
}

function createTranslation() {
  const current = task.value
  if (current) void run(() => createTask([current.targetPath], true, current.id))
}

async function stopTask() {
  if (busy.value || stopping.value) return
  stopping.value = true
  error.value = ''
  try {
    await parseTaskStop(props.ParseTaskId)
  } catch (cause) {
    stopping.value = false
    error.value = String(cause)
  }
}
</script>

<template>
  <div v-if="task" class="normalcard container-fluid taskcard rounded-0 shadow-sm border">
    <div class="d-flex align-items-center gap-3 p-2">
      <img :src="icon" alt="" width="42" height="48" />
      <div class="task-main flex-grow-1">
        <div class="d-flex align-items-center gap-2">
          <a v-if="status === 'done'" href="#" class="task-file-link text-truncate d-block flex-grow-1" :title="path" :aria-disabled="busy" @click.prevent="!busy && run(openFile)">{{ filename }}</a>
          <div v-else class="task-filename text-truncate flex-grow-1" :title="path">{{ filename }}</div>
          <span v-if="status === 'doing'" class="small text-secondary d-inline-flex align-items-center gap-1 flex-shrink-0" role="status">
            <span class="spinner-border spinner-border-sm" aria-hidden="true"></span>{{ stageLabel }}
          </span>
        </div>
        <div class="small text-secondary d-flex flex-wrap gap-2 align-items-center mt-1">
          <span>解析选项：</span>
          <template v-if="status === 'waiting'">
            <label v-for="value in ['standard', 'advanced']" :key="value" class="form-check mb-0">
              <input class="form-check-input square-radio" type="radio" :name="'option-' + task.id" :value="value" :checked="task.option === value" :disabled="busy" @change="changeOption(value)" />
              <span>{{ value === 'standard' ? 'Standard' : 'Advanced' }}</span>
            </label>
          </template>
          <span v-else>{{ task.option === 'advanced' ? 'Advanced' : 'Standard' }}</span>
          <span v-if="showSource" class="ms-2">目标格式：{{ targetFormat }}。</span>
        </div>
        <div v-if="status === 'doing'" class="d-flex align-items-center gap-2 mt-2">
          <div class="progress flex-grow-1" role="progressbar" aria-label="解析进度" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-bar" :style="{ width: progress + '%' }"></div>
          </div>
          <span class="small">{{ progress }}%</span>
        </div>
      </div>
      <div class="d-flex gap-2 flex-shrink-0">
        <button v-if="['MD', 'EPUB', 'DOCX'].includes(targetFormat)" class="btn btn-outline-primary action" title="新建翻译任务" aria-label="新建翻译任务" :disabled="busy || stopping" @click="createTranslation"><i class="bi bi-translate"></i></button>
        <button class="btn btn-primary action" :title="status === 'waiting' ? '编辑任务' : '任务属性'" :aria-label="status === 'waiting' ? '编辑任务' : '任务属性'" :disabled="busy" @click="showInfo = true"><i :class="status === 'waiting' ? 'bi bi-pencil-square' : 'bi bi-info-circle'"></i></button>
        <button v-if="status === 'waiting'" class="btn btn-danger action" title="删除任务" aria-label="删除任务" :disabled="busy" @click="run(() => parseTaskDelete(ParseTaskId))"><i class="bi bi-trash"></i></button>
        <button v-if="status === 'doing'" class="btn btn-danger action" :title="stopping ? '正在停止' : '任务停止'" :aria-label="stopping ? '正在停止' : '任务停止'" :aria-busy="stopping" :disabled="busy || stopping" @click="stopTask"><span v-if="stopping" class="spinner-border spinner-border-sm" aria-hidden="true"></span><i v-else class="bi bi-stop-fill"></i></button>
        <button v-if="status === 'done'" class="btn btn-warning text-white action" title="打开目录" aria-label="打开目录" :disabled="busy" @click="run(openDirectory)"><i class="bi bi-folder2-open"></i></button>
      </div>
    </div>
    <div v-if="error" class="alert alert-danger small" role="alert">{{ error }}</div>
    <div v-if="task.error" class="alert alert-danger small" role="alert">解析失败：{{ task.error }}</div>
    <ParseTaskInfo v-if="showInfo" :task="task" :status="status" @close="showInfo = false" />
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
.task-main { min-width: 0; }
.task-filename { min-width: 0; }
.task-file-link { color: inherit; text-decoration: none; }
.task-file-link:hover,
.task-file-link:focus-visible { color: var(--bs-primary); text-decoration: underline; }
.action { width: 38px; height: 38px; padding: 0; }
.square-radio { border-radius: 0.2em; }
.square-radio:checked {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath fill='none' stroke='white' stroke-linecap='round' stroke-linejoin='round' stroke-width='3' d='m4 8 3 3 5-6'/%3E%3C/svg%3E");
}
</style>
