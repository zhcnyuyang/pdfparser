import unittest
from unittest.mock import MagicMock, patch

import mineru_llama_cpp
from mineru.config import config
from onnxruntime.capi.onnxruntime_pybind11_state import RuntimeException

import inference_runtime
from inference_runtime import CUDA_PROVIDER, _log_onnx_session


class InferenceRuntimeTests(unittest.TestCase):
    def test_cuda_execution_error_retries_the_same_inputs_on_cpu(self):
        providers = [(CUDA_PROVIDER, {}), ("CPUExecutionProvider", {})]
        session = MagicMock()
        session.get_providers.return_value = [provider for provider, _ in providers]
        run = session.run
        run.side_effect = [RuntimeException("CUDA out of memory"), ["result"]]
        inputs = {"input": "data"}

        wrapped = _log_onnx_session(session, "layout.onnx", providers[1:], attempted_cuda=True)

        self.assertEqual(wrapped.run(None, inputs), ["result"])
        session.set_providers.assert_called_once_with(providers[1:])
        self.assertEqual([call.args for call in run.call_args_list], [(None, inputs), (None, inputs)])

    def test_unrelated_inference_error_does_not_retry_on_cpu(self):
        session = MagicMock()
        session.get_providers.return_value = [CUDA_PROVIDER, "CPUExecutionProvider"]
        session.run.side_effect = RuntimeException("bad output shape")

        wrapped = _log_onnx_session(session, "layout.onnx", ["CPUExecutionProvider"], attempted_cuda=True)

        with self.assertRaisesRegex(RuntimeException, "bad output shape"):
            wrapped.run(None, {})
        session.set_providers.assert_not_called()

    def test_llama_gpu_initialization_failure_retries_on_cpu(self):
        layers = []

        class Engine:
            def __init__(self, model, mmproj, *, n_gpu_layers, **options):
                layers.append(n_gpu_layers)
                if n_gpu_layers:
                    raise RuntimeError("GPU memory allocation failed")

        with (
            patch.object(config.model.vlm, "server_url", ""),
            patch.object(config.model.vlm, "engine", "llama-cpp"),
            patch.dict("os.environ", {"PDFPARSER_LLAMACPP_DEVICE": "auto"}),
            patch.object(inference_runtime, "configure_onnx_runtime"),
            patch.object(mineru_llama_cpp, "Engine", Engine),
            self.assertLogs(inference_runtime.logger, "WARNING"),
        ):
            inference_runtime.configure_inference_runtime.__wrapped__()
            mineru_llama_cpp.Engine("model.gguf", "mmproj.gguf")

        self.assertEqual(layers, [99, 0])
