<script setup lang="ts">
import { computed, ref } from 'vue'
import { deleteTranslation, retryTranslation, type TranslationTask } from '../api/translatetaskapi'
import { getBridge } from '../api/bridge'
import TranslateTaskInfo from './TranslateTaskInfo.vue'
import mdIcon from '../assets/md.svg'
import docxIcon from '../assets/docx.svg'
import epubIcon from '../assets/epub.svg'

const props = defineProps<{ task: TranslationTask }>()
const icons: Record<string, string> = { md: mdIcon, docx: docxIcon, epub: epubIcon }
const icon = computed(() => icons[props.task.targfile.split('.').pop()?.toLowerCase() ?? ''])
const done = computed(() => props.task.status === 'done')
const path = computed(() => done.value ? props.task.targfile : props.task.sourcefile)
const filename = computed(() => path.value.split(/[\\/]/).pop())
const progress = computed(() => Math.round(props.task.progress * 100))
const busy = ref(false)
const error = ref('')
const showInfo = ref(false)

async function run(action: () => Promise<void>) {
  busy.value = true
  error.value = ''
  try { await action() }
  catch (cause) { error.value = String(cause) }
  finally { busy.value = false }
}
</script>

<template>
  <article class="normalcard container-fluid taskcard shadow-sm border">
    <div class="d-flex align-items-center gap-3 p-2">
      <img v-if="icon" :src="icon" alt="" width="42" height="48" />
      <div class="task-main flex-grow-1">
        <div class="d-flex align-items-center gap-2">
          <button v-if="done" class="btn btn-link p-0 text-truncate text-start" :title="path"
                  :disabled="busy" @click="run(() => getBridge().open_target_file(task.targfile))">{{ filename }}</button>
          <span v-else class="text-truncate" :title="path">{{ filename }}</span>
          <span v-if="task.status === 'doing'" class="ms-auto small text-secondary text-nowrap">{{ task.stage }}</span>
          <span v-else-if="!done" class="ms-auto small text-nowrap" :class="task.error ? 'text-danger' : 'text-secondary'">
            {{ task.error ? '翻译失败' : task.status === 'unparsed' ? '等待解析' : '排队中' }}
          </span>
        </div>
        <div class="small text-secondary mt-1">
          {{ task.targlanguage }} · {{ task.option === 'BOTH' ? '原文对照' : '仅译文' }}
          <template v-if="task.config.mode"> · {{ task.config.mode === 'advanced' ? '增强模式' : '标准模式' }}</template>
        </div>
        <div v-if="task.status === 'doing'" class="d-flex align-items-center gap-2 mt-2">
          <div class="progress flex-grow-1" role="progressbar" aria-label="翻译进度" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-bar" :style="{ width: progress + '%' }"></div>
          </div>
          <span class="small">{{ progress }}%</span>
        </div>
      </div>
      <div class="d-flex gap-2 flex-shrink-0">
        <button v-if="task.error && task.config.mode" class="btn btn-outline-primary" :disabled="busy" @click="run(() => retryTranslation(task.id))">重试</button>
        <button class="btn btn-primary" title="任务属性" aria-label="任务属性" @click="showInfo = true"><i class="bi bi-info-circle"></i></button>
        <button v-if="done" class="btn btn-warning text-white" title="打开目录" aria-label="打开目录"
                :disabled="busy" @click="run(() => getBridge().open_target_directory(task.targfile))"><i class="bi bi-folder2-open"></i></button>
        <button v-else-if="task.status !== 'doing'" class="btn btn-danger" title="删除翻译任务" aria-label="删除翻译任务"
                :disabled="busy" @click="run(() => deleteTranslation(task.id))"><i class="bi bi-trash"></i></button>
      </div>
    </div>
    <div v-if="error || task.error" class="alert alert-danger small mb-0 text-break" role="alert">{{ error || task.error }}</div>
    <TranslateTaskInfo v-if="showInfo" :task="task" @close="showInfo = false" />
  </article>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
.task-main { min-width: 0; }
</style>
