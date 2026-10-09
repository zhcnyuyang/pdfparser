from __future__ import annotations

import backend
import webviewpage


def main() -> None:
    backend.initialize_database()

    if not webviewpage.INDEX_FILE.is_file():
        raise FileNotFoundError(f"Frontend page not found: {webviewpage.INDEX_FILE}")

    webviewpage.create_window(
        "PDF Parser",
        webviewpage.serve_frontpage,
        width=1200,
        height=800,
    )
    webviewpage.start()


if __name__ == "__main__":
    main()
