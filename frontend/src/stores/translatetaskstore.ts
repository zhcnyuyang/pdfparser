import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { translationTasks, type TranslationTask } from '../api/translatetaskapi'

export const useTranslateTaskStore = defineStore('translatetask', () => {
  const pending = ref<TranslationTask[]>([])
  const completed = ref<TranslationTask[]>([])
  const newDone = ref(false)
  const error = ref('')
  const doing = computed(() => pending.value.filter(task => task.status === 'doing'))
  const waiting = computed(() => pending.value.filter(task => task.status !== 'doing'))
  let refreshing = false
  let updated = false
  let reachedEnd = false

  function mergeCompleted(rows: TranslationTask[]) {
    const tasks = new Map(completed.value.map(task => [task.id, task]))
    for (const task of rows) tasks.set(task.id, task)
    completed.value = Array.from(tasks.values()).sort((left, right) => right.id - left.id)
  }

  async function refresh() {
    // A task can finish while the initial list is still crossing the webview bridge.
    updated = true
    if (refreshing) return
    refreshing = true
    try {
      while (updated) {
        updated = false
        // Older PDFs may finish after the user has already loaded their page.
        const through = reachedEnd ? 1 : completed.value.at(-1)?.id
        const rows = await translationTasks(0, through)
        if (updated) continue
        pending.value = rows.filter(task => task.status !== 'done')
        mergeCompleted(rows.filter(task => task.status === 'done'))
        error.value = ''
      }
    } catch (cause) {
      error.value = String(cause)
    } finally {
      refreshing = false
    }
  }

  async function loadMore(before: number) {
    const rows = await translationTasks(before)
    mergeCompleted(rows)
    reachedEnd = rows.length === 0
    if (refreshing) updated = true
    return rows.length
  }

  function progress(id: number, value: number, stage: string) {
    const task = pending.value.find(item => item.id === id)
    if (task) Object.assign(task, { status: 'doing', progress: value, stage })
    if (refreshing) updated = true
  }

  return { pending, doing, waiting, completed, newDone, error, refresh, loadMore, progress }
})
