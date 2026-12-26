"""Provider URL handling and interface selection shared by both settings windows."""
import re
from os.path import commonprefix
from urllib.parse import urlsplit


_ENDPOINT = re.compile(
    r"/(?:chat/completions|completions|responses|embeddings|messages(?:/count_tokens)?"
    r"|models(?:/[^/]+:(?:streamGenerateContent|generateContent))?)$",
    re.IGNORECASE,
)


def normalize_provider_url(value: str) -> str:
    """Keep the gateway prefix and API version, without a specific operation or query."""
    value = value.strip().strip("\"'").replace(r"\:", ":").replace(r"\/", "/")
    try:
        url = urlsplit(value)
        valid = (url.scheme in ("http", "https") and url.hostname and url.username is None
                 and url.port != 0 and not re.search(r"[\s\\]", url.netloc + url.path))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("请输入有效的 HTTP 或 HTTPS 模型服务地址。")
    path = _ENDPOINT.sub("", url.path.rstrip("/")).rstrip("/")
    return url._replace(netloc=url.netloc.lower(), path=path, query="", fragment="").geturl()


def api_base(value: str, interface: str) -> str:
    base = normalize_provider_url(value)
    if urlsplit(base).path:
        return base
    return base + ("/v1beta" if interface == "Gemini" else "/v1")


def _series(name: str) -> tuple[str, ...]:
    # Compare model words without a gateway namespace, version numbers or dates.
    # For example, claude-3-5-sonnet and claude-sonnet-4 share (claude, sonnet).
    leaf = name.casefold().rsplit("/", 1)[-1]
    return tuple(re.findall(r"[^\W\d_]+", re.sub(r"\bv(?=\d)", "", leaf)))


class ModelInterfaces:
    """Match against the provider's saved models, independent of discovery order."""

    def __init__(self, models):
        self.series = {}
        for model in models:
            words = _series(model["name"])
            if words:
                self.series.setdefault(words[0], []).append(
                    (words, model["name"].casefold(), model["interface"])
                )

    def choose(self, name: str) -> str:
        words = _series(name)
        lower = name.casefold()
        if words:
            candidates = self.series.get(words[0], ())
            if candidates:
                # Prefer a matching variant, then the closest version string.
                match = max(candidates, key=lambda item: (
                    item[0] == words, len(commonprefix([item[0], words])), len(commonprefix([item[1], lower])),
                ))
                return match[2]
        if "claude" in lower or "anthropic" in lower:
            return "Anthropic"
        if "gemini" in lower:
            return "Gemini"
        return "OpenAI"
