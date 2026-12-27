# PDF Parser

PDF Parser 是一款基于 [MinerU 4](https://pypi.org/project/mineru/4.0.10/) 的 Windows 桌面工具，可以把普通 PDF、扫描件和影印书批量转换为 **EPUB、Markdown、DOCX 和 LaTeX**。支持 CPU 运行和 GPU 加速。使用本地模型时，可离线解析，无需上传文档。并支持解析，翻译一体化，并且使用RAG技术来维持前后术语一致，保证翻译质量。

**[下载 Windows 安装包](https://github.com/zhcnyuyang/pdfparser/releases/latest)** · [安装与首次配置](#安装与首次配置) · [使用方法](#使用方法) · [Windows 推理加速](#windows-推理加速)

[为什么用 PDF Parser](#为什么用-pdf-parser) · [三种方案优劣对比](#三种方案优劣对比) · [未来展望](#未来展望) · [开发与打包](#开发与打包)

例如，你想把一套扫描教材放进电子书阅读器，同时把正文收进笔记库。将 PDF 一起拖进窗口，勾选 EPUB 和 Markdown，分别指定书库和笔记目录。程序会在后台排队处理，同一份 PDF 在相同档位下可以复用已有的解析结果。

## 为什么用 PDF Parser

### 传统pdf解析的痛点

尽管解析pdf的功能早已有之，[Adobe Acrobat](https://zhida.zhihu.com/search?content_id=289937729&content_type=Article&match_order=1&q=Adobe+Acrobat&zhida_source=entity)，福昕PDF编辑器，都提供过相关的功能，可以把PDF转成word，金山WPS更是收费提供了这项功能。但是，解析的效果惨不忍睹：

#### 分不清段落

用传统的PDF解析软件，最令人恼火的就是：段落根本分不清。在原文件里本来是一段的内容，到了解析出来的文档里，变成两段了。不是一行的字，解析出来反倒变成一行了。跨两页的内容，根本看不出来是不是同一段。

#### 识别不出来文档结构

这是最令人火冒三丈的。原先的PDF电子书里，有章，有节，一级标题和二级标题，结构分明。还有目录帮忙查找。但是解析出来之后，分不清谁是标题，谁是正文，全都是一个格式。而且，就算能分出来谁是标题，也分不出来标题层级，分不清一级标题，二级标题。哪一节属于哪一章，完全没有表示。

#### OCR功能有限

一般的OCR平台，只能识别出写的是什么字，但是，排版看成灾难。这些字，哪些是标题，哪些是文章，哪些是广告，全然分不清。所以，把排版功能和OCR功能结合起来，把从图片中的文字自动整理排版，是所有用户共同的心声。

### 原生MinerU的痛点

到了AI时代，MinerU等pdf解析工具横空出世，解决了传统OCR解析结果混乱的缺点，解析出来的文件，段落格式清晰，排版整齐，结构分明，但是，存在如下缺陷：

#### 使用门槛过高

使用MinerU，需要配python环境，熟悉python安装依赖命令的用法，这本身需要一定技术门槛。

#### 只有命令行版本，操作麻烦

原版的MinerU，没有图形界面，需要敲命令才能解析文档。而且，解析文档，不能一站式搞定：首先输入一个命令解析pdf文档，把文档转换成中间格式。这个时候输出的，只是一个json格式的中间文件，还需要再转换一次，才能转换成epub或者word文档。

### 云端服务的痛点

网上已经有了一些云端的服务，可以解析pdf文件，但是：

#### 有页数限制

就拿MinerU的在线服务来说，一篇文档一次解析的上限只有200页。页数多的电子书，就只能选一段解析了。

#### 收钱

几乎所有的在线服务，超过一定用量，都要收费。

#### 无法自由设置

MinerU的文档解析质量，分成两档，standard格式和advanced格式，然而在在线服务里，无法自由选择档位。

### 最完美的选项：PDF Parser！

PDF Parser在易用的同时，兼顾着性能。是您不可多得的一款省心的PDF解析工具。比起原有方案，PDF Parser有如下的优势：

#### 安装方便

不同于原生MinerU繁琐的配置步骤，在Windows平台下，PDF Parser只需一个安装包，即可安装到本地。

#### 图形化操作，批量转换不用愁！

PDF Parser是图形化操作的，支持拖拽添加任务。支持多个PDF文件批量解析。是您迄今为止，用过的最方便的PDF处理引擎！

#### 解析格式准确

PDF Parser基于MinerU引擎，解析出的文件段落清晰，排版整洁，即使是影印版的文件。

#### 格式支持丰富

PDF Parser基于MinerU引擎，支持生成以下四种格式的文件，包括：

- **epub：**常见电子书格式。
- **docx：**现如今Word文档常用格式。
- **tex：**LaTex文件格式。
- **md：**markdown文档格式。

#### 完全本地离线运行，全免费，自主定义

PDF Parser的文档解析功能完全运行在本地，可以断网离线运行。并且软件本身免费。用户可以自主决定使用standard档位解析，还是使用advanced档位解析。

#### 集成翻译服务

PDF Parser带有翻译功能，可以接入AI模型对文档进行翻译。支持PDF文件解析，翻译过程一体化，全流程搞定。并且，PDF Parser的翻译过程，拥有完善的AI校对，使用基于chroma的向量数据库存储术语表。实现了前后文术语一致。

### 三种方案优劣对比

| 解析方案 | 优点 | 局限 | PDF Parser 的做法 |
| --- | --- | --- | --- |
| 传统 PDF 解析 | 常用办公软件就能将简单的文字版 PDF 转成 Word | 基础 OCR 容易漏掉标题层级，跨页段落和多栏正文常需手动整理 | 用 MinerU 结合文字识别与版面分析，识别段落、标题和阅读顺序 |
| 原生 MinerU（本地部署） | 擅长处理扫描件和复杂版面，适合用脚本批量处理 | 需要自行配置运行环境和模型，用命令行时还要熟悉解析与导出参数 | 安装包自带运行环境，首次启动时按提示配置模型。拖入多份 PDF 后可勾选 EPUB、Markdown、DOCX 和 LaTeX 批量导出 |
| 云端解析服务 | 无需在本机安装模型，适合偶尔转换少量文件 | 需要联网上传文档，部分服务限制单次页数、免费额度或可选档位 | 配好模型后可在本地免费离线解析，按任务选择 `standard` 或 `advanced` 档位 |

## 安装与首次配置

### 安装桌面程序

使用 **Windows x64**。安装包已包含 Python 运行环境，无需另装 Python、uv 或 Node.js。若系统缺少 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/zh-cn/microsoft-edge/webview2/)，请先安装该运行时。

1. 打开 [GitHub Releases](https://github.com/zhcnyuyang/pdfparser/releases/latest)，展开 **Assets**，下载文件名以 `win64.exe` 结尾的安装包，例如 `PDFParser_0_78_4win64.exe`。
2. 双击安装包，按向导选择安装位置。默认目录为 `%LOCALAPPDATA%\Programs\PDF Parser`。
3. 从桌面或开始菜单打开 **PDF Parser**。升级已有版本时，先右键单击系统托盘图标并选择「关闭」，再运行新版安装包。

<details>
<summary>查看 Windows 安装向导</summary>

![PDF Parser 安装向导的欢迎页面](img/install.png)

</details>

### 首次配置模型

先在「首次配置」窗口选择一个可写的「解析中间文件存储目录」。这里保存解析缓存和图片，最终文件的输出目录在新建任务时指定。

- **第一次使用 MinerU** 时，选择「全新安装 MinerU」，在至少有 **10 GB** 可用空间的磁盘上选择一个新目录，点击「下载安装」。程序会联网从 ModelScope 下载并校验 ONNX 和 GGUF 模型。
- **已有本地模型** 时，选择「使用已安装的 MinerU」，选中 MinerU 根目录（通常是 `%USERPROFILE%\.mineru`），点击「保存配置」。本地离线解析需要完整的 ONNX 和 GGUF 模型。如果旧目录只有 Torch 模型，可另选一个目录全新安装。

看到「配置已就绪」后点击「确定」。程序会保存配置，下次启动时直接使用。

## 未来展望

PDF Parser目前已经实现校对功能。

在接下来的版本中，将会集成原生的AI校对功能。从而使得翻译格式更准确，质量更高，并且消耗更少资源来实现这个效果。

此外，在更远的以后，拟加入对Linux平台的支持。

## 使用方法

### 添加 PDF 并选择输出格式

1. 把一份或多份 PDF 拖到首页的「添加任务」区域，也可以点击左侧「新建任务」选择文件。
2. 在「新建解析任务」里检查每份 PDF 的导出文件名。默认沿用原文件名，程序会自动添加扩展名。同名文件要输出到同一目录时，请先改名。
3. 初次使用可选 `standard`。遇到版面复杂、识别效果不理想的文件，可改用 `advanced` 对比结果。
4. 勾选一种或多种格式，为每种格式选择输出目录，然后点击「确定」。

![新建解析任务，可为每份 PDF 改名，并为每种输出格式选择目录](img/addtask.png)

<details>
<summary>查看首页的拖放区域</summary>

![首页中央的添加任务区域支持拖入多份 PDF](img/homepage.png)

</details>

### 查看进度与管理队列

每份 PDF 的每种输出格式对应一条任务。例如，添加 3 份 PDF 并同时勾选 EPUB 和 Markdown，队列里会出现 6 条任务。只要相同档位的解析缓存仍然有效，第二种格式可以直接从缓存生成。

在「进行中（文档解析）」中，正在处理的文件会显示当前阶段和进度。点击红色方块会停止并移除这条任务，队列会继续处理下一条。对于「待解析文件」，可以切换档位、点击铅笔修改目标文件，或点击垃圾桶移除任务。

![任务队列上方显示正在解析的文件和进度，下方列出待解析文件](img/parsing.png)

### 打开与移动导出文件

进入「已完成（文档解析）」，点击文件名可打开文档，点击黄色文件夹可打开输出目录，点击蓝色信息按钮可查看任务属性。

| 格式 | 适合的用途 | 使用提示 |
| --- | --- | --- |
| EPUB（`.epub`） | 在手机或电子书阅读器上阅读长文 | 打开阅读器的目录即可跳转章节 |
| Markdown（`.md`） | 整理笔记、搭建知识库或准备 RAG 语料 | 若有插图，移动 `教材.md` 时请一并移动 `教材_resource` 文件夹 |
| DOCX（`.docx`） | 在 Word 中校对、批注或编辑译稿 | 可对照原 PDF 复核表格、公式和专有名词 |
| LaTeX（`.tex`） | 继续排版论文或技术资料 | 可在输出目录用 XeLaTeX 编译。移动时请保留同目录的 `tex_resources` 文件夹（如有） |

<details>
<summary>查看同一份 PDF 导出为四种格式的结果</summary>

![已完成列表中的 LaTeX、DOCX、Markdown 和 EPUB 文件](img/parsedone.png)

</details>

### 后台运行与缓存清理

- 点击窗口右上角的 `×` 后，后台会继续处理队列。单击系统托盘图标或右键选择「显示」可恢复主窗口。
- 需要退出程序时，选择托盘菜单或主窗口左下角的「关闭」。退出时中断的任务会回到队列，下次启动后重新处理。
- 若希望批量任务结束后关机，请先保存其他工作，再勾选窗口底部的「完成所有任务之后关闭计算机」。
- 在「设置」里可以调整模型目录、中间文件目录、默认档位和缓存保留天数。手动清理缓存后，已导出的文件仍会保留，再次导出时可能需要重新解析。

<details>
<summary>查看系统托盘、右键菜单和设置页面</summary>

![Windows 通知区域中的 PDF Parser 图标](img/bottom.png)
![托盘菜单中的显示、设置和关闭](img/bottomlist.png)

![设置页面中的存储路径、MinerU 路径、解析选项和清理选项](img/settings.png)

</details>

### Windows 推理加速

Windows x64 发布包使用 MinerU 4.0.10。ONNX Runtime 优先使用 NVIDIA CUDA 处理版面、OCR、公式和表格等小模型。需要支持 CUDA 12.8 的 NVIDIA 驱动、CUDA 12.8 或更新的 12.x 运行库，以及适配 CUDA 12 的 cuDNN 9。[ONNX Runtime CUDA 依赖](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)

CUDA 和 cuDNN 运行库可由系统安装，也可放在 `PdfParser.exe` 旁的 `cuda/` 目录。程序识别 NVIDIA 的默认安装目录、`CUDA_PATH`、`CUDNN_PATH`、`PATH`，以及 `PDFPARSER_CUDA_DLL_DIRS` 指定的绝对目录。多个目录用分号分隔。源码环境也可使用 Python 环境中已安装的 NVIDIA 运行库。缺少依赖或 CUDA 推理因设备、显存等原因失败时，相应 ONNX 模型回退到 CPU。`PDFPARSER_ONNX_DEVICE=cpu` 可直接选用 CPU。

视觉语言模型使用 llama.cpp。Windows 发布包使用 mineru-llama-cpp 0.1.5，由 Vulkan 优先选择可用的 GPU。GPU 后端不可用或初始化失败时使用 CPU。`PDFPARSER_LLAMACPP_DEVICE=cpu` 可直接选用 CPU。实际运行的 ONNX 执行提供程序和 llama.cpp 卸载状态写入解析日志。[mineru-llama-cpp 0.1.5](https://github.com/opendatalab/mineru-llama-cpp/releases/tag/v0.1.5)

如果解析进程在加载模型、识别版面或提取内容时异常退出，程序会用 ONNX CPU 路径重试一次。界面显示「CPU 兼容解析」。这次使用 MinerU 的 `basic` 档位保留版面、文字识别和导出功能，后续任务会重新尝试原档位。

## 开发与打包

以下命令适用于 Windows x64 上的 PowerShell。源码运行需要 Git、uv 0.12 或更新版本、Python 3.12 和 WebView2 Runtime。Python 可以由 uv 安装。只有重新构建前端时才需要 Node.js 和 npm。

### 1. 克隆仓库

安装 [Git for Windows](https://git-scm.com/download/win) 后，在准备存放项目的目录打开 PowerShell。

```powershell
git clone https://github.com/zhcnyuyang/pdfparser.git
Set-Location .\pdfparser
```

后续命令都在包含 `pyproject.toml` 和 `uv.lock` 的项目根目录执行。

### 2. 安装 uv

```powershell
winget install --id astral-sh.uv -e
```

安装后在项目根目录重新打开 PowerShell，执行 `uv --version` 确认版本。没有 WinGet 时可使用 [uv 官方安装文档](https://docs.astral.sh/uv/getting-started/installation/) 中的其他方式。

### 3. 创建虚拟环境并安装依赖

首次配置时，用 uv 安装 Python 3.12 并创建项目的 `.venv`。

```powershell
uv python install 3.12
uv venv --python 3.12 .venv
```

**每次新开终端**，先进入项目根目录，再激活已有的虚拟环境。

```powershell
.\.venv\Scripts\Activate.ps1
```

首次使用或拉取依赖变更后，按 `uv.lock` 安装或更新依赖。

```powershell
uv sync --locked
```

运行 `python --version` 应显示 `Python 3.12.x`。结束开发时可用 `deactivate` 退出虚拟环境。

### 4. 从源码启动

在已激活的虚拟环境中启动桌面程序。

```powershell
python mainframe.py
```

也可以直接运行 `uv run --locked python mainframe.py`，由 uv 选择项目环境。第一次启动时按[首次配置模型](#首次配置模型)完成设置。

源码版将任务数据库（`data.db`）、日志（`logs\`）和默认解析缓存放在项目根目录的 `devdatas\` 下，Git 会忽略该目录。`files\` 保留建表脚本和程序资源。EXE 版仍使用 `%APPDATA%\PdfParser\` 存放运行数据。两种模式都可以在「设置」中更改解析缓存目录。

仓库已包含编译好的 `frontpage/`。如果修改了 `frontend/` 中的 Vue 源码，先按下一节安装前端依赖，再执行 `npm.cmd run build --prefix frontend` 更新界面。

### 5. 准备打包环境

安装 [Node.js](https://nodejs.org/zh-cn/download) 22.12 或更高版本，也可使用 20.19 及以上的 20.x 版本。在项目根目录、已激活的 `.venv` 中执行以下命令，安装前端依赖和包含 PyInstaller 的 `build` 依赖组。

```powershell
npm.cmd ci --prefix frontend
uv sync --locked --group build
```

默认打包会先编译前端，再打包桌面程序。若只使用已有的 `frontpage/`，可跳过安装 Node.js 和前端依赖，准备好 Python 的 `build` 依赖组后使用 `--skipbuildfront`。

### 6. 打包 EXE

**只同步代码**时，双击 `ship\merge.bat`，或在项目根目录运行 `.\ship\merge.bat --no-pause`。脚本提交并推送当前分支，合并到 `main` 并推送，再切回原分支，快进到同一提交并推送。从 `main` 启动时只同步 `main`。此操作只需要 Git 和仓库推送权限，跳过打包、创建标签和发布 Release。

安装 Git、uv、第 5 步所需的 Node.js 和 [GitHub CLI](https://cli.github.com/)，通过 `gh auth login` 登录有仓库发布权限的账号。确认版本号、`uv.lock` 和 `ship\release.md` 已更新后，在资源管理器中双击 **`ship\ship.bat`** 即可一键打包并发布。双击会提交并推送当前改动，请先检查工作区。

脚本自动进入项目根目录，用 uv 在 `build\.venv-ship` 中准备独立的打包环境，并在缺少 `frontend\node_modules` 时安装前端依赖。无需手动激活 `.venv`。双击运行结束后，按任意键关闭窗口。也可以在项目根目录的终端中运行以下命令跳过等待。

```powershell
.\ship\ship.bat --no-pause
```

发布时，`ship.bat` 先在原分支的 `frontend\` 目录执行一次 `npm run build`，将生成的 `frontpage\` 和源码一起提交并推送。前端构建失败时，脚本会在提交前停止。随后脚本切换到 `main`，快进同步远端，合并原分支并推送，再切回原分支并快进、推送。两个分支指向同一提交后才开始打包。若直接从 `main` 启动，则只在 `main` 上执行上述构建、提交和推送。

脚本运行 `python build.py --windows --skipbuildfront`，直接打包已提交的前端。打包前后都会核对 `frontpage\` 与发布提交是否一致，发现差异就停止发布。打包后不会再提交或推送分支。`build\` 下生成的构建文件如有改动，会留在本地工作区。

最后，脚本根据 `pyproject.toml` 中的版本号，在打包前已推送的 `main` 提交上创建 `v<版本号>` 标签和同名 GitHub Release，例如 `v0.80.0`。发布说明直接读取 `ship\release.md`，附件使用本次生成在 `setup\` 下的安装包，发布后标记为 Latest。

两个脚本都跳过没有改动的提交。若 `ship\ship.bat` 或 `ship\merge.bat` 发生合并冲突，采用原分支的对应脚本。其他文件发生冲突时会保留冲突供手动处理。遇到推送失败、打包错误、已有同名标签或 GitHub 发布失败时，脚本会停在失败步骤所在的分支。

只需要在本地打包 EXE 时，执行以下命令。

```powershell
uv run --locked --group build python build.py
```

直接使用现有的 `frontpage\` 时，可单独使用 `--skipbuildfront` 生成 EXE，或与 `--windows` 连用，同时生成安装包。

```powershell
uv run --locked --group build python build.py --skipbuildfront
uv run --locked --group build python build.py --windows --skipbuildfront
```

构建结束时，终端的 `Built:` 行会显示 `PdfParser.exe` 的完整路径。每次构建都会在 `dist\` 下新建一个目录，路径形如 `dist\PDFParser_0_78_4win64-<构建标识>\PdfParser\PdfParser.exe`。可用下列命令定位最近一次构建的程序。

```powershell
$releaseInfo = Get-Content -LiteralPath .\dist\current-release.json -Raw | ConvertFrom-Json
Get-Item -LiteralPath ".\dist\$($releaseInfo.directory)\PdfParser\PdfParser.exe" | Select-Object -ExpandProperty FullName
```

双击 `PdfParser.exe` 即可启动。分发时请保留整个 `PdfParser\` 目录，包括 `_internal\` 和 `files\`。需要 ZIP 压缩包时，在虚拟环境中运行 `python release.py`，默认输出到 `build\`。

### 7. 构建 Windows 安装包

完成第 5 步后即可直接运行以下命令。`--build` 会在生成 EXE 后调用仓库自带的 `nsis\makensis.exe`，利用 `PDFParser.nsi` 创建安装包。

```powershell
uv run --locked --group build python build.py --build
```

打开项目根目录下的 **`setup\`**，找到 `PDFParser_<版本号>win64.exe`。例如，`pyproject.toml` 中的版本号为 `0.78.4` 时，安装包就是 `setup\PDFParser_0_78_4win64.exe`。终端的 `Built installer:` 行也会显示完整路径。旧命令中的 `--windows` 与 `--build` 等效。
