from __future__ import annotations

import json
import shutil
import time
import zipfile
from pathlib import Path

import requests
from pypdf import PdfReader

from mineru.parser import ParseResult
from mineru.render import RenderFormat, render


# =========================
# 配置
# =========================

MINERU_TOKEN = "sk-IrYDsktssGtNl0vQ4g77Q16NRFHwldrvttZEhSE2dyh8XMze"

API_BASE = "https://mineru.net/api/v4"

MAX_PAGES = 600
MAX_FILE_SIZE = 200 * 1024 * 1024  # 200 MB

POLL_INTERVAL = 5


# =========================
# PDF 检查
# =========================

def check_pdf(pdf_path: Path) -> int:
    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("目前只支持 PDF 文件")

    file_size = pdf_path.stat().st_size

    if file_size > MAX_FILE_SIZE:
        raise ValueError(
            f"文件过大：{file_size / 1024 / 1024:.1f} MB，"
            f"最大支持 200 MB"
        )

    reader = PdfReader(str(pdf_path))
    page_count = len(reader.pages)

    if page_count > MAX_PAGES:
        raise ValueError(
            f"PDF 共 {page_count} 页，"
            f"当前程序最多支持 {MAX_PAGES} 页"
        )

    return page_count


# =========================
# MinerU API
# =========================

def get_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {MINERU_TOKEN}",
        "Content-Type": "application/json",
    }


