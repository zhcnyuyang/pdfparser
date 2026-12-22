# 渲染进程jsapi函数接口

## 1. 定义

渲染进程负责加载pywebview窗口。前端页面通过jsapi与渲染进程交互，调用渲染进程中的函数。所有jsapi函数接口，定义在webapi.py的WebApi类里，每需要一个新的函数接口，就在这个类里新定义一个函数。

## 2.函数接口

### 2.1 退出应用函数

#### 参数

无参数

#### 命名

shut_down

#### 功能

向 `queueIn` 发送 `Close`，由主进程退出 PDF Parser。

### 2.2 解析任务新建函数

#### 参数

一个 `list[dict]` 对象，每项包含 `sourcefile`、`targetfile` 和 `option`。

#### 命名

parse_task_new

#### 功能

每个任务写入 `generatetasks`，其中 `targetfile` 写入 `targfile` 列，`status` 为 `waiting`，`id` 由 SQLite 分配。如果自动关机状态为 `waiting`，成功创建任务后会将它更新为 `armed`。随后向前端发送 `ParseTaskCreated`，再向 `queueIn` 发送 `NewParseTask`。

### 2.3 设置提交函数

#### 参数

一个结构体，字段包括storage_dir，option，mineru_dir，auto_clean_day。

#### 命名

config_system

#### 功能

在settings表里新建一个行，storage_dir，option，mineru_dir，auto_clean_day和参数里的字段一致，confirmed_time为当前时间，年月日时分秒格式。然后向queueIn管道中发送应用设置信号。

### 2.4 解析任务更改函数

#### 参数

一个结构体，包含id，sourcefile，targfile，option四个字段

#### 命名

parse_task_modify

#### 功能

在generatetasks里找到指定id的行，如果status为waiting，就把sourcefile，targfile，option分别改为参数对应字段值。

### 2.5 解析任务删除函数

#### 参数

一个int值，为删除的任务id。

#### 命名

parse_task_delete

#### 功能

在generatetasks表里找到该id的行，如果status为waiting就删除。

### 2.6 待完成解析任务初始查询函数

#### 参数

无参数

#### 命名

parse_task_list

#### 功能

查询generatetasks表中status为waiting的行，id正序排列，取前50个，返回一个结构体数组。每一项字段包括id，sourcefile，targfile，option。

### 2.7 待完成解析任务增量查询函数

#### 参数

一个int值，为前台显示的最后的解析任务的id。

#### 命名

parse_task_more

#### 功能

查询generatetasks表中status为waiting的行，id正序排列，取参数id对应这一项之后的后续20个（不含该id），返回一个结构体数组。每一项字段包括id，sourcefile，targfile，option。

### 2.8 已完成解析任务初始查询函数

#### 参数

无参数

#### 命名

parse_finish_list

#### 功能

查询generatetasks表中status为finish的行，id倒序排列，取前50个，返回一个结构体数组。每一项字段包括id，targfile，option，finishtime。

### 2.9 已完成解析任务增量查询函数

#### 参数

一个int值，为前台显示的最早的解析任务的id。

#### 命名

parse_finish_more

#### 功能

查询generatetasks表中status为finish的行，id倒序排列，取参数id对应这一项之后的后续20个（不含该id），返回一个结构体数组。每一项字段包括id，targfile，option，finishtime。

### 2.10 当前解析任务查询函数

#### 参数

无参数

#### 命名

current_parse_task

#### 功能

查询generatetasks表中status为working的行，取第一项。返回一个结构体，字段包括id，targfile，option，starttime，curprogress。其中id，targfile，option，starttime为表中对应字段，curprogress为parse_utilities.CurrentProgress值。

### 2.11 设置查询函数

#### 参数

无参数

#### 命名

get_config

#### 功能

将settings表根据id降序排列，取第一个。返回一个结构体，字段包括storage_dir，option，mineru_dir，auto_clean_day。为表中对应字段的值。

### 2.12 查询自动关机状态

主窗口前端通过 `window.pywebview.api.get_shutdown_after_tasks()` 调用，无参数，返回 `Promise<ShutdownAfterTasksStatus>`。

| 状态 | 含义 |
| --- | --- |
| `off` | 自动关机已关闭。应用启动时默认为此状态，成功提交 Windows 关机请求后也切回此状态。 |
| `waiting` | 已启用，当前队列为空，等待下一批任务。 |
| `armed` | 已启用，已有任务进入检查范围，等待任务完成并提交关机请求。 |
| `failed` | 后台检查或关机请求失败，自动关机已经停止，错误已写入程序日志。 |

该状态保存在主进程与主窗口渲染进程共享的内存中。关闭窗口后，只要程序仍在托盘运行，后台便会继续检查。重新启动应用时恢复为 `off`。

### 2.13 设置自动关机

主窗口前端通过 `window.pywebview.api.set_shutdown_after_tasks(enabled)` 调用。参数 `enabled` 必须是布尔值，返回 `Promise<ShutdownAfterTasksStatus>`，状态含义见第 2.12 节。

- `true` 在 Windows 上启用自动关机。已有未完成任务时返回 `armed`，队列为空时返回 `waiting`。已启用时重复传入 `true` 会保留当前状态。
- `false` 取消等待并返回 `off`。
- 参数类型不符时抛出 `ValueError`，在 Windows 以外的平台尝试启用时抛出 `RuntimeError`。

后台以 `generatetasks.status = 'finish'` 表示解析和导出都已完成，以 `translatetasks.status = 'done'` 表示翻译任务已完成。自动关机只读取翻译表的状态。处于 `armed` 时，后台等两张表均无未完成任务、没有活动解析任务且清理已结束，再请求 Windows 关机。后台处理结束后发送 [`ShutdownAfterTasksResult`](interface_doc.md#46-自动关机结果信号)。
