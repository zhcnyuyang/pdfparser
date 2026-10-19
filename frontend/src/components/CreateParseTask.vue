<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { filterSupportedFiles, newTaskFormatSupport } from '../api/ApiFormat.ts'

type LocalFile = File & {
  path?: string
  pywebviewFullPath?: string
}

export type CreateParseTaskResult = {
  files: string[]
  option: string
  outputs: Array<{
    extension: 'epub' | 'md'
    directory: string
  }>
}

const props = defineProps<{
  initialFiles: string[]
  defaultOption: string
}>()

const emit = defineEmits<{
  confirm: [result: CreateParseTaskResult]
  cancel: []
}>()

const dialog = ref<HTMLDialogElement>()
const directoryDialog = ref<HTMLDialogElement>()
const files = ref<string[]>([])
const option = ref(props.defaultOption === 'advanced' ? 'advanced' : 'standard')
const epubEnabled = ref(false)
const markdownEnabled = ref(false)
const epubDirectory = ref('')
const markdownDirectory = ref('')
const dragging = ref(false)
const directoryTarget = ref<'epub' | 'md'>('epub')
const directory = ref<{ path: string; parent: string; folders: { name: string; path: string }[] }>()
const directoryPath = ref('')
const directoryHome = ref('')
const directoryDrives = ref<{ path: string; free: number; total: number }[]>([])
const directoryLoading = ref(false)
const directoryError = ref('')

const assetIcons = import.meta.glob('../assets/*.svg', {
  eager: true,
  import: 'default',
  query: '?url'
}) as Record<string, string>

const canConfirm = computed(() => {
  if (!files.value.length || (!epubEnabled.value && !markdownEnabled.value)) return false
  if (epubEnabled.value && !epubDirectory.value.trim()) return false
  return !markdownEnabled.value || Boolean(markdownDirectory.value.trim())
})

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
  files.value = [...new Set([...files.value, ...supported])]
}

function pathOf(file: File): string {
  const localFile = file as LocalFile
  return localFile.pywebviewFullPath || localFile.path || ''
}

async function chooseFiles() {
  const selectedFiles = await pywebview?.api.select_source_files()
  if (selectedFiles) addPaths(selectedFiles)
}

async function browseDirectory(target: 'epub' | 'md') {
  directoryTarget.value = target
  directoryError.value = ''
  directory.value = undefined
  directoryDialog.value?.showModal()
  try {
    const state = await pywebview?.api.get_directory_browser_state()
    if (!state) throw new Error('目录浏览接口不可用。')
    directoryHome.value = state.home
    directoryDrives.value = state.drives
    const current = target === 'epub' ? epubDirectory.value.trim() : markdownDirectory.value.trim()
    await navigateDirectory(current || state.home)
  } catch (cause) {
    directoryError.value = cause instanceof Error ? cause.message : String(cause)
  }
}

async function navigateDirectory(path: string) {
  if (directoryLoading.value) return
  directoryLoading.value = true
  directoryError.value = ''
  try {
    const result = await pywebview?.api.list_directory(path)
    if (!result) throw new Error('无法读取目录。')
    directory.value = result
    directoryPath.value = result.path
  } catch (cause) {
    directoryError.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    directoryLoading.value = false
  }
}

function selectDirectory() {
  if (!directory.value || directoryLoading.value) return
  if (directoryTarget.value === 'epub') epubDirectory.value = directory.value.path
  else markdownDirectory.value = directory.value.path
  directoryDialog.value?.close()
}

function addDroppedFiles(event: DragEvent) {
  dragging.value = false
  addPaths(Array.from(event.dataTransfer?.files ?? []).map(pathOf))
}

function removeFile(path: string) {
  files.value = files.value.filter(item => item !== path)
}

function cancel() {
  dialog.value?.close()
  emit('cancel')
}

function confirm() {
  if (!canConfirm.value) return
  const outputs: CreateParseTaskResult['outputs'] = []
  if (epubEnabled.value) outputs.push({ extension: 'epub', directory: epubDirectory.value.trim() })
  if (markdownEnabled.value) outputs.push({ extension: 'md', directory: markdownDirectory.value.trim() })
  dialog.value?.close()
  emit('confirm', { files: [...files.value], option: option.value, outputs })
}

