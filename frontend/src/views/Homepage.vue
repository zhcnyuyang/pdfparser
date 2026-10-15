<script lang="ts">
import {defineComponent} from 'vue'
import CleanProgressBar from "../components/CleanProgressBar.vue";

export default defineComponent({
  name: "Homepage",
  components: {
    CleanProgressBar
  }
})
</script>

<template>
  <div class="container-fluid" id="maincontent">
    <CleanProgressBar />
    <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white m-0"
      id="homepagemaincard">

    </div>
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
