import type { ApiParseTaskInput } from './ApiFormat'
import { getBridge } from './bridge'

export interface Provider {
  id: number
  name: string
  url: string
  models: Model[]
}

export interface Model {
  id: number
  name: string
  providerid: number
  interface: 'OpenAI' | 'Anthropic' | 'Gemini'
}

export type ProviderInput = Omit<Provider, 'id' | 'models'> & { id?: number; secretkey: string }
export type ModelInput = Omit<Model, 'id' | 'interface'> & { id?: number; interface: Model['interface'] | 'auto' }
export type DiscoveredModel = Pick<Model, 'name' | 'interface'>
export type ModelChoice = { modelid: number; effort: string }
export type TranslationConfig =
  | { mode: 'standard'; model: ModelChoice }
  | { mode: 'advanced'; model: Record<'preread' | 'translate' | 'proof' | 'final', ModelChoice> }

export interface TranslationInput {
  sourcefile: string
  targetfile: string
  option: 'BOTH' | 'TRANSLATEONLY'
  targlanguage: string
  config: TranslationConfig
  relatedparsetaskid?: number
  parseIndex?: number
}

export interface TranslationTask extends Omit<TranslationInput, 'targetfile' | 'parseIndex' | 'relatedparsetaskid'> {
  id: number
  targfile: string
  relatedparsetaskid: number | null
  status: 'unparsed' | 'waiting' | 'doing' | 'done'
  starttime: string
  finishtime: string
  progress: number
  stage: string
  error: string
}

export function createTasks(parses: ApiParseTaskInput[], translations: TranslationInput[]): Promise<void> {
  return getBridge().create_tasks(parses, translations)
}

export function listProviders() { return getBridge().list_providers() }
export function normalizeProviderUrl(url: string) { return getBridge().normalize_provider_url(url) }
export function saveProvider(provider: ProviderInput) { return getBridge().save_provider(provider) }
export function deleteProvider(id: number) { return getBridge().delete_provider(id) }
export function discoverModels(providerId: number) { return getBridge().discover_models(providerId) }
export function addModels(providerId: number, names: string[]) { return getBridge().add_models(providerId, names) }
export function saveModel(model: ModelInput) { return getBridge().save_model(model) }
export function deleteModel(id: number) { return getBridge().delete_model(id) }
export function testModel(id: number, effort = '') { return getBridge().test_model(id, effort) }
export function translationTasks(before = 0, through = 0) { return getBridge().translate_task_list(before, through) }
export function deleteTranslation(id: number) { return getBridge().translate_task_delete(id) }
export function retryTranslation(id: number) { return getBridge().translate_task_retry(id) }