onMounted(async () => {
  addPaths(props.initialFiles)
  await nextTick()
  dialog.value?.showModal()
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
        <button class="btn-close" type="button" aria-label="关闭" @click="cancel"></button>
      </div>

      <div class="modal-body">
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
            <div v-for="file in files" :key="file" class="file-row">
              <img :src="iconOf(file)" width="30" height="30" alt="" />
              <div class="file-info">
                <div class="file-name">{{ fileNameOf(file) }}</div>
                <div class="small text-secondary file-path">{{ file }}</div>
              </div>
              <button class="btn btn-sm btn-outline-danger" type="button" title="删除" @click="removeFile(file)">
                <i class="bi bi-trash" aria-hidden="true"></i>
                <span class="visually-hidden">删除 {{ fileNameOf(file) }}</span>
              </button>
            </div>
          </div>
          <div class="form-text">支持拖放文件，仅添加 {{ newTaskFormatSupport.join('、').toUpperCase() }} 格式。</div>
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
          <div class="output-row">
            <label class="form-check output-format">
              <input v-model="epubEnabled" class="form-check-input" type="checkbox" />
              <span class="form-check-label">epub</span>
            </label>
            <div class="input-group">
              <input
                v-model="epubDirectory"
                class="form-control"
                type="text"
                placeholder="输出目录"
                aria-label="EPUB 输出目录"
                :disabled="!epubEnabled"
                :required="epubEnabled"
              />
              <button class="btn btn-outline-secondary" type="button" :disabled="!epubEnabled" @click="browseDirectory('epub')">浏览</button>
            </div>
          </div>
          <div class="output-row mt-2">
            <label class="form-check output-format">
              <input v-model="markdownEnabled" class="form-check-input" type="checkbox" />
              <span class="form-check-label">markdown</span>
            </label>
            <div class="input-group">
              <input
                v-model="markdownDirectory"
                class="form-control"
                type="text"
                placeholder="输出目录"
                aria-label="Markdown 输出目录"
                :disabled="!markdownEnabled"
                :required="markdownEnabled"
              />
              <button class="btn btn-outline-secondary" type="button" :disabled="!markdownEnabled" @click="browseDirectory('md')">浏览</button>
            </div>
          </div>
        </fieldset>
      </div>

      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" @click="cancel">取消</button>
        <button class="btn btn-primary" type="submit" :disabled="!canConfirm">确定</button>
      </div>
    </form>
  </dialog>

  <dialog ref="directoryDialog" class="directory-dialog" aria-labelledby="directory-dialog-title" @cancel.self.prevent="directoryDialog?.close()">
    <div class="modal-content">
      <div class="modal-header">
        <h2 id="directory-dialog-title" class="modal-title fs-5">选择输出目录</h2>
        <button class="btn-close" type="button" aria-label="关闭目录选择" @click="directoryDialog?.close()"></button>
      </div>
      <div class="modal-body">
        <div class="d-flex flex-wrap gap-2 mb-3">
          <button v-for="drive in directoryDrives" :key="drive.path" class="btn btn-outline-secondary" type="button" :disabled="directoryLoading || !drive.total" @click="navigateDirectory(drive.path)">
            <i class="bi bi-hdd me-1" aria-hidden="true"></i>{{ drive.path }}
          </button>
          <button class="btn btn-outline-secondary" type="button" :disabled="directoryLoading || !directoryHome" @click="navigateDirectory(directoryHome)">
            <i class="bi bi-house me-1" aria-hidden="true"></i>主目录
          </button>
        </div>
        <form class="input-group mb-3" @submit.prevent="navigateDirectory(directoryPath)">
          <button class="btn btn-outline-secondary" type="button" title="上一级" :disabled="directoryLoading || !directory || directory.path === directory.parent" @click="directory && navigateDirectory(directory.parent)">
            <i class="bi bi-arrow-up" aria-hidden="true"></i>
          </button>
          <input v-model="directoryPath" class="form-control" aria-label="当前目录" :disabled="directoryLoading" />
          <button class="btn btn-outline-secondary" type="submit" title="打开目录" :disabled="directoryLoading || !directoryPath">
            <i class="bi bi-arrow-right" aria-hidden="true"></i>
          </button>
        </form>
        <div v-if="directoryError" class="alert alert-danger small" role="alert">{{ directoryError }}</div>
        <div class="directory-list border rounded" :aria-busy="directoryLoading">
          <div v-if="directoryLoading" class="p-3 text-secondary" role="status"><span class="spinner-border spinner-border-sm me-2"></span>正在读取目录...</div>
          <template v-else-if="directory">
            <button v-for="folder in directory.folders" :key="folder.path" type="button" class="directory-row btn text-start" @dblclick="navigateDirectory(folder.path)" @click="navigateDirectory(folder.path)">
              <i class="bi bi-folder me-2 text-warning" aria-hidden="true"></i><span>{{ folder.name }}</span><i class="bi bi-chevron-right ms-auto text-secondary" aria-hidden="true"></i>
            </button>
            <div v-if="!directory.folders.length" class="p-3 text-secondary small">此目录下没有子文件夹</div>
          </template>
        </div>
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" @click="directoryDialog?.close()">取消</button>
        <button class="btn btn-primary" type="button" :disabled="!directory || directoryLoading" @click="selectDirectory">选定</button>
      </div>
    </div>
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

.directory-dialog {
  width: min(680px, calc(100% - 32px));
  max-height: calc(100dvh - 32px);
  padding: 0;
  border: 0;
  border-radius: 10px;
  color: inherit;
}

.directory-dialog::backdrop {
  background: rgb(0 0 0 / 28%);
}

.directory-list {
  height: 260px;
  overflow-y: auto;
}

.directory-row {
  display: flex;
  width: 100%;
  align-items: center;
  border-radius: 0;
}

.directory-row:hover,
.directory-row:focus-visible {
  background: var(--bs-secondary-bg);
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
