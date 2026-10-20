import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap-icons/font/bootstrap-icons.css'
import './style.css'
import App from './App.vue'
import router from './router'
import * as taskListener from './api/tasklistener.ts'
import * as configListener from './api/configListener.ts'

import {taskPreload} from "./preloads/indexPreload.ts";

window.taskListener = taskListener
window.configListener = configListener

createApp(App).use(createPinia()).use(router).mount('#app')

if (window.pywebview?.api) {
  taskPreload()
} else {
  window.addEventListener('pywebviewready', () => taskPreload(), { once: true })
}
