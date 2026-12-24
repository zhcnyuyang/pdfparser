# 翻译功能

本产品接下来添加翻译功能。实现如下：
翻译功能写在translate.py里，调用ai与rag功能，写在langchain.py里。

## 前端

前端页面中：

src/views/TranslateDoing.vue为正在进行的翻译任务的页面。

src/views/TranslateDone.vue为已经完成的翻译任务的页面。

src/stores/translatetaskstore.ts为翻译任务的pinia仓库，参考解析任务用的taskstore。

src/api/translatetaskapi.ts为翻译任务请求pywebapi的接口，参考src/api/taskapi.ts。

src/api/translatetasklistener.ts为翻译任务监听pywebapi消息的接口，参考src/api/tasklistener.ts。

## 后端

翻译的api也在webapi.py里。

## 过程

