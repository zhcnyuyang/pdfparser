<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ lastId?: number; load: (id: number) => Promise<number> }>()
const sentinel = ref<HTMLElement>()
const loading = ref(false)
const exhausted = ref(false)
const error = ref('')
let observer: IntersectionObserver | undefined
let mounted = true

async function loadMore() {
  if (loading.value || exhausted.value || props.lastId === undefined) return
  loading.value = true
  error.value = ''
  try { exhausted.value = await props.load(props.lastId) === 0 }
  catch (cause) { error.value = String(cause) }
  finally {
    loading.value = false
    await nextTick()
    if (mounted && sentinel.value && !error.value && !exhausted.value) {
      observer?.unobserve(sentinel.value)
      observer?.observe(sentinel.value)
    }
  }
}

watch(() => props.lastId, () => {
  exhausted.value = false
  if (!loading.value && sentinel.value) {
    observer?.unobserve(sentinel.value)
    observer?.observe(sentinel.value)
  }
})
onMounted(() => {
  observer = new IntersectionObserver(entries => {
    if (entries.some(entry => entry.isIntersecting) && !error.value) void loadMore()
  }, { root: sentinel.value?.closest('#mainframe') ?? null })
  if (sentinel.value) observer.observe(sentinel.value)
})
onBeforeUnmount(() => { mounted = false; observer?.disconnect() })
</script>

<template>
  <div ref="sentinel" class="w-100 text-center py-3">
    <div v-if="loading" role="status"><span class="spinner-border spinner-border-sm me-2"></span>正在加载…</div>
    <div v-else-if="error" class="text-danger" role="alert">{{ error }} <button class="btn btn-sm btn-outline-primary" @click="loadMore">重试</button></div>
    <div v-else-if="exhausted && lastId !== undefined" class="small text-secondary">已加载全部任务</div>
  </div>
</template>
