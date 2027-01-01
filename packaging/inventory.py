"""Inventory a staged Windows build offline. Treat metadata as labels, not legal advice.

Usage: python inventory.py [portable_directory] [--audit]
The optional audit prints findings locally. It writes no scan results into the build.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from email.parser import BytesHeaderParser
from pathlib import Path
import csv
import os
import re


ROOT = Path(__file__).resolve().parents[2] / "UMAPStudio_Portable"
HEADER = ["组件类型", "名称", "版本", "许可证标注", "来源 URL 或仓库", "包内许可和版权文件", "元数据或组件路径"]
LEGAL_NAMES = re.compile(r"licen[cs]e|copying|copyright|notice|authors", re.I)
WVIEW = ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll")


def dcf(file):
    doc = file.read_text(encoding="utf-8-sig", errors="replace")
    doc = re.sub(r"\n[ \t]+", " ", doc)
    return dict(re.findall(r"^([\w./-]+):[ \t]*(.*)$", doc, re.M))


def python_source(meta):
    urls = {}
    for field in meta.get_all("Project-URL", []):
        key, _, value = field.partition(",")
        urls[key.strip().lower()] = value.strip()
    urls["home-page"] = meta.get("Home-page", "")
    for name in ("repository", "source", "source code", "homepage", "home-page"):
        if urls.get(name, "").startswith(("http://", "https://")):
            return urls[name]
    return "https://pypi.org/project/" + meta["Name"] + "/"


def python_license(meta):
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    value = str(meta.get("License", "")).strip()
    if value and len(value) < 100 and value != "UNKNOWN":
        return value
    first = value.partition("\n")[0].strip()
    if first.startswith(("License agreement", "BSD ", "MIT ")):
        return first
    if "Modified BSD License" in value:
        return "Modified BSD License"
    labels = [c.split(" :: ")[-1] for c in meta.get_all("Classifier", []) if c.startswith("License :: ")]
    return " / ".join(labels) or "详见 METADATA"


def python_legal(folder):
    # RECORD also accounts for font notices and vendored code outside dist-info.
    site = folder.parent
    files = []
    with (folder / "RECORD").open("r", encoding="utf-8", newline="") as fp:
        for row in csv.reader(fp):
            item = Path(row[0])
            if item.is_absolute() or ".." in item.parts:
                continue
            if (item.parts[:2] == (folder.name, "licenses") or LEGAL_NAMES.search(item.name)) and (site/item).is_file():
                files.append(site/item)
    # Also retain supplementary notices placed alongside METADATA.
    files.extend(p for p in folder.iterdir() if LEGAL_NAMES.search(p.name) and p.is_file())
    return files


def r_legal(rhome, folder, license_text):
    files = [item for item in folder.iterdir() if LEGAL_NAMES.search(item.name) and item.is_file()]
    if license_text.startswith("Part of R "):
        files.extend([rhome/"COPYING", rhome/"doc/COPYRIGHTS"])
    for family in ("Apache", "LGPL", "GPL", "Artistic", "MIT", "BSD_3_clause"):
        if not re.search(r"\b" + family + r"\b", license_text):
            continue
        for filename in (rhome/"share/licenses").iterdir():
            if filename.name.split("-")[0] != family:
                continue
            if ("-" not in filename.name or filename.name in license_text or
                    filename.name in ("Apache-2.0", "LGPL-2.1", "LGPL-2", "LGPL-3", "GPL-2", "GPL-3")
                    and (">=" in license_text or license_text == family)):
                files.append(filename)
    return files


def windows_version(dll):
    """Read numeric file version from the PE resource, without loading the DLL."""
    import ctypes as c
    lib = c.WinDLL("version")
    name = str(dll)
    size = lib.GetFileVersionInfoSizeW(name, None)
    if not size:
        raise RuntimeError(f"No version for {dll.name}")
    data = c.create_string_buffer(size)
    block, length = c.POINTER(c.c_uint32)(), c.c_uint()
    if not lib.GetFileVersionInfoW(name, 0, size, data):
        raise OSError(dll)
    if not lib.VerQueryValueW(data, "\\", c.byref(block), c.byref(length)) or length.value < 16:
        raise OSError(dll)
    values = [block[2] >> 16, block[2] & 65535, block[3] >> 16, block[3] & 65535]
    return ".".join(map(str, values))


def inventory(root):
    rows = []
    py, r, win = root/"runtime/python", root/"runtime/R", root/"app/windows"

    def paths(items):
        paths = sorted({p.relative_to(root).as_posix() for p in items if p.is_file()})
        return " | ".join(paths)

    def add(kind, name, version, license_text, source, licenses, files):
        references = paths(files)
        if not references or not (name and version and license_text and source):
            raise ValueError(f"Incomplete inventory for {name}")
        record = [kind, name, version, license_text, source, paths(licenses), references]
        if any(s.lstrip().startswith(("=", "+", "-", "@")) for s in record):
            raise ValueError("Unexpected spreadsheet formula in metadata")
        rows.append(record)

    rlist = r/"PACKAGES.tsv"
    with rlist.open("r", encoding="utf-8-sig", newline="") as f:
        packages = {line["Package"]:line for line in csv.DictReader(f, delimiter="\t")}
    if set(packages) != {p.parent.name for p in (r/"library").glob("*/DESCRIPTION")}:
        raise ValueError("R package index differs from filesystem")
    add("运行时", "R", packages["base"]["Version"], "GPL-2 | GPL-3", "https://www.r-project.org/",
        [r/"COPYING", r/"doc/COPYRIGHTS", r/"doc/AUTHORS", r/"share/licenses/GPL-2", r/"share/licenses/GPL-3"],
        [rlist, r/"bin/Rscript.exe"])
    for name, info in sorted(packages.items(), key=lambda row: row[0].lower()):
        folder = r/"library"/name
        data = dcf(folder/"DESCRIPTION")
        for key in ["Package", "Version", "License"]:
            if data[key] != info[key]:
                raise ValueError(f"R manifest mismatch for {name} {key}")
        url = data.get("RemoteUrl") or data.get("URL") or info["Repository"] or "https://www.r-project.org/"
        add("R 包", name, info["Version"], info["License"], url,
            r_legal(r, folder, info["License"]), [folder/"DESCRIPTION"])

    pylist = py/"versions.txt"
    ver, *items = pylist.read_text(encoding="utf-8-sig").splitlines()
    wanted = dict(p.split("==",1) for p in items if p)
    add("运行时", "CPython", ver.split()[1], "Python Software Foundation License", "https://www.python.org/",
        [py/"LICENSE.txt"], [pylist, py/"python.exe"])
    for folder in sorted((py/"Lib/site-packages").glob("*.dist-info")):
        file = folder/"METADATA"
        meta = BytesHeaderParser().parsebytes(file.read_bytes().replace(b"\r\r\n", b"\r\n"))
        name, version = meta["Name"], meta["Version"]
        if wanted.pop(name, None) != version:
            raise ValueError(f"Python manifest mismatch for {name}")
        add("Python 包", name, version, python_license(meta), python_source(meta), python_legal(folder), [file])
    if wanted:
        raise ValueError("Missing Python packages: " + ", ".join(wanted))
    if win.is_dir():
        dlls = [win/name for name in WVIEW]
        versions = {windows_version(f) for f in dlls}
        if len(versions) != 1:
            raise ValueError("Inconsistent WebView2 versions")
        add("Windows SDK", "Microsoft.Web.WebView2", versions.pop(), "Microsoft LICENSE.txt（3 条款）",
            "https://www.nuget.org/packages/Microsoft.Web.WebView2/", [win/"LICENSE.txt", win/"NOTICE.txt"], dlls)
    out = root/"第三方组件/依赖清单.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(rows)
    print("Components:", len(rows), dict(Counter(row[0] for row in rows)))
    print("No package-specific or shared license file:", [row[1] for row in rows if not row[5]])
    print(out)


def audit(root):
    """Scan regular files for local identifiers, drive paths and private file types.
    This is a best-effort review of names and uncompressed text/byte strings.
    Only relative file names, drive roots and counts appear in the console.
    """
    names = {".env", ".rprofile", ".renviron", ".rhistory", ".rdata", ".netrc", "id_rsa",
             "id_ed25519", "credentials", "credentials.json", "desktop.ini", "thumbs.db",
             "direct_url.json", "pip.ini", "pyvenv.cfg", "uv_cache.json", "uv_build.json"}
    extensions = {".h5ad", ".rdata", ".rda", ".ipynb", ".pyc", ".pdb", ".pfx", ".p12", ".key", ".pem",
                  ".log", ".kdbx", ".sqlite", ".sqlite3", ".bak", ".lnk", ".xlsx", ".docx", ".pptx"}
    tokens = {Path.home().as_posix(), Path.cwd().as_posix(), root.parent.as_posix(),
              os.environ.get("CONDA_PREFIX",""), os.environ.get("R_HOME",""), "UMAPStudio_Portable"}
    signs = [b"-----BEGIN PRIVATE KEY-----", b"-----BEGIN RSA PRIVATE KEY-----", b"-----BEGIN OPENSSH PRIVATE KEY-----"]
    for t in tokens:
        if len(t) < 6:
            continue
        for text in {t, t.replace("/", "\\"), t.replace("/", "\\\\")}:
            for enc in ("utf-8", "utf-16le"):
                signs.append(text.encode(enc))
    signatures = re.compile(b"|".join(map(re.escape, signs)))
    drive = re.compile(rb"(?<![a-zA-Z0-9_])([a-zA-Z]:[\\/]{1,2}[a-zA-Z_0-9.\- ]{2,60})[\\/]")
    wide = re.compile(rb"([a-zA-Z]\x00:\x00[\\/]\x00(?:[a-zA-Z_0-9.\- ]\x00){2,60})[\\/]\x00")
    hits, suspicious, drives = [], [], defaultdict(set)
    count = 0
    for base, _, files in os.walk(root/"runtime"):
        for name in files:
            file = Path(base)/name
            short = file.relative_to(root).as_posix()
            count += 1
            if (name.lower() in names or file.suffix.lower() in extensions or
                    (file.suffix.lower() == ".rds" and "/Meta/" not in short and not name == "symbols.rds")):
                suspicious.append(short)
            data = file.read_bytes()
            if signatures.search(data):
                hits.append(short)
            if b":\\" in data or b":/" in data:
                for m in drive.finditer(data):
                    drives[m[1].decode("ascii").replace("\\", "/").replace("//","/").lower()].add(short)
            if b":\0\\\0" in data or b":\0/\0" in data:
                for m in wide.finditer(data):
                    drives[m[1].decode("utf-16le").replace("\\", "/").lower()].add(short)
    print(f"Inspected {count} runtime files")
    print("Local identifiers or private key headers:", len(hits), hits[:15])
    print("Review by extension/name:", len(suspicious), suspicious[:25])
    for prefix, files in sorted(drives.items()):
        print("Drive reference:", prefix, len(files), sorted(files)[:2])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    inventory(args.root.resolve())
    if args.audit:
        audit(args.root.resolve())
