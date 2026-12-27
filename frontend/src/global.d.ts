import type * as taskListener from './api/tasklistener'
import type * as configListenr from './api/configListener'
import type { ApiParseTask, ApiParseFinishTask, ApiParseTaskInput } from './api/ApiFormat.ts'
import type { DiscoveredModel, ModelInput, Provider, ProviderInput, TranslationInput, TranslationTask } from './api/translatetaskapi'

export type ShutdownAfterTasksStatus = 'off' | 'waiting' | 'armed' | 'failed'

type PywebviewApi = {
  shut_down(): void | Promise<void>
  get_shutdown_after_tasks(): Promise<ShutdownAfterTasksStatus>
  set_shutdown_after_tasks(enabled: boolean): Promise<ShutdownAfterTasksStatus>
  get_config(): Promise<any>
  config_system(config: any): Promise<void>
  get_current_clean_status(): Promise<any>
  do_clean(day: number): Promise<void>
  select_directory(path: string): Promise<string | null>
  select_target_file(path: string): Promise<string | null>
  open_target_directory(path: string): Promise<void>
  open_target_file(path: string): Promise<void>
  select_source_files(): Promise<string[]>
  get_directory_browser_state(): Promise<{
    home: string
    drives: Array<{ path: string; free: number; total: number }>
  }>
  list_directory(path: string): Promise<{
    path: string
    parent: string
    folders: Array<{ name: string; path: string }>
  }>

  parse_task_new(task: ApiParseTaskInput[]): Promise<void>
  parse_task_modify(task: ApiParseTask): Promise<void>
  parse_task_delete(id: number): Promise<void>
  parse_task_stop(id: number): Promise<void>
  parse_task_list(): Promise<ApiParseTask[]>
  parse_task_more(id: number): Promise<ApiParseTask[]>
  parse_task_next(id: number): Promise<ApiParseTask[]>
  parse_finish_list(): Promise<ApiParseFinishTask[]>
  parse_finish_more(id: number): Promise<ApiParseFinishTask[]>
  current_parse_task(): Promise<ApiParseTask[]>
  list_providers(): Promise<Provider[]>
  normalize_provider_url(url: string): Promise<string>
  save_provider(provider: ProviderInput): Promise<number>
  delete_provider(id: number): Promise<void>
  discover_models(providerId: number): Promise<DiscoveredModel[] | null>
  add_models(providerId: number, names: string[]): Promise<number>
  save_model(model: ModelInput): Promise<number>
  delete_model(id: number): Promise<void>
  test_model(id: number, effort: string): Promise<void>
  create_tasks(parses: ApiParseTaskInput[], translations: TranslationInput[]): Promise<void>
  translate_task_list(before: number, through: number): Promise<TranslationTask[]>
  translate_task_delete(id: number): Promise<void>
  translate_task_retry(id: number): Promise<void>
}

declare global {
  interface Window {
    taskListener: typeof taskListener
    configListener: typeof configListenr
    pywebview?: {
      api: PywebviewApi
    }
  }

  const pywebview: Window['pywebview']
}

export {}
