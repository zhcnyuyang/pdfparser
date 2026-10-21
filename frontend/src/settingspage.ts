import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap-icons/font/bootstrap-icons.css'
import './style.css'
import Settings from './views/Settings.vue'
import * as configListener from './api/configListener.ts'
import { configPreload } from './preloads/configPreload.ts'

window.configListener = configListener
function waitForPywebviewReady(timeout = 3000): Promise<void> {
  if (window.pywebview?.api) return Promise.resolve()

  return new Promise((resolve) => {
    const timer = window.setTimeout(resolve, timeout)

    window.addEventListener('pywebviewready', () => {
      window.clearTimeout(timer)
      resolve()
    }, { once: true })
  })
}

void waitForPywebviewReady().finally(() => {
  createApp(Settings).use(createPinia()).mount('#app')
  configPreload()
})

