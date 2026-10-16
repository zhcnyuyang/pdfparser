<script lang="ts">
import {defineComponent} from 'vue'
import SectionTitle  from "../components/SectionTitle.vue";

export default defineComponent({
  name: "About",
  components:{
    SectionTitle
  }
})
</script>

<template>
<div class="container-fluid" id="maincontent">
  <SectionTitle text="PDF Parser：关于我们" color="purple" />
  <div class="maincard container-fluid rounded-0 shadow-sm border bg-white"
       id="settingspagemaincard">
    <p class="small">PDF Parser是一个本地部署的PDF解析工具。基于MinerU 4。能精准识别影印版，扫描版以及常规pdf文档结构，并输出epub和markdown格式。性能超过市面上主流pdf解析服务。</p>
    <p class="small">未来将提供翻译功能，支持在解析pdf之后通过AI进行翻译，一站式实现pdf的解析和翻译。</p>
  </div>

</div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
