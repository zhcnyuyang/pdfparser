# 清理功能

## 1.概述

清理功能用于清理先前生成的，不用的中间文件以及图片等缓存。全部定义在cleanthread.py中。

## 2.基础函数

### 2.1 clean_a_task

#### 功能

清理一个pdf解析任务的中间文件。

#### 参数

id，int值，为被清理的任务在parsetasks中的id。

#### 流程

在parsetasks中找到该id，没找到就返回True，如果该id的finish为0就返回False。

如果finish为1：

在generatetasks表中找到status为waiting或working，sourcefile和option与该任务一致的行。如果找到了就返回False，没找到，就继续：

在images中找到task为该task的行，逐个根据path找到图片路径，然后删除图片，最后删除images里的这些记录。

删除parsetasks中该行的targfile，然后删除parsetasks中的该条记录，返回True。

### 2.2 clean_tasks_before

#### 功能

删除一定天数之前的任务。

#### 参数

day，int值，为要删除多少天之前的任务。0表示删除所有。例如，day=5，表示删除截止到五天前的数据。

#### 流程

算出截止日期，在parsetasks中找到last_use_time早于该日期的记录，逐个执行clean_a_task。返回是True还是False都没关系，没删除成的就不管了。

运行中全程向queueOut中发送清理任务进度信号。按照清理的历史解析任务数量计算进度。完成记为1。每一项无论是否清理都一律算做完成。

### 2.3 基础变量

#### 2.3.1 clean_status

在parse_utilities.py中定义一个全局的结构体变量，名为**clean_status**，参数包括：

**cleaning：**bool类型，默认为False，表示现在是否正在清理。

**progress：**浮点类型，默认为0。表示当前清理进度。

#### 2.3.2 clean_current_task

在parse_utilities.py中定义一个全局的结构体变量，名为**clean_current_task**，参数包括：

**days_before：**int类型，表示要清理多长时间之前的。默认为-1。

## 3.queueIn信号

### 3.1 清理任务提交信号

#### 结构

##### InType

值为"CleanTaskCommit"

##### Content

一个字段，"daysbefore"，为int值，表示要清理这些天之前的

#### 功能

向后台提交解析任务

#### 示例

```json
{
    "InType":"CleanTaskCommit",
    "Content":{
        "daysbefore": 5
    }
}
```

#### 处理方式

接收到信号之后，先检查clean_status.cleaning。如果为True就向queueOut中发送清理任务打回信号然后结束。反之：

clean_status.cleaning设为True，clean_current_task.days_before设为daysbefore的值。

## 4.queueOut信号

### 4.1 处理方式

渲染进程收到后向前端转发，但是本文档中的几个queueOut信号是转发到src/api/configListener.ts的onConfigUpdate函数里。

### 4.2 清理任务开始信号

#### 结构

##### OutType

值为"CleanTaskStart"。

##### Content

无

#### 功能

告知解析任务开始

#### 示例

```json
{
    "OutType":"CleanTaskStart"
}
```

### 4.3 清理任务完成信号

#### 结构

##### OutType

值为"CleanTaskFinish"。

##### Content

无

#### 功能

告知清理任务完成。

#### 示例

```json
{
    "OutType":"CleanTaskFinish"
}
```

### 4.4 清理任务进度信号

#### 结构

##### OutType

值为"CleanTaskProgress"。

##### Content

一个结构体，包含1个字段：

**Progress：**一个浮点数值，为clean_status的progress值。

#### 功能

告知清理任务进度

#### 示例

```json
{
    "OutType":"CleanTaskProgress",
    "Content":{
        "Progress":0.45
    }
}
```

### 4.5 清理任务打回信号

#### 结构

**OutType:**值为"CleanTaskPushback"。

无Content。

#### 功能

告知现在无法提交清理任务

#### 示例

```json
{
    "OutType":"CleanTaskPushback"
}
```

## 5.实现流程

在主进程中再建一个线程池，线程数为1。在线程池里运行循环：

首先遇到一个条件变量，在clean_status.cleaning=False的时候阻塞，为True的时候放行。

然后读取clean_current_task的daysbefore值。如果是-1就表示不清理，clean_status.cleaning置为False，然后跳过本次循环。

queueOut中发送清理任务开始信号。

调用clean_tasks_before，参数为clean_current_task的daysbefore值。

queueOut中发送清理任务完成信号。

同时，workthread.py中负责解析任务循环的那个线程，在循环开头再加一个条件变量：每次开始循环的时候，clean_status.cleaning=True的时候阻塞，为False的时候放行。

## 6.WebAPI接口

这是需要新增的WebApi接口，在WebApi里定义。

### 6.1 get_current_clean_status

#### 功能

获取现在的解析状态。

#### 参数

无

#### 流程

返回clean_status。

### 6.2 do_clean

#### 功能

提交解析任务。

#### 参数

day，int值，为要删除多少天之前的任务。0表示删除所有。

#### 流程

向queueIn管道中发送清理任务提交信号，daysbefore为days值。