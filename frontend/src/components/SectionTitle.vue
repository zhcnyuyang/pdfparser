<script lang="ts">
import {defineComponent} from 'vue'

export default defineComponent({
  name: "SectionTitle",
  props: {
    text: String,
    color: {
      type: String,
      default: 'blue'
    }
  }
})
</script>

<template>
  <div class="normalcard container-fluid rounded-2 shadow-sm border d-flex align-items-center justify-content-start" :style="{ backgroundColor: color }">
    <h4 class="text-white text-start my-0">{{ text }}</h4>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