def create_upload_task(pdf_path: Path) -> tuple[str, str]:
    """
    向 MinerU 申请上传地址。

    返回:
        batch_id
        upload_url
    """

    url = f"{API_BASE}/file-urls/batch"

    payload = {
        "files": [
            {
                "name": pdf_path.name,
                "data_id": pdf_path.stem,
            }
        ],
        "model_version": "vlm",
    }

    response = requests.post(
        url,
        headers=get_headers(),
        json=payload,
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    if data.get("code") != 0:
        raise RuntimeError(
            f"创建 MinerU 任务失败：{data.get('msg')}"
        )

    batch_id = data["data"]["batch_id"]
    upload_urls = data["data"]["file_urls"]

    if not upload_urls:
        raise RuntimeError("MinerU 未返回上传地址")

    return batch_id, upload_urls[0]


def upload_pdf(pdf_path: Path, upload_url: str) -> None:
    """
    PUT 上传 PDF 到 MinerU 提供的签名地址。
    """

    with pdf_path.open("rb") as f:
        response = requests.put(
            upload_url,
            data=f,
            timeout=300,
        )

    response.raise_for_status()


def wait_for_result(batch_id: str) -> str:
    """
    等待 MinerU 解析完成。

    返回完整结果 ZIP 下载地址。
    """

    url = f"{API_BASE}/extract-results/batch/{batch_id}"

    while True:
        response = requests.get(
            url,
            headers=get_headers(),
            timeout=30,
        )

        response.raise_for_status()

        result = response.json()

        if result.get("code") != 0:
            raise RuntimeError(
                f"查询任务失败：{result.get('msg')}"
            )

        extract_results = result["data"].get(
            "extract_result",
            []
        )

        if not extract_results:
            print("等待 MinerU 创建解析任务...")
            time.sleep(POLL_INTERVAL)
            continue

        item = extract_results[0]

        state = item["state"]

        if state == "done":
            return item["full_zip_url"]

        if state == "failed":
            raise RuntimeError(
                f"MinerU 解析失败："
                f"{item.get('err_msg', '未知错误')}"
            )

        progress = item.get("extract_progress")

        if progress:
            current = progress.get("extracted_pages", 0)
            total = progress.get("total_pages", 0)

            print(
                f"MinerU 解析中：{current}/{total}"
            )
        else:
            print(f"MinerU 状态：{state}")

        time.sleep(POLL_INTERVAL)


# =========================
# 下载 MinerU 结果
# =========================

def download_file(
    url: str,
    output_path: Path
) -> None:

    with requests.get(
        url,
        stream=True,
        timeout=300,
    ) as response:

        response.raise_for_status()

        with output_path.open("wb") as f:
            for chunk in response.iter_content(
                chunk_size=1024 * 1024
            ):
                if chunk:
                    f.write(chunk)


def extract_zip(
    zip_path: Path,
    output_dir: Path
) -> None:

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    with zipfile.ZipFile(zip_path) as z:
        z.extractall(output_dir)


# =========================
# 查找 MiddleJson
# =========================

def find_middle_json(
    result_dir: Path
) -> Path:

    candidates = []

    for path in result_dir.rglob("*.json"):

        name = path.name.lower()

        if (
            "middle" in name
            or name == "layout.json"
            or name.endswith("_layout.json")
        ):
            candidates.append(path)

    if not candidates:
        raise RuntimeError(
            "MinerU ZIP 中没有找到 middle.json / layout.json"
        )

    # 优先 middle
    for path in candidates:
        if "middle" in path.name.lower():
            return path

    return candidates[0]


# =========================
# EPUB 输出
# =========================

def render_epub(
    middle_json_path: Path,
    epub_path: Path
) -> None:

    json_text = middle_json_path.read_text(
        encoding="utf-8"
    )

    # MinerU 4.x 当前结果可以通过
    # ParseResult.from_json() 恢复
    result = ParseResult.from_json(json_text)

    epub_bytes = render(
        result.middle_json,
        RenderFormat.EPUB,
    )

    epub_path.write_bytes(epub_bytes)


# =========================
# 总流程
# =========================

def convert_pdf_to_epub(
    pdf_path: str | Path,
    output_path: str | Path | None = None,
) -> Path:

    pdf_path = Path(pdf_path)

    if output_path is None:
        output_path = pdf_path.with_suffix(".epub")

    output_path = Path(output_path)

    print("检查 PDF...")

    pages = check_pdf(pdf_path)

    print(
        f"PDF：{pdf_path.name}"
    )
    print(
        f"页数：{pages}"
    )

    work_dir = (
        pdf_path.parent
        / f".{pdf_path.stem}_mineru"
    )

    if work_dir.exists():
        shutil.rmtree(work_dir)

    work_dir.mkdir(
        parents=True
    )

    zip_path = (
        work_dir / "mineru_result.zip"
    )

    result_dir = (
        work_dir / "result"
    )

    try:
        # ---------------------
        # 1. 创建任务
        # ---------------------

        print("创建 MinerU 任务...")

        batch_id, upload_url = (
            create_upload_task(pdf_path)
        )

        print(
            f"batch_id: {batch_id}"
        )

        # ---------------------
        # 2. 上传 PDF
        # ---------------------

        print("上传 PDF...")

        upload_pdf(
            pdf_path,
            upload_url,
        )

        print("上传完成")

        # ---------------------
        # 3. 等待解析
        # ---------------------

        print("等待 MinerU 解析...")

        zip_url = wait_for_result(
            batch_id
        )

        # ---------------------
        # 4. 下载结果
        # ---------------------

        print("下载 MinerU 结果...")

        download_file(
            zip_url,
            zip_path,
        )

        # ---------------------
        # 5. 解压
        # ---------------------

        print("解压解析结果...")

        extract_zip(
            zip_path,
            result_dir,
        )

        # ---------------------
        # 6. 找 MiddleJson
        # ---------------------

        middle_json = find_middle_json(
            result_dir
        )

        print(
            f"MiddleJson: "
            f"{middle_json}"
        )

        # ---------------------
        # 7. EPUB
        # ---------------------

        print("生成 EPUB...")

        render_epub(
            middle_json,
            output_path,
        )

        print(
            f"完成：{output_path}"
        )

        return output_path

    finally:
        # 第一版可以先保留工作目录，
        # 方便检查问题。
        #
        # 稳定后可以改为：
        #
        # shutil.rmtree(
        #     work_dir,
        #     ignore_errors=True
        # )
        pass


# =========================
# CLI
# =========================

if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(
        description=(
            "通过 MinerU API "
            "将 PDF 转换为 EPUB"
        )
    )

    parser.add_argument(
        "pdf",
        help="输入 PDF 文件",
    )

    parser.add_argument(
        "-o",
        "--output",
        help="输出 EPUB",
    )

    args = parser.parse_args()

    convert_pdf_to_epub(
        args.pdf,
        args.output,
    )