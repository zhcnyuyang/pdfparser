<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { listProviders, type TranslationTask } from '../api/translatetaskapi'

const props = defineProps<{ task: TranslationTask }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const names = ref<Record<number, string>>({})
const lookupFailed = ref(false)
const stages = { preread: '全书预读', translate: '正文翻译', proof: '翻译审校', final: '最终定稿' }
const efforts: Record<string, string> = { '': '默认强度', low: '低', medium: '中', high: '高' }
const choices = computed(() => {
  const { config } = props.task
  if (config.mode === 'standard') return [{ label: '翻译模型', ...config.model }]
  if (config.mode !== 'advanced') return []
  return (Object.keys(stages) as Array<keyof typeof stages>).map(stage => ({
    label: stages[stage], ...config.model[stage],
  }))
})

onMounted(async () => {
  dialog.value?.showModal()
  try {
    for (const provider of await listProviders()) {
      for (const model of provider.models) names.value[model.id] = provider.name + ' / ' + model.name
    }
  } catch {
    lookupFailed.value = true
  }
})
</script>

<template>
  <dialog ref="dialog" class="border-0 rounded shadow p-4" @close="emit('close')">
    <h2 class="h5 mb-4">翻译任务属性</h2>
    <p v-if="lookupFailed" class="text-secondary" role="status">无法读取模型名称，已显示模型编号。</p>
    <dl class="text-break">
      <dt>翻译源文件</dt><dd>{{ task.sourcefile }}</dd>
      <dt>译文文件</dt><dd>{{ task.targfile }}</dd>
      <template v-for="choice in choices" :key="choice.label">
        <dt>{{ choice.label }}</dt>
        <dd>{{ names[choice.modelid] ?? '模型 #' + choice.modelid }} · {{ efforts[choice.effort] ?? choice.effort }}</dd>
      </template>
      <template v-if="task.starttime"><dt>开始时间</dt><dd>{{ task.starttime }}</dd></template>
      <template v-if="task.finishtime"><dt>完成时间</dt><dd>{{ task.finishtime }}</dd></template>
    </dl>
    <form method="dialog" class="text-end"><button class="btn btn-primary">关闭</button></form>
  </dialog>
</template>

<style scoped>
dialog { width: min(620px, calc(100% - 32px)); max-height: calc(100vh - 32px); }
dialog::backdrop { background: rgb(0 0 0 / 40%); }
</style>
