<script lang="ts">
import {defineComponent} from 'vue'
import CleanProgressBar from "../components/CleanProgressBar.vue";
import SectionTitle  from "../components/SectionTitle.vue";
import ParseTaskItem from "../components/ParseTaskItem.vue";
import LoadMore from '../components/LoadMore.vue'
import { parseTaskMore } from '../api/taskapi'

import { useParseTaskStore} from "../stores/taskstore.ts";
import { useConfigStore } from '../stores/configstore'
import { useTaskDrop } from '../composables/useTaskDrop'

export default defineComponent({
  name: "ParseDoing",
  components:{
    CleanProgressBar,
    SectionTitle,
    ParseTaskItem,
    LoadMore
  },
  setup() {
    const configStore = useConfigStore()
    const parseTaskStore = useParseTaskStore()
    const taskDrop = useTaskDrop()

    return { configStore, parseTaskStore, parseTaskMore, ...taskDrop }
  }
})
</script>

<template>
<div
  class="container-fluid"
  id="maincontent"
  :class="{ 'task-drop-active': dragDepth > 0 }"
  :aria-busy="busy || waitingForPaths"
  @dragenter.prevent="dragEnter"
  @dragover.prevent="dragOver"
  @dragleave.prevent="dragLeave"
  @drop.prevent="dropFiles"
>
  <div class="small text-secondary mb-2" role="status">
    {{ waitingForPaths ? '正在读取文件路径…' : dragDepth > 0 ? '松开鼠标以添加任务' : '可拖入 PDF、MD、DOCX 或 EPUB 文件添加任务。' }}
  </div>
  <div v-if="error" class="alert alert-danger w-100" role="alert">{{ error }}</div>
  <SectionTitle text="正在解析" color="red"/>
  <div v-for="taskItem in parseTaskStore.getTaskDoing" :key="taskItem.id" class="w-100">
    <ParseTaskItem :ParseTaskId="taskItem.id" ParseTaskStatus="doing" />
  </div>
  <div class="normalcard container-fluid" v-if="parseTaskStore.isTaskDoingEmpty === true">
    <div class="small mb-1" v-if="configStore.getCleanStatus.cleaning === true && parseTaskStore.getTaskWaiting.length > 0">当前正在清理中,请稍候。</div>
    <div class="small mb-1" v-else>当前暂无正在解析的任务。</div>
  </div>
  <CleanProgressBar v-if="configStore.getCleanStatus.cleaning === true" />

  <SectionTitle text="待解析文件" color="green"/>
  <div v-for="taskItem in parseTaskStore.getTaskWaiting" :key="taskItem.id" class="w-100">
    <ParseTaskItem :ParseTaskId="taskItem.id" ParseTaskStatus="waiting" />
  </div>
  <div class="normalcard container-fluid" v-if="parseTaskStore.isTaskWaitingEmpty === true">
    <div class="small mb-1">当前暂无待解析的任务。</div>
  </div>
  <LoadMore :last-id="parseTaskStore.taskWaiting.at(-1)?.id" :load="parseTaskMore" />
</div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";

#maincontent.task-drop-active {
  box-shadow: inset 0 0 0 2px var(--bs-primary);
}
</style>
