<script lang="ts">
import {defineComponent} from 'vue'
import {useParseTaskStore} from '../stores/taskstore.ts'

const parseTaskStore = useParseTaskStore()
parseTaskStore.setNewDone(false)

export default defineComponent({
  name: "ParseDone"
})
</script>

<template>

</template>

<style scoped>

</style>
