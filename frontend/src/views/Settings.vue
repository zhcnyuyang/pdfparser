<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import CleanProgressBar from '../components/CleanProgressBar.vue'
import SectionTitle from '../components/SectionTitle.vue'
import { useConfigStore } from '../stores/configstore'
import { setConfig, doClean } from '../api/configapi'
import { getBridge } from '../api/bridge'

const store = useConfigStore()
const draft = reactive({ storage_dir: '', mineru_dir: '', option: 'standard', auto_clean_day: 15 })
const baseline = ref('')
const autoMode = ref('days')
const autoDays = ref(15)
const cleanMode = ref('days')
const cleanDays = ref(15)
const saving = ref(false)
const starting = ref(false)
const browsing = ref(false)
const error = ref('')
const cleanError = ref('')
const cleanPending = ref(false)
const cleaning = computed(() => Boolean(store.cleanStatus.cleaning) || cleanPending.value)
const dirty = computed(() => JSON.stringify(draft) !== baseline.value)
const valid = computed(() => draft.storage_dir.trim() && draft.mineru_dir.trim() &&
  Number.isInteger(draft.auto_clean_day) && (autoMode.value === 'days' ? draft.auto_clean_day > 0 : true))
const validClean = computed(() => cleanMode.value === 'all' || Number.isInteger(cleanDays.value) && cleanDays.value > 0)

function reset() {
  const config = {
    storage_dir: store.config.storage_dir ?? '',
    mineru_dir: store.config.mineru_dir ?? '',
    option: store.config.option ?? 'standard',
    auto_clean_day: store.config.auto_clean_day ?? 15
  }
  autoMode.value = config.auto_clean_day === -1 ? 'never' : config.auto_clean_day === 0 ? 'all' : 'days'
  autoDays.value = config.auto_clean_day > 0 ? config.auto_clean_day : 15
  Object.assign(draft, config)
  baseline.value = JSON.stringify(draft)
  error.value = ''
}

watch(() => store.config, () => {
  reset()
  cleanDays.value = store.config.auto_clean_day > 0 ? store.config.auto_clean_day : 15
}, { immediate: true, deep: true })
watch(() => store.cleanStatus, () => { cleanPending.value = false }, { deep: true })
watch([autoMode, autoDays], () => {
  draft.auto_clean_day = autoMode.value === 'never' ? -1 : autoMode.value === 'all' ? 0 : autoDays.value
}, { flush: 'sync' })

async function browse(field: 'storage_dir' | 'mineru_dir') {
  browsing.value = true
  error.value = ''
  try {
    const path = await getBridge().select_directory(draft[field])
    if (path) draft[field] = path
  } catch (cause) { error.value = String(cause) }
  finally { browsing.value = false }
}

async function apply() {
  if (!dirty.value || !valid.value) return
  saving.value = true
  error.value = ''
  try { await setConfig({ ...draft }) }
  catch (cause) { error.value = String(cause) }
  finally { saving.value = false }
}

async function clean() {
  if (cleaning.value || starting.value || !validClean.value) return
  starting.value = true
  cleanError.value = ''
  cleanPending.value = true
  try { await doClean(cleanMode.value === 'all' ? 0 : cleanDays.value) }
  catch (cause) { cleanError.value = String(cause); cleanPending.value = false }
  finally { starting.value = false }
}
</script>

