import * as taskApi from '../api/taskapi.ts'
import { configPreload} from "./configPreload.ts";
import { useTranslateTaskStore } from '../stores/translatetaskstore'

export function taskPreload(): void {
    configPreload();
    taskApi.parseTaskList();
    taskApi.parseFinishList();
    taskApi.currrentParseTask();
    void useTranslateTaskStore().refresh()
}
