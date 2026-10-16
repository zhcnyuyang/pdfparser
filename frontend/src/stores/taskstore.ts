import { defineStore } from 'pinia'

export interface Task {
    id: number
    sourcePath: string
    targetPath: string
    finished: boolean
    progress: number | 0
    option: string | 'standard'
}

export const useParseTaskStore = defineStore('task', {
    state: () => ({
        taskDoing: {} as Task,
        taskDone: [] as Task[],
        taskWaiting: [] as Task[],
        newDone: false
    }),
    actions: {
        removeTaskDoing():void {
            this.taskDoing = {} as Task
        },
        adjustTaskDoing(task: Task):void {
            this.taskDoing = task
        },
        addTask(task:Task):void {
            this.taskWaiting.push(task)
        },
        addMoreThanOneTask(tasks: Task[]):void {
            this.taskWaiting.push(...tasks)
        },
        adjustTaskWaiting(task: Task):void {
            const index = this.taskWaiting.findIndex(t => t.id === task.id)
            if (index !== -1) {
                this.taskWaiting[index] = task
            }
        },
        removeTaskWaiting(taskId: number):void {
            this.taskWaiting = this.taskWaiting.filter(t => t.id !== taskId)
        },
        addTaskDone(task: Task):void {
            this.taskDone.push(task)
        },
        addMoreThanOneTaskDone(tasks: Task[]):void {
            this.taskDone.push(...tasks)
        },
        insertTaskDoneAtBeginning(tasks: Task[]):void {
            this.taskDone.unshift(...tasks)
        },
        getTaskTargFileType(): string {
            if (this.taskDoing.targetPath) {
                const parts: string[] = this.taskDoing.targetPath.split('.')
                if (parts.length > 1) {
                    return parts[parts.length - 1]
                }
            }
            return ''
        },
        clearTaskWaiting():void {
            this.taskWaiting = []
        },
        clearTaskDone():void {
            this.taskDone = []
        },
        AllClear():void {
            this.taskDoing = {} as Task
            this.taskWaiting = []
            this.taskDone = []
        },
        setNewDone(newDone: boolean):void {
            this.newDone = newDone
        }
    },
    getters: {
        getTaskDoing(): Task {
            return this.taskDoing
        },
        getTaskWaiting(): Task[] {
            return this.taskWaiting
        },
        getTaskDone(): Task[] {
            return this.taskDone
        },
        isTaskDoingEmpty(): boolean {
            return Object.keys(this.taskDoing).length === 0
        },
        isTaskDoneEmpty(): boolean {
            return this.taskDone.length === 0
        },
        isTaskWaitingEmpty(): boolean {
            return this.taskWaiting.length === 0
        },
        getTaskUndoneCount(): number {
            return this.taskWaiting.length + (this.taskDoing.id ? 1 : 0)
        },
        ifnewDone(): boolean {
            return this.newDone
        }
    }
})
