# PDF Parser说明文档

## 概述

PDF Parser是一个本地部署的PDF解析工具。基于MinerU 4。能精准识别影印版，扫描版以及常规pdf文档结构，并输出 EPUB、Markdown、DOCX 和 LaTeX 格式。性能超过市面上主流pdf解析服务。并且解析功能可以离线运行，把专业的PDF解析带回家！

未来将提供翻译功能，支持在解析pdf之后通过AI进行翻译，一站式实现pdf的解析和翻译。

## 1. 使用 Python 启动

桌面程序在 Windows 上运行，使用 Python 3.12 和 Microsoft Edge WebView2 Runtime。若系统缺少 WebView2，可按微软文档安装。[WebView2 Runtime 安装说明](https://learn.microsoft.com/zh-cn/microsoft-edge/webview2/concepts/distribution)

项目使用 `uv` 0.12 或更新版本。如果还没有安装 `uv`，在 PowerShell 中执行以下命令，然后重新打开 PowerShell。[uv 安装文档](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
winget install --id astral-sh.uv -e
```

进入项目根目录（包含 `pyproject.toml` 的目录），执行以下命令。`uv` 会安装 Python 3.12，在 `.venv` 中按 `uv.lock` 同步依赖，并用该环境启动桌面程序。

```powershell
uv --version
uv python install 3.12
uv sync --locked --python 3.12
uv run --locked python mainframe.py
```

仓库已包含编译好的 `frontpage/`，可直接启动。修改 `frontend/` 下的界面源码后，用下一节的 `npm.cmd ci --prefix frontend` 安装依赖，再执行 `npm.cmd run build --prefix frontend` 更新 `frontpage/`。

## 2. 打包 Windows EXE

在 Windows 上完成上一节的 `uv` 和 Python 3.12 环境配置，并安装 Node.js 20.19 及以上的 20.x 版本，或 22.12 及以上版本。然后在项目根目录执行以下命令。

```powershell
npm.cmd ci --prefix frontend
uv sync --locked --group build
uv run --locked --group build python build.py
```

`build.py` 先通过 Vite 将 Vue 前端编译到 `frontpage/`，再以 `mainframe.py` 为入口，调用 PyInstaller 的 `--onedir --windowed` 模式生成桌面程序。PyInstaller 将 Python 运行时、第三方依赖、前端页面和图标收集到发布目录。脚本随后复制 `files/` 中的初始资源和 SQLite 建表脚本，跳过运行时数据库及日志。MinerU 模型通过首次配置下载或从已有安装目录加载。

每次构建在 `dist/` 下生成一个独立的版本目录，命令会打印新版 **`PDFParser/PdfParser.exe`** 的完整路径。运行时双击该文件。分发时请保留所选版本的完整 `PDFParser/` 目录及其结构。

```text
PDFParser/
├── PdfParser.exe
├── _internal/    Python 运行时、依赖及前端资源
└── files/        初始资源及数据库结构脚本
```

发布版本和发布者分别由 `pyproject.toml` 中的 `[project].version` 和 `[tool.pdfparser].publisher` 管理。构建完成后，运行 `python release.py` 会把最新构建打成 ZIP，默认输出到 `build/`，也可以传入输出目录。构建时给 `build.py` 加上 `--windows` 会在 `setup/` 生成安装包。也可以创建 `setup/` 后运行 `makensis PDFParser.nsi`，用已完成的构建生成安装包。两个文件名均由发布版本生成。安装向导默认使用 `%LOCALAPPDATA%\Programs\PDF Parser`，也可以选择其他安装目录。升级时会先卸载当前用户已登记的旧版本。

### Windows 推理加速

Windows x64 发布包使用 MinerU 4.0.10。ONNX Runtime 优先使用 NVIDIA CUDA 处理版面、OCR、公式和表格等小模型。需要支持 CUDA 12.8 的 NVIDIA 驱动、CUDA 12.8 或更新的 12.x 运行库，以及适配 CUDA 12 的 cuDNN 9。[ONNX Runtime CUDA 依赖](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)

CUDA 和 cuDNN 运行库可由系统安装，也可放在 `PdfParser.exe` 旁的 `cuda/` 目录。程序识别 NVIDIA 的默认安装目录、`CUDA_PATH`、`CUDNN_PATH`、`PATH`，以及 `PDFPARSER_CUDA_DLL_DIRS` 指定的绝对目录。多个目录用分号分隔。源码环境也可使用 Python 环境中已安装的 NVIDIA 运行库。缺少依赖或 CUDA 推理因设备、显存等原因失败时，相应 ONNX 模型回退到 CPU。`PDFPARSER_ONNX_DEVICE=cpu` 可直接选用 CPU。

视觉语言模型使用 llama.cpp。Windows 发布包使用 mineru-llama-cpp 0.1.5，由 Vulkan 优先选择可用的 GPU。GPU 后端不可用或初始化失败时使用 CPU。`PDFPARSER_LLAMACPP_DEVICE=cpu` 可直接选用 CPU。实际运行的 ONNX 执行提供程序和 llama.cpp 卸载状态写入解析日志。[mineru-llama-cpp 0.1.5](https://github.com/opendatalab/mineru-llama-cpp/releases/tag/v0.1.5)

如果解析进程在加载模型、识别版面或提取内容时异常退出，程序会用 ONNX CPU 路径重试一次。界面显示「CPU 兼容解析」。这次使用 MinerU 的 `basic` 档位保留版面、文字识别和导出功能，后续任务会重新尝试原档位。

## 3. 启动过程与快速使用

1. 用 Python 启动桌面程序或双击 `PdfParser.exe`。程序先检查是否已有实例在运行，再初始化 SQLite 数据库和进程间消息队列。重复启动会唤起已有实例的主窗口。源码运行使用项目内的 `files/data.db`，EXE 运行使用 `%APPDATA%\PdfParser\data.db`。
2. 首次启动会弹出「首次配置」。先选择一个可写的解析中间文件存储目录，再选择「使用已安装的 MinerU」或「全新安装 MinerU」。已有安装可复用完整的 ONNX 和 GGUF 模型。只有 Torch 小模型的旧目录可以先补齐模型再重新选择，也可以选择新目录安装。全新安装需要安装盘至少有 10 GB 可用空间，点击「下载安装」后联网从 ModelScope 下载 ONNX 和 GGUF 模型。显示「配置已就绪」后，点「确定」。
3. 程序启动后台任务处理，打开主窗口并显示托盘图标。之后启动时会读取保存的配置。提交 PDF 后，在「进行中（文档解析）」查看排队和解析进度，在「已完成（文档解析）」点击结果文件名打开文件，或点击文件夹图标打开输出目录。

## 4. 解析任务管理

### 4.1 添加任务

点击左侧「新建任务」或首页「添加任务」，在弹窗中选择一个或多个 PDF。也可以将 PDF 拖到首页的添加区域或「进行中（文档解析）」页面。每份 PDF 可单独修改导出文件名，默认与原 PDF 同名。选择 `standard` 或 `advanced` 解析档位，勾选所需的 EPUB、Markdown、DOCX 或 LaTeX 格式，为每种选中的格式指定输出目录，再点击「确定」。扩展名根据所选格式添加。

![addtask](img/addtask.png)

每份 PDF 的每种输出格式各生成一条任务。前端通过 pywebview 调用 Python 接口，将任务以 `waiting` 状态写入 SQLite 的 `generatetasks` 表，并通知后台开始处理。后台按任务 ID 顺序执行，回传当前解析阶段、版面识别和内容提取的实时进度以及完成状态。同一份 PDF 使用相同档位时，多种输出可以复用已经完成的解析缓存。

也可以通过命令行生成 DOCX。`--output` 可省略，默认将同名 `.docx` 保存到源 PDF 所在目录。

```powershell
uv run --locked python localmain.py input.pdf --format docx --output output.docx
```

命令行使用 `--format tex` 导出 LaTeX。需要编译时，在 `.tex` 所在目录运行 XeLaTeX。移动文件时，请一起移动同目录下的 `tex_resources` 图片目录（如有）。

```powershell
uv run --locked python localmain.py input.pdf --format tex --output output.tex
```

### 4.2 删除或停止任务

- **待解析任务**可在「进行中（文档解析）」的「待解析文件」列表中点击垃圾桶图标「删除任务」。后端按任务 ID 删除状态仍为 `waiting` 的数据库记录。
- **正在解析的任务**可点击红色方块「任务停止」。后台终止解析子进程，删除任务记录并尝试清理未完成的解析缓存，随后通知界面移除该任务并继续处理队列。
- **已完成的任务**保留在「已完成（文档解析）」列表中，可查看任务属性、打开结果文件或打开输出目录。

## 5. 使用系统托盘

在 Windows 任务栏右下角找到「PDF Parser」图标。如果图标折叠了，点击通知区域的 `^` 展开。

![bottom](img/bottom.png)

- **显示**。左键单击托盘图标，或右键选择「显示」，即可打开或恢复主窗口。

  ![bottomlist](img/bottomlist.png)

- **设置**。右键选择「设置」可打开设置窗口，调整解析中间文件存储路径、默认解析档位和自动清理策略，也可手动清理缓存。

- **关闭**。右键选择「关闭」，或点击主窗口左侧底部的「关闭」，可退出程序并停止后台处理。退出时中断的解析任务会回到待解析队列，下次启动后重新处理。

点击主窗口右上角的 `×` 只会关闭窗口，托盘仍然可用，后台会继续处理解析任务。
