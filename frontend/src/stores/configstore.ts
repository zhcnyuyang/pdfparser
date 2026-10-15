import { defineStore } from 'pinia'

export interface Config {
    id: number
    storage_dir: string
    confirmed_time: string
    option: string
    mineru_dir: string
    auto_clean_day: number
}

export interface CleanStatus {
    cleaning: boolean | false
    progress: number | 0
}

export const useConfigStore = defineStore('config', {
    state: () => ({
        config: {} as Config,
        cleanStatus: {} as CleanStatus
    }),
    getters: {
        getConfig: (state) => state.config,
        getCleanStatus: (state) => state.cleanStatus
    },
    actions: {
        setConfig(config: Config): void {
            this.config = config
        },
        setCleanStatus(cleanStatus: CleanStatus): void {
            this.cleanStatus = cleanStatus
        }
    }
})
