<script setup lang="ts">
import SectionTitle from '../components/SectionTitle.vue'
import TranslateTaskItem from '../components/TranslateTaskItem.vue'
import TranslationList from '../components/TranslationList.vue'
import LoadMore from '../components/LoadMore.vue'
import { useTranslateTaskStore } from '../stores/translatetaskstore'

const tasks = useTranslateTaskStore()
tasks.newDone = false
</script>

<template>
  <TranslationList>
    <SectionTitle text="已完成翻译的文件" color="#24665d" />
    <TranslateTaskItem v-for="task in tasks.completed" :key="task.id" :task="task" />
    <p v-if="!tasks.completed.length" class="small m-2">当前暂无已完成的翻译任务。</p>
    <LoadMore :last-id="tasks.completed.at(-1)?.id" :load="tasks.loadMore" />
  </TranslationList>
</template>
