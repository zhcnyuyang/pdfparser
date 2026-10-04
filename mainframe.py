from pathlib import Path

import webview


def main() -> None:
    index_path = Path(__file__).resolve().parent / "frontpage" / "index.html"
    if not index_path.is_file():
        raise FileNotFoundError(f"Frontend page not found: {index_path}")

    webview.create_window("PDF Parser", str(index_path), width=1200, height=800)
    webview.start()


if __name__ == "__main__":
    main()
