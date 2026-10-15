# 渲染进程jsapi函数接口

## 1. 定义

渲染进程负责加载pywebview窗口。前端页面通过jsapi与渲染进程交互，调用渲染进程中的函数。所有jsapi函数接口，定义在webapi.py的WebApi类里，每需要一个新的函数接口，就在这个类里新定义一个函数。

## 2.函数接口

### 2.1 关机函数

#### 参数

无参数

#### 命名

shut_down

#### 功能

向queueIn队列发布关机信号。

### 2.2 解析任务新建函数

#### 参数

一个list[dict]对象，每一项是一个结构体，包含sourcefile，targfile，option三个字段

#### 命名

parse_task_new

#### 功能

遍历参数的list[dict]，每遍历一项，就在generatetasks里新建一行，sourcefile，targfile，option与该项中对应字段一致。status设为waiting。id由sqlite自动填写。其余空着。随后向queueIn管道中发送解析任务新建信号。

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
