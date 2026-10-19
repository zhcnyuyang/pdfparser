import { type Task, useParseTaskStore } from '../stores/taskstore.ts'

export function onTaskUpdate(data: string):void {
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

        taskStore.addTaskDoing(task)
    }
    else if (jsonObject.OutType === 'ParseTaskFinish')
    {
        const taskStore = useParseTaskStore()
        taskStore.addTaskDone(jsonObject.Content.ParseTaskId)
    }
    else if (jsonObject.OutType === 'ParseTaskProgress')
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
    else if (jsonObject.OutType === 'TaskUpdate')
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
        taskStore.adjustTaskWaiting(task)
    }
    else if (jsonObject.OutType === 'ParseTaskCreated')
    {
        const taskStore = useParseTaskStore()
        const tasks: Task[] = []
        for (const task of jsonObject.Content) {
            tasks.push({
                id: task.ParseTaskId,
                sourcePath: task.ParseTaskSourceFile,
                targetPath: task.ParseTaskTargFile,
                finished: false,
                progress: 0,
                option: task.ParseTaskOption || 'standard'
            })
        }
        taskStore.addMoreThanOneTask(tasks)
    }
}

// export default onTaskUpdate
