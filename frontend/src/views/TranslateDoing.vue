<script lang="ts">
import {defineComponent} from 'vue'
import SectionTitle  from "../components/SectionTitle.vue";
import ParseTaskItem from "../components/ParseTaskItem.vue";
import LoadMore from '../components/LoadMore.vue'

import { useConfigStore } from '../stores/configstore'
import { useTaskDrop } from '../composables/useTaskDrop'
import { useTranslateTaskStore } from "../stores/translatetaskstore.ts";
import {parseTaskMore} from "../api/taskapi.ts";

export default defineComponent({
  name: "TranslateDoing",
  components:{
    SectionTitle,
    ParseTaskItem,
    LoadMore
  },
  setup() {
    const configStore = useConfigStore()
    const translateTaskStore= useTranslateTaskStore()
    const taskDrop = useTaskDrop()

    return { configStore, translateTaskStore, parseTaskMore, ...taskDrop }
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
    <SectionTitle text="正在翻译" color="#495b8f"/>
<!--    翻译中的任务-->

    <SectionTitle text="待翻译" color="#495b8f"/>
<!--    翻译完成的任务-->

  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";

</style>
