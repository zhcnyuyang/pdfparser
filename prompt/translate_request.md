# 翻译功能

本产品接下来添加翻译功能。实现如下：
翻译功能写在translate.py里，调用ai与rag功能，写在langchain.py里。

## 前端

前端页面中：

src/views/TranslateDoing.vue为正在进行的翻译任务的页面。

src/views/TranslateDone.vue为已经完成的翻译任务的页面。

翻译任务也支持拖拽添加。

src/stores/translatetaskstore.ts为翻译任务的pinia仓库，参考解析任务用的taskstore。

src/api/translatetaskapi.ts为翻译任务请求pywebapi的接口，参考src/api/taskapi.ts。

src/api/translatetasklistener.ts为翻译任务监听pywebapi消息的接口，参考src/api/tasklistener.ts。

## 后端

翻译的api也在webapi.py里。

## 过程

本项目支持翻译的文档类型有三类：docx，epub，md。翻译过程是，先提取文档结构，再进行翻译，然后回填到结构里，导出新文档。新文档支持仅译文和对照。

### 提取结构

epub使用ebooklib读写 EPUB 容器、spine、manifest、元数据，使用lxml读取内部xhtml页面。

markdown使用mistletoe。

docx使用python-docx，用run模式读取。

以上依赖已经在项目中安装。

### 翻译

翻译分成两个档位，使用langchain调取模型，分为标准模式和增强模式。

标准模式翻译流程参考项目：F:\TranslateBooksWithLLMs，翻译流程（不含前后解析流程）完全沿用，请移植过来。

增强模式参考项目：F:\ltranslation，全书预读，正文翻译，翻译审校，最终定稿可以选择不同模型，以及不同档位。langchain使用的是项目里已安装好的langchain-chroma。建立RAG的时候使用chroma内置模型。

### 回填

把翻译完的内容回填到原本文档，支持仅译文和对照两个选项，对照版原文在前译文在后。

### 注意

关于每种格式提取和回填的代码，写在parsers文件夹里。每个文件格式的结构抽取和回填定义成一个类，有共同的基类，通过多态实现。以便后续扩展。类中提取部分和回填部分要分开，以预备以后可能面临的抽取和结构用的不是一套库的情况。

### 关联

一个翻译任务可以和一个解析任务关联。该解析任务生成出文件之后，翻译任务开始执行，将生成好的目标文件翻译出来。在解析页面里，也对每个解析选项给出一个“新建翻译任务”的选项。

## 翻译线程池

翻译有自己单独的线程池，4个线程。每个文档在一个线程里线性从头翻译到尾。

## 新建任务

更改新建任务对话框，新建任务支持添加的文件类型，从只有Pdf扩展到pdf，md，docx，epub四种。上方有两个横着排列的复选框，内容分别是“解析”“翻译”。同时新建任务窗口里，文件列表里每一项也有一个单选框，选中代表这个文件要翻译。如果新加进来的任务里没有pdf文件，上方“解析”选项就空着。如果有pdf格式的文件在里边，“解析”就会被强制选中。

然后接下来依旧是原先的解析选项。

再之后是翻译选项，如果上方“翻译”被选中了，就显示，否则就不显示。

翻译选项中，首先是pdf翻译哪个格式，有epub，md，docx三个格式。如果选了一个格式，而解析选项里没选该格式，那么解析选项中该格式就会被强制选中，但是目标路径空出来让用户自己填。

再之后是翻译选项，包括翻译后的文件目标路径，翻译选项（使用标准模式还是增强模式，用哪个模型。标准模式下只选一个模型及其档位，增强模式下要分别选四个环节的模型及其档位。），目标语言（默认为中文，做成菜单选项，目前只支持简体中文和繁体中文，English三个。每个目标语言要用该语言写。）。

成功添加任务后，源文件是pdf的，任务先放在那，等解析完之后，拿着目标文件进行翻译。其他格式的直接排队等着翻译。但是在任务队列里不区分，就按照添加顺序倒序排列。

## 数据库结构

翻译相关添加了三个表

### AIProviders

是用户添加的AI API服务商，name由用户自己起，url和secretkey顾名思义。

### models

用户添加的模型，name是该模型在API中的调用名，providerid是模型API服务商在AIProviders表中的id，interface表示使用的请求类型，默认是OpenAPI，支持OpenAPI，Anthropic，Gemini三种。

### translatetasks

是管理翻译任务的表，其几列说一下：

#### status

为翻译任务状态，分成四种

unparsed：对pdf解析后翻译的任务适用，在该翻译任务对应的pdf解析任务还没完成的时候置为这个状态。完成后如果继续等待转为waiting。

waiting，doing，done：为等待中，进行中，已完成。

#### option

TRANSLATEONLY表示输出的文件是仅译文的，BOTH表示输出的文件是对照的。

#### relatedparsetaskid

关联的pdf解析任务，对先解析后翻译的任务适用。为在**generatetasks**表里对应项的id。

#### targlanguage

目标语言，默认为简体中文。

#### config

翻译设置，是一个json字符串结构是，在根节点下，有两个字段：

mode：分为“standard”和“advanced”两项。分别对应标准模式和增强模式。

model：是一个结构体，如果mode是standard的话，字段就是：
	modelid：模型在models表里的id。

​	effort：选择的模型强度。

如果mode是advanced的话，字段有四个，preread，translate，proof，final，分别是全书预读，正文翻译，翻译审校，最终定稿四个环节时候的模型选项，每个都是一个结构体，有各自的modelid和effort。

举例一、

```
{
	"mode":"standard",
	"model":{
		"modelid":1,
		"effort":"low"
	}
}
```

举例二、

```
{
	"mode":"advanced",
	"model":{
		"preread":{
			"modelid":1,
			"effort":"low"
		},
		"translate":{
			"modelid":1,
			"effort":"low"
		},
		"proof":{
			"modelid":1,
			"effort":"low"
		},
		"final":{
			"modelid":1,
			"effort":"low"
		}
	}
}
```

## 设置页面

设置页面settings.vue中，“解析选项”模块是设置翻译模型的，有一个简要的介绍，然后一个按钮导航到settings/settingsmodel页面下。对应的是SettingsModel.vue。在这个页面里，负责添加删除以及修改所添加的AI API地址以及其中的模型。并支持测试连通。

## 左侧导航栏说明

左侧的导航栏里，不仅仅在当前处在对应路由的时候高亮，也要在当前处在对应路由的子路由时候高亮。

在有新翻译任务完成但是当前页面并不处在/translatedone中时候，已完成“文档翻译”这一按钮文字末尾显示圆点，进入该页面后消失。

## 通信

翻译任务中，可以创建翻译任务相关的queueIn和queueOut管道，定义好的管道写成文档，记录在prompt/translate_prompt.md中，可以参考prompt/interface_doc.md。
