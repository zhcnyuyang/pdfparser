from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

binaries = [
    (source, destination)
    for source, destination in collect_dynamic_libs("mineru_llama_cpp")
    if not Path(source).name.startswith("ggml-vulkan")
]
