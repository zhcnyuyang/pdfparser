<script setup lang="ts">
import SectionTitle from '../components/SectionTitle.vue'
import TranslateTaskItem from '../components/TranslateTaskItem.vue'
import TranslationList from '../components/TranslationList.vue'
import { useTranslateTaskStore } from '../stores/translatetaskstore'

const tasks = useTranslateTaskStore()
</script>

<template>
  <TranslationList>
    <SectionTitle text="正在翻译" color="#495b8f" />
    <TranslateTaskItem v-for="task in tasks.doing" :key="task.id" :task="task" />
    <p v-if="!tasks.doing.length" class="small m-2">当前暂无正在翻译的任务。</p>
    <SectionTitle text="待翻译" color="#24665d" />
    <TranslateTaskItem v-for="task in tasks.waiting" :key="task.id" :task="task" />
    <p v-if="!tasks.waiting.length" class="small m-2">当前暂无待翻译的任务。</p>
  </TranslationList>
</template>
