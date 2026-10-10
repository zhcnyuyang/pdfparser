from __future__ import annotations

from multiprocessing import freeze_support

import parse_utilities
import backend
from tray_app import TrayApplication

def main() -> None:
    backend.backend_init()
    try:
        TrayApplication().run()
    finally:
        for queue in (parse_utilities.queueIn, parse_utilities.queueOut):
            if queue is not None:
                queue.close()
                queue.join_thread()

if __name__ == "__main__":
    freeze_support()
    main()
