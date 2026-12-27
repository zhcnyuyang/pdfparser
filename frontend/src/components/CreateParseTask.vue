<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { filterSupportedFiles, newTaskFormatSupport, parseOutputFormats } from '../api/ApiFormat.ts'
import { getBridge } from '../api/bridge'
import TranslationModels from './TranslationModels.vue'
import type { TranslationConfig, TranslationInput } from '../api/translatetaskapi'

type LocalFile = File & {
  path?: string
  pywebviewFullPath?: string
}

type OutputFormat = typeof parseOutputFormats[number]
type OutputSelection = OutputFormat & { enabled: boolean; directory: string }
type PendingFile = { path: string; outputName: string; translate: boolean; translatedName: string }
type TranslationFormat = Exclude<OutputFormat['extension'], 'tex'>

export type CreateParseTaskResult = {
  files: PendingFile[]
  option: string
  outputs: Array<{
    extension: OutputFormat['extension']
    directory: string
  }>
  translation?: Pick<TranslationInput, 'option' | 'config' | 'targlanguage'> & {
    directory: string
    pdfFormat: TranslationFormat
  }
}

const props = defineProps<{
  initialFiles: string[]
  preferTranslation: boolean
  linked: boolean
  defaultOption: string
  submit: (result: CreateParseTaskResult) => Promise<void>
}>()

const emit = defineEmits<{
  confirm: []
  cancel: []
}>()

const dialog = ref<HTMLDialogElement>()
const files = ref<PendingFile[]>([])
const hasPdf = computed(() => files.value.some(file => extensionOf(file.path) === 'pdf'))
const translatingPdf = computed(() => files.value.some(file => file.translate && extensionOf(file.path) === 'pdf'))
const translate = ref(props.preferTranslation)
const translation = ref({
  pdfFormat: 'epub' as TranslationFormat,
  directory: '',
  option: 'BOTH' as TranslationInput['option'],
  targlanguage: '简体中文',
})
const config = ref<TranslationConfig | null>(null)
const translationFormats = parseOutputFormats.filter(format => format.extension !== 'tex')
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

const requiredFormat = computed(() => translatingPdf.value ? translation.value.pdfFormat : undefined)
const enabledOutputs = computed(() => hasPdf.value
  ? outputFormats.value.filter(format => format.enabled || format.extension === requiredFormat.value)
  : [])

watch(requiredFormat, extension => {
  const output = outputFormats.value.find(format => format.extension === extension)
  if (output && !output.enabled) output.directory = ''
})

