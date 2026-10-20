<script lang="ts">
import {defineComponent} from 'vue'
import SectionTitle  from "../components/SectionTitle.vue";
import LoadMarkdown from '../components/LoadMarkdown.vue'

export default defineComponent({
  name: "About",
  components:{
    SectionTitle,
    LoadMarkdown
  }
})
</script>

<template>
<div class="container-fluid" id="maincontent">
  <SectionTitle text="PDF Parser：关于我们" color="purple" />
  <div class="maincard container-fluid rounded-0 shadow-sm border bg-white"
       id="settingspagemaincard">
    <LoadMarkdown src="../assets/About.md" base-path="/src/views/" />
  </div>
</div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
