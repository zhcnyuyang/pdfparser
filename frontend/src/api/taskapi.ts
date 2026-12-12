import { type ApiParseTask, type ApiParseFinishTask, filterSupportedFiles } from './ApiFormat.ts'
import { type Task, useParseTaskStore } from '../stores/taskstore.ts'
import { useConfigStore } from '../stores/configstore.ts'
import { createApp, h } from 'vue'
import CreateParseTask, { type CreateParseTaskResult } from '../components/CreateParseTask.vue'
import { getBridge } from './bridge'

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

export function parseTaskModify(task: ApiParseTask): Promise<void> {
    return getBridge().parse_task_modify({ ...task, targfile: task.targetfile }).then(() => {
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
export function parseTaskDelete(id: number): Promise<void> {
    return getBridge().parse_task_delete(id).then(() => {
        const taskStore:any = useParseTaskStore();
        taskStore.removeTaskWaiting(id);
    });
}

export function parseTaskStop(id: number): Promise<void> {
    return getBridge().parse_task_stop(id)
}

export function currrentParseTask(): void {
    pywebview?.api.current_parse_task().then((tasks: ApiParseTask[]) => {
        const taskStore:any = useParseTaskStore();
        taskStore.clearTaskDoing();
        tasks.forEach((task) => {
            taskStore.adjustTaskDoing({
                id: task.id,
                sourcePath: task.sourcefile,
                targetPath: task.targetfile ?? task.targfile ?? '',
                finished: false,
                progress: task.curprogress ?? 0,
                stage: task.stage,
                option: task.option
            });
        });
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
                targetPath: task.targetfile ?? task.targfile ?? '',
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
                sourcePath: task.sourcefile ?? '',
                targetPath: task.targetfile ?? task.targfile ?? '',
                finished: true,
                progress: 1,
                option: task.option
            });
        });
    });
}

export function parseFinishMore(id: number): Promise<number> {
    return getBridge().parse_finish_more(id).then((tasks: ApiParseFinishTask[]) => {
        const taskStore:any = useParseTaskStore();
        taskStore.addMoreThanOneTaskDone(tasks.map((task: ApiParseFinishTask) => ({
            id: task.id,
            sourcePath: task.sourcefile ?? '',
            targetPath: task.targetfile ?? task.targfile ?? '',
            finished: true,
            progress: 1,
            option: task.option
        })));
        return tasks.length
    });
}

export function parseTaskMore(id: number): Promise<number> {
    return getBridge().parse_task_more(id).then((tasks: ApiParseTask[]) => {
        const taskStore:any = useParseTaskStore();
        tasks.forEach((task: ApiParseTask) => {
            taskStore.addTask({
                id: task.id,
                sourcePath: task.sourcefile,
                targetPath: task.targetfile ?? task.targfile ?? '',
                finished: false,
                progress: 0,
                option: task.option
            });
        });
        return tasks.length
    });
}

function openCreateTaskDialog(
    initialFiles: string[],
    defaultOption: string,
    submit: (result: CreateParseTaskResult) => Promise<void>
): Promise<boolean> {
    return new Promise(resolve => {
        const host = document.createElement('div')
        document.body.appendChild(host)

        let closed = false
        const finish = (created: boolean) => {
            if (closed) return
            closed = true
            app.unmount()
            host.remove()
            resolve(created)
        }

        const app = createApp({
            render: () => h(CreateParseTask, {
                initialFiles,
                defaultOption,
                submit,
                onConfirm: () => finish(true),
                onCancel: () => finish(false)
            })
        })
        app.mount(host)
    })
}

export async function createTask(inputFilePaths: string[]): Promise<void> {
    // Filter the input file paths to only include supported formats
    const supportedFiles:string[] = filterSupportedFiles(inputFilePaths);
    const configStore = useConfigStore()
    const created = await openCreateTaskDialog(supportedFiles, configStore.getConfig.option, result => {
        const tasks: TaskFrontInput[] = result.files.flatMap(file =>
            result.outputs.map(output => ({
                sourcefile: file.path,
                targetfile: joinOutputPath(output.directory, file.outputName, output.extension),
                option: result.option
            }))
        )
        return getBridge().parse_task_new(tasks)
    })
    if (!created) return

    const { default: router } = await import('../router')
    await router.push('/parsedoing')
}

function joinOutputPath(directory: string, baseName: string, extension: string): string {
    const separator = directory.includes('\\') ? '\\' : '/'
    return `${directory.replace(/[\\/]+$/, '')}${separator}${baseName}.${extension}`
}

export function getPathFileType(inputPath: string): string{
    const parts: string[] = inputPath.split('.')
    if (parts.length > 1) {
        return parts[parts.length - 1]
    }

    return 'No Format'
}
