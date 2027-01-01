"""Localize only the application's own static resources, never a user's data."""
from functools import lru_cache
import json
import locale
import os
from pathlib import Path
import re
import tempfile

UI = Path(__file__).resolve().parent / "ui"


def preference():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config"
    return Path(base)/"UMAP Studio"/"language.txt"


def default_language():
    try:
        saved = preference().read_text(encoding="ascii").strip()
        if saved in ("zh", "en"):
            return saved
    except (OSError, UnicodeError):
        pass
    if os.name == "nt":
        import ctypes
        return "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023 == 4 else "en"
    return "zh" if (locale.getlocale()[0] or "").lower().startswith("zh") else "en"


def save_language(language):
    if language not in ("en","zh"):
        raise ValueError("Unsupported language")
    target = preference()
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=target.parent,delete=False,encoding="ascii") as f:
        f.write(language)
    try:
        os.replace(f.name,target)
    finally:
        Path(f.name).unlink(missing_ok=True)


@lru_cache(maxsize=1)
def dictionaries():
    result = {}
    for name in ("en_static.json","en_scripts.json"):
        result.update(json.loads((UI/name).read_text(encoding="utf-8-sig")))
    return result


def translate_asset(name, source):
    pairs = dictionaries().get(name)
    if not pairs:
        return source
    # Longest source phrase wins. A translated phrase is never processed twice.
    pattern = re.compile("|".join(re.escape(key) for key in sorted(pairs,key=len,reverse=True)))
    result = pattern.sub(lambda match:pairs[match.group()],source)
    if name == "index.html":
        result = result.replace('id="language" lang="en">English', 'id="language" lang="zh-CN">中文')
    return result


@lru_cache(maxsize=40)
def asset(name, language):
    path = UI/name
    if language=="en" and path.suffix in (".js",".html"):
        return translate_asset(name,path.read_text(encoding="utf8")).encode("utf8")
    return path.read_bytes()
