# 前端文档

## 1. src/components/ParseTaskItem.vue

这是任务列表里的每一个菜单项的组件。构成如下。

监听taskstore.ts，如果ParseTaskStatus为Waiting，就从taskWaiting里找，如果为Done就从taskDone里找，如果为Doing就从taskDoing里找。找到id和ParseTaskId相等的项，作为本组件对应的任务。

组件的结构是：

最左侧为图标。如果ParseTaskStatus为Waiting，就用src/assets/pdf.svg。

如果ParseTaskStatus为Doing或者done，就根据组件对应任务的targetPath的文件后缀名选择图标，如果是md就用src/assets/md.svg，如果是epub就用src/assets/epub.svg，如果是其他类型就用src/assets/file.svg。

中间是文件名，占据整个剩余宽度。第一行是文件名。如果为Waiting就是原文件名，如果为Doing或者Done，就是目标文件名。第二行为灰体字。先是“解析选项：”，随后如果是Waiting，就是一组横着的单选框，方框对号形式，可以选择Standard还是Advanced。同步到Pinia中。如果是Doing或Done，就写一个Standard或者advanced。第三行只在ParseTaskStatus为Doing的时候显示，为一个进度条，显示当前任务进度。同步当前任务的progress。显示成百分比形式。比如progress为0.45，就显示45%。满格为100%。

右侧是几个按钮，为bootstrap的方按钮形式，里边显示一个白色bi图标。鼠标放上去之后，显示标签。

如果是Waiting，按钮依次是：编辑按钮，蓝色，标记为“编辑任务”，点开可弹出编辑对话框。删除按钮，红色，标记为“删除任务”。点开执行src/api/taskapi.ts中的parseTaskDelete函数。

如果是Doing，按钮为：info按钮，蓝色，标记为“任务属性”。点开可弹出属性对话框。

如果是Done，按钮为，info按钮，同上。打开目录按钮，黄色，内容为一个文件夹图标，在资源管理器中进入该任务目标文件所在目录。

本组件外边框已经给出。

## 2. src/components/ParseTaskInfo.vue

在ParseTaskItem.vue中弹出的编辑对话框和属性对话框，都是这个组件。这个组件是一个模态框。内容包括：

第一行：源文件，为源文件的完整文件路径。是文字项，不可编辑。

第二行：目标文件。为转换成的目标文件的完整文件路径，包括目录和文件名。如果是Done和Doing，这一行是文字项，不可编辑。如果为Waiting，就为一个文本框，文本框内容是目标文件路径，不可编辑。右侧有一个浏览目录的按钮，可以选择保存的路径以及文件名，支持md和epub两种格式。

第三行：解析选项。分为Standard和Advanced。如果是Done和Doing，这一行是文字项，如果是Waiting，就是横着的单选框组，为圆圈+点形式。

按钮是确定和取消。

## 3. src/views/ParseDoing.vue

在现在内容基础上，当滚动到底部的时候，调用src/api/taskapi.ts中的parseTaskMore函数，参数是原有的taskWaiting里最后一项的id。等候的时候底部显示加载动画组件。

## 4. src/views/ParseDone.vue

在现在内容基础上，当滚动到底部的时候，调用src/api/taskapi.ts中的parseFinishMore函数，参数是原有的taskDone里最后一项的id。等候的时候底部显示加载动画组件。

## 5. src/components/LoadMarkdown.vue

通过remark-parse（已在项目里安装好）加载一个props里指定的markdown文件。props里传入的是相对于组件调用者的相对路径。然后在组件里，根据解析好的markdown结构，用bootstrap的类，将其在组件里显示出来。

## 6. src/views/About.vue

调用src/components/LoadMarkdown.vue，加载../assets/About.md。

本组件外边框已经给出。

## 7. src/views/Settings.vue

为设置页面，分为两个部分，监听src/stores/configStore.ts。两部分边框与标题组件已经给出。

### 7.1 PDF Parser设置

这个部分分成以下几个配置，每个配置包括标题，描述以及内容。

#### 解析文件存储路径

##### 标题

解析文件存储路径

##### 描述

设置解析任务中间文件存储路径。

##### 内容

一个文本框，绑定storage_dir，旁边有一个浏览目录按钮。

#### MinerU路径

##### 标题

MinerU路径

##### 描述

设置PDF Parser所使用的本地MinerU存放路径。

##### 内容

一个文本框，绑定mineru_dir，旁边有一个浏览目录按钮。

#### 解析选项

##### 标题

解析选项

##### 描述

设置PDF Parser解析PDF文档时的默认选项。

##### 内容

一个单选按钮组，选项包括：standard和advanced，绑定option。

#### 清理选项

##### 标题

清理选项

##### 描述

设置PDF Parser自动清理多少天之前的数据。

##### 内容

一个单选按钮组，绑定auto_clean_day。内容包括：

从不清理，绑定auto_clean_day值为-1。

全部，绑定auto_clean_day值为0

清理该天数之前的数据，绑定auto_clean_day值为其他数值。下一行缩进一步，是一个文本框，值为auto_clean_day值。默认为15。如果该选项没选中，文本框为不可用状态。

#### 确认按钮

底部提供两个按钮，包括

##### 应用设置

在已经编辑过的情况下才启用，否则为不可用状态。事件为执行src/api/configapi.ts的setconfig函数，将configStore里的config转为ConfigInput，作为参数调用setconfig。随后设置页面和pinia同步。

##### 恢复默认

将编辑过未提交的设置恢复成默认值。点击后将会同步src/stores/configStore.ts并返回未编辑状态。

#### 同步

当configstore的config更新的时候无论是已编辑状态还是未编辑状态，均同步设置各个选项的内容。如果同步之前是已编辑状态，就重置回未编辑状态。

### 7.2 临时文件清理

这个部分监听src/stores/configStore.ts里的cleanStatus。包括以下部分

#### 清理按钮

这个按钮蓝底白字，写有“开始清理”。当cleanStatus的cleaning为false的时候可用。否则为不可用状态，变成灰底白字，并在旁边附有转圈动画图标，配文“清理中”。按钮事件是执行src/api/configapi.ts的doclean函数，参数由下方的单选按钮组设置。

#### 单选按钮组

这是用来指定清理任务清理多长时间之前内容的。在cleanStatus的cleaning为false的时候显示，否则隐藏。分成两个选项：

**清理全部：**doclean函数参数设为0。

**清理以下天数之前的缓存：**默认选项，是一个文本框，默认填写auto_clean_day的值。如果选中这个，点击清理按钮时，doclean参数将会设置为文本框中的值。

#### 进度条组件

在下方放置一个src/components/CleanProgressBar.vue。在cleanStatus的cleaning为true的时候显示。