function nameError(name: string) {
  if (!name.trim()) return '请输入导出文件名。'
  if (/[<>:"/\\|?*\u0000-\u001f]/.test(name) || /^(?:CON|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]) *(?:\.|$)/i.test(name)) {
    return '此文件名包含 Windows 不支持的字符或保留名称。'
  }
  return ''
}

const nameErrors = computed(() => files.value.map(file => ({
  parse: extensionOf(file.path) === 'pdf' ? nameError(file.outputName) : '',
  translation: file.translate ? nameError(file.translatedName) : '',
})))
const canConfirm = computed(() =>
  !submitting.value && !directoryLoading.value && !waitingForPaths.value &&
  (hasPdf.value || files.value.some(file => file.translate)) &&
  nameErrors.value.every(error => !error.parse && !error.translation) &&
  (!hasPdf.value || (enabledOutputs.value.length > 0 && enabledOutputs.value.every(format => format.directory.trim()))) &&
  (!translate.value || (config.value !== null && Boolean(translation.value.directory.trim()))),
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
  const translateNewPdfs = translate.value
  for (const path of new Set(supported)) {
    if (existingPaths.has(path)) continue
    const name = fileNameOf(path)
    const lastDot = name.lastIndexOf('.')
    const outputName = lastDot > 0 ? name.slice(0, lastDot) : name
    const selected = translateNewPdfs || extensionOf(path) !== 'pdf'
    files.value.push({ path, outputName, translate: selected, translatedName: outputName + '_翻译' })
    if (selected) translate.value = true
  }
}

function setAllTranslations() {
  for (const file of files.value) file.translate = translate.value
}

function updateTranslationSelection() {
  translate.value = files.value.some(file => file.translate)
}

function pathOf(file: File): string {
  const localFile = file as LocalFile
  return localFile.pywebviewFullPath || localFile.path || ''
}

async function chooseFiles() {
  dropError.value = ''
  try {
    addPaths(await getBridge().select_source_files())
  } catch (cause) {
    dropError.value = cause instanceof Error ? cause.message : String(cause)
  }
}

async function browseDirectory(output: { directory: string }) {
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
  if (props.linked || waitingForPaths.value) return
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
    dropError.value = '无法读取拖入文件的完整路径，请重试或使用“添加文件”选择文件。'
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
  updateTranslationSelection()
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
    await props.submit({
      files: files.value,
      option: option.value,
      outputs,
      translation: translate.value && config.value
        ? { ...translation.value, directory: translation.value.directory.trim(), config: config.value }
        : undefined,
    })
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
        <h2 id="create-task-title" class="modal-title fs-5">{{ linked ? '新建翻译任务' : '新建任务' }}</h2>
        <button class="btn-close" type="button" aria-label="关闭" :disabled="submitting" @click="cancel"></button>
      </div>

      <div class="modal-body" :inert="submitting">
        <section>
          <div v-if="!linked" class="d-flex align-items-center gap-4 mb-2">
            <label class="form-check mb-0">
              <input class="form-check-input" type="checkbox" :checked="hasPdf" disabled />
              解析
            </label>
            <label class="form-check mb-0">
              <input v-model="translate" class="form-check-input" type="checkbox" @change="setAllTranslations" />
              翻译
            </label>
            <button class="btn btn-sm btn-primary ms-auto" type="button" @click="chooseFiles">
              <i class="bi bi-plus-lg me-1" aria-hidden="true"></i>添加文件
            </button>
          </div>
          <h3 v-else class="h6">关联的解析结果</h3>

          <div
            class="file-list border rounded"
            :class="{ dragging, linked }"
            @dragenter.prevent="dragging = !linked"
            @dragover.prevent="dragging = !linked"
            @dragleave.prevent="dragging = false"
            @drop.prevent="addDroppedFiles"
          >
            <div v-for="(file, index) in files" :key="file.path" class="file-row">
              <img :src="iconOf(file.path)" width="30" height="30" alt="" />
              <div class="file-info">
                <div class="file-name">{{ fileNameOf(file.path) }}</div>
                <div class="small text-secondary file-path">{{ file.path }}</div>
                <div v-if="extensionOf(file.path) === 'pdf'" class="input-group input-group-sm mt-1">
                  <label class="input-group-text" :for="`export-name-${index}`">导出文件名</label>
                  <input
                    :id="`export-name-${index}`"
                    v-model="file.outputName"
                    class="form-control"
                    :class="{ 'is-invalid': nameErrors[index]?.parse }"
                    :aria-label="`${fileNameOf(file.path)} 的导出文件名（不含扩展名）`"
                    :aria-invalid="Boolean(nameErrors[index]?.parse)"
                    :aria-describedby="nameErrors[index]?.parse ? `export-name-error-${index}` : undefined"
                    type="text"
                  />
                </div>
                <div v-if="nameErrors[index]?.parse" :id="`export-name-error-${index}`" class="invalid-feedback d-block">
                  {{ nameErrors[index]?.parse }}
                </div>
                <div v-if="file.translate" class="input-group input-group-sm mt-1">
                  <label class="input-group-text" :for="`translate-name-${index}`">译文文件名</label>
                  <input :id="`translate-name-${index}`" v-model="file.translatedName" class="form-control"
                         :class="{ 'is-invalid': nameErrors[index]?.translation }" type="text" />
                  <span class="input-group-text">.{{ extensionOf(file.path) === 'pdf' ? translation.pdfFormat : extensionOf(file.path) }}</span>
                </div>
                <div v-if="nameErrors[index]?.translation" class="invalid-feedback d-block">{{ nameErrors[index]?.translation }}</div>
              </div>
              <label v-if="!linked" class="form-check mb-0">
                <input v-model="file.translate" type="checkbox" class="form-check-input rounded-circle"
                       :aria-label="`翻译 ${fileNameOf(file.path)}`" @change="updateTranslationSelection" />
                翻译
              </label>
              <button v-if="!linked" class="btn btn-sm btn-outline-danger" type="button" title="删除" @click="removeFile(file.path)">
                <i class="bi bi-trash" aria-hidden="true"></i>
                <span class="visually-hidden">删除 {{ fileNameOf(file.path) }}</span>
              </button>
            </div>
          </div>
          <div v-if="!linked" class="form-text">支持拖放 {{ newTaskFormatSupport.join('、').toUpperCase() }} 文件。PDF 自动解析，其他文件仅在选中翻译后加入队列。</div>
          <div v-if="waitingForPaths" class="form-text" role="status">正在读取文件路径…</div>
          <div v-if="dropError" class="alert alert-danger small mt-2 mb-0" role="alert">{{ dropError }}</div>
        </section>

        <fieldset v-if="hasPdf" class="mt-4">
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

        <fieldset v-if="hasPdf" class="mt-4">
          <legend class="h6">输出格式</legend>
          <div v-for="output in outputFormats" :key="output.extension" class="output-row">
            <label class="form-check output-format">
              <input class="form-check-input" type="checkbox" :checked="enabledOutputs.includes(output)"
                     :disabled="output.extension === requiredFormat" @change="output.enabled = !output.enabled" />
              <span class="form-check-label">{{ output.label }}</span>
            </label>
            <fieldset class="input-group" :disabled="!enabledOutputs.includes(output)">
              <input
                v-model="output.directory"
                class="form-control"
                type="text"
                placeholder="输出目录"
                :aria-label="`${output.label} 输出目录`"
                required
              />
              <button class="btn btn-outline-secondary" type="button" :disabled="directoryLoading" @click="browseDirectory(output)">浏览</button>
            </fieldset>
          </div>
        </fieldset>
        <fieldset v-if="translate" class="mt-4">
          <legend class="h6">翻译选项</legend>
          <div v-if="translatingPdf" class="output-row">
            <label for="pdf-format" class="output-format">PDF 翻译来源</label>
            <select id="pdf-format" v-model="translation.pdfFormat" class="form-select">
              <option v-for="format in translationFormats" :key="format.extension" :value="format.extension">{{ format.label }}</option>
            </select>
          </div>
          <div class="output-row">
            <label for="translate-directory" class="output-format">译文目录</label>
            <div class="input-group">
              <input id="translate-directory" v-model="translation.directory" class="form-control" placeholder="译文输出目录" required />
              <button type="button" class="btn btn-outline-secondary" :disabled="directoryLoading" @click="browseDirectory(translation)">浏览</button>
            </div>
          </div>
          <div class="output-row">
            <label for="target-language" class="output-format">目标语言</label>
            <select id="target-language" v-model="translation.targlanguage" class="form-select">
              <option>简体中文</option>
              <option>繁體中文</option>
              <option>English</option>
            </select>
          </div>
          <div class="output-row">
            <label for="translation-output" class="output-format">译文内容</label>
            <select id="translation-output" v-model="translation.option" class="form-select">
              <option value="BOTH">原文与译文对照</option>
              <option value="TRANSLATEONLY">仅译文</option>
            </select>
          </div>
          <TranslationModels v-model="config" />
        </fieldset>
        <div v-if="directoryError" class="alert alert-danger small mt-2 mb-0" role="alert">{{ directoryError }}</div>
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

.file-list.linked { min-height: 0; }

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
