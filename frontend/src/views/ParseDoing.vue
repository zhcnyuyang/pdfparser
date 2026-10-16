<script lang="ts">
import {defineComponent} from 'vue'
import CleanProgressBar from "../components/CleanProgressBar.vue";
import SectionTitle  from "../components/SectionTitle.vue";

import { useParseTaskStore} from "../stores/taskstore.ts";
import { useConfigStore } from '../stores/configstore'

export default defineComponent({
  name: "ParseDoing",
  components:{
    CleanProgressBar,
    SectionTitle
  },
  setup() {
    const configStore = useConfigStore()
    const parseTaskStore = useParseTaskStore()

    return { configStore, parseTaskStore }
  }
})
</script>

<template>
<div class="container-fluid" id="maincontent">
  <SectionTitle text="正在解析" color="red"/>
  <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white" v-if="parseTaskStore.isTaskDoingEmpty === true">
    <div class="small mb-1" v-if="configStore.getCleanStatus.cleaning === true && parseTaskStore.getTaskWaiting.length > 0">当前正在清理中,请稍候。</div>
    <div class="small mb-1" v-else>当前暂无正在解析的任务。</div>
  </div>
  <CleanProgressBar v-if="configStore.getCleanStatus.cleaning === true" />

  <SectionTitle text="待解析文件" color="green"/>
  <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white" v-if="parseTaskStore.isTaskDoneEmpty === true">
    <div class="small mb-1">当前暂无待解析的任务。</div>
  </div>
</div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
