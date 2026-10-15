<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useEventListener, useFileDialog, useIntervalFn } from '@vueuse/core'
import icon from '../assets/icon.svg'

type Mode = 'existing' | 'install'
type Phase = 'idle' | 'checking' | 'downloading' | 'cancelling' | 'cancelled' | 'ready' | 'error'
type Drive = { path: string; free: number; total: number; available: boolean }
type Directory = { path: string; parent: string; free: number; folders: { name: string; path: string }[] }
type Status = { phase: Phase; message: string; percent: number; downloaded: number; total: number; path: string; error: string }
type Api = {
  get_initial_state(): Promise<{ existing: string; suggested: string; storage_dir: string; home: string; drives: Drive[] }>
  get_status(): Promise<Status>
  get_drives(): Promise<Drive[]>
  list_directory(path: string, installing: boolean): Promise<Directory>
  create_directory(parent: string, name: string, installing: boolean): Promise<Directory>
  start(mode: Mode, path: string, storagePath: string): Promise<Status>
  cancel(): Promise<Status>
  confirm(): Promise<boolean>
}

const mode = ref<Mode>('existing')
const existingPath = ref('')
const installPath = ref('')
const storagePath = ref('')
const selectedPath = computed({
  get: () => mode.value === 'existing' ? existingPath.value : installPath.value,
  set: (value: string) => { if (mode.value === 'existing') existingPath.value = value; else installPath.value = value },
})
const status = ref<Status>({ phase: 'idle', message: '', percent: 0, downloaded: 0, total: 0, path: '', error: '' })
const busy = computed(() => ['checking', 'downloading', 'cancelling'].includes(status.value.phase))
const ready = computed(() => status.value.phase === 'ready')
const connected = ref(false)
const loading = ref(true)
const submitting = ref(false)
const error = ref('')
const drives = ref<Drive[]>([])
const home = ref('')
let api: Api | undefined
let connecting = false
let polling = false
let bridgeTimer: ReturnType<typeof setTimeout> | undefined

function messageOf(value: unknown): string {
  if (value instanceof Error) return value.message
  if (value && typeof value === 'object' && 'message' in value) return String(value.message)
  return String(value)
}

function size(value: number): string {
  return value >= 1024 ** 3 ? `${(value / 1024 ** 3).toFixed(1)} GB` : `${(value / 1024 ** 2).toFixed(1)} MB`
}

async function connect() {
  const bridge = (window as Window & { pywebview?: { api: Api } }).pywebview?.api
  if (!bridge || connecting || connected.value) return
  connecting = true
  clearTimeout(bridgeTimer)
  error.value = ''
  loading.value = true
  try {
    const initial = await bridge.get_initial_state()
    api = bridge
    existingPath.value = initial.existing
    installPath.value = initial.suggested
    storagePath.value = initial.storage_dir
    home.value = initial.home
    drives.value = initial.drives
    mode.value = initial.existing ? 'existing' : 'install'
    connected.value = true
    resume()
  } catch (cause) { error.value = messageOf(cause) }
  finally { connecting = false; loading.value = false }
}

const { pause, resume } = useIntervalFn(async () => {
  if (!api || polling || !busy.value) return
  polling = true
  try { status.value = await api.get_status() }
  catch (cause) { error.value = messageOf(cause) }
  finally { polling = false }
}, 500, { immediate: false })

useEventListener(window, 'pywebviewready', connect)
onMounted(() => {
  bridgeTimer = setTimeout(() => {
    if (!connected.value && !connecting) {
      loading.value = false
      error.value = '未连接到桌面程序，请从主程序打开配置窗口。'
    }
  }, 15000)
  void connect()
})
onUnmounted(() => { clearTimeout(bridgeTimer); pause() })

async function start() {
  if (!api || submitting.value) return
  submitting.value = true
  error.value = ''
  try { status.value = await api.start(mode.value, selectedPath.value, storagePath.value) }
  catch (cause) { error.value = messageOf(cause) }
  finally { submitting.value = false }
}

