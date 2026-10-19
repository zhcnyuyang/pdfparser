import type * as taskListener from './api/taskListener'
import type * as configListenr from './api/configListener'
import { ApiParseTask, ApiParseFinishTask, ApiParseTaskInput } from './ApiFormat.ts'

type PywebviewApi = {
  shut_down(): void | Promise<void>
  get_config(): Promise<any>
  config_system(config: any): Promise<void>
  get_current_clean_status(): Promise<any>
  do_clean(day: int): Promise<void>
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

  parse_task_new(task: ApiParseTaskInput): Promise<void>
  parse_task_modify(task: ApiParseTask): Promise<void>
  parse_task_delete(id: number): Promise<void>
  parse_task_list(): Promise<ApiParseTask[]>
  parse_task_more(id: number): Promise<ApiParseTask[]>
  parse_task_next(id: number): Promise<ApiParseTask[]>
  parse_finish_list(): Promise<ApiParseFinishTask[]>
  parse_finish_more(id: number): Promise<ApiParseFinishTask[]>
  current_parse_task(): Promise<ApiParseTask | null>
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
