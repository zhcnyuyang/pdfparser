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
    <h3 class="text-white text-start my-0" id="section-title">{{ text }}</h3>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";

#section-title{
  font-size: 18px;
  font-weight: bold;
  color: white;
}
</style>