async function cancel() {
  if (!api) return
  try { status.value = await api.cancel() }
  catch (cause) { error.value = messageOf(cause) }
}

async function confirm() {
  if (!api || submitting.value) return
  submitting.value = true
  error.value = ''
  try { await api.confirm() }
  catch (cause) { error.value = messageOf(cause); submitting.value = false }
}

const folderInput = document.createElement('input')
// The bridge-backed picker provides absolute paths, empty folders and disk capacity.
const { open: openFileDialog } = useFileDialog({ input: folderInput, directory: true, multiple: false })
useEventListener(folderInput, 'click', (event) => { event.preventDefault(); void openDirectoryBrowser() })
const directoryDialog = ref<HTMLDialogElement>()
const directory = ref<Directory>()
const directoryPath = ref('')
const folderName = ref('')
const folderError = ref('')
const folderLoading = ref(false)
const creating = ref(false)
const newFolderInput = ref<HTMLInputElement>()
const directoryTarget = ref<'mineru' | 'storage'>('mineru')
const choosingInstallDirectory = computed(() => directoryTarget.value === 'mineru' && mode.value === 'install')

function browseDirectory(target: 'mineru' | 'storage') {
  directoryTarget.value = target
  openFileDialog()
}

async function navigate(path: string) {
  if (!api || folderLoading.value) return
  folderLoading.value = true
  folderError.value = ''
  directory.value = undefined
  try {
    const result = await api.list_directory(path, choosingInstallDirectory.value)
    directory.value = result
    directoryPath.value = result.path
    creating.value = false
    folderName.value = ''
  } catch (cause) { folderError.value = messageOf(cause) }
  finally { folderLoading.value = false }
}

async function openDirectoryBrowser() {
  if (!api) return
  folderError.value = ''
  directory.value = undefined
  directoryPath.value = ''
  creating.value = false
  directoryDialog.value?.showModal()
  try {
    drives.value = await api.get_drives()
    const path = (directoryTarget.value === 'storage' ? storagePath.value : selectedPath.value) || home.value
    const drive = drives.value.find(item => path.toLowerCase().startsWith(item.path.toLowerCase()))
    if (!choosingInstallDirectory.value || drive?.available) await navigate(path)
    if (!directory.value && path !== home.value) {
      const homeDrive = drives.value.find(item => home.value.toLowerCase().startsWith(item.path.toLowerCase()))
      if (!choosingInstallDirectory.value || homeDrive?.available) await navigate(home.value)
    }
  } catch (cause) { folderError.value = messageOf(cause) }
}

async function beginCreateFolder() {
  creating.value = true
  await nextTick()
  newFolderInput.value?.focus()
}

async function createFolder() {
  if (!api || !directory.value || !folderName.value.trim() || folderLoading.value) return
  folderLoading.value = true
  folderError.value = ''
  try {
    const result = await api.create_directory(directory.value.path, folderName.value.trim(), choosingInstallDirectory.value)
    directory.value = result
    directoryPath.value = result.path
    folderName.value = ''
    creating.value = false
  } catch (cause) { folderError.value = messageOf(cause) }
  finally { folderLoading.value = false }
}

function selectDirectory() {
  if (!directory.value || folderLoading.value) return
  if (directoryTarget.value === 'storage') storagePath.value = directory.value.path
  else selectedPath.value = directory.value.path
  error.value = ''
  directoryDialog.value?.close()
}
</script>

