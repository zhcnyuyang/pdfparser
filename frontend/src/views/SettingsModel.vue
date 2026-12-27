<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import SectionTitle from '../components/SectionTitle.vue'
import ModelDiscovery from '../components/ModelDiscovery.vue'
import {
  deleteModel, deleteProvider, listProviders, normalizeProviderUrl, saveModel, saveProvider, testModel,
  type Model, type ModelInput, type Provider, type ProviderInput
} from '../api/translatetaskapi'

type Editor =
  | { kind: 'provider'; data: ProviderInput }
  | { kind: 'model'; data: ModelInput }

const providers = ref<Provider[]>([])
const editor = ref<Editor>()
const fetchAfterSave = ref(true)
const discovering = ref<Provider>()
const notice = ref<{ providerId: number; text: string }>()
const dialog = ref<HTMLDialogElement>()
const busy = ref(false)
const testing = ref<number>()
const tested = ref<number>()
const error = ref('')

async function run(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  tested.value = undefined
  try {
    await action()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    busy.value = false
    testing.value = undefined
  }
}

async function refresh() {
  providers.value = await listProviders()
}

onMounted(() => run(refresh))

async function openEditor(draft: Editor) {
  error.value = ''
  editor.value = draft
  await nextTick()
  dialog.value?.showModal()
}

function editProvider(provider?: Provider) {
  fetchAfterSave.value = true
  void openEditor({
    kind: 'provider',
    data: { id: provider?.id, name: provider?.name ?? '', url: provider?.url ?? '', secretkey: '' }
  })
}

async function normalizeUrl(provider: ProviderInput, event: Event) {
  // Clean a pasted URL immediately, and let typed URLs finish before normalizing.
  if (event.type === 'input' && (event as InputEvent).inputType !== 'insertFromPaste') return
  const url = provider.url
  if (!url) return
  try {
    const base = await normalizeProviderUrl(url)
    if (provider.url === url) provider.url = base
  } catch {
    // Keep an unfinished URL editable. Saving runs the same validation.
  }
}

function editModel(provider: Provider, model?: Model) {
  void openEditor({
    kind: 'model',
    data: { id: model?.id, name: model?.name ?? '', interface: model?.interface ?? 'auto', providerid: provider.id }
  })
}

function closeEditor() {
  dialog.value?.close()
  editor.value = undefined
  error.value = ''
}

function save() {
  const draft = editor.value
  if (!draft) return
  void run(async () => {
    let discoverId: number | undefined
    if (draft.kind === 'provider') {
      const id = await saveProvider(draft.data)
      if (!draft.data.id && fetchAfterSave.value) discoverId = id
    } else {
      await saveModel(draft.data)
    }
    closeEditor()
    notice.value = undefined
    await refresh()
    if (discoverId) discovering.value = providers.value.find(provider => provider.id === discoverId)
  })
}

function startDiscovery(provider: Provider) {
  error.value = ''
  notice.value = undefined
  discovering.value = provider
}

function closeDiscovery(message?: string) {
  if (message && discovering.value) notice.value = { providerId: discovering.value.id, text: message }
  discovering.value = undefined
}

function modelsAdded(count: number) {
  closeDiscovery(count ? `已添加 ${count} 个模型。` : '没有需要添加的新模型。')
  void run(refresh)
}

function removeProvider(provider: Provider) {
  if (!window.confirm(`确定删除服务商“${provider.name}”及其模型吗？`)) return
  void run(async () => {
    await deleteProvider(provider.id)
    await refresh()
  })
}

function removeModel(model: Model) {
  if (!window.confirm(`确定删除模型“${model.name}”吗？`)) return
  void run(async () => {
    await deleteModel(model.id)
    await refresh()
  })
}

function testConnection(model: Model) {
  void run(async () => {
    testing.value = model.id
    await testModel(model.id)
    tested.value = model.id
  })
}
</script>

