"""Build the portable Windows R runtime from an installed CRAN R distribution.

Usage: python bundle_r.py [output_directory] [--source R_HOME]
The destination is the R directory itself (the one containing bin/Rscript.exe).
Only installed binary package payloads are needed. There is no package download
or R startup during the build, and user profiles are excluded.
"""
import argparse
import csv
import os
from pathlib import Path
import re
import shutil


DEFAULT_SOURCE = Path(os.environ["R_HOME"]) if os.environ.get("R_HOME") else None
DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "UMAPStudio_Portable/runtime/R"
REQUIRED = {"Seurat", "SeuratObject", "jsonlite", "Matrix", "SingleCellExperiment", "SummarizedExperiment"}
PACKAGE_DIRS = {"R", "Meta", "libs", "po", "data", "fonts", "afm", "enc", "icc",
                "exec", "etc", "misc", "config", "bin", "scripts", "share",
                "lib", "www", "rmd", "htmlwidgets", "components", "fontawesome",
                "css-precompiled", "bs3compat", "builtin", "rmarkdown", "themes", "python"}
PACKAGE_FILES = {"DESCRIPTION", "NAMESPACE", "CITATION", "INDEX", "cacert.pem", "win-askpass.exe"}
LEGAL = ("licence", "license", "copyright", "notice", "authors", "copying")


def description(file):
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    logical = re.sub(r"\n[ \t]+", " ", text)
    return dict(re.findall(r"^([A-Za-z][\w./-]*):[ \t]*(.*)$", logical, re.M))


def dependency_set(source):
    db = {file.parent.name: description(file) for file in (source / "library").glob("*/DESCRIPTION")}
    todo = set(REQUIRED) | {name for name, fields in db.items()
                            if fields.get("Priority") in ("base", "recommended")}
    needed = {}
    while todo:
        name = todo.pop()
        if name == "R" or name in needed:
            continue
        if name not in db or db[name].get("Package") != name:
            raise RuntimeError(f"Missing installed R package {name}")
        fields = needed[name] = db[name]
        for key in ("Depends", "Imports"):
            for requirement in fields.get(key, "").split(","):
                package = requirement.partition("(")[0].strip()
                if package:
                    todo.add(package)
    if "base" not in needed:
        raise RuntimeError("Missing base package")
    return dict(sorted(needed.items()))


def manifest(root):
    # Only copy files named in upstream distribution manifests when available.
    paths = set()
    for line in (root / "MD5").read_text(encoding="utf-8", errors="replace").splitlines():
        if re.match(r"^[\da-fA-F]{32} [ *]", line):
            paths.add(line[34:].replace("\\", "/"))
    if not paths:
        raise RuntimeError(f"Missing installation file list in {root}")
    return paths


def app_file(path):
    if path in {"COPYING", "README", "CHANGES", "bin/Rscript.exe", "bin/R.exe",
                "etc/rgb.txt", "etc/Rdevga", "etc/curl-ca-bundle.crt", "etc/repositories",
                "doc/AUTHORS", "doc/THANKS", "doc/RESOURCES", "doc/COPYRIGHTS",
                "doc/COPYING", "doc/README.Rterm", "doc/README.packages"}:
        return True
    if path.startswith(("README.R-", "share/licenses/", "share/zoneinfo/", "share/encodings/",
                        "share/R/", "share/dictionaries/", "modules/x64/")):
        return True
    if path.startswith("bin/x64/"):
        return path.endswith((".dll", "/Rscript.exe", "/R.exe", "/Rterm.exe"))
    if path.startswith("Tcl/"):  # tcltk is part of the Windows base packages
        return path.endswith(".dll") or (path.startswith("Tcl/lib/") and
                                         "/demos/" not in path and not path.endswith("Config.sh")) or \
            Path(path).name.lower().startswith(LEGAL)
    return False


def package_file(path):
    return (path in PACKAGE_FILES or path.partition("/")[0] in PACKAGE_DIRS or
            Path(path).name.lower().startswith(LEGAL))


def build(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("Build into a separate output directory")
    packages = dependency_set(source)
    files = manifest(source)
    keep = {name for name in files if app_file(name)}
    for name in packages:
        folder = source / "library" / name
        prefix = f"library/{name}/"
        if (folder / "MD5").is_file():
            upstream = manifest(folder)
        else:
            upstream = {path[len(prefix):] for path in files if path.startswith(prefix)}
        if "DESCRIPTION" not in upstream:
            raise RuntimeError(f"No upstream file list for {name}")
        keep.update(prefix + path for path in upstream if package_file(path))
    if not {"bin/Rscript.exe", "bin/x64/Rscript.exe", "bin/x64/R.dll",
            "library/base/R/Rprofile", "doc/COPYRIGHTS", "COPYING"} <= keep:
        raise RuntimeError("Expected a CRAN Windows x64 R installation")
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise FileExistsError(f"Use an empty destination: {destination}")
    n_bytes = 0
    for item in sorted(keep):
        original, target = source / item, destination / item
        if (source not in original.resolve().parents or destination not in target.resolve().parents
                or any(part.startswith(".") for part in Path(item).parts)):
            raise ValueError(f"Invalid distribution file name {item}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
        n_bytes += target.stat().st_size
    with (destination / "PACKAGES.tsv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t")
        keys = ["Package", "Version", "License", "Repository", "URL"]
        writer.writerow(keys)
        for fields in packages.values():
            writer.writerow([fields.get(k, "") for k in keys])
    print(f"R {packages['base']['Version']}, {len(packages)} packages, "
          f"{len(keep)} files, {n_bytes/1e6:.1f} MB -> {destination}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, nargs="?", default=DEFAULT_OUTPUT)
    cli.add_argument("--source", type=Path, default=DEFAULT_SOURCE, required=DEFAULT_SOURCE is None)
    args = cli.parse_args()
    build(args.source, args.output)
