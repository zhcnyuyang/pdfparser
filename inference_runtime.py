"""Configure the ONNX and llama.cpp runtimes used by MinerU."""
from __future__ import annotations

import atexit
import ctypes
import logging
import os
import sys
from contextlib import ExitStack
from functools import cache
from pathlib import Path
from threading import Lock

logger = logging.getLogger("workthread.inference_runtime")
CUDA_PROVIDER = "CUDAExecutionProvider"
CUDA_DLLS = (
    "cudart64_12.dll",
    "cublasLt64_12.dll",
    "cublas64_12.dll",
    "cufft64_11.dll",
)
CUDNN_DLLS = (
    "cudnn_engines_runtime_compiled64_9.dll",
    "cudnn_engines_precompiled64_9.dll",
    "cudnn_heuristic64_9.dll",
    "cudnn_ops64_9.dll",
    "cudnn_adv64_9.dll",
    "cudnn_graph64_9.dll",
    "cudnn64_9.dll",
)


def ensure_output_streams() -> None:
    """Provide the output streams MinerU expects in console-free Windows workers."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _cuda_dll_directories(ort) -> list[Path]:
    package_root = Path(ort.__file__).resolve().parent.parent
    app_root = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    cuda_install = program_files / "NVIDIA GPU Computing Toolkit" / "CUDA"
    cudnn_install = program_files / "NVIDIA" / "CUDNN"
    roots = [
        *(Path(entry.strip('"')) for entry in os.environ.get("PDFPARSER_CUDA_DLL_DIRS", "").split(os.pathsep) if entry),
        app_root / "cuda",
        *(Path(os.environ[key]) for key in ("CUDA_PATH_V12_8", "CUDA_PATH", "CUDNN_PATH", "CUDNN_HOME")
          if os.environ.get(key)),
        cuda_install / "v12.8",
        *sorted(cuda_install.glob("v12.*"), reverse=True),
        *sorted(cudnn_install.glob("v9.*"), reverse=True),
        package_root,
        *(Path(entry.strip('"')) for entry in os.get_exec_path() if entry),
    ]
    directories = {}
    library_names = (*CUDA_DLLS, *CUDNN_DLLS, "nvrtc64_120_0.dll")
    for root in roots:
        if not root.is_absolute():
            continue
        try:
            paths = (root, root / "bin", root / "bin" / "x64",
                     *sorted((root / "bin").glob("12.*"), reverse=True), *root.glob("nvidia/*/bin"))
        except OSError:
            continue
        for path in paths:
            try:
                if any((path / name).is_file() for name in library_names):
                    directories[path.resolve()] = None
            except OSError:
                logger.debug("Skipping inaccessible CUDA search directory: %s", path)
    return list(directories)


def _load_windows_dll(name: str, directories: list[Path]) -> None:
    for directory in directories:
        candidate = directory / name
        if not candidate.is_file():
            continue
        try:
            ctypes.WinDLL(str(candidate))
            return
        except OSError as error:
            logger.debug("Could not load %s: %s", candidate, error)
    ctypes.WinDLL(name, winmode=0x00001000)  # LOAD_LIBRARY_SEARCH_DEFAULT_DIRS


def _load_cuda_provider(ort) -> bool:
    if CUDA_PROVIDER not in ort.get_available_providers():
        logger.info("ONNX Runtime has no CUDA provider")
        return False
    if sys.platform != "win32":
        return True
    try:
        driver = ctypes.WinDLL("nvcuda.dll", winmode=0x00000800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        count = ctypes.c_int()
        if driver.cuInit(0) != 0 or driver.cuDeviceGetCount(ctypes.byref(count)) != 0 or not count.value:
            logger.info("No CUDA device is available to ONNX Runtime")
            return False

        directories = _cuda_dll_directories(ort)
        with ExitStack() as stack:
            for path in directories:
                stack.enter_context(os.add_dll_directory(str(path)))
            atexit.register(stack.pop_all().close)
        if directories:
            # cuDNN and ggml can also load dependencies using the native PATH search.
            old_path = os.environ.get("PATH", "")
            os.environ["PATH"] = os.pathsep.join(dict.fromkeys([*map(str, directories), *old_path.split(os.pathsep)]))

        for name in CUDA_DLLS:
            _load_windows_dll(name, directories)
        if any((path / "nvrtc64_120_0.dll").is_file() for path in directories):
            _load_windows_dll("nvrtc64_120_0.dll", directories)
        for name in CUDNN_DLLS:
            # Preflight the components cuDNN loads lazily during inference.
            _load_windows_dll(name, directories)
        provider = Path(ort.__file__).resolve().parent / "capi" / "onnxruntime_providers_cuda.dll"
        ctypes.WinDLL(str(provider))
    except OSError as error:
        logger.info("ONNX CUDA initialization unavailable, using CPU: %s", error)
        return False
    return True


def _log_onnx_session(session, model_path, cpu_providers, *, attempted_cuda):
    providers = session.get_providers()
    model = Path(model_path).name
    if attempted_cuda and CUDA_PROVIDER not in providers:
        logger.warning("ONNX CUDA session for %s fell back to %s", model, providers)
    else:
        logger.info("ONNX model %s uses %s", model, providers)
    if CUDA_PROVIDER not in providers:
        return session

    from onnxruntime.capi.onnxruntime_pybind11_state import EPFail, Fail, RuntimeException

    run = session.run
    lock = Lock()
    session.disable_fallback()

    def run_with_fallback(*args, **kwargs):
        with lock:
            try:
                return run(*args, **kwargs)
            except (EPFail, Fail, RuntimeException) as error:
                if CUDA_PROVIDER not in session.get_providers():
                    raise
                if not isinstance(error, EPFail) and not any(
                    name in str(error).lower() for name in ("cuda", "cudnn", "cublas", "out of memory")
                ):
                    raise
                logger.warning("ONNX CUDA inference failed for %s, retrying on CPU: %s", model, error)
                session.set_providers(cpu_providers)
                return run(*args, **kwargs)

    session.run = run_with_fallback
    return session


def _device_mode(variable: str) -> str:
    mode = os.environ.get(variable, "auto").strip().lower()
    if mode not in {"auto", "cpu"}:
        raise ValueError(f"{variable} must be 'auto' or 'cpu'")
    return mode


@cache
def configure_onnx_runtime(force_cpu: bool = False) -> None:
    """Configure both upstream session factories before loading MinerU models."""
    os.environ["MINERU_MODEL_SMALL_BACKEND"] = "onnx"
    from mineru.config import config
    from mineru.model.runtime import onnx

    config.model.small_backend = "onnx"
    ort = onnx.ort
    if force_cpu or _device_mode("PDFPARSER_ONNX_DEVICE") == "cpu" or not _load_cuda_provider(ort):
        os.environ["MINERU_TABLE_DEVICE"] = "cpu"
        logger.info("MinerU ONNX small models use CPU")
        return

    cpu_providers = onnx.ort_providers()
    cuda_providers = [
        (CUDA_PROVIDER, {"cudnn_conv_algo_search": "HEURISTIC", "arena_extend_strategy": "kSameAsRequested"}),
        *cpu_providers,
    ]
    make_table_session = onnx.table_ort_session

    def ort_session(model_path: str, device: str | None = None, intra_op_num_threads: int = 0):
        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        onnx.configure_ort_threads(options, intra_op_num_threads=intra_op_num_threads)
        try:
            session = ort.InferenceSession(model_path, sess_options=options, providers=cuda_providers)
        except Exception as error:
            logger.warning("ONNX CUDA initialization failed for %s, retrying on CPU: %s", Path(model_path).name, error)
            session = ort.InferenceSession(model_path, sess_options=options, providers=cpu_providers)
        return _log_onnx_session(session, model_path, cpu_providers, attempted_cuda=True)

    def table_ort_session(model_path: str, *, sess_options=None):
        session = make_table_session(model_path, sess_options=sess_options)
        attempted_cuda = os.environ.get("MINERU_TABLE_DEVICE", "auto").strip().lower() != "cpu"
        return _log_onnx_session(session, model_path, cpu_providers, attempted_cuda=attempted_cuda)

    onnx.ort_session = ort_session
    onnx.table_ort_session = table_ort_session


def _llama_gpu_available(package) -> bool | None:
    if sys.platform != "win32":
        return None
    try:
        library = ctypes.CDLL(str(Path(package.__file__).resolve().parent / "bin" / "llama.dll"))
        probe = library.llama_supports_gpu_offload
        probe.argtypes = []
        probe.restype = ctypes.c_bool
        return probe()
    except (OSError, AttributeError):
        return None


@cache
def configure_inference_runtime() -> None:
    configure_onnx_runtime()
    from mineru.config import config

    if config.model.vlm.server_url or config.model.vlm.engine not in {"auto", "llama-cpp"}:
        return

    import mineru_llama_cpp

    engine = mineru_llama_cpp.Engine
    force_cpu = (
        _device_mode("PDFPARSER_LLAMACPP_DEVICE") == "cpu"
        or os.environ.get("MINERU_LLAMA_CPP_BACKEND", "").strip().lower() == "cpu"
    )

    class EngineWithFallback(engine):
        def __init__(self, model, mmproj, **options):
            self._cpu_inference_lock = None
            layers = options.pop("n_gpu_layers", 99)
            if layers and not force_cpu:
                try:
                    super().__init__(model, mmproj, n_gpu_layers=layers, **options)
                except (RuntimeError, mineru_llama_cpp.EngineError) as error:
                    logger.warning("llama.cpp GPU initialization failed, retrying on CPU: %s", error)
                else:
                    gpu_available = _llama_gpu_available(mineru_llama_cpp)
                    if gpu_available is False:
                        self._cpu_inference_lock = Lock()
                        logger.info("llama.cpp uses CPU")
                    elif gpu_available:
                        logger.info("llama.cpp uses GPU offload")
                    else:
                        logger.info("llama.cpp GPU offload requested")
                    return

            if sys.platform == "win32":
                # Reserve parallel slots for GPU inference to limit CPU memory use.
                options["n_parallel"] = 1
                options.setdefault("n_threads", min(os.cpu_count() or 1, 4))
                self._cpu_inference_lock = Lock()
            super().__init__(model, mmproj, n_gpu_layers=0, **options)
            logger.info("llama.cpp uses CPU")

        def generate(self, messages, sampling_params=None):
            # MinerU can submit simultaneous native requests even with a single decode slot.
            if self._cpu_inference_lock is None:
                return super().generate(messages, sampling_params)
            with self._cpu_inference_lock:
                return super().generate(messages, sampling_params)

    mineru_llama_cpp.Engine = EngineWithFallback
