import {type Config, type CleanStatus, useConfigStore } from '../stores/configstore.ts'
import { getBridge } from './bridge'

export interface ConfigInput {
    storage_dir?: string
    option?: string
    mineru_dir?: string
    auto_clean_day?: number
}

export function getConfig(): Promise<void> {
    return getBridge().get_config().then((config: Config) => {
        const configStore = useConfigStore();
        if (config) configStore.setConfig(config);
    });
}

export function setConfig(config: ConfigInput): Promise<void> {
    return getBridge().config_system(config).then(() => {
        return getConfig();
    });
}

export function getCurrentCleanStatus(): Promise<void> {
    return getBridge().get_current_clean_status().then((cleanStatus: CleanStatus) => {
        const configStore = useConfigStore();
        configStore.setCleanStatus(cleanStatus);
    });
}

export function doClean(day: number): Promise<void> {
    if (!Number.isInteger(day) || day < 0) return Promise.reject(new Error('清理天数必须是非负整数。'))
    return getBridge().do_clean(day).then(() => {
        return getCurrentCleanStatus();
    });
}
