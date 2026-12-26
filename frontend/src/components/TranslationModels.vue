<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { listProviders, type ModelChoice, type Provider, type TranslationConfig } from '../api/translatetaskapi'

const config = defineModel<TranslationConfig | null>({ required: true })
const providers = ref<Provider[]>([])
const loading = ref(true)
const error = ref('')
const stages = [
  { key: 'preread', label: '全书预读' },
  { key: 'translate', label: '正文翻译' },
  { key: 'proof', label: '翻译审校' },
  { key: 'final', label: '最终定稿' },
] as const

const rows = computed(() => {
  const current = config.value
  if (!current) return []
  if (current.mode === 'standard') return [{ label: '翻译模型', choice: current.model }]
  return stages.map(stage => ({ label: stage.label, choice: current.model[stage.key] }))
})

function setMode(mode: TranslationConfig['mode'], choice: ModelChoice) {
  if (mode === 'standard') {
    config.value = { mode, model: { ...choice } }
  } else {
    config.value = {
      mode,
      model: { preread: { ...choice }, translate: { ...choice }, proof: { ...choice }, final: { ...choice } }
    }
  }
}

async function loadModels() {
  loading.value = true
  error.value = ''
  const previous = config.value
  config.value = null
  try {
    providers.value = (await listProviders()).filter(provider => provider.models.length)
    const models = providers.value.flatMap(provider => provider.models)
    if (!models[0]) return
    const choices = previous?.mode === 'advanced' ? Object.values(previous.model) : [previous?.model]
    if (previous && choices.every(choice => models.some(model => model.id === choice?.modelid))) {
      config.value = previous
    } else {
      setMode('standard', { modelid: models[0].id, effort: '' })
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    loading.value = false
  }
}

onMounted(loadModels)
</script>

<template>
  <p v-if="loading" class="mt-3 text-secondary" role="status">正在读取翻译模型…</p>
  <div v-else-if="!config" class="alert alert-warning mt-3 mb-0" role="alert">
    {{ error || '请先在“设置 → 管理翻译模型”中添加服务商和模型。' }}
    <button class="btn btn-sm btn-link" type="button" @click="loadModels">刷新</button>
  </div>
  <div v-else class="mt-3">
    <div class="model-row">
      <span>翻译模式</span>
      <div class="d-flex gap-3">
        <label class="form-check mb-0">
          <input class="form-check-input" type="radio" name="translation-mode" :checked="config.mode === 'standard'"
                 @change="config.mode === 'advanced' && setMode('standard', config.model.translate)" />
          标准模式
        </label>
        <label class="form-check mb-0">
          <input class="form-check-input" type="radio" name="translation-mode" :checked="config.mode === 'advanced'"
                 @change="config.mode === 'standard' && setMode('advanced', config.model)" />
          增强模式
        </label>
      </div>
    </div>
    <div v-for="row in rows" :key="row.label" class="model-row mt-2">
      <label :for="'translation-model-' + row.label">{{ row.label }}</label>
      <select :id="'translation-model-' + row.label" v-model="row.choice.modelid" class="form-select" required>
        <optgroup v-for="provider in providers" :key="provider.id" :label="provider.name">
          <option v-for="model in provider.models" :key="model.id" :value="model.id">{{ provider.name }} / {{ model.name }}</option>
        </optgroup>
      </select>
      <select v-model="row.choice.effort" class="form-select" :aria-label="row.label + '推理强度'">
        <option value="">默认强度</option>
        <option value="low">低</option>
        <option value="medium">中</option>
        <option value="high">高</option>
      </select>
    </div>
  </div>
</template>

<style scoped>
.model-row {
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr) 128px;
  align-items: center;
  gap: 12px;
}
.model-row > div { grid-column: span 2; }
@media (max-width: 520px) {
  .model-row { grid-template-columns: minmax(0, 1fr) 110px; gap: 6px; }
  .model-row > :first-child { grid-column: 1 / -1; }
}
</style>
