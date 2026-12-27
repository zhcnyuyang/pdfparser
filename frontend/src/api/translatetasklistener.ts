import { useTranslateTaskStore } from '../stores/translatetaskstore'
import router from '../router'

type TranslationMessage =
  | { OutType: 'TranslateTaskProgress'; Content: { id: number; progress: number; stage: string } }
  | { OutType: 'TranslateTaskUpdate' | 'TranslateTaskFinish' }

export function onTranslateTaskUpdate(message: TranslationMessage) {
  const store = useTranslateTaskStore()
  if (message.OutType === 'TranslateTaskProgress') {
    const { id, progress, stage } = message.Content
    store.progress(id, progress, stage)
    return
  }
  if (message.OutType === 'TranslateTaskFinish' && router.currentRoute.value.name !== 'translate-done') {
    store.newDone = true
  }
  void store.refresh()
}
