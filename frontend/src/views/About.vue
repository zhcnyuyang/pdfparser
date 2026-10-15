<script lang="ts">
import {defineComponent} from 'vue'

export default defineComponent({
  name: "About"
})
</script>

<template>
<div class="container-fluid" id="maincontent">
  <h2>关于我们</h2>
  <p>PDF Parser是一个本地部署的PDF解析工具。基于MinerU 4。能精准识别影印版，扫描版以及常规pdf文档结构，并输出epub和markdown格式。性能超过市面上主流pdf解析服务。</p>
  <p>未来将提供翻译功能，支持在解析pdf之后通过AI进行翻译，一站式实现pdf的解析和翻译。</p>
</div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