<template>
  <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white breadcrumbbox" id="breadcrumbbox">
    <ol class="breadcrumb">
      <li class="breadcrumb-item"><RouterLink to="/settings">PDF Parser设置</RouterLink></li>
      <li class="breadcrumb-item active" aria-current="page">AI 翻译设置</li>
    </ol>
  </div>
  <div class="container-fluid settings-model-content" id="maincontent">
    <SectionTitle text="AI 翻译设置" color="purple" />
    <div class="d-flex align-items-center flex-wrap gap-2 my-3 w-100">
      <button class="btn btn-primary" :disabled="busy" @click="editProvider()">添加服务商</button>
      <span v-if="!providers.length && !busy && !error" class="text-secondary small">添加 API 服务商后，可以为其配置多个模型。</span>
    </div>
    <div v-if="error && !editor" class="alert alert-danger w-100" role="alert">{{ error }}</div>
    <section v-for="provider in providers" :key="provider.id" class="normalcard container-fluid border shadow-sm p-3 mb-2">
      <header class="d-flex align-items-center flex-wrap gap-2">
        <div class="me-auto text-break">
          <h2 class="h5 mb-1">{{ provider.name }}</h2>
          <div class="small text-secondary">{{ provider.url }}</div>
        </div>
        <button class="btn btn-sm btn-outline-primary" :disabled="busy" @click="startDiscovery(provider)">刷新模型</button>
        <button class="btn btn-sm btn-primary" :disabled="busy" @click="editModel(provider)">添加模型</button>
        <button class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="editProvider(provider)">编辑服务商</button>
        <button class="btn btn-sm btn-outline-danger" :disabled="busy" @click="removeProvider(provider)">删除服务商</button>
      </header>
      <p v-if="notice?.providerId === provider.id" class="small text-secondary mt-2 mb-0" role="status">{{ notice.text }}</p>
      <div v-for="model in provider.models" :key="model.id" class="d-flex align-items-center flex-wrap gap-2 border-top mt-3 pt-3">
        <span class="text-break">{{ model.name }}</span>
        <span class="small text-secondary me-auto">{{ model.interface }}</span>
        <span v-if="tested === model.id" class="small text-success" role="status">连接成功</span>
        <button class="btn btn-sm btn-outline-primary" :disabled="busy" @click="testConnection(model)">
          {{ testing === model.id ? '测试中…' : '测试连接' }}
        </button>
        <button class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="editModel(provider, model)">编辑</button>
        <button class="btn btn-sm btn-outline-danger" :disabled="busy" @click="removeModel(model)">删除</button>
      </div>
    </section>

    <ModelDiscovery v-if="discovering" :provider="discovering" @close="closeDiscovery" @added="modelsAdded" />

    <dialog ref="dialog" class="border-0 rounded shadow p-4" aria-labelledby="editor-title" @cancel.prevent="!busy && closeEditor()">
      <form v-if="editor" @submit.prevent="save">
        <h2 id="editor-title" class="h5 mb-3">{{ editor.data.id ? '编辑' : '添加' }}{{ editor.kind === 'provider' ? '服务商' : '模型' }}</h2>
        <fieldset :disabled="busy">
          <template v-if="editor.kind === 'provider'">
            <label class="form-label" for="provider-name">服务商名称</label>
            <input id="provider-name" v-model.trim="editor.data.name" class="form-control mb-3" required autofocus />
            <label class="form-label" for="provider-url">API 地址</label>
            <input id="provider-url" v-model.trim="editor.data.url" type="text" inputmode="url" class="form-control"
                   required aria-describedby="provider-url-hint" @input="normalizeUrl(editor.data, $event)"
                   @change="normalizeUrl(editor.data, $event)" />
            <div id="provider-url-hint" class="form-text mb-3">可粘贴完整请求地址，系统会自动去除接口后缀和查询参数。</div>
            <label class="form-label" for="provider-key">API 密钥</label>
            <input id="provider-key" v-model.trim="editor.data.secretkey" type="password" class="form-control mb-3"
                   autocomplete="new-password" :placeholder="editor.data.id ? '留空可沿用已保存的密钥' : ''" />
            <label v-if="!editor.data.id" class="form-check mb-3">
              <input v-model="fetchAfterSave" type="checkbox" class="form-check-input" />
              保存后获取模型列表
            </label>
          </template>
          <template v-else>
            <label class="form-label" for="model-provider">服务商</label>
            <select id="model-provider" v-model="editor.data.providerid" class="form-select mb-3" required>
              <option v-for="provider in providers" :key="provider.id" :value="provider.id">{{ provider.name }}</option>
            </select>
            <label class="form-label" for="model-name">模型调用名</label>
            <input id="model-name" v-model.trim="editor.data.name" class="form-control mb-3" required autofocus />
            <label class="form-label" for="model-interface">请求接口</label>
            <select id="model-interface" v-model="editor.data.interface" class="form-select mb-3">
              <option value="auto">自动匹配</option>
              <option value="OpenAI">OpenAI（OpenAPI）</option>
              <option>Anthropic</option>
              <option>Gemini</option>
            </select>
          </template>
          <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
          <div class="d-flex justify-content-end gap-2">
            <button class="btn btn-secondary" type="button" @click="closeEditor">取消</button>
            <button class="btn btn-primary" type="submit">{{ busy ? '保存中…' : '保存' }}</button>
          </div>
        </fieldset>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";

/* 主窗口和独立设置窗口分别由 #mainframe 和 #app 提供可用高度。 */
:global(:is(#mainframe, #app):has(> .settings-model-content)) {
  display: flex;
  flex-direction: column;
}

#maincontent {
  flex: 1 0 auto;
  min-height: auto;
}

dialog { width: min(480px, calc(100% - 32px)); }
dialog::backdrop { background: rgb(0 0 0 / 42%); }
</style>
