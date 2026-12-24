<script lang="ts">
import {defineComponent} from 'vue'
import SectionTitle from '../components/SectionTitle.vue'

export default defineComponent({
  name: "SettingsModel"
})
</script>

<template>
  <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white breadcrumbbox" id="breadcrumbbox">
    <ol class="breadcrumb">
      <li class="breadcrumb-item"><RouterLink to="/settings">PDF Parser设置</RouterLink></li>
      <li class="breadcrumb-item"><RouterLink to="/settings/settingsmodel">AI翻译设置</RouterLink></li>
    </ol>
  </div>
  <div class="container-fluid" id="maincontent">
    <SectionTitle text="AI翻译设置" color="purple" />
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
