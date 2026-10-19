<script lang="ts">
import {defineComponent} from 'vue'
import CleanProgressBar from "../components/CleanProgressBar.vue";
import SectionTitle  from "../components/SectionTitle.vue";
import { useConfigStore } from '../stores/configstore'

export default defineComponent({
  name: "Settings",
  components: {
    CleanProgressBar,
    SectionTitle
  },
  setup() {
    const configStore = useConfigStore()

    return { configStore }
  }
})
</script>

<template>
  <div class="container-fluid" id="maincontent">
    <SectionTitle text="PDF Parser设置" color="purple" />
    <div class="maincard container-fluid rounded-0 shadow-sm border bg-white"
         id="settingspagemaincard">
      <div class="normalcard container-lg rounded-0 shadow-sm border bg-white">
        <div class="h2">PDF Parser设置</div>
      </div>
      <div class="normalcard container-lg rounded-0 shadow-sm border bg-white">
        <div class="h2">临时文件清理</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
