import {type Config, type CleanStatus, useConfigStore } from '../stores/configstore.ts'

export function onConfigUpdate(data: string):void {
    let jsonObject:any = JSON.parse(data);
    if(jsonObject.OutType === "ConfigUpdate") {
        const configStore = useConfigStore();
        configStore.setConfig(jsonObject.Content as Config);
    }
    else if(jsonObject.OutType === "CleanTaskStart") {
        const configStore = useConfigStore();
        configStore.setCleanStatus({ cleaning: true, progress: 0 } as CleanStatus);
    }
    else if (jsonObject.OutType === "CleanTaskProgress") {
        const configStore = useConfigStore();
        configStore.setCleanStatus({ cleaning: true, progress: jsonObject.Content.Progress as number } as CleanStatus);
    }
    else if (jsonObject.OutType === "CleanTaskFinish") {
        const configStore = useConfigStore();
        configStore.setCleanStatus({ cleaning: false, progress: 0 } as CleanStatus);
    }
}

// export default onConfigUpdate
