import sys
import unittest
from unittest.mock import patch

from tqdm import tqdm

import mainframe


class MainFrameTests(unittest.TestCase):
    def test_windowless_worker_can_use_progress_output(self):
        def run_worker():
            self.assertEqual(list(tqdm(range(1))), [0])
            sys.stdout.write("worker output")
            raise SystemExit(0)

        with (
            patch.multiple(sys, stdout=None, stderr=None),
            patch.object(mainframe, "freeze_support", side_effect=run_worker),
            patch.object(mainframe, "SingleInstance") as instance,
        ):
            try:
                with self.assertRaises(SystemExit) as exit_code:
                    mainframe.main()
                self.assertEqual(exit_code.exception.code, 0)
                instance.assert_not_called()
            finally:
                for stream in (sys.stdout, sys.stderr):
                    if stream is not None:
                        stream.close()
