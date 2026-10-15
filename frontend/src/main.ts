import { createApp } from 'vue'
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap-icons/font/bootstrap-icons.css'
import './style.css'
import App from './App.vue'
import router from './router'
import * as taskListener from './api/taskListener.ts'
import * as configListener from './api/configListener.ts'

import {taskPreload} from "./preloads/indexPreload.ts";

window.taskListener = taskListener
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
  taskPreload();
  createApp(App).use(router).mount('#app')
})
