"""Windows smoke test. Supply the unpacked folder and optionally --rds and --h5ad."""
import argparse
from base64 import b64decode
import csv
import ctypes as C
from ctypes import wintypes as W
from io import StringIO
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import urllib.request


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verify_runtimes(pid, root, need_r):
    """Check actual executable paths of this launcher's Python and R children."""
    class Entry(C.Structure):
        _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD),
                    ("heap", C.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                    ("parent", W.DWORD), ("priority", W.LONG), ("flags", W.DWORD),
                    ("name", W.WCHAR * 260)]
    kernel = C.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = W.HANDLE
    kernel.OpenProcess.restype = W.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    require(snapshot != W.HANDLE(-1).value, "process snapshot failed")
    child = {}
    try:
        item = Entry(size=C.sizeof(Entry))
        ok = kernel.Process32FirstW(W.HANDLE(snapshot), C.byref(item))
        while ok:
            child.setdefault(item.parent, []).append((item.pid, item.name.lower()))
            ok = kernel.Process32NextW(W.HANDLE(snapshot), C.byref(item))
    finally:
        kernel.CloseHandle(W.HANDLE(snapshot))
    todo = [pid]
    seen = set()
    while todo:
        for subpid, name in child.get(todo.pop(), []):
            todo.append(subpid)
            if name not in ("python.exe", "pythonw.exe", "rscript.exe", "rterm.exe", "r.exe"):
                continue
            runtime = "python" if name.startswith("python") else "R"
            handle = kernel.OpenProcess(0x1000, 0, subpid)
            require(handle, "cannot query child process")
            try:
                buf, length = C.create_unicode_buffer(32768), W.DWORD(32768)
                require(kernel.QueryFullProcessImageNameW(W.HANDLE(handle), 0, buf, C.byref(length)),
                        "cannot query runtime path")
                require(Path(buf.value).resolve().is_relative_to(root / "runtime" / runtime),
                        "unexpected external " + runtime)
                seen.add(runtime)
            finally:
                kernel.CloseHandle(W.HANDLE(handle))
    require("python" in seen and (not need_r or "R" in seen), "missing bundled subprocess")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--rds", type=Path)
    ap.add_argument("--h5ad", type=Path)
    ap.add_argument("--genes", nargs="+", default=["Clu", "Tnnt2"])
    ap.add_argument("--timeout", type=int, default=180, help="Seconds per operation")
    args = ap.parse_args()
    root = args.root.resolve()
    env = os.environ.copy()
    win = Path(os.environ["SystemRoot"])
    env["PATH"] = str(win / "System32") + ";" + str(win)
    for key in ("R_HOME", "R_LIBS", "R_LIBS_USER", "R_LIBS_SITE", "UMAPSTUDIO_RSCRIPT",
                "UMAPSTUDIO_PYTHON", "PYTHONPATH", "PYTHONHOME", "TCL_LIBRARY", "TK_LIBRARY"):
        env[key] = str(root / "missing-test-environment" / key)
    p = subprocess.Popen([str(root / "UMAP Studio.exe"), "--no-browser"], cwd=root,
                         env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    ready = queue.Queue()

    def consume():
        for line in p.stdout:
            match = re.search(rb"(http://127\.0\.0\.1:\d+/)#([\w-]+)", line)
            if match:
                ready.put(tuple(v.decode("ascii") for v in match.groups()))
        ready.put(None)

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    token = None

    def post(route, **params):
        req = urllib.request.Request(base + route, json.dumps(params).encode("utf8"),
                                     {"X-Studio": token, "Content-Type": "application/json"})
        with opener.open(req, timeout=8 if route == "quit" else args.timeout) as resp:
            return resp.read() if route == "export" else json.load(resp)

    try:
        threading.Thread(target=consume, daemon=True).start()
        result = ready.get(timeout=args.timeout)
        require(result, "launcher exited before startup")
        base, token = result
        for page in ("", "style.css", "app.js", "icon.svg", "workspace.js", "viewport.js", "colors.js", "workspace.css","spatial.js"):
            with opener.open(base + page, timeout=10) as resp:
                require(resp.status == 200 and resp.read(), "static resource missing")
        print("PASS static assets", flush=True)
        for kind, path in (("DEMO", None), ("RDS", args.rds), ("H5AD", args.h5ad)):
            if kind != "DEMO" and not path:
                continue
            print("Checking " + kind, flush=True)
            info = post("info") if not path else post("open", path=str(path.resolve(strict=True)))
            require(info["kind"] == kind and info["n"] > 0, "invalid dataset")
            verify_runtimes(p.pid, root, kind == "RDS")
            uid, opts = info["uid"], info["defaults"]
            genes = args.genes if path else ["Clu", "Tnnt2"]
            if info.get("sections"):
                slides=info["sections"]
                first=slides[0]["name"]
                current=dict(opts,view="spatial",section=first,genes=genes,rotations={first:37},allSliceScale=True)
                one=post("plot",uid=uid,options=current)
                svg=b64decode(one["image"])
                require(one['n']==slides[0]['n'] and one['slices'][0]['angle']==37, "wrong slide or angle")
                require(b'<circle' in svg and (b'<image' in svg)==slides[0]['hasImage'], "incorrect tissue overlay")
                tab=post("export",uid=uid,format="csv",options=current)
                rows=list(csv.DictReader(StringIO(tab.decode("utf-8-sig"))))
                require(len(rows)==one["n"] and all(r['section']==first for r in rows),"wrong spot IDs")
                if 1<len(slides)<=24:
                    all_panels=post("plot",uid=uid,options=dict(current,section="",genes=[genes[0]]))
                    require(len(all_panels["slices"])==len(slides),"missing section")
                    require(all_panels["n"]==sum(s["n"] for s in slides),"wrong spot total")
                    require(all_panels["scales"][0]==one["scales"][0],"changed gene scale")
                for show in [True,False]:
                    stream=post("export",uid=uid,format="pdf",options=dict(current,showImage=show))
                    require(stream.startswith(b"%PDF") and (b"/Subtype /Image" in stream)==(show and slides[0]["hasImage"]),
                            "invalid slide PDF")
                print(f"PASS {kind} spatial {len(slides)} sections, tissue image, rotation, CSV and PDF",flush=True)
                if not opts["embedding"]:
                    continue
            require(opts["embedding"], "no UMAP")
            preview = post("plot", uid=uid, options=dict(opts, view="cluster"))
            svg=b64decode(preview["image"])
            require(preview["n"]>0 and b"<svg" in svg and b"<circle" in svg and b"<image" not in svg,
                    "invalid vector preview")
            pc=next((k for k,n in info["dimensions"].items() if "pca" in k.lower() and n>=5),None)
            if pc:
                pc_plot=post("plot",uid=uid,options=dict(opts,view="cluster",embedding=pc,xDim=5,yDim=3))
                svg=b64decode(pc_plot["image"])
                require(b"PC 5" in svg and b"PC 3" in svg, "invalid PC projection")
            pdf = post("export", uid=uid, format="pdf", options=dict(opts, view="feature", genes=genes,
                    scaleMode="manual", vmin=0, vmax=3, midpoint=.35, gamma=.7))
            require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF") and
                    not re.search(rb"/Subtype\s*/Image\b", pdf), "not a vector PDF")
            data = post("export", uid=uid, format="csv", options=dict(opts, view="composition"))
            rows = csv.DictReader(StringIO(data.decode("utf-8-sig")))
            require(sum(int(row["cells"]) for row in rows) == info["n"], "composition mismatch")
            print(f"PASS {kind} {info['n']} cells, runtime paths, preview, vector PDF, CSV", flush=True)
    finally:
        try:
            if token and p.poll() is None:
                post("quit")
            require(p.wait(timeout=15) == 0, "nonzero launcher exit")
        finally:
            if p.poll() is None:
                subprocess.run([str(win / "System32" / "taskkill.exe"), "/T", "/F", "/PID", str(p.pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                p.wait(timeout=5)
            p.stdout.close()
    print("PASS clean exit")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("FAIL", str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
        raise SystemExit(1)
