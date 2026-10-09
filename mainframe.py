from __future__ import annotations

from multiprocessing import Process

import parse_utilities
import backend
import webviewpage

def main() -> None:
    backend.backend_init()
    webview_process=Process(target=webviewpage.generate_window)
    webview_process.start()

if __name__ == "__main__":
    main()
