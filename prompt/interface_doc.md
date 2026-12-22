# 接口文档

## 1.软件结构
本软件由三部分组成：

1.**主进程**，负责运行和管理整个应用程序的生命周期，维护系统托盘以及渲染进程的启停，并管理用于运行MinerU的独立解析子进程。

2.**渲染进程**，基于pywebview，负责管理webview窗口，显示用户界面，并与主进程通过管道进行通信。

3.**前端页面**，基于vue3+Bootstrap+vite，用于展示用户界面，并与渲染进程通信。

## 2.接口说明
### 2.1 主进程与渲染进程接口
主进程与渲染进程之间通过管道进行通信，有以下两个管道：

1. **queueIn**：用于渲染进程向主进程发送请求，主进程接收请求后进行处理。
2. **queueOut**：用于主进程向渲染进程发送响应，渲染进程接收响应后进行处理。

### 2.2 渲染进程与前端之间接口
渲染进程与前端之间通过jsapi进行双向通信。

## 3.queueIn管道

queueIn管道为渲染进程向主进程发送的内容。为字符串格式，是一个json结构。

### 3.1 基本结构

queueIn传送的内容是一个字符串，内容为一个json结构体，包含两个字段：

**InType**

字符串，为消息类型。

**Content**

内容，为结构体，结构不固定。部分信号没有这个字段，只有InType。

#### 示例

```json
{
    "InType":"消息类型",
    "Content":{
        //结构体内容，可选。
    }
}
```
### 3.2 退出应用信号

#### 结构

InType值为"Close"，无Content。

#### 功能

主进程收到后，应关闭程序。

#### 示例

```json
{
    "InType":"Close"
}
```

### 3.3 应用设置信号

#### 结构

InType值为"ApplyConfig"，无Content。

#### 功能

主进程接收到之后，应当调用parse_utilities.apply_config函数，只需调用即可。数据库内容已经由渲染进程写好了。

#### 示例

```json
{
    "InType":"ApplyConfig"
}
```

### 3.4 解析任务新建信号

#### 结构

**InType**

值为"NewParseTask"。无Content。

#### 功能

告知主进程出现了新的解析任务。具体处理流程详情请见本文档《6.主进程处理解析任务流程》。

#### 示例

```json
{
    "InType":"NewParseTask"
}
```

### 3.5 解析任务停止信号

InType 为 `ParseTaskStop`，Content 包含 `ParseTaskId`（generatetasks 的 id）。解析线程通过独立子进程执行 MinerU，并复用该子进程处理后续任务。主进程收到停止请求后终止对应的解析子进程，使解析线程退出，清理未完成的解析缓存（包括临时文件），然后启动新的解析线程继续处理队列。

```json
{"InType":"ParseTaskStop","Content":{"ParseTaskId":3}}
```

### 3.6 处理流程

主进程的消息线程监听 `queueIn`，按 `InType` 分发消息。`ApplyConfig` 交给 `parse_utilities.apply_config()`，其他请求按各自的消息结构读取 `Content`。

