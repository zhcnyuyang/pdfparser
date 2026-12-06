from __future__ import annotations

import sys
from multiprocessing import freeze_support

from inference_runtime import ensure_output_streams
from single_instance import SingleInstance


def main() -> None:
    if getattr(sys, "frozen", False) and sys.argv[1:2] == ["--uninstall-cleanup"]:
        from uninstall_cleanup import run

        raise SystemExit(run(sys.argv[2:]))

    ensure_output_streams()
    freeze_support()
    with SingleInstance() as instance:
        if not instance.is_primary:
            return

        import parse_utilities
        import backend
        from tray_app import TrayApplication
        from workthread import WorkThreads

        backend.backend_init()
        application = TrayApplication()
        workers = WorkThreads(application.stop)
        try:
            instance.listen(application.show_window)
            workers.start()
            application.run()
        finally:
            try:
                application.stop()
                workers.stop()
            finally:
                for queue in (parse_utilities.queueIn, parse_utilities.queueOut):
                    if queue is not None:
                        queue.cancel_join_thread()
                        queue.close()

if __name__ == "__main__":
    main()
