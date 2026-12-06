import { defineStore } from 'pinia'

export interface Task {
    id: number
    sourcePath: string
    targetPath: string
    finished: boolean
    progress: number | 0
    stage?: string
    option: string | 'standard'
    error?: string
}

interface ParseTaskState {
    taskDoing: Task[]
    taskDone: Task[]
    taskWaiting: Task[]
    newDone: boolean
}

export const useParseTaskStore = defineStore('task', {
    state: (): ParseTaskState => ({
        taskDoing: [] as Task[],
        taskDone: [] as Task[],
        taskWaiting: [] as Task[],
        newDone: false
    }),
    actions: {
        removeTaskDoing(taskId: number):void {
            this.taskDoing = this.taskDoing.filter(t => t.id !== taskId)
        },
        adjustTaskDoing(task: Task):void {
            const index = this.taskDoing.findIndex(t => t.id === task.id)
            if (index !== -1) {
                this.taskDoing[index] = task
            } else {
                this.addTaskDoing(task)
            }
        },
        removeTaskWaiting(taskId: number):void {
            this.taskWaiting = this.taskWaiting.filter(t => t.id !== taskId)
        },
        addTask(task:Task):void {
            if (!this.taskWaiting.some(item => item.id === task.id)) this.taskWaiting.push(task)
        },
        addMoreThanOneTask(tasks: Task[]):void {
            tasks.forEach(task => this.addTask(task))
        },
        adjustTaskWaiting(task: Task):void {
            const index = this.taskWaiting.findIndex(t => t.id === task.id)
            if (index !== -1) {
                this.taskWaiting[index] = task
            }
        },
        addTaskDoing(task: Task):void {
            this.removeTaskWaiting(task.id)
            this.removeTaskDoing(task.id)
            this.taskDoing.push(task)
        },
        returnTaskToWaiting(taskId: number, error: string):void {
            const task = this.taskDoing.find(item => item.id === taskId)
            if (task) {
                this.removeTaskDoing(taskId)
                this.addTask({ ...task, progress: 0, stage: undefined, error })
                this.taskWaiting.sort((left, right) => left.id - right.id)
            }
        },
        addTaskDone(task: Task):void {
            this.removeTaskDoing(task.id)
            if (!this.taskDone.some(item => item.id === task.id)) {
                this.taskDone.push(task)
                this.taskDone.sort((left, right) => right.id - left.id)
            }
        },
        addMoreThanOneTaskDone(tasks: Task[]):void {
            tasks.forEach(task => this.addTaskDone(task))
        },
        insertTaskDoneAtBeginning(tasks: Task[]):void {
            this.taskDone.unshift(...tasks)
        },
        clearTaskWaiting():void {
            this.taskWaiting = []
        },
        clearTaskDone():void {
            this.taskDone = []
        },
        clearTaskDoing():void {
            this.taskDoing = []
        },
        AllClear():void {
            this.taskDoing = []
            this.taskWaiting = []
            this.taskDone = []
        },
        setNewDone(newDone: boolean):void {
            this.newDone = newDone
        }
    },
    getters: {
        getTaskDoing(): Task[] {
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
            return this.taskWaiting.length + this.taskDoing.length
        },
        ifnewDone(): boolean {
            return this.newDone
        },
        getTaskDoingOfId(): (inId: number) => Task {
            return (inId: number): Task =>
                this.taskDoing.find(task => task.id === inId) ?? ({} as Task)
        },
        getTaskDoneOfId(): (inId: number) => Task {
            return (inId: number): Task =>
                this.taskDone.find(task => task.id === inId) ?? ({} as Task)
        },
        getTaskWaitingOfId(): (inId: number) => Task {
            return (inId: number): Task =>
                this.taskWaiting.find(task => task.id === inId) ?? ({} as Task)
        },
        getTaskOfId(): (inId: number) => Task {
            return (inId: number): Task =>
                this.taskWaiting.find(task => task.id === inId) ??
                this.taskDoing.find(task => task.id === inId) ??
                this.taskDone.find(task => task.id === inId) ??
                ({} as Task)
        }
    }
})
