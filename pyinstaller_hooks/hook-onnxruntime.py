from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = collect_data_files("onnxruntime", includes=["LICENSE", "ThirdPartyNotices.txt"])
binaries = [
    (source, destination)
    for source, destination in collect_dynamic_libs("onnxruntime")
    if Path(source).name in {"onnxruntime.dll", "onnxruntime_providers_shared.dll"}
]
