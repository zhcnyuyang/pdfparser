from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docvortex import RenderArtifact
    from mineru.types import MiddleJson


EXPORT_FORMATS = {
    ".md": "Markdown",
    ".epub": "EPUB",
    ".docx": "Word",
    ".tex": "LaTeX",
}
EXPORT_FILE_TYPES = tuple(f"{label} (*{suffix})" for suffix, label in EXPORT_FORMATS.items())
HTML_IMAGE_BLOCKS = {"image_body", "table_body", "chart_body"}


def asset_references(data, *, rich_images_only=False):
    references = set()

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if value.get("image_path"):
                references.add(value["image_path"])
            content = value.get("content")
            if (isinstance(content, str) and "<img" in content.lower()
                    and (not rich_images_only or value.get("type") in HTML_IMAGE_BLOCKS)):
                from bs4 import BeautifulSoup
                for image in BeautifulSoup(content, "html.parser").find_all("img"):
                    source = image.get("src")
                    if isinstance(source, str) and source and not source.startswith(("https:", "http:", "data:")):
                        references.add(source)
            for item in value.values():
                if isinstance(item, (dict, list)):
                    visit(item)

    visit(data)
    return sorted(references)


def rewrite_assets(value, replacements, *, rich_images_only=False):
    if isinstance(value, list):
        for item in value:
            rewrite_assets(item, replacements, rich_images_only=rich_images_only)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key == "image_path" and item in replacements:
                value[key] = replacements[item]
            elif (key == "content" and isinstance(item, str) and "<img" in item.lower()
                  and (not rich_images_only or value.get("type") in HTML_IMAGE_BLOCKS)):
                from bs4 import BeautifulSoup
                markup = BeautifulSoup(item, "html.parser")
                for image in markup.find_all("img"):
                    if image.get("src") in replacements:
                        image["src"] = replacements[image["src"]]
                value[key] = str(markup)
            elif isinstance(item, (dict, list)):
                rewrite_assets(item, replacements, rich_images_only=rich_images_only)


def prepare_tex(
    middle: MiddleJson, *, asset_resolver: Callable[[str], bytes] | None = None,
) -> RenderArtifact:
    from docvortex import RenderArtifact
    from docvortex.assets import AssetStore
    from docvortex.export import materialize_middle
    from docvortex.render import RenderFormat, render
    from docvortex.schema import MiddleJson

    if asset_resolver is None:
        middle, embedded_assets = materialize_middle(middle)
        asset_resolver = embedded_assets.__getitem__

    data = middle.to_dict()
    assets = AssetStore()
    replacements = {}
    for name in asset_references(data, rich_images_only=True):
        payload = asset_resolver(name)
        suffix = PurePosixPath(name).suffix.lower()
        # Keep image paths TeX-safe and prevent new exports from changing existing figures.
        relative = f"tex_resources/{sha256(payload).hexdigest()}{suffix}"
        assets.add(relative, payload)
        replacements[name] = relative
    rewrite_assets(data, replacements, rich_images_only=True)
    output = render(MiddleJson.from_dict(data), RenderFormat.LATEX)
    return RenderArtifact(output.encode("utf-8"), RenderFormat.LATEX, "application/x-tex", assets)
