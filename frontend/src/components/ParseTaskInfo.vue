<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import type { Task } from '../stores/taskstore'
import { parseTaskModify } from '../api/taskapi'
import { getBridge } from '../api/bridge'
import { parseOutputFormats } from '../api/ApiFormat'

const props = defineProps<{ task: Task; status: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const targetPath = ref(props.task.targetPath)
const option = ref(props.task.option)
const busy = ref(false)
const error = ref('')
const editable = computed(() => props.status.toLowerCase() === 'waiting')
const outputExtensions = parseOutputFormats.map(({ extension }) => `.${extension}`)
watch(() => props.task, task => {
  targetPath.value = task.targetPath
  option.value = task.option
}, { deep: true })
onMounted(() => dialog.value?.showModal())

async function browse() {
  error.value = ''
  busy.value = true
  try {
    const path = await getBridge().select_target_file(targetPath.value)
    if (path) targetPath.value = path
  } catch (cause) { error.value = String(cause) }
  finally { busy.value = false }
}

async function confirm() {
  if (!editable.value) return emit('close')
  const target = targetPath.value.toLowerCase()
  if (!outputExtensions.some(extension => target.endsWith(extension))) {
    error.value = `请选择以下格式的目标文件（${outputExtensions.join('、')}）。`
    return
  }
  busy.value = true
  error.value = ''
  try {
    await parseTaskModify({
      id: props.task.id, sourcefile: props.task.sourcePath,
      targetfile: targetPath.value, option: option.value
    })
    emit('close')
  } catch (cause) { error.value = String(cause) }
  finally { busy.value = false }
}
</script>
<template>
  <dialog ref="dialog" class="task-dialog border-0 rounded shadow" @cancel.prevent="!busy && emit('close')">
    <form @submit.prevent="confirm">
      <h2 class="h5 mb-4">{{ editable ? '编辑任务' : '任务属性' }}</h2>
      <div class="mb-3">
        <div class="form-label">源文件</div>
        <div class="text-break">{{ task.sourcePath || '暂无源文件路径' }}</div>
      </div>
      <div class="mb-3">
        <label v-if="editable" class="form-label" :for="`target-${task.id}`">目标文件</label>
        <div v-else class="form-label">目标文件</div>
        <div v-if="editable" class="input-group">
          <input :id="`target-${task.id}`" :value="targetPath" class="form-control" readonly />
          <button type="button" class="btn btn-outline-primary" :disabled="busy" @click="browse">浏览目录</button>
        </div>
        <div v-else class="text-break">{{ task.targetPath }}</div>
      </div>
      <fieldset class="mb-3">
        <legend class="fs-6">解析选项</legend>
        <div v-if="editable" class="d-flex gap-4">
          <label v-for="value in ['standard', 'advanced']" :key="value" class="form-check">
            <input v-model="option" class="form-check-input" type="radio" :name="`dialog-option-${task.id}`" :value="value" :disabled="busy" />
            <span class="form-check-label">{{ value === 'standard' ? 'Standard' : 'Advanced' }}</span>
          </label>
        </div>
        <div v-else>{{ task.option === 'advanced' ? 'Advanced' : 'Standard' }}</div>
      </fieldset>
      <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
      <div class="d-flex justify-content-end gap-2">
        <button type="button" class="btn btn-secondary" :disabled="busy" @click="emit('close')">取消</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">确定</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.task-dialog { width: min(680px, calc(100% - 32px)); max-height: calc(100vh - 32px); padding: 24px; }
.task-dialog::backdrop { background: rgb(0 0 0 / 40%); }
</style>
