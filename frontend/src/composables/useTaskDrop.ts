import { onMounted, onUnmounted, ref } from 'vue'
import { createTask } from '../api/taskapi'
import { filterSupportedFiles, newTaskFormatSupport } from '../api/ApiFormat'

type LocalFile = File & { path?: string; pywebviewFullPath?: string }

export function useTaskDrop(preferTranslation = false) {
  const busy = ref(false)
  const dragDepth = ref(0)
  const error = ref('')
  const waitingForPaths = ref(false)
  let dropTimeout: number | undefined

  function isDialogEvent(event: DragEvent) {
    return event.target instanceof Element && Boolean(event.target.closest('dialog'))
  }

  async function addTask(paths: string[] = []) {
    if (busy.value || waitingForPaths.value) return
    busy.value = true
    error.value = ''
    try { await createTask(paths, preferTranslation) }
    catch (cause) { error.value = cause instanceof Error ? cause.message : String(cause) }
    finally { busy.value = false }
  }

  function dragEnter(event: DragEvent) {
    if (isDialogEvent(event) || busy.value || waitingForPaths.value) return
    if (event.dataTransfer?.types.includes('Files')) dragDepth.value++
  }

  function dragOver(event: DragEvent) {
    if (isDialogEvent(event)) return
    if (event.dataTransfer) event.dataTransfer.dropEffect = busy.value || waitingForPaths.value ? 'none' : 'copy'
  }

  function dragLeave() {
    dragDepth.value = Math.max(0, dragDepth.value - 1)
  }

  function dropFiles(event: DragEvent) {
    dragDepth.value = 0
    if (isDialogEvent(event) || busy.value || waitingForPaths.value) return
    error.value = ''
    const files = Array.from(event.dataTransfer?.files ?? []) as LocalFile[]
    if (!files.length) return
    const supported = files.filter(file => filterSupportedFiles([file.name]).length > 0)
    if (!supported.length) {
      error.value = `请拖入 ${newTaskFormatSupport.join('、').toUpperCase()} 文件。`
      return
    }
    const paths = supported.map(file => file.pywebviewFullPath || file.path || '')
    if (paths.every(path => /^(?:[a-zA-Z]:[\\/]|\\\\|\/)/.test(path))) {
      void addTask(paths)
      return
    }
    if (!window.pywebview?.api) {
      error.value = '请在 PDF Parser 桌面程序中拖入文件，以获取完整路径。'
      return
    }
    waitingForPaths.value = true
    dropTimeout = window.setTimeout(() => {
      waitingForPaths.value = false
      error.value = '无法读取拖入文件的完整路径，请重试或使用“新建任务”选择文件。'
    }, 5000)
  }

  function receivePaths(event: Event) {
    if (!waitingForPaths.value) return
    window.clearTimeout(dropTimeout)
    waitingForPaths.value = false
    const detail: unknown = (event as CustomEvent).detail
    const paths = Array.isArray(detail) ? filterSupportedFiles(detail.filter((path): path is string => typeof path === 'string')) : []
    if (!paths.length) {
      error.value = '无法读取拖入文件的完整路径，请重新选择文件。'
      return
    }
    void addTask(paths)
  }

  onMounted(() => window.addEventListener('pdfparser-files-dropped', receivePaths))
  onUnmounted(() => {
    window.removeEventListener('pdfparser-files-dropped', receivePaths)
    window.clearTimeout(dropTimeout)
  })

  return { busy, dragDepth, error, waitingForPaths, addTask, dragEnter, dragOver, dragLeave, dropFiles }
}
