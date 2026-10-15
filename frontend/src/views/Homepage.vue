<script lang="ts">
import {defineComponent} from 'vue'
import CleanProgressBar from "../components/CleanProgressBar.vue";
import SectionTitle  from "../components/SectionTitle.vue";
import { useConfigStore } from '../stores/configstore'

export default defineComponent({
  name: "Homepage",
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
    <SectionTitle text="欢迎使用PDF Parser" color="#007bff" />
    <CleanProgressBar v-if="configStore.getCleanStatus.cleaning === true" />
    <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white"
      id="homepagemaincard">

    </div>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";

#maincontent {
  height: 100%;
  min-height: 0;
}

#homepagemaincard{
  flex: 1;
  min-height: 50vh;
  margin-top: 5px;
}
</style>
