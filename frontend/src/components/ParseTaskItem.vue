<script lang="ts">
import {computed, defineComponent} from 'vue'
import {type Task, useParseTaskStore} from "../stores/taskstore.ts"
import { getPathFileType } from "../api/taskapi.ts"

export default defineComponent({
  name: "ParseTaskItem",
  methods: {getPathFileType},
  props:{
    ParseTaskStatus: String,
    ParseTaskId: {
      type: Number,
      required: true
    }
  },
  setup (props) {
    const parseTaskStore = useParseTaskStore()
    const myTask = computed<Task | undefined>(() => {
      if (props.ParseTaskStatus === "Doing" && props.ParseTaskId !== undefined) {
        return parseTaskStore.getTaskDoingOfId(props.ParseTaskId)
      }
      else if (props.ParseTaskStatus === "Done" && props.ParseTaskId !== undefined) {
        return parseTaskStore.getTaskDoneOfId(props.ParseTaskId)
      }
      else if (props.ParseTaskStatus === "Waiting" && props.ParseTaskId !== undefined) {
        return parseTaskStore.getTaskWaitingOfId(props.ParseTaskId)
      }
      return undefined
    })
    const taskStatus=props.ParseTaskStatus
    const taskId=props.ParseTaskId

    return { parseTaskStore, myTask, taskStatus, taskId }
  }
})
</script>

<template>
  <div class="normalcard container-fluid taskcard rounded-0 shadow-sm border">
    <div class="taskcardimghead">
      <img
          v-if="getPathFileType(parseTaskStore.getTaskOfId(taskId).targetPath) == 'epub'"
          src="../assets/epub.svg"
      />
      <img v-else-if="getPathFileType(parseTaskStore.getTaskOfId(taskId).targetPath) == 'md'"
           src="../assets/md.svg"
      />
    </div>

    <div class="cardmain">
      <div class="small">
        {{parseTaskStore.getTaskOfId(taskId).targetPath}}
      </div>
      <div class="small">

      </div>
      <div class="taskcard_progressbar" v-if="taskStatus == 'doing'"></div>
    </div>


  </div>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
</style>
