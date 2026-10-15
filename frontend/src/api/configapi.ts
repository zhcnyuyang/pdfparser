import {type Config, type CleanStatus, useConfigStore } from '../stores/configstore.ts'

export interface ConfigInput {
    storage_dir?: string
    option?: string
    mineru_dir?: string
    auto_clean_day?: number
}

export function getConfig(): void {
    pywebview?.api.get_config().then((config: Config) => {
        const configStore = useConfigStore();
        configStore.setConfig(config);
    });
}

export function setConfig(config: ConfigInput): void {
    pywebview?.api.config_system(config).then(() => {
        pywebview?.api.config_system(config);
        getConfig();
    });
}

export function getCurrentCleanStatus(): void {
    pywebview?.api.get_current_clean_status().then((cleanStatus: CleanStatus) => {
        const configStore = useConfigStore();
        configStore.setCleanStatus(cleanStatus);
    });
}

export function doClean(day: number): void {
    pywebview?.api.do_clean(day).then(() => {
        getCurrentCleanStatus();
    });
}