自动关机开关由主进程和渲染进程共享的 `parse_utilities.shutdown_after_tasks` 保存。前端通过 [WebApi](renderprocess_doc.md#212-查询自动关机状态) 读写该状态，无需发送 `queueIn` 消息。主进程的消息线程即使未收到请求，也会定期检查自动关机条件。

## 4. queueOut管道

### 4.1 基本结构
queueOut传送的内容是一个字符串，内容为一个json结构体，包含两个字段：

**OutType**

字符串，为消息类型。

**Content**

内容为 JSON 对象或数组，字段取决于 `OutType`。部分消息省略 `Content`。

#### 示例

```json
{
    "OutType":"消息类型",
    "Content":{
        //结构体内容，可选。
    }
}
```

### 4.2 解析任务开始信号

#### 结构

**OutType**

值为ParseTaskStart

**Content**

一个结构体，包含以下字段：
ParseTaskId，目标任务的id，取数据库中generatetasks表该任务行的id列值。

ParseTaskSourceFile，取数据库中generatetasks表该任务行的sourcefile列值。

ParseTaskTargFile，取数据库中generatetasks表该任务行的targfile列值。

ParseTaskOption，取数据库中generatetasks表该任务行的option列值。

#### 功能

向渲染进程宣布一个解析任务开始。

#### 示例

```json
{
    "OutType":"ParseTaskStart",
    "Content":{
        "ParseTaskId":3,
        "ParseTaskSourceFile":"C:/test.pdf",
        "ParseTaskTargFile":"D:/targ.epub",
        "ParseTaskOption":"standard"
    }
}
```

### 4.3 解析任务进度信号

#### 结构

**OutType**

值为ParseTaskProgress

**Content**

一个结构体，包含以下字段：
ParseTaskId，目标任务的id，取数据库中generatetasks表该任务行的id列值。

Progress，目标任务的进度百分比，完成记为1。

Stage，可选的当前阶段，取值为 `prepare`、`rasterize`、`layout`、`extract`、`postprocess`、`export` 或 `cpu_recovery`。

#### 功能

向渲染进程宣布一个解析任务达到某进度。

#### 示例

```json
{
    "OutType":"ParseTaskProgress",
    "Content":{
        "ParseTaskId":3,
        "Progress":0.70
    }
}
```


### 4.4 解析任务完成信号

#### 结构

**OutType**

值为ParseTaskFinish

**Content**

一个结构体，包含一个字段：
ParseTaskId，目标任务的id，取数据库中generatetasks表该任务行的id列值。

#### 功能

向渲染进程宣布一个解析任务结束。

#### 示例

```json
{
    "OutType":"ParseTaskFinish",
    "Content":{
        "ParseTaskId":3
    }
}
```

### 4.5 解析任务停止完成信号

OutType 为 `ParseTaskStopped`，Content 包含 `ParseTaskId`。任务从 generatetasks 删除且清理流程结束后发送，前端据此移除正在解析的任务。

```json
{"OutType":"ParseTaskStopped","Content":{"ParseTaskId":3}}
```

### 4.6 自动关机结果信号

主进程完成自动关机处理后向 `queueOut` 发送 `ShutdownAfterTasksResult`。`Content` 是空对象。成功提交 Windows 关机请求后，共享状态为 `off`。检查任务状态或执行关机命令失败时，共享状态为 `failed`，错误写入程序日志。

```json
{"OutType":"ShutdownAfterTasksResult","Content":{}}
```

### 4.7 处理流程

页面加载后，渲染进程的消息线程读取 `queueOut`，检查 `OutType` 并通过 `evaluate_js` 转发原始 JSON 字符串。[清理消息](clean.md#4queueout信号)交给 `window.configListener.onConfigUpdate`。包括 `ShutdownAfterTasksResult` 在内的其他消息交给 `window.taskListener.onTaskUpdate`。

## 5. 渲染进程向前端发送的内容

### 5.1 结构

同4.1

### 5.2 解析任务开始信号

同4.2

### 5.3 解析任务进度信号

同4.3。

### 5.4 解析任务完成信号

同4.4。

### 5.5 解析任务变更信号

#### 功能

渲染进程修改或删除待解析任务后，向前端发送该消息。

#### 结构

**OutType：**TaskUpdate

**Content：**为一个结构体数组，数组里的每一项包括:

ParseTaskId，目标任务的id，取数据库中generatetasks表该任务行的id列值。

ParseTaskChangeType，更改类型，取值为 `modify` 或 `delete`。

ParseTaskSourceFile，取数据库中generatetasks表该任务行的sourcefile列值。delete类变更可以不含此字段。

ParseTaskTargFile，取数据库中generatetasks表该任务行的targfile列值。delete类变更可以不含此字段。

ParseTaskOption，取数据库中generatetasks表该任务行的option列值。delete类变更可以不含此字段。

#### 示例

```json
{
    "OutType":"TaskUpdate",
    "Content":[
        {
            "ParseTaskId":1,
            "ParseTaskChangeType":"delete"
        },
        {
            "ParseTaskId":2,
            "ParseTaskChangeType":"modify",
            "ParseTaskSourceFile":"C:/a.pdf",
            "ParseTaskTargFile":"D:/a.epub",
            "ParseTaskOption":"standard"
        }
    ]
}
```



#### 调用时机

在WebApi类的parse_task_modify和parse_task_delete末尾。

### 5.6 设置应用信号

#### 功能

告知前端设置已更改

#### 结构

**OutType：**ConfigUpdate

**Content：**为一个结构体，字段包括：storage_dir，option，mineru_dir，auto_clean_day

#### 示例

```json
{
    "OutType":"ConfigUpdate",
    "Content":{
        "storage_dir":"F:/temp",
        "option":"standard",
        "mineru_dir":"F:/mineru",
        "auto_clean_day":15
    }
}
```

#### 调用时机

在config_system的结尾

### 5.7 解析任务新建信号

`WebApi.parse_task_new()` 提交写入后，先直接向 `window.taskListener.onTaskUpdate` 发送 `ParseTaskCreated`，再向 `queueIn` 发送 `NewParseTask` 唤醒主进程。前端收到的 `Content` 是数组，每项包含 `ParseTaskId`、`ParseTaskSourceFile`、`ParseTaskTargFile` 和 `ParseTaskOption`。

### 5.8 自动关机结果信号

渲染进程将第 4.6 节的 `ShutdownAfterTasksResult` 转发给 `window.taskListener.onTaskUpdate`。该监听器派发浏览器事件 `pdfparser-task-shutdown-result`。`PageBase.vue` 收到事件后调用 `window.pywebview.api.get_shutdown_after_tasks()`，用返回状态更新底栏复选框和错误提示。

### 5.9 发送流程

渲染进程通过 `evaluate_js` 调用前端监听器，参数为完整的 JSON 字符串。解析和自动关机消息交给 `window.taskListener.onTaskUpdate`。`ConfigUpdate` 和清理消息交给 `window.configListener.onConfigUpdate`。

## 6. 主进程处理解析任务流程

### 6.1 解析任务流程

### 函数定义

解析任务所有函数，消息处理，线程定义全都定义在workthread.py里。

#### do_parse_pdf函数

##### 功能

把pdf文件解析为MinerU的json中间格式，供后续渲染md或epub文件。

##### 参数

**sourcepath：**一个字符串类型，为待解析pdf的路径。

**option：**字符串类型，解析档位。

##### 返回值

bool类型，true表示成功，false表示失败。

##### 流程

启动函数后，在parsetask表里，找到sourcefile一列值为sourcepath变量值，并且option为option变量值的行，如果finish值为1，直接返回true，如果为0，继续后续步骤。

读取targfile的值，targfile为解析成的json文件的完整路径。为.json扩展名。这个文件所在目录为图片等资源文件的存放位置。

表中option为解析档位选项，分为standard和advanced，对应MinerU的standard和advanced。

开始解析，调用MinerU函数进行解析。json路径为targfile，图片等存储路径为targfile所在目录（没有就创建），档位为option。解析时时不时在queueOut管道中发送进度信号。每解析出来一个图片，并将其存储到目录里之后，就在images表里创建一个记录，path为图片存储路径，time为创建时间，字符串类型，年月日时分秒毫秒。task为当前解析任务在parsetask表里的id。并且图片在json中的路径要是它在该目录中的路径。

解析完成后，编辑parsetask表里对应行，finish置为1，finish_time为完成时间，字符串类型，年月日时分秒毫秒。

#### render_epub函数

##### 功能
用MinerU的epub渲染函数，将MinerU的json中间文件渲染为epub。

##### 参数

**sourcepath：**MinerU的json中间文件路径。

**targfile：**输出的epub文件路径。

##### 流程

调用MinerU的epub渲染函数生成路径为targfile的epub文件。运行期间不断向queueOut管道输出进度信号。

#### render_md函数

##### 功能

用MinerU的markdown渲染函数，将MinerU的json中间文件渲染为markdown。

##### 参数

**sourcepath：**MinerU的json中间文件路径。

**targfile：**输出的md文件路径。

##### 流程

调用MinerU的epub渲染函数生成路径为targfile的md文件。如果文档中有图片，在目标文件同级目录中创建文件名_resource的文件夹，将资源存放在这里。并让md文件通过相对路径指向该目录里的内容。运行期间不断向queueOut管道输出进度信号。

#### do_task函数

##### 功能

进行完整的文档解析任务并输出epub或md文件。

##### 参数

**sourcepath：**一个字符串类型，为待解析pdf的路径。

**targfile：**输出的epub或md文件路径。

**option：**字符串类型，解析档位。

##### 流程

首先读取parsetasks表，找到sourcepath，option的值均与参数一致，且finish为1的行。如果找到了，就取targfile的值为中间文件路径。如果没找到，就在parsetasks里新建一个行，sourcefile，option均与参数一致，finish为0。targfile为中间文件的路径。设置规则如下：中间文件的目录，是parse_utilities.STORAGE_DIR的值。文件名是 pdf文件原名_pdf.json。取生成的中间文件路径。

然后调用do_parse_pdf函数，解析出中间文件。

然后，根据targfile的后缀判断目标文件是markdown还是epub，调用render_epub或render_md。转换出文件。

### 信号变量

在workthread.py里定义变量taskleft，bool类型，默认为False。

### 任务流程

主进程中在进行完backend.backend_init后，创建一个线程池。线程池内线程数量为1。

线程执行一个循环：首先再循环中定义一个bool类型局部变量skip，默认值为False。在generatetasks表中查找status不为finish的项，id升序排列，取第一个。如果status为working就改为waiting。如果没有，就把skip置为True，并把TaskLeft置为false。

接下来遇见一个条件变量，条件变量判断，当TaskLeft为False的时候就阻塞线程，反之就继续运行。

接下来判断skip值，如果为True就跳过本次循环，直接进入下一次循环。

再接下来，将generatetasks这一行中的starttime设为当前时间，年月日时分秒。status设置为working。然后向queueOut管道里发送解析任务开始信号，接下来。调用do_task，三个参数值均为该行对应列值。

任务完成后，将finishtime设为当前时间，年月日时分秒。然后status置为finish。然后向queueOut管道里传入解析任务完成信号。

然后进入下一轮循环。

### 6.2 任务提交流程

数据表里的新任务由渲染进程预先写入，然后向主进程发送解析任务新建信号。在workthread.py里定义一个函数，当主进程监听到的queueIn管道中解析任务开始信号时，交给这个函数处理。参数为一个json结构体数组对象。

进入这个函数之后，把TaskLeft置为true。

### 6.3 进度计算方式

#### 基本原则

如果这个任务需要先解析pdf到json，然后再渲染成目标文件。那么，解析过程记为总进度90%，生成目标文件过程记为总进度10%。如果已经完成了解析，只需要渲染目标文件，那就生成目标文件的进度就是总进度。

#### 解析过程进度

只与页数有关。根据页数判断解析过程进度。

#### 渲染目标文件进度

你来决定。

最后解析任务进度信号里，输出的是该任务进度算好的，占总进度百分比。
