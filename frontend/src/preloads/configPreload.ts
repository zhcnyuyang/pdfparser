import * as ConfigApi from '../api/configapi.ts'

export function configPreload(): void {
    ConfigApi.getConfig();
    ConfigApi.getCurrentCleanStatus()
}
