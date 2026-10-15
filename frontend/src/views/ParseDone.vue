<script lang="ts">
import {defineComponent} from 'vue'
import {useParseTaskStore} from '../stores/taskstore.ts'

export default defineComponent({
  name: "ParseDone",
  setup() {
    const parseTaskStore = useParseTaskStore()
    parseTaskStore.setNewDone(false)
  }
})
</script>

<template>
  <div class="container-fluid" id="maincontent">

  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
