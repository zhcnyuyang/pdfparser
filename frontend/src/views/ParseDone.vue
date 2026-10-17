<script lang="ts">
import {defineComponent} from 'vue'
import {useParseTaskStore} from '../stores/taskstore.ts'
import SectionTitle  from "../components/SectionTitle.vue";
import ParseTaskItem from "../components/ParseTaskItem.vue";

export default defineComponent({
  name: "ParseDone",
  components: {
    SectionTitle,
    ParseTaskItem
  },
  setup() {
    const parseTaskStore = useParseTaskStore()
    parseTaskStore.setNewDone(false)

    return { parseTaskStore }
  }
})
</script>

<template>
  <div class="container-fluid" id="maincontent">
    <SectionTitle text="已完成解析文件" color="brown"/>
    <div class="normalcard container-fluid rounded-0" v-if="parseTaskStore.isTaskDoneEmpty === true">
      <div class="small mb-1">当前暂无已完成的任务。</div>
    </div>
    <div v-for="taskItem in parseTaskStore.getTaskDone" :key="taskItem.id">
      <ParseTaskItem :ParseTaskId="taskItem.id" ParseTaskStatus="done" />
    </div>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
