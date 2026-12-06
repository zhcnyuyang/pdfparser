<script setup lang="ts">
import {createTask} from "../api/taskapi.ts";
import { onMounted, onUnmounted, ref } from 'vue'
import { useParseTaskStore } from '../stores/taskstore.ts'

const pywebviewReady = ref(false)
const parseTaskStore = useParseTaskStore()

function markPywebviewReady() {
  pywebviewReady.value = Boolean(window.pywebview?.api)
}

async function shutDown() {
  if (!window.pywebview?.api) return
  await window.pywebview.api.shut_down()
}

onMounted(() => {
  markPywebviewReady()
  window.addEventListener('pywebviewready', markPywebviewReady)
})

onUnmounted(() => {
  window.removeEventListener('pywebviewready', markPywebviewReady)
})
</script>
<template>
  <div class="page-shell d-flex">
    <aside class="sidebar bg-primary p-3 d-flex flex-column flex-shrink-0" style="overflow-y: auto">
      <nav class="nav nav-pills flex-column flex-grow-1 gap-1" aria-label="主导航">
        <button class="nav-link sidebar-button" id="createnew" type="button" :disabled="!pywebviewReady" @click="createTask([])">
          <i class="bi bi-plus-circle" aria-hidden="true"></i>
          <span>新建任务</span>
        </button>

        <splitter class="my-2" />

        <div class="small text-center text-white-50 mt-4 mb-1">通用</div>
        <RouterLink
          class="nav-link sidebar-link"
          to="/home"
          active-class=""
          :class="{ 'router-link-active': $route.name === 'home' }"
        >
          <i class="bi bi-house-door-fill" aria-hidden="true"></i>
          <span>首页</span>
        </RouterLink>
        <RouterLink class="nav-link sidebar-link" to="/settings">
          <i class="bi bi-gear-fill" aria-hidden="true"></i>
          <span>设置</span>
        </RouterLink>
        <RouterLink class="nav-link sidebar-link" to="/about">
          <i class="bi bi-info-circle-fill" aria-hidden="true"></i>
          <span>关于</span>
        </RouterLink>

        <splitter class="my-2" />

        <div class="small text-center text-white-50 mt-3 mb-1">文档解析</div>
        <RouterLink class="nav-link sidebar-link" to="/parsedoing">
          <i class="bi bi-file-earmark-arrow-up-fill" aria-hidden="true"></i>
          <span>进行中（文档解析）<b v-if="parseTaskStore.getTaskUndoneCount > 0">({{ parseTaskStore.getTaskUndoneCount }})</b> </span>
        </RouterLink>
        <RouterLink class="nav-link sidebar-link" to="/parsedone">
          <i class="bi bi-file-earmark-check-fill" aria-hidden="true"></i>
          <span>已完成（文档解析）</span>
          <i v-if="parseTaskStore.ifnewDone" class="bi bi-circle-fill" style="color: #ffc107;" aria-hidden="true"></i>
        </RouterLink>

        <splitter class="my-2" />

        <!-- <div class="small text-center text-white-50 mt-4 mb-1">文档翻译</div>
        <RouterLink class="nav-link sidebar-link" to="/translatedoing">
          <i class="bi bi-translate" aria-hidden="true"></i>
          <span>进行中（文档翻译）</span>
        </RouterLink>
        <RouterLink class="nav-link sidebar-link" to="/translatedone">
          <i class="bi bi-file-earmark-text-fill" aria-hidden="true"></i>
          <span>已完成（文档翻译）</span>
        </RouterLink> -->

        <div class="small text-center text-white-50 mt-4 mb-1">文档翻译（待完工）</div>
        <span class="nav-link sidebar-link disabled" aria-disabled="true">
          <i class="bi bi-translate" aria-hidden="true"></i>
          <span>进行中（文档翻译）</span>
        </span>
        <span class="nav-link sidebar-link disabled" aria-disabled="true">
          <i class="bi bi-file-earmark-text-fill" aria-hidden="true"></i>
          <span>已完成（文档翻译）</span>
          <i v-if="parseTaskStore.ifnewDone" class="bi bi-circle-fill" style="color: #ffc107;" aria-hidden="true"></i>
        </span>

        <!--关闭按钮，居于左侧导航最底部，高度略高，宽度与链接一致，红底白字，请运行代码提示修改为居于左侧栏最底部-->
        <button class="nav-link sidebar-button mt-auto" type="button" :disabled="!pywebviewReady" @click="shutDown">
          <i class="bi bi-power" aria-hidden="true"></i>
          <span>关闭</span>
        </button>
      </nav>
    </aside>

    <main class="flex-grow-1" id="mainframe">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.sidebar {
  width: 280px;
  height: 100vh;
  overflow: hidden;
}

.page-shell {
  height: 100vh;
  overflow: hidden;
}

.sidebar-link {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: var(--bs-white);
  white-space: nowrap;
}

.sidebar-button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.75rem;
  color: var(--bs-white);
  background-color: var(--bs-danger);
  border: 0;
  min-height: 3rem;
  width: 100%;
  white-space: nowrap;
}

.sidebar-button:hover,
.sidebar-button:focus-visible {
  color: var(--bs-white);
  background-color: #bb2d3b;
}

#createnew {
  background-color: blueviolet;
}

#createnew:hover,
#createnew:focus-visible{
  background-color: rebeccapurple;
}

.sidebar-button:disabled {
  color: rgba(255, 255, 255, 0.65);
  background-color: rgba(220, 53, 69, 0.65);
  cursor: not-allowed;
}

.sidebar-link:hover,
.sidebar-link.router-link-active {
  color: var(--bs-primary);
  background-color: var(--bs-white);
}

.sidebar-link.disabled {
  color: rgba(255, 255, 255, 0.45);
  background-color: transparent;
  pointer-events: none;
}

.sidebar-link .bi {
  width: 1.25rem;
  text-align: center;
}

@media (max-width: 575.98px) {
  .sidebar {
    width: 240px;
  }
}

splitter {
  display: block;
  width: 100%;
  height: 1px;
  flex: none;
  background-color: rgba(255, 255, 255, 0.75);
}

#mainframe{
  position: relative;
  background-color: lightgrey;
  height: 100vh;
  overflow-x: hidden;
  overflow-y: auto;
  padding: 5px;
}
</style>
