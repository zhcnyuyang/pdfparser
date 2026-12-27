import { type Task, useParseTaskStore } from '../stores/taskstore.ts'
import router from '../router'
import { onTranslateTaskUpdate } from './translatetasklistener'

export function onTaskUpdate(data: string):void {
    let jsonObject:any = JSON.parse(data);
    if (jsonObject.OutType?.startsWith('TranslateTask')) {
        onTranslateTaskUpdate(jsonObject)
        return
    }
    if (jsonObject.OutType === 'ParseTaskStart')
    {
        const taskStore = useParseTaskStore()
        const task: Task = {
            id: jsonObject.Content.ParseTaskId,
            sourcePath: jsonObject.Content.ParseTaskSourceFile,
            targetPath: jsonObject.Content.ParseTaskTargFile ?? jsonObject.Content.ParseTaskTargetFile,
            finished: false,
            progress: 0,
            option: jsonObject.Content.ParseTaskOption || 'standard'
        }

        taskStore.addTaskDoing(task)
    }
    else if (jsonObject.OutType === 'ParseTaskFinish')
    {
        const taskStore = useParseTaskStore()
        const task = taskStore.taskDoing.find(item => item.id === jsonObject.Content.ParseTaskId)
        if (task) taskStore.addTaskDone({ ...task, finished: true, progress: 1 })
        taskStore.setNewDone(router.currentRoute.value.name !== 'parse-done')
    }
    else if (jsonObject.OutType === 'ParseTaskProgress')
    {
        const taskStore = useParseTaskStore()
        const task = taskStore.taskDoing.find(item => item.id === jsonObject.Content.ParseTaskId)
        if (task) taskStore.adjustTaskDoing({
            ...task,
            progress: jsonObject.Content.Progress ?? jsonObject.Content.ParseTaskProgress ?? 0,
            stage: jsonObject.Content.Stage ?? task.stage
        })
    }
    else if (jsonObject.OutType === 'ParseTaskStopped')
    {
        useParseTaskStore().removeTaskDoing(jsonObject.Content.ParseTaskId)
    }
    else if (jsonObject.OutType === 'ParseTaskFailed')
    {
        useParseTaskStore().returnTaskToWaiting(jsonObject.Content.ParseTaskId, jsonObject.Content.Error)
    }
    else if (jsonObject.OutType === 'ShutdownAfterTasksResult')
    {
        window.dispatchEvent(new Event('pdfparser-task-shutdown-result'))
    }
    else if (jsonObject.OutType === 'TaskUpdate')
    {
        const taskStore = useParseTaskStore()
        const changes = Array.isArray(jsonObject.Content) ? jsonObject.Content : [jsonObject.Content]
        for (const change of changes) {
            if (change.ParseTaskChangeType === 'delete') taskStore.removeTaskWaiting(change.ParseTaskId)
            else taskStore.adjustTaskWaiting({
                id: change.ParseTaskId,
                sourcePath: change.ParseTaskSourceFile,
                targetPath: change.ParseTaskTargFile ?? change.ParseTaskTargetFile,
                finished: false,
                progress: 0,
                option: change.ParseTaskOption || 'standard'
            })
        }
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
