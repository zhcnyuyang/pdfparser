import { type ApiParseTask, type ApiParseFinishTask, filterSupportedFiles } from './ApiFormat.ts'
import { type Task, useParseTaskStore } from '../stores/taskstore.ts'
import { useConfigStore } from '../stores/configstore.ts'
import { createApp, h } from 'vue'
import CreateParseTask, { type CreateParseTaskResult } from '../components/CreateParseTask.vue'

export type TaskFrontInput = {
    sourcefile: string
    targetfile: string
    option: string
}

export function parseTaskNew(tasks: TaskFrontInput[]): void {
    pywebview?.api.parse_task_new(tasks).then(() => {
       const taskStore:any = useParseTaskStore();
       tasks.forEach((task: TaskFrontInput) => {
           const newTask: Task = {
               id: 0, // ID will be assigned by the backend
               sourcePath: task.sourcefile,
               targetPath: task.targetfile,
               finished: false,
               progress: 0,
               option: task.option
           };
           taskStore.addTask(newTask);
       });
    });
}

export function parseTaskModify(task: ApiParseTask): void {
    pywebview?.api.parse_task_modify(task).then(() => {
        const taskStore:any = useParseTaskStore();
        taskStore.adjustTaskWaiting({
            id: task.id,
            sourcePath: task.sourcefile,
            targetPath: task.targetfile,
            finished: false,
            progress: 0,
            option: task.option
        });
    });
}

//parseTaskDelete
export function parseTaskDelete(id: number): void {
    pywebview?.api.parse_task_delete(id).then(() => {
        const taskStore:any = useParseTaskStore();
        taskStore.removeTaskWaiting(id);
    });
}

export function currrentParseTask(): void {
    pywebview?.api.current_parse_task().then((task: ApiParseTask | null) => {
        const taskStore:any = useParseTaskStore();
        if (task) {
            taskStore.adjustTaskDoing({
                id: task.id,
                sourcePath: task.sourcefile,
                targetPath: task.targetfile,
                finished: false,
                progress: 0,
                option: task.option
            });
        } else {
            taskStore.removeTaskDoing();
        }
    });
}

export function parseTaskList(): void {
    pywebview?.api.parse_task_list().then((tasks: ApiParseTask[]) => {
        const taskStore:any = useParseTaskStore();
        taskStore.clearTaskWaiting();
        tasks.forEach((task) => {
            taskStore.addTask({
                id: task.id,
                sourcePath: task.sourcefile,
                targetPath: task.targetfile,
                finished: false,
                progress: 0,
                option: task.option
            });
        });
    });
}

export function parseFinishList(): void {
    pywebview?.api.parse_finish_list().then((tasks: ApiParseFinishTask[]) => {
        const taskStore:any = useParseTaskStore();
        taskStore.clearTaskDone();
        tasks.forEach((task: ApiParseFinishTask) => {
            taskStore.addTaskDone({
                id: task.id,
                sourcePath: '', // Source path is not provided in finish list
                targetPath: task.targetfile,
                finished: true,
                progress: 100,
                option: task.option
            });
        });
    });
}

export function parseFinishMore(id: number): void {
    pywebview?.api.parse_finish_more(id).then((tasks: ApiParseFinishTask[]) => {
        const taskStore:any = useParseTaskStore();
        taskStore.insertTaskDoneAtBeginning(tasks.map((task: ApiParseFinishTask) => ({
            id: task.id,
            sourcePath: '', // Source path is not provided in finish list
            targetPath: task.targetfile,
            finished: true,
            progress: 100,
            option: task.option
        })));
    });
}

export function parseTaskMore(id: number): void {
    pywebview?.api.parse_task_more(id).then((tasks: ApiParseTask[]) => {
        const taskStore:any = useParseTaskStore();
        tasks.forEach((task: ApiParseTask) => {
            taskStore.addTask({
                id: task.id,
                sourcePath: task.sourcefile,
                targetPath: task.targetfile,
                finished: false,
                progress: 0,
                option: task.option
            });
        });
    });
}

function openCreateTaskDialog(
    initialFiles: string[],
    defaultOption: string
): Promise<CreateParseTaskResult | null> {
    return new Promise(resolve => {
        const host = document.createElement('div')
        document.body.appendChild(host)

        let closed = false
        const finish = (result: CreateParseTaskResult | null) => {
            if (closed) return
            closed = true
            app.unmount()
            host.remove()
            resolve(result)
        }

        const app = createApp({
            render: () => h(CreateParseTask, {
                initialFiles,
                defaultOption,
                onConfirm: (result: CreateParseTaskResult) => finish(result),
                onCancel: () => finish(null)
            })
        })
        app.mount(host)
    })
}

export async function createTask(inputFilePaths: string[]): Promise<void> {
    // Filter the input file paths to only include supported formats
    const supportedFiles:string[] = filterSupportedFiles(inputFilePaths);
    const configStore = useConfigStore()
    const result = await openCreateTaskDialog(supportedFiles, configStore.getConfig.option)
    if (!result) return

    let taskId = Date.now()
    const tasks: Task[] = result.files.flatMap(sourcePath =>
        result.outputs.map(output => ({
            id: taskId++,
            sourcePath,
            targetPath: output.directory,
            finished: false,
            progress: 0,
            option: result.option
        }))
    )

    useParseTaskStore().addMoreThanOneTask(tasks)
}

export function getPathFileType(inputPath: string): string{
    const parts: string[] = inputPath.split('.')
    if (parts.length > 1) {
        return parts[parts.length - 1]
    }

    return 'No Format'
}