<template>
  <main class="setup-shell">
    <header class="setup-header border-bottom">
      <img :src="icon" width="36" height="36" alt="PDF Parser" />
      <div><strong>PDF Parser</strong><div class="small text-secondary">首次配置</div></div>
      <span class="badge text-bg-light border ms-auto">MinerU 4</span>
    </header>
    <section class="setup-body">
      <h1 class="h4 mb-4">配置解析中间文件存储路径</h1>
      <div v-if="loading" class="d-flex align-items-center gap-2 text-secondary py-4" role="status">
        <span class="spinner-border spinner-border-sm" aria-hidden="true"></span>正在查找本地安装...
      </div>
      <template v-else>
        <fieldset :disabled="!connected || busy || ready || submitting" class="mb-4 pb-4 border-bottom">
          <label for="storage-path" class="form-label">解析中间文件存储目录</label>
          <div class="input-group path-input">
            <input id="storage-path" v-model="storagePath" class="form-control" type="text" spellcheck="false" autocomplete="off" />
            <button class="btn btn-outline-secondary" type="button" @click="browseDirectory('storage')"><i class="bi bi-folder2-open me-2" aria-hidden="true"></i>浏览</button>
          </div>
          <div class="small text-secondary mt-2">用于存放解析生成的中间文件和图片缓存，请选择可写入的目录。</div>
        </fieldset>
        <h2 class="h4 mb-4">配置 MinerU</h2>
        <fieldset :disabled="!connected || busy || ready || submitting" class="mb-4">
          <legend class="small text-secondary mb-3">安装方式</legend>
          <div class="mode-options border rounded">
            <label class="mode-option form-check m-0" :class="{ selected: mode === 'existing' }">
              <input v-model="mode" class="form-check-input" type="radio" value="existing" name="install-mode" />
              <span class="form-check-label">使用已安装的 MinerU</span>
            </label>
            <label class="mode-option form-check m-0 border-top" :class="{ selected: mode === 'install' }">
              <input v-model="mode" class="form-check-input" type="radio" value="install" name="install-mode" />
              <span class="form-check-label">全新安装 MinerU</span>
              <span class="small text-secondary ms-auto">ModelScope</span>
            </label>
          </div>
          <label for="mineru-path" class="form-label mt-4">{{ mode === 'existing' ? 'MinerU 安装目录' : '安装到' }}</label>
          <div class="input-group path-input">
            <input id="mineru-path" v-model="selectedPath" class="form-control" type="text" spellcheck="false" autocomplete="off" />
            <button class="btn btn-outline-secondary" type="button" @click="browseDirectory('mineru')"><i class="bi bi-folder2-open me-2" aria-hidden="true"></i>浏览</button>
          </div>
          <div v-if="mode === 'install'" class="small text-secondary mt-2">磁盘可用空间至少 10 GB</div>
        </fieldset>
        <div v-if="error || status.error" class="alert alert-danger error-message" role="alert"><i class="bi bi-exclamation-circle me-2" aria-hidden="true"></i>{{ error || status.error }}</div>
        <button v-if="!connected && !loading" class="btn btn-outline-secondary" @click="connect"><i class="bi bi-arrow-clockwise me-2" aria-hidden="true"></i>重试连接</button>
        <section v-if="busy || ready || status.phase === 'cancelled'" class="status-section border-top pt-4" aria-live="polite">
          <div class="d-flex align-items-center gap-2 mb-3">
            <i v-if="ready" class="bi bi-check-circle-fill text-success" aria-hidden="true"></i>
            <span v-else-if="busy" class="spinner-border spinner-border-sm text-primary" aria-hidden="true"></span>
            <strong class="status-message">{{ status.message }}</strong>
            <span v-if="status.total || ready" class="ms-auto text-secondary progress-number">{{ status.percent }}%</span>
          </div>
          <div v-if="status.total || ready" class="progress" role="progressbar" aria-label="MinerU 下载进度" :aria-valuenow="status.percent" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-bar" :class="{ 'bg-success': ready }" :style="{ width: `${status.percent}%` }"></div>
          </div>
          <div v-if="status.total && !ready" class="small text-secondary mt-2">{{ size(status.downloaded) }} / {{ size(status.total) }}</div>
          <div v-if="ready" class="small text-secondary mt-2 selected-path">{{ status.path }}</div>
        </section>
      </template>
    </section>
    <footer class="setup-footer border-top">
      <span class="small text-secondary">{{ ready ? '配置已就绪' : '存储目录与本地模型' }}</span>
      <button v-if="busy" class="btn btn-outline-secondary ms-auto" :disabled="status.phase === 'cancelling'" @click="cancel"><i class="bi bi-x-lg me-2" aria-hidden="true"></i>{{ status.phase === 'cancelling' ? '正在取消' : '取消下载' }}</button>
      <button v-else-if="ready" class="btn btn-primary ms-auto" :disabled="submitting" @click="confirm"><i class="bi bi-check-lg me-2" aria-hidden="true"></i>确定</button>
      <button v-else class="btn btn-primary ms-auto" :disabled="!connected || loading || submitting || !selectedPath.trim() || !storagePath.trim()" @click="start"><i :class="mode === 'existing' ? 'bi bi-folder-check' : 'bi bi-download'" class="me-2" aria-hidden="true"></i>{{ mode === 'existing' ? '保存配置' : '下载安装' }}</button>
    </footer>
    <dialog ref="directoryDialog" class="directory-dialog" aria-labelledby="directory-title">
      <div class="modal-content">
        <div class="modal-header">
          <h2 id="directory-title" class="modal-title fs-5">{{ directoryTarget === 'storage' ? '选择解析中间文件存储目录' : `选择${mode === 'install' ? '安装' : 'MinerU'}目录` }}</h2>
          <button class="btn-close" aria-label="关闭目录选择" title="关闭" @click="directoryDialog?.close()"></button>
        </div>
        <div class="modal-body">
          <div class="drive-list mb-3">
            <button v-for="drive in drives" :key="drive.path" class="btn btn-outline-secondary drive-button" :class="{ active: directory?.path.toLowerCase().startsWith(drive.path.toLowerCase()) }" :disabled="folderLoading || !drive.total || (choosingInstallDirectory && !drive.available)" @click="navigate(drive.path)">
              <i class="bi bi-hdd" aria-hidden="true"></i><span><strong>{{ drive.path }}</strong><span class="d-block small">{{ drive.total ? `可用 ${size(drive.free)}` : '不可用' }}</span><span v-if="choosingInstallDirectory && drive.total && !drive.available" class="d-block small">空间不足 10 GB</span></span>
            </button>
          </div>
          <form class="input-group mb-3" @submit.prevent="navigate(directoryPath)">
            <button class="btn btn-outline-secondary" type="button" title="上一级" aria-label="上一级" :disabled="folderLoading || !directory || directory.path === directory.parent" @click="directory && navigate(directory.parent)"><i class="bi bi-arrow-up" aria-hidden="true"></i></button>
            <input v-model="directoryPath" class="form-control" aria-label="当前目录" spellcheck="false" :disabled="folderLoading" />
            <button class="btn btn-outline-secondary" type="submit" title="打开目录" aria-label="打开目录" :disabled="folderLoading || !directoryPath"><i class="bi bi-arrow-right" aria-hidden="true"></i></button>
          </form>
          <div v-if="folderError" class="alert alert-danger small error-message" role="alert">{{ folderError }}</div>
          <div class="folder-list border rounded" :aria-busy="folderLoading">
            <div v-if="folderLoading" class="text-secondary p-3" role="status"><span class="spinner-border spinner-border-sm me-2"></span>正在读取目录...</div>
            <template v-else-if="directory">
              <button v-for="folder in directory.folders" :key="folder.path" type="button" class="folder-row btn text-start" @click="navigate(folder.path)"><i class="bi bi-folder me-2 text-warning" aria-hidden="true"></i><span>{{ folder.name }}</span><i class="bi bi-chevron-right ms-auto text-secondary" aria-hidden="true"></i></button>
              <div v-if="!directory.folders.length" class="p-3 text-secondary small">此目录下没有子文件夹</div>
            </template>
            <div v-else class="p-3 text-secondary small">请选择磁盘</div>
          </div>
          <form v-if="creating" class="input-group mt-3" @submit.prevent="createFolder">
            <input ref="newFolderInput" v-model="folderName" class="form-control" aria-label="新文件夹名称" placeholder="新文件夹名称" :disabled="folderLoading" />
            <button class="btn btn-outline-primary" :disabled="folderLoading || !folderName.trim()"><i class="bi bi-plus-lg me-1" aria-hidden="true"></i>创建</button>
          </form>
        </div>
        <div class="modal-footer">
          <button class="btn btn-outline-secondary me-auto" :disabled="!directory || folderLoading" @click="beginCreateFolder"><i class="bi bi-folder-plus me-2" aria-hidden="true"></i>新建文件夹</button>
          <button class="btn btn-primary" :disabled="!directory || folderLoading" @click="selectDirectory"><i class="bi bi-check-lg me-2" aria-hidden="true"></i>选择此目录</button>
        </div>
      </div>
    </dialog>
  </main>
