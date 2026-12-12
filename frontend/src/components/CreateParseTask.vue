<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { filterSupportedFiles, newTaskFormatSupport, parseOutputFormats } from '../api/ApiFormat.ts'
import { getBridge } from '../api/bridge'

type LocalFile = File & {
  path?: string
  pywebviewFullPath?: string
}

type OutputFormat = typeof parseOutputFormats[number]
type OutputSelection = OutputFormat & { enabled: boolean; directory: string }
type PendingFile = { path: string; outputName: string }

export type CreateParseTaskResult = {
  files: PendingFile[]
  option: string
  outputs: Array<{
    extension: OutputFormat['extension']
    directory: string
  }>
}

const props = defineProps<{
  initialFiles: string[]
  defaultOption: string
  submit: (result: CreateParseTaskResult) => Promise<void>
}>()

const emit = defineEmits<{
  confirm: []
  cancel: []
}>()

const dialog = ref<HTMLDialogElement>()
const files = ref<PendingFile[]>([])
const option = ref(props.defaultOption === 'advanced' ? 'advanced' : 'standard')
const outputFormats = ref<OutputSelection[]>(parseOutputFormats.map(format => ({
  ...format,
  enabled: false,
  directory: '',
})))
const dragging = ref(false)
const waitingForPaths = ref(false)
const dropError = ref('')
const directoryLoading = ref(false)
const directoryError = ref('')
const submitting = ref(false)
const submissionError = ref('')
let dropTimeout: number | undefined

const assetIcons = import.meta.glob('../assets/*.svg', {
  eager: true,
  import: 'default',
  query: '?url'
}) as Record<string, string>

