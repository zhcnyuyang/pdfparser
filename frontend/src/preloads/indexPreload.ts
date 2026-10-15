import * as taskApi from '../api/taskapi.ts'
import { configPreload} from "./configPreload.ts";

export function taskPreload(): void {
    configPreload();
    taskApi.parseTaskList();
    taskApi.parseFinishList();
    taskApi.currrentParseTask();
}