</template>

<style scoped>
.setup-shell { height: 100dvh; display: flex; flex-direction: column; overflow: hidden; background: #fff; color: #25282b; letter-spacing: 0; }
.setup-header { display: flex; align-items: center; gap: 12px; padding: 18px 28px; flex-shrink: 0; }
.setup-body { width: 100%; max-width: 740px; margin: 0 auto; padding: 24px 28px; flex: 1; min-height: 0; overflow-y: auto; }
.setup-footer { display: flex; align-items: center; gap: 12px; padding: 16px 28px; background: #f7f8fa; flex-shrink: 0; }
.setup-footer .btn { min-width: 120px; }
.mode-option { display: flex; align-items: center; gap: 12px; padding: 16px; min-height: 58px; cursor: pointer; }
.mode-option .form-check-input { float: none; flex: 0 0 auto; margin: 0; }
.mode-option.selected { background: #f0f6ff; }
.mode-option .form-check-label { font-weight: 500; }
.mode-options { overflow: hidden; }
fieldset:disabled .mode-option { cursor: default; }
.path-input input { min-width: 0; }
.progress { height: 8px; }
.progress-number { font-variant-numeric: tabular-nums; flex-shrink: 0; }
.status-message, .error-message, .selected-path { overflow-wrap: anywhere; }
.status-message { font-size: 14px; min-width: 0; }
.directory-dialog { border: 0; border-radius: 8px; padding: 0; width: min(680px, calc(100% - 24px)); max-height: calc(100vh - 32px); overflow-y: auto; color: inherit; }
.directory-dialog::backdrop { background: rgb(0 0 0 / 35%); }
.directory-dialog .modal-content { border: 0; max-height: calc(100dvh - 32px); }
.directory-dialog .modal-header, .directory-dialog .modal-body, .directory-dialog .modal-footer { padding: 16px; }
.directory-dialog .modal-header { border-bottom: 1px solid var(--bs-border-color); }
.directory-dialog .modal-body { overflow-y: auto; min-height: 0; }
.directory-dialog .modal-footer { border-top: 1px solid var(--bs-border-color); gap: 8px; flex-shrink: 0; }
.drive-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; }
.drive-button { display: flex; align-items: center; gap: 10px; text-align: left; min-height: 68px; font-size: 13px; }
.drive-button span { min-width: 0; overflow-wrap: anywhere; }
.drive-button:disabled { background: #f0f0f0; color: #686868; opacity: 0.8; }
.folder-list { height: 220px; overflow-y: auto; }
.folder-row { width: 100%; display: flex; align-items: center; border-radius: 0; font-size: 14px; }
.folder-row:hover, .folder-row:focus-visible { background: #edf3fa; }
.folder-row span { min-width: 0; overflow-wrap: anywhere; }
.folder-row i { flex-shrink: 0; }
@media (max-width: 580px) {
  .setup-header { padding: 16px; }
  .setup-body { padding: 24px 16px; }
  .setup-footer { padding: 16px; }
  .mode-option { flex-wrap: wrap; gap: 10px; padding: 14px 12px; }
  .mode-option .text-secondary { font-size: 11px; }
  .directory-dialog .modal-footer { gap: 8px; }
  .directory-dialog .modal-footer .btn { margin: 0; font-size: 13px; }
}
</style>
