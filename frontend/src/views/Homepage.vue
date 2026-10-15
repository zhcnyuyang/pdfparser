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
  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