<template>
  <RouterView v-if="$route.name === 'settings-model'" />
  <template v-else>
  <div class="normalcard container-fluid rounded-0 shadow-sm border bg-white" id="breadcrumbbox">
    <ol class="breadcrumb">
      <li class="breadcrumb-item"><RouterLink to="/settings">PDF Parser设置</RouterLink></li>
    </ol>
  </div>
  <div class="container-fluid" id="maincontent">
    <SectionTitle text="PDF Parser设置" color="purple" />
    <div class="maincard container-fluid rounded-0 shadow-sm border bg-white" id="settingspagemaincard">
      <form class="normalcard container-lg rounded-0 shadow-sm border bg-white p-4" @submit.prevent="apply">
        <h2 class="h2 mb-4">PDF Parser：设置</h2>
        <fieldset :disabled="saving || browsing">
          <div class="mb-4">
            <label class="form-label fw-semibold" for="storage-dir">解析文件存储路径</label>
            <p class="small text-secondary">设置解析任务中间文件存储路径。</p>
            <div class="input-group"><input id="storage-dir" v-model="draft.storage_dir" class="form-control" required /><button type="button" class="btn btn-outline-primary" @click="browse('storage_dir')">浏览目录</button></div>
          </div>
          <div class="mb-4">
            <label class="form-label fw-semibold" for="mineru-dir">MinerU路径</label>
            <p class="small text-secondary">设置PDF Parser所使用的本地MinerU存放路径。</p>
            <div class="input-group"><input id="mineru-dir" v-model="draft.mineru_dir" class="form-control" required /><button type="button" class="btn btn-outline-primary" @click="browse('mineru_dir')">浏览目录</button></div>
          </div>
          <fieldset class="mb-4">
            <legend class="fs-6 fw-semibold">解析选项</legend>
            <p class="small text-secondary">设置PDF Parser解析PDF文档时的默认选项。</p>
            <label v-for="value in ['standard', 'advanced']" :key="value" class="form-check form-check-inline"><input v-model="draft.option" class="form-check-input" type="radio" name="default-option" :value="value" /><span>{{ value }}</span></label>
            
          </fieldset>
          <fieldset class="mb-4">
            <legend class="fs-6 fw-semibold">清理选项</legend>
            <p class="small text-secondary">设置PDF Parser自动清理多少天之前的数据。</p>
            <label class="form-check"><input v-model="autoMode" class="form-check-input" type="radio" name="auto-clean" value="never" />从不清理</label>
            <label class="form-check"><input v-model="autoMode" class="form-check-input" type="radio" name="auto-clean" value="all" />全部</label>
            <label class="form-check"><input v-model="autoMode" class="form-check-input" type="radio" name="auto-clean" value="days" />清理该天数之前的数据</label>
            <div class="input-group days-input ms-4 mt-2"><input v-model.number="autoDays" type="number" min="1" step="1" required class="form-control" aria-label="自动清理天数" :disabled="autoMode !== 'days'" /><span class="input-group-text">天</span></div>
          </fieldset>
          <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
          <div class="d-flex gap-2">
            <button class="btn btn-primary" :disabled="!dirty || !valid" type="submit">{{ saving ? '正在应用…' : '应用设置' }}</button>
            <button class="btn btn-outline-secondary" type="button" :disabled="!dirty" @click="reset">恢复默认</button>
          </div>
        </fieldset>
      </form>
      <section class="normalcard container-lg rounded-0 shadow-sm border bg-white p-4">
        <h2 class="h2 mb-4">文档翻译设置</h2>
        <p class="small text-secondary mt-3 mb-2">可直接翻译文档，也可在 PDF 解析后自动翻译。请先添加 AI 服务商和模型，并测试连接。</p>
        <RouterLink class="btn btn-primary" to="/settings/settingsmodel">管理翻译模型</RouterLink>
      </section>
      <section class="normalcard container-lg rounded-0 shadow-sm border bg-white p-4">
        <h2 class="h2 mb-4">临时文件清理</h2>
        <button class="btn text-white" :class="cleaning ? 'btn-secondary' : 'btn-primary'" :disabled="cleaning || starting || !validClean" @click="clean">开始清理</button>
        <span v-if="cleaning" class="ms-3" role="status"><span class="spinner-border spinner-border-sm me-2"></span>清理中</span>
        <fieldset v-else class="mt-3" :disabled="starting">
          <legend class="visually-hidden">清理范围</legend>
          <label class="form-check"><input v-model="cleanMode" class="form-check-input" type="radio" name="manual-clean" value="all" />清理全部</label>
          <label class="form-check"><input v-model="cleanMode" class="form-check-input" type="radio" name="manual-clean" value="days" />清理以下天数之前的缓存</label>
          <div class="input-group days-input ms-4 mt-2"><input v-model.number="cleanDays" class="form-control" type="number" min="1" step="1" aria-label="手动清理天数" :disabled="cleanMode !== 'days'" /><span class="input-group-text">天</span></div>
        </fieldset>
        <div v-if="cleanError" class="alert alert-danger mt-3" role="alert">{{ cleanError }}</div>
        <CleanProgressBar v-if="cleaning" class="mt-3" />
      </section>
    </div>
  </div>
  </template>
</template>

<style scoped>
@import "../styles/commonstyle.sass";
.days-input { max-width: 220px; }
</style>
