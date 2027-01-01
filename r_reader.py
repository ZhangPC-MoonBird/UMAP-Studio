"""Local, read-only RDS adapter. Each open object lives in its own R process."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import RLock

import numpy as np
import pandas as pd


def find_rscript() -> str:
    """Allow an explicit override, PATH and registered Windows installations."""
    override = os.environ.get("UMAPSTUDIO_RSCRIPT")
    if override:
        if Path(override).is_file():
            return str(Path(override).resolve())
        raise FileNotFoundError("UMAPSTUDIO_RSCRIPT 指向的 Rscript 不存在。")
    found = shutil.which("Rscript")
    if found:
        return found
    roots = []
    if os.environ.get("R_HOME"):
        roots.append(Path(os.environ["R_HOME"]))
    if os.name == "nt":
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\R-core\R") as key:
                    roots.append(Path(winreg.QueryValueEx(key, "InstallPath")[0]))
            except OSError:
                pass
        parent = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "R"
        roots.extend(sorted(parent.glob("R-*"), reverse=True))
    for root in roots:
        for executable in ("Rscript.exe", "Rscript"):
            path = root / "bin" / executable
            if path.is_file():
                return str(path)
    raise FileNotFoundError("找不到 Rscript。请安装 R，或将环境变量 UMAPSTUDIO_RSCRIPT 设为其完整路径。")


class RReader:
    """Align data by cell ID and materialize only the genes requested by the UI."""

    def __init__(self, path):
        path = Path(path).resolve(strict=True)
        exe = find_rscript()
        self._lock = RLock()
        self._genes = {}
        self._proc = None
        self._tmp = tempfile.TemporaryDirectory(prefix="umap-r-")
        self._dir = Path(self._tmp.name)
        self._log = None
        try:
            # The Windows R runtime rejects POSIX locale strings such as C.UTF-8.
            env = os.environ.copy()
            if os.name == "nt":
                for key in list(env):
                    if (key == "LANG" or key.startswith("LC_")) and env[key].upper() in ("C.UTF-8", "C.UTF8"):
                        del env[key]
            self._log = (self._dir / "worker.log").open("w+b")
            self._proc = subprocess.Popen(
                [exe, "--vanilla", "read_object.R"],
                cwd=Path(__file__).resolve().parent, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._request("open", path=str(path), folder=str(self._dir))
            info = self._json("index.json")
            ids = self._json("cells.json")
            n = len(ids)
            columns = {}
            for i, item in enumerate(info["columns"], 1):
                stem = f"col{i}"
                kind = item["kind"]
                if kind == "factor":
                    codes = self._array(stem + ".bin", "<i4", n)
                    values = pd.Categorical.from_codes(
                        codes, self._json(stem + ".json"), ordered=item["ordered"]
                    )
                elif kind == "integer":
                    raw = self._array(stem + ".bin", "<i4", n)
                    # NA_integer_ is R's reserved INT_MIN sentinel.
                    values = pd.arrays.IntegerArray(raw, raw == np.iinfo(np.int32).min)
                elif kind == "numeric":
                    values = self._array(stem + ".bin", "<f8", n)
                else:
                    values = self._json(stem + ".json")
                columns[item["name"]] = values
            self.meta = pd.DataFrame(columns, index=pd.Index(ids, dtype=object))
            self.embeddings = {
                key: self._array(f"xy{i}.bin", "<f8", n * 2).reshape(n, 2, order="F")
                for i, key in enumerate(info["embeddings"], 1)
            }
            self.dimensions = dict(zip(info["embeddings"], info["dimensions"], strict=True))
            self.sources = info["sources"]
            self.warnings = info["warnings"]
            self.spatial = {}
            self._slides = {}
            for slide in info["spatial"]:
                key, idx = slide["key"], slide["index"]
                self._slides[key] = (idx, slide["shape"])
                self.spatial[key] = {
                    "xy": self._array(f"slide{idx}.bin", "<f8", n * 2).reshape(n, 2, order="F"),
                    "diameter": slide["diameter"], "hasImage": bool(slide["shape"]),
                }
        except BaseException:
            self.close()
            raise

    def _json(self, name):
        p = self._dir / name
        with p.open(encoding="utf-8") as f:
            value = json.load(f)
        p.unlink()
        return value

    def _array(self, name, dtype, size):
        p = self._dir / name
        values = np.fromfile(p, dtype=dtype)
        p.unlink()
        if values.size != size:
            raise ValueError("R 返回的数据长度与细胞数不符。")
        return values

    def _request(self, op, **args):
        # Commands are JSON data, never interpolated into R code. Large replies
        # use short-lived binary files to avoid platform limits on pipe lines.
        if self._proc is None:
            raise RuntimeError("RDS 已关闭，请重新打开。")
        payload = json.dumps({"op": op, **args}, ensure_ascii=True)
        try:
            self._proc.stdin.write(payload.encode("ascii") + b"\n")
            self._proc.stdin.flush()
            for line in self._proc.stdout:
                if line.strip() == b"UMAP_OK":
                    return
                if line.strip() == b"UMAP_ERROR":
                    raise ValueError(self._json("error.json"))
        except BrokenPipeError:
            pass
        self._log.seek(0)
        reason = self._log.read().decode("utf-8", "replace").strip()[-1200:]
        raise RuntimeError("R 进程意外退出，请检查内存及 R 包。\n" + reason)

    def _source(self, source):
        if source not in self.sources:
            raise ValueError(f"找不到表达层 {source}。")
        return self.sources.index(source) + 1

    def projection(self, key, x, y):
        with self._lock:
            index = list(self.embeddings).index(key) + 1
            self._request("projection", index=index, axes=[x, y])
            data = self._array("projection.bin", "<f8", len(self.meta) * 2)
            return data.reshape(len(self.meta), 2, order="F")

    def spatial_image(self, name):
        """Decode a single slide, leaving other slides in the R worker."""
        with self._lock:
            if name not in self._slides:
                raise ValueError(f"找不到空间切片 {name}。")
            index, shape = self._slides[name]
            if not shape:
                return None
            self._request("spatial_image", index=index)
            h, w = shape[:2]
            buf = self._array("tissue.bin", np.uint8, int(np.prod(shape)))
            pixels = buf.reshape(h, w, -1, order="F")
            if pixels.shape[2] < 3:
                # Convert grayscale or grayscale + alpha to RGB(A).
                pixels = pixels[:, :, [0, 0, 0] + ([1] if pixels.shape[2] == 2 else [])]
            return np.ascontiguousarray(pixels)

    def genes(self, source):
        with self._lock:
            if source not in self._genes:
                self._request("genes", source=self._source(source))
                self._genes[source] = self._json("genes.json")
            return self._genes[source]

    def expression(self, source, genes):
        with self._lock:
            genes = list(genes)
            if not genes:
                return np.empty((len(self.meta), 0))
            self._request("expression", source=self._source(source), genes=genes)
            data = self._array("values.bin", "<f8", len(self.meta) * len(genes))
            return data.reshape(len(self.meta), len(genes), order="F")

    def close(self):
        with self._lock:
            proc = self._proc
            self._proc = None
            if proc is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
            if self._log is not None:
                self._log.close()
            self._tmp.cleanup()