const enabledOutputs = computed(() => outputFormats.value.filter(format => format.enabled))
const nameErrors = computed(() => {
  const counts = new Map<string, number>()
  for (const { outputName } of files.value) {
    const key = outputName.toLowerCase()
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return files.value.map(({ outputName }) => {
    if (!outputName.trim()) return '请输入导出文件名。'
    if (/[<>:"/\\|?*\u0000-\u001f]/.test(outputName) || /^(?:CON|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]) *(?:\.|$)/i.test(outputName)) {
      return '此文件名包含 Windows 不支持的字符或保留名称。'
    }
    if ((counts.get(outputName.toLowerCase()) ?? 0) > 1) return '同一批任务的导出文件名不能重复。'
    return ''
  })
})
const canConfirm = computed(() =>
  !submitting.value && !directoryLoading.value && !waitingForPaths.value && files.value.length > 0 &&
  nameErrors.value.every(error => !error) &&
  enabledOutputs.value.length > 0 && enabledOutputs.value.every(format => format.directory.trim()),
)

function extensionOf(path: string): string {
  return path.split('.').pop()?.toLowerCase() ?? ''
}

function fileNameOf(path: string): string {
  return path.split(/[\\/]/).pop() ?? path
}

function iconOf(path: string): string {
  return assetIcons[`../assets/${extensionOf(path)}.svg`] ?? assetIcons['../assets/icon.svg']
}

function isAbsolutePath(path: string): boolean {
  return /^(?:[a-zA-Z]:[\\/]|\\\\|\/)/.test(path)
}

function addPaths(paths: string[]) {
  const supported = filterSupportedFiles(paths.filter(isAbsolutePath))
  const existingPaths = new Set(files.value.map(file => file.path))
  for (const path of new Set(supported)) {
    if (existingPaths.has(path)) continue
    const name = fileNameOf(path)
    const lastDot = name.lastIndexOf('.')
    files.value.push({ path, outputName: lastDot > 0 ? name.slice(0, lastDot) : name })
  }
}

function pathOf(file: File): string {
  const localFile = file as LocalFile
  return localFile.pywebviewFullPath || localFile.path || ''
}

async function chooseFiles() {
  const selectedFiles = await pywebview?.api.select_source_files()
  if (selectedFiles) addPaths(selectedFiles)
}

async function browseDirectory(output: OutputSelection) {
  if (directoryLoading.value) return
  directoryLoading.value = true
  directoryError.value = ''
  try {
    const selected = await getBridge().select_directory(output.directory.trim())
    if (selected) output.directory = selected
  } catch (cause) {
    directoryError.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    directoryLoading.value = false
  }
}

function addDroppedFiles(event: DragEvent) {
  dragging.value = false
  if (waitingForPaths.value) return
  dropError.value = ''
  const droppedFiles = Array.from(event.dataTransfer?.files ?? [])
  const supported = droppedFiles.filter(file => filterSupportedFiles([file.name]).length > 0)
  if (!supported.length) return
  const paths = supported.map(pathOf)
  if (paths.every(isAbsolutePath)) {
    addPaths(paths)
    return
  }
  if (!window.pywebview?.api) {
    dropError.value = '请在 PDF Parser 桌面程序中拖入文件，以获取完整路径。'
    return
  }
  waitingForPaths.value = true
  dropTimeout = window.setTimeout(() => {
    waitingForPaths.value = false
    dropError.value = '无法读取拖入文件的完整路径，请重试或使用“添加任务”选择文件。'
  }, 5000)
}

function receiveDroppedPaths(event: Event) {
  if (!waitingForPaths.value) return
  window.clearTimeout(dropTimeout)
  waitingForPaths.value = false
  const detail: unknown = (event as CustomEvent).detail
  const paths = Array.isArray(detail)
    ? filterSupportedFiles(detail.filter((path): path is string => typeof path === 'string' && isAbsolutePath(path)))
    : []
  if (!paths.length) {
    dropError.value = '无法读取拖入文件的完整路径，请重新选择文件。'
    return
  }
  addPaths(paths)
}

function removeFile(path: string) {
  files.value = files.value.filter(file => file.path !== path)
}

function cancel() {
  if (submitting.value) return
  dialog.value?.close()
  emit('cancel')
}

async function confirm() {
  if (!canConfirm.value) return
  const outputs = enabledOutputs.value.map(({ extension, directory }) => ({
    extension,
    directory: directory.trim(),
  }))
  submitting.value = true
  submissionError.value = ''
  try {
    await props.submit({ files: files.value, option: option.value, outputs })
    dialog.value?.close()
    emit('confirm')
  } catch (cause) {
    submissionError.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  window.addEventListener('pdfparser-files-dropped', receiveDroppedPaths)
  addPaths(props.initialFiles)
  await nextTick()
  dialog.value?.showModal()
})

onUnmounted(() => {
  window.removeEventListener('pdfparser-files-dropped', receiveDroppedPaths)
  window.clearTimeout(dropTimeout)
})
</script>

<template>
  <dialog
    ref="dialog"
    class="create-task-dialog"
    aria-labelledby="create-task-title"
    @cancel.self.prevent="cancel"
  >
    <form class="modal-content" @submit.prevent="confirm">
      <div class="modal-header">
        <h2 id="create-task-title" class="modal-title fs-5">新建解析任务</h2>
        <button class="btn-close" type="button" aria-label="关闭" :disabled="submitting" @click="cancel"></button>
      </div>

      <div class="modal-body" :inert="submitting">
        <section>
          <div class="d-flex align-items-center mb-2">
            <h3 class="h6 mb-0">待解析文件</h3>
            <button class="btn btn-sm btn-primary ms-auto" type="button" @click="chooseFiles">
              <i class="bi bi-plus-lg me-1" aria-hidden="true"></i>添加任务
            </button>
          </div>

          <div
            class="file-list border rounded"
            :class="{ dragging }"
            @dragenter.prevent="dragging = true"
            @dragover.prevent="dragging = true"
            @dragleave.prevent="dragging = false"
            @drop.prevent="addDroppedFiles"
          >
            <div v-for="(file, index) in files" :key="file.path" class="file-row">
              <img :src="iconOf(file.path)" width="30" height="30" alt="" />
              <div class="file-info">
                <div class="file-name">{{ fileNameOf(file.path) }}</div>
                <div class="small text-secondary file-path">{{ file.path }}</div>
                <div class="input-group input-group-sm mt-1">
                  <label class="input-group-text" :for="`export-name-${index}`">导出文件名</label>
                  <input
                    :id="`export-name-${index}`"
                    v-model="file.outputName"
                    class="form-control"
                    :class="{ 'is-invalid': nameErrors[index] }"
                    :aria-label="`${fileNameOf(file.path)} 的导出文件名（不含扩展名）`"
                    :aria-invalid="Boolean(nameErrors[index])"
                    :aria-describedby="nameErrors[index] ? `export-name-error-${index}` : undefined"
                    type="text"
                  />
                </div>
                <div v-if="nameErrors[index]" :id="`export-name-error-${index}`" class="invalid-feedback d-block">
                  {{ nameErrors[index] }}
                </div>
              </div>
              <button class="btn btn-sm btn-outline-danger" type="button" title="删除" @click="removeFile(file.path)">
                <i class="bi bi-trash" aria-hidden="true"></i>
                <span class="visually-hidden">删除 {{ fileNameOf(file.path) }}</span>
              </button>
            </div>
          </div>
          <div class="form-text">支持拖放 {{ newTaskFormatSupport.join('、').toUpperCase() }} 文件。扩展名根据所选输出格式添加。</div>
          <div v-if="waitingForPaths" class="form-text" role="status">正在读取文件路径…</div>
          <div v-if="dropError" class="alert alert-danger small mt-2 mb-0" role="alert">{{ dropError }}</div>
        </section>

        <fieldset class="mt-4">
          <legend class="h6">解析选项</legend>
          <div class="d-flex gap-4">
            <label class="form-check">
              <input v-model="option" class="form-check-input" type="radio" name="parse-option" value="standard" />
              <span class="form-check-label">standard</span>
            </label>
            <label class="form-check">
              <input v-model="option" class="form-check-input" type="radio" name="parse-option" value="advanced" />
              <span class="form-check-label">advanced</span>
            </label>
          </div>
        </fieldset>

        <fieldset class="mt-4">
          <legend class="h6">输出格式</legend>
          <div v-for="output in outputFormats" :key="output.extension" class="output-row">
            <label class="form-check output-format">
              <input v-model="output.enabled" class="form-check-input" type="checkbox" />
              <span class="form-check-label">{{ output.label }}</span>
            </label>
            <div class="input-group">
              <input
                v-model="output.directory"
                class="form-control"
                type="text"
                placeholder="输出目录"
                :aria-label="`${output.label} 输出目录`"
                :disabled="!output.enabled"
                :required="output.enabled"
              />
              <button class="btn btn-outline-secondary" type="button" :disabled="!output.enabled || directoryLoading" @click="browseDirectory(output)">浏览</button>
            </div>
          </div>
          <div v-if="directoryError" class="alert alert-danger small mt-2 mb-0" role="alert">{{ directoryError }}</div>
        </fieldset>
        <div v-if="submissionError" class="alert alert-danger small mt-3 mb-0" role="alert">{{ submissionError }}</div>
      </div>

      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" :disabled="submitting" @click="cancel">取消</button>
        <button class="btn btn-primary" type="submit" :disabled="!canConfirm">{{ submitting ? '正在添加…' : '确定' }}</button>
      </div>
    </form>
  </dialog>

</template>

<style scoped>
.create-task-dialog {
  width: min(760px, calc(100% - 32px));
  max-height: calc(100dvh - 32px);
  padding: 0;
  border: 0;
  border-radius: 10px;
  color: inherit;
}

.create-task-dialog::backdrop {
  background: rgb(0 0 0 / 42%);
}

.modal-content {
  max-height: calc(100dvh - 32px);
  border: 0;
}

.modal-header,
.modal-body,
.modal-footer {
  padding: 16px 20px;
}

.modal-body {
  overflow-y: auto;
}

.file-list {
  width: 100%;
  min-height: 180px;
  max-height: 280px;
  overflow-y: auto;
  transition: border-color 0.15s, background-color 0.15s;
}

.file-list.dragging {
  border-color: var(--bs-primary) !important;
  background: var(--bs-primary-bg-subtle);
}

.file-row {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 58px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--bs-border-color);
}

.file-row:last-child {
  border-bottom: 0;
}

.file-info {
  min-width: 0;
  flex: 1;
}

.file-name,
.file-path {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.output-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.output-row + .output-row {
  margin-top: 0.5rem;
}

.output-format {
  width: 110px;
  flex: 0 0 110px;
  margin: 0;
}

@media (max-width: 520px) {
  .output-row {
    align-items: flex-start;
    flex-direction: column;
  }

  .output-format {
    width: auto;
    flex-basis: auto;
  }
}

</style>
