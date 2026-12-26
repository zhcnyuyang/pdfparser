# 翻译任务通信

主窗口与主进程复用 `parse_utilities.queueIn`、`queueOut`。两条管道都传 JSON 字符串。任务和模型配置保存在 SQLite，管道只传通知、任务编号和进度。

## 新建任务

前端调用 `window.pywebview.api.create_tasks(parses, translations)`，两组任务在同一事务中写入。原有的 `parse_task_new(parses)` 继续用于纯解析。下面的例子把 PDF 导出的 Markdown 关联到一个翻译任务。

```json
{
  "parses": [
    {"sourcefile":"D:/book.pdf","targetfile":"D:/book.md","option":"standard"}
  ],
  "translations": [
    {
      "parseIndex":0,
      "sourcefile":"D:/book.md",
      "targetfile":"D:/book_翻译.md",
      "option":"BOTH",
      "targlanguage":"简体中文",
      "config":{"mode":"standard","model":{"modelid":1,"effort":"low"}}
    }
  ]
}
```

- `parseIndex` 是本次 `parses` 数组从 0 开始的下标。关联已有解析任务时改用 `relatedparsetaskid`，其值为 `generatetasks.id`。程序按对应记录的 `targfile` 读取原文。
- 直接翻译 Markdown、DOCX、EPUB 时省略两个关联字段。源文件与译文格式相同，`BOTH` 按原文、译文顺序对照，`TRANSLATEONLY` 仅输出译文。
- `targlanguage` 可选 `简体中文`、`繁體中文`、`English`。增强模式将 `config.mode` 设为 `advanced`，`config.model` 包含 `preread`、`translate`、`proof`、`final` 四个对象。每个对象各有 `modelid` 和 `effort`，空字符串表示模型默认强度。

## queueIn

渲染进程在事务提交后发送 `{"InType":"NewTranslateTask"}`。重试也发送此消息。主进程唤醒独立的四个翻译工作线程，每个线程按添加顺序领取一个可执行任务，并在同一线程内顺序处理该文档。

PDF 尚未导出时，翻译任务为 `unparsed`。导出完成后，主进程在标记解析成功的同一事务中将关联翻译改为 `waiting`，提交后直接唤醒翻译线程。删除或停止解析会移除仍在等待该解析结果的翻译。直接翻译及关联已完成解析的任务从 `waiting` 开始。

## queueOut

主进程通过 `window.taskListener.onTaskUpdate` 转发消息，前端由 `translatetasklistener.ts` 处理。渲染进程在新建、修改关联、删除和重试时也会直接向相同回调发送 `TranslateTaskUpdate`。

| OutType | Content 示例 | 处理 |
| --- | --- | --- |
| `TranslateTaskUpdate` | `{}` 或 `{"id":12}` | 刷新队列，读取最新的任务状态和错误 |
| `TranslateTaskProgress` | `{"id":12,"progress":0.5,"stage":"正文翻译"}` | 更新对应任务的阶段和 0 至 1 的进度 |
| `TranslateTaskFinish` | `{"id":12}` | 刷新已完成列表。在其他页面时显示新完成提示，进入已完成页面清除 |

## 查询和恢复

`translate_task_list(0)` 按 ID 降序返回所有未完成任务和最近 50 条完成记录。`translate_task_list(before)` 返回 ID 小于 `before` 的 20 条完成记录。刷新已加载的历史页时，`translate_task_list(0, through)` 还会返回 ID 大于等于 `through` 的完成记录，避免遗漏晚完成的任务。返回值包含 `translatetasks` 的字段，`config` 已解码成对象。

工作线程领取任务后写入 `doing`，译文落盘后写入 `done`。失败的任务退回 `waiting`，将原因保存在 `error`，等待 `translate_task_retry(id)`。退出时中断的任务在下次启动后重新排队。分段进度保存在数据库同级的 `translations` 目录，源文或模型配置发生变化时重新翻译。成功或调用 `translate_task_delete(id)` 删除待处理任务后清除对应断点。

## 模型设置

主窗口和独立设置窗口都提供 `list_providers()`、`save_provider(provider)`、`delete_provider(id)`、`save_model(model)`、`delete_model(id)`、`test_model(id, effort)`。服务商列表包含各自的模型。编辑服务商时密钥留空沿用原值，列表和任务消息中均省略密钥。接口名称为 `OpenAI`（兼容 `OpenAPI`）、`Anthropic` 或 `Gemini`。

- `normalize_provider_url(url)` 去除具体调用路径、查询参数和片段，保留网关路径和版本号。保存和请求时使用相同规则。
- 新建服务商后可跳过获取列表。自动获取和手动刷新都调用 `discover_models(provider_id)`，按 OpenAI 格式请求 `GET {基础地址}/models`。仅返回该服务商尚未添加的模型名称和建议接口。空数组表示没有新增模型，`null` 表示未获取到列表。跳过或请求失败均保留已保存的服务商。
- `add_models(provider_id, names)` 批量添加勾选的模型并返回实际新增数量。批量添加和手动选择 `auto` 时，优先沿用同一服务商下同系列模型的接口，其次按名称中的 Claude 或 Anthropic、Gemini 依次匹配，默认使用 OpenAI。手动指定接口时使用所选值。
