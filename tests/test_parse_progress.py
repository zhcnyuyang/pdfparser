from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mineru import parser
from mineru.backend.analysis.pdf import window
from mineru.model.layout import pp_doclayout_v2_onnx as layout
from mineru_vl_utils.vlm_client import llama_cpp_engine_client, utils as vlm_utils

import workthread


class ParseProgressTests(unittest.TestCase):
    def test_advanced_reports_progress_inside_a_processing_window(self):
        self.check_window_progress("advanced", vlm_utils, "Two Step Extraction")

    def test_standard_reports_progress_as_llama_requests_complete(self):
        self.check_window_progress("standard", llama_cpp_engine_client, vlm_utils.VLM_PREDICT_DESC)

    def test_inference_process_exit_retries_once_on_cpu(self):
        worker, recovery = Mock(), Mock()
        worker.run.side_effect = workthread.InferenceProcessExited("Parse process exited")
        context = SimpleNamespace(task_id=7, progress=0.4, parse_process=worker)

        with (
            patch.object(workthread, "_context", context),
            patch.object(workthread, "_TaskProcess", return_value=recovery),
            patch.object(workthread, "_progress") as progress,
            self.assertLogs(workthread.logger, "WARNING"),
        ):
            workthread._run_task_process("source.pdf", "target.epub", "advanced")

        worker.close.assert_called_once()
        recovery.run.assert_called_once_with(7, "source.pdf", "target.epub", "advanced", cpu_recovery=True)
        recovery.close.assert_called_once()
        progress.assert_called_once_with(0.4, "cpu_recovery")
        self.assertIsNone(context.parse_process)

    def check_window_progress(self, option, extraction_module, description):
        result = object()
        layout_tqdm, vlm_tqdm = layout.tqdm, extraction_module.tqdm

        def process_window(*args, **kwargs):
            with layout.tqdm(total=4, desc="Layout Predict", disable=True) as bar:
                bar.update(1)
                self.assertEqual(progress.call_args.args[1], "layout")
                self.assertGreater(progress.call_args.args[0], 0.16)
                bar.update(3)
            with extraction_module.tqdm(total=4, desc=description, disable=True) as bar:
                bar.update(1)
                self.assertEqual(progress.call_args.args[1], "extract")
                self.assertGreater(progress.call_args.args[0], 0.4)
                self.assertLess(progress.call_args.args[0], 0.85)
                bar.update(3)
            return result

        def parse(*args, **kwargs):
            return window._process_pdf_window(None, None, SimpleNamespace(start=0, end=3), page_count=4)

        with (
            patch.object(workthread, "configure_inference_runtime"),
            patch.object(workthread, "_progress") as progress,
            patch.object(window, "_process_pdf_window", process_window),
            patch.object(parser, "parse", parse),
        ):
            self.assertIs(workthread._parse_with_progress("example.pdf", option), result)
            self.assertIs(window._process_pdf_window, process_window)
            values = [call.args[0] for call in progress.call_args_list]
            self.assertEqual(values, sorted(values))
            self.assertIs(layout.tqdm, layout_tqdm)
            self.assertIs(extraction_module.tqdm, vlm_tqdm)
