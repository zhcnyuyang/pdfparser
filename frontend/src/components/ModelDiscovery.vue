<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { addModels, discoverModels, type DiscoveredModel, type Provider } from '../api/translatetaskapi'

const props = defineProps<{ provider: Provider }>()
const emit = defineEmits<{ close: [message?: string]; added: [count: number] }>()
const dialog = ref<HTMLDialogElement>()
const models = ref<Array<DiscoveredModel & { selected: boolean }>>([])
const selected = computed(() => models.value.filter(model => model.selected))
const saving = ref(false)
const error = ref('')

onMounted(async () => {
  dialog.value?.showModal()
  const result = await discoverModels(props.provider.id).catch(() => null)
  if (!dialog.value?.open) return
  if (!result?.length) {
    emit('close', result ? '没有发现新模型。' : '未获取到模型列表，可手动添加模型。')
    return
  }
  models.value = result.map(model => ({ ...model, selected: true }))
})

function toggleAll(event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  for (const model of models.value) model.selected = checked
}

async function save() {
  if (saving.value || !selected.value.length) return
  saving.value = true
  error.value = ''
  try {
    const count = await addModels(props.provider.id, selected.value.map(model => model.name))
    emit('added', count)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="border-0 rounded shadow p-4" aria-labelledby="discovery-title"
          @cancel.prevent="!saving && emit('close')">
    <h2 id="discovery-title" class="h5 mb-2 text-break">{{ provider.name }}</h2>
    <div v-if="!models.length" class="d-flex align-items-center gap-2 py-3" role="status">
      <span class="spinner-border spinner-border-sm" aria-hidden="true"></span>正在获取模型列表…
    </div>
    <fieldset v-else :disabled="saving">
      <div class="d-flex justify-content-between align-items-center my-3">
        <label class="d-flex align-items-center gap-2">
          <input type="checkbox" class="form-check-input mt-0" :checked="selected.length === models.length"
                 :indeterminate="selected.length > 0 && selected.length < models.length" @change="toggleAll" />
          全选
        </label>
        <span class="text-secondary small">已选 {{ selected.length }} / {{ models.length }} 个新模型</span>
      </div>
      <div class="model-list border rounded">
        <label v-for="model in models" :key="model.name" class="d-flex align-items-center gap-2 p-2">
          <input v-model="model.selected" type="checkbox" class="form-check-input mt-0 flex-shrink-0" />
          <span class="me-auto text-break">{{ model.name }}</span>
          <span class="small text-secondary">{{ model.interface }}</span>
        </label>
      </div>
      <p class="small text-secondary mt-2 mb-0">已自动匹配请求接口，添加后可在模型设置中修改。</p>
    </fieldset>
    <div v-if="error" class="alert alert-danger mt-2 mb-0" role="alert">{{ error }}</div>
    <div class="d-flex justify-content-end gap-2 mt-3">
      <button class="btn btn-outline-secondary" :disabled="saving" @click="emit('close')">跳过</button>
      <button v-if="models.length" class="btn btn-primary" :disabled="saving || !selected.length" @click="save">
        {{ saving ? '正在添加…' : '一键添加所选模型' }}
      </button>
    </div>
  </dialog>
</template>

<style scoped>
dialog { width: min(560px, calc(100% - 32px)); }
dialog::backdrop { background: rgb(0 0 0 / 42%); }
.model-list { max-height: 50vh; overflow-y: auto; }
label { cursor: pointer; }
.model-list label + label { border-top: 1px solid var(--bs-border-color); }
.model-list label:hover { background-color: var(--bs-light); }
</style>
