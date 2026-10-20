<script setup lang="ts">
import { computed, defineComponent, h, ref, watch, type VNodeChild } from 'vue'
import { unified } from 'unified'
import remarkParse from 'remark-parse'
import remarkGfm from 'remark-gfm'
import type { Root, RootContent, Definition } from 'mdast'

const props = withDefaults(defineProps<{ src: string; basePath?: string }>(), { basePath: '/src/components/' })
const markdown = ref('')
const error = ref('')
const loading = ref(false)
const sources = import.meta.glob('../**/*.md', { query: '?raw', import: 'default' })
const parser = unified().use(remarkParse).use(remarkGfm)
const tree = computed(() => parser.parse(markdown.value))
const definitions = computed(() => new Map(
  tree.value.children.filter((node): node is Definition => node.type === 'definition')
    .map(node => [node.identifier.toUpperCase(), node])
))
let request = 0

watch(() => [props.src, props.basePath], async () => {
  const current = ++request
  loading.value = true
  error.value = ''
  markdown.value = ''
  try {
    const resolved = new URL(props.src, new URL(props.basePath, window.location.origin + '/'))
    const entry = Object.entries(sources).find(([key]) => new URL(key, window.location.origin + '/src/components/').pathname === resolved.pathname)
    let text: string
    if (entry) text = await entry[1]() as string
    else {
      if (!['http:', 'https:'].includes(resolved.protocol)) throw new Error('不支持此文档地址。')
      const response = await fetch(resolved.href)
      if (!response.ok) throw new Error('无法加载文档：' + response.status)
      text = await response.text()
    }
    if (current === request) markdown.value = text
  } catch (cause) {
    if (current === request) error.value = String(cause)
  } finally {
    if (current === request) loading.value = false
  }
}, { immediate: true })

function safeUrl(value: string): string | undefined {
  const compact = value.replace(/[\u0000-\u0020]/g, '')
  if (/^(?:https?:|mailto:|tel:)/i.test(compact) || !/^[a-z][a-z\d+.-]*:/i.test(compact)) return value
  return undefined
}

function renderNode(node: Root | RootContent): VNodeChild {
  const children = 'children' in node ? node.children.map(child => renderNode(child as RootContent)) : []
  switch (node.type) {
    case 'root': return h('div', { class: 'markdown-content' }, children)
    case 'text': return node.value
    case 'paragraph': return h('p', { class: 'mb-3' }, children)
    case 'heading': return h('h' + node.depth, { class: 'mt-4 mb-3' }, children)
    case 'strong': return h('strong', children)
    case 'emphasis': return h('em', children)
    case 'delete': return h('del', children)
    case 'blockquote': return h('blockquote', { class: 'blockquote border-start border-4 ps-3 text-secondary' }, children)
    case 'list': return h(node.ordered ? 'ol' : 'ul', { start: node.ordered ? node.start : undefined }, children)
    case 'listItem': return h('li', { class: 'mb-1' }, [
      ...(typeof node.checked === 'boolean' ? [h('input', { type: 'checkbox', checked: node.checked, disabled: true, class: 'form-check-input me-2', 'aria-label': '任务状态' })] : []),
      ...children
    ])
    case 'code': return h('pre', { class: 'bg-body-tertiary border rounded p-3' }, [h('code', node.value)])
    case 'inlineCode': return h('code', node.value)
    case 'link': return h('a', { href: safeUrl(node.url), title: node.title, rel: 'noopener noreferrer' }, children)
    case 'image': return h('img', { src: safeUrl(node.url), alt: node.alt ?? '', title: node.title, class: 'img-fluid rounded' })
    case 'linkReference': {
      const definition = definitions.value.get(node.identifier.toUpperCase())
      return h('a', { href: definition ? safeUrl(definition.url) : undefined, title: definition?.title }, children)
    }
    case 'imageReference': {
      const definition = definitions.value.get(node.identifier.toUpperCase())
      return h('img', { src: definition ? safeUrl(definition.url) : undefined, alt: node.alt ?? '', class: 'img-fluid' })
    }
    case 'table': return h('div', { class: 'table-responsive' }, [
      h('table', { class: 'table table-bordered table-striped' }, [
        h('thead', [h('tr', node.children[0]?.children.map((cell, index) => h('th', { style: { textAlign: node.align?.[index] ?? undefined } }, cell.children.map(child => renderNode(child)))))]),
        h('tbody', node.children.slice(1).map(row => h('tr', row.children.map((cell, index) => h('td', { style: { textAlign: node.align?.[index] ?? undefined } }, cell.children.map(child => renderNode(child)))))))
      ])
    ])
    case 'thematicBreak': return h('hr')
    case 'break': return h('br')
    case 'html': return node.value
    case 'definition': return null
    default: return h('span', children)
  }
}
const MarkdownBody = defineComponent({ setup: () => () => renderNode(tree.value) })
</script>

<template>
  <div class="markdown-body p-4">
    <div v-if="loading" role="status"><span class="spinner-border spinner-border-sm me-2"></span>正在加载文档…</div>
    <div v-else-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
    <MarkdownBody v-else />
  </div>
</template>

<style scoped>
.markdown-body { overflow-wrap: anywhere; }
.markdown-body :deep(.markdown-content > :first-child) { margin-top: 0 !important; }
.markdown-body :deep(.markdown-content > :last-child) { margin-bottom: 0 !important; }
</style>
