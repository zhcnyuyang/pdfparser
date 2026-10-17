import { type Task, useParseTaskStore } from '../stores/taskstore.ts'

function onTaskUpdate(data: string):void {
    let jsonObject:any = JSON.parse(data);
    if (jsonObject.OutType === 'ParseTaskStart')
    {
        const taskStore = useParseTaskStore()
        const task: Task = {
            id: jsonObject.Content.ParseTaskId,
            sourcePath: jsonObject.Content.ParseTaskSourceFile,
            targetPath: jsonObject.Content.ParseTaskTargetFile,
            finished: false,
            progress: 0,
            option: jsonObject.Content.ParseTaskOption || 'standard'
        }
        taskStore.addTask(task)
    }
    else if (jsonObject.OutType === 'ParseTaskFinish')
    {
        const taskStore = useParseTaskStore()
        taskStore.removeTaskDoing(jsonObject.Content.ParseTaskId)
    }
    else if (jsonObject.OutType === 'ParseTaskProgress' ||
             jsonObject.OutType === 'TaskUpdate')
    {
        const taskStore = useParseTaskStore()
        const task: Task = {
            id: jsonObject.Content.ParseTaskId,
            sourcePath: jsonObject.Content.ParseTaskSourceFile,
            targetPath: jsonObject.Content.ParseTaskTargetFile,
            finished: false,
            progress: jsonObject.Content.ParseTaskProgress || 0,
            option: jsonObject.Content.ParseTaskOption || 'standard'
        }
        taskStore.adjustTaskDoing(task)
    }
}

export default onTaskUpdate
