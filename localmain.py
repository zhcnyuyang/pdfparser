from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from mineru.render import RenderFormat, render
from pypdf import PdfReader

from document_export import prepare_tex
from epub_navigation import repair_epub_navigation
from inference_runtime import configure_inference_runtime

if TYPE_CHECKING:
    from mineru.parser import ParseResult


MAX_PAGES = 600
MAX_FILE_SIZE = 200 * 1024 * 1024  # 200 MB
MINERU_TIER = "standard"
OutputFormat = Literal["epub", "md", "docx", "tex", "both"]


def check_pdf(pdf_path: Path) -> int:
    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)

    if not pdf_path.is_file():
        raise ValueError(f"不是文件：{pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("目前只支持 PDF 文件")

    file_size = pdf_path.stat().st_size
    if file_size > MAX_FILE_SIZE:
        raise ValueError(
            f"文件过大：{file_size / 1024 / 1024:.1f} MB，最大支持 200 MB"
        )

    page_count = len(PdfReader(str(pdf_path)).pages)
    if page_count > MAX_PAGES:
        raise ValueError(
            f"PDF 共 {page_count} 页，当前程序最多支持 {MAX_PAGES} 页"
        )

    return page_count


def parse_pdf(pdf_path: Path, pages: str = "") -> ParseResult:
    configure_inference_runtime()
    from mineru.parser import parse as parse_local

    return parse_local(
        pdf_path,
        tier=MINERU_TIER,
        page_range=pages,
    )


def render_epub(result: ParseResult, pdf_path: Path, epub_path: Path) -> None:
    epub_bytes = render(
        result.middle_json,
        RenderFormat.EPUB,
    )
    epub_bytes, bookmark_count = repair_epub_navigation(epub_bytes, pdf_path)
    if bookmark_count:
        print(f"已写入 PDF 书签目录：{bookmark_count} 项")
    else:
        print("PDF 没有可用书签：已为 MinerU 自动目录添加可见目录页和兼容目录")

    epub_path.parent.mkdir(parents=True, exist_ok=True)
    epub_path.write_bytes(epub_bytes)


def render_markdown(result: ParseResult, md_path: Path) -> None:
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(result.markdown(), encoding="utf-8", errors="replace")


def render_docx(result: ParseResult, docx_path: Path) -> None:
    docx_bytes = render(result.middle_json, RenderFormat.DOCX)
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    docx_path.write_bytes(docx_bytes)


def convert_pdf(
    pdf_path: str | Path,
    output_path: str | Path | None = None,
    *,
    pages: str = "",
    output_format: OutputFormat = "epub",
) -> tuple[Path, ...]:
    if output_format not in ("epub", "md", "docx", "tex", "both"):
        raise ValueError(f"不支持的输出格式：{output_format}")

    pdf_path = Path(pdf_path).expanduser()
    output_base = pdf_path if output_path is None else Path(output_path).expanduser()

    print("检查 PDF...")
    page_count = check_pdf(pdf_path)

    print(f"PDF：{pdf_path.name}")
    print(f"页数：{page_count}")
    print(f"解析档位：{MINERU_TIER}（本地）")
    if pages:
        print(f"解析范围：{pages}")

    print("使用本地 MinerU 解析...")
    result = parse_pdf(pdf_path, pages)

    outputs: list[Path] = []
    if output_format in ("epub", "both"):
        epub_path = output_base.with_suffix(".epub")
        print("生成 EPUB...")
        render_epub(result, pdf_path, epub_path)
        outputs.append(epub_path)

    if output_format in ("md", "both"):
        md_path = output_base.with_suffix(".md")
        print("生成 Markdown...")
        render_markdown(result, md_path)
        outputs.append(md_path)

    if output_format == "docx":
        docx_path = output_base.with_suffix(".docx")
        print("生成 DOCX...")
        render_docx(result, docx_path)
        outputs.append(docx_path)

    if output_format == "tex":
        tex_path = output_base.with_suffix(".tex")
        print("生成 LaTeX...")
        prepare_tex(result.middle_json).write(tex_path, overwrite=True)
        outputs.append(tex_path)

    for path in outputs:
        print(f"完成：{path}")
    return tuple(outputs)


def convert_pdf_to_epub(
    pdf_path: str | Path,
    output_path: str | Path | None = None,
    *,
    pages: str = "",
) -> Path:
    return convert_pdf(pdf_path, output_path, pages=pages, output_format="epub")[0]


def convert_pdf_to_markdown(
    pdf_path: str | Path,
    output_path: str | Path | None = None,
    *,
    pages: str = "",
) -> Path:
    return convert_pdf(pdf_path, output_path, pages=pages, output_format="md")[0]


def convert_pdf_to_docx(
    pdf_path: str | Path,
    output_path: str | Path | None = None,
    *,
    pages: str = "",
) -> Path:
    return convert_pdf(pdf_path, output_path, pages=pages, output_format="docx")[0]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用本地 MinerU standard 模式将 PDF 转换为 EPUB、Markdown、DOCX 或 LaTeX"
    )
    parser.add_argument("pdf", help="输入 PDF 文件")
    parser.add_argument(
        "-o", "--output", help="输出文件路径；实际后缀由 --format 决定"
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("epub", "md", "docx", "tex", "both"),
        default="epub",
        help="输出格式；both 同时生成同名 EPUB 和 Markdown（默认：epub）",
    )
    parser.add_argument(
        "-p",
        "--pages",
        default="",
        help="PDF 页码，例如 '1-5,8' 或 'r3-r1'；默认解析全部页面",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    convert_pdf(
        args.pdf,
        args.output,
        pages=args.pages,
        output_format=args.format,
    )


if __name__ == "__main__":
    main()
