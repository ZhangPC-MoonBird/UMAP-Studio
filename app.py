"""Local browser shell for UMAP Studio. No uploads and no external resources."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if os.name == "nt":
    # Conda's native libraries need to precede those in the system PATH.
    prefix = Path(sys.prefix)
    if (prefix / "Library/bin").exists():
        os.environ["PATH"] = os.pathsep.join(map(str, (prefix / "Library/bin", prefix, prefix / "Scripts", os.environ["PATH"])))
        _dll = os.add_dll_directory(str(prefix / "Library/bin"))

import argparse
from base64 import b64encode
import gzip
import json
import secrets
import subprocess
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dataset import open_data
from plots import Plot
from languages import asset, default_language, save_language
from messages import set_language, tr

STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/tour.js": ("tour.js", "text/javascript; charset=utf-8"),
          "/tour.css": ("tour.css", "text/css; charset=utf-8"),
          "/workspace.js": ("workspace.js", "text/javascript; charset=utf-8"),
          "/workspace.css": ("workspace.css", "text/css; charset=utf-8"),
          "/viewport.js": ("viewport.js", "text/javascript; charset=utf-8"),
          "/colors.js": ("colors.js", "text/javascript; charset=utf-8"),
          "/spatial.js": ("spatial.js", "text/javascript; charset=utf-8"),
          "/icon.svg": ("icon.svg", "image/svg+xml")}
FORMATS = {"pdf":"application/pdf", "svg":"image/svg+xml", "png":"image/png",
           "tiff":"image/tiff", "csv":"text/csv; charset=utf-8"}


def choose_file(language="zh"):
    # Tk must run on the main thread on some platforms.
    result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "choose_file.py"), language],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError("系统文件选择器无法打开，可以在输入框粘贴完整路径。")
    paths = json.loads(result.stdout.decode("utf-8"))
    return dict(paths=paths, path=paths[0] if paths else "")


def data_path(value):
    """Resolve against the current directory before passing to a launcher with another cwd."""
    if not isinstance(value, (str, os.PathLike)):
        raise ValueError("请选择文件或粘贴路径。")
    raw = str(value).strip()
    if len(raw) > 1 and raw[0] in ("'", '"') and raw[0] == raw[-1]:
        raw = raw[1:-1]
    if not raw:
        raise ValueError("请选择文件或粘贴路径。")
    path = Path(raw).expanduser().absolute()
    if path.suffix.lower() not in (".rds", ".h5ad"):
        raise ValueError("请选择处理好的 .rds 或 .h5ad 文件。")
    if not path.is_file():
        raise ValueError("没有找到该文件，请检查路径和访问权限。")
    return path


def new_window(source):
    """Start a separate app process. Only a data file may cross the API boundary."""
    if (ROOT / "bootstrap.py").is_file():
        launcher = ROOT.parent / "UMAP Studio.exe"
        if not launcher.is_file():
            raise FileNotFoundError("未找到桌面启动器，请确认便携包完整。")
        command = [str(launcher)]
    else:
        command = [sys.executable, "-B", "-X", "utf8", str(ROOT / "app.py")]
    if source is not None:
        command.append(str(data_path(source)))
    try:
        subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        raise RuntimeError("新窗口启动失败，请检查软件目录和运行权限。") from exc
    return {"opened": True}


# Matplotlib's figure registry is shared. Reading another file does not need this lock.
_render_lock = threading.Lock()


class Document:
    def __init__(self, source):
        self.source = source
        self.ds = open_data(source)
        self.lock = threading.RLock()
        self.closed = False
        self.plot = self.id = None

    def close(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.plot = self.id = None
                self.ds.close()

    def action(self, path, payload):
        with self.lock:
            if path == "/hover":
                if not self.plot or payload.get("id") != self.id:
                    return None
                return self.plot.hover(payload["x"], payload["y"], min(80,payload["radius"]))
            if self.closed:
                raise ValueError("此数据已关闭，请重新打开。")
            if path == "/genes":
                return self.ds.genes(payload["source"])
            if path == "/levels":
                return self.ds.levels(payload["field"])
            if path not in ("/plot", "/export"):
                raise ValueError("无效操作。")
            preview = path == "/plot"
            fmt = "svg" if preview else payload["format"]
            if fmt not in FORMATS:
                raise ValueError("不支持此格式。")
            plot = Plot(self.ds, payload["options"], preview)
            with _render_lock:
                try:
                    plot.draw()
                    data = plot.encode(fmt)
                finally:
                    plot.close()
            if not preview:
                return data, FORMATS[fmt]
            self.plot = plot
            self.id = secrets.token_hex(8)
            return dict(id=self.id, image=b64encode(data).decode("ascii"),
                        mime=FORMATS[fmt], **plot.info)


class Studio:
    def __init__(self, path=None):
        initial = Document(data_path(path) if path else None)
        self.lock = threading.RLock()
        self.documents = {initial.ds.uid: initial}
        self.active = initial.ds.uid
        self.closed = False
        self.loading = 0

    def close(self):
        with self.lock:
            self.closed = True
            documents = list(self.documents.values())
            self.documents.clear()
            self.active = None
        for doc in documents:
            try:
                doc.close()
            except Exception:
                traceback.print_exc()

    def _list(self):
        return dict(datasets=[doc.ds.info() for doc in self.documents.values()], active=self.active)

    def _open(self, payload):
        with self.lock:
            if self.closed:
                raise ValueError("当前工作区已关闭。")
            self.loading += 1
        try:
            # Construct outside the workspace lock. A failed read leaves all open files intact.
            source = None if payload.get("demo") else data_path(payload.get("path"))
            new = Document(source)
            with self.lock:
                if not self.closed:
                    self.documents[new.ds.uid] = new
                    self.active = new.ds.uid
                    return new.ds.info()
            new.close()
            raise ValueError("当前工作区已关闭。")
        finally:
            with self.lock:
                self.loading -= 1

    def action(self, path, payload):
        if path == "/tour":
            state = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "UMAP Studio" / "tour-v1.seen"
            if payload.get("seen") is True:
                state.parent.mkdir(parents=True,exist_ok=True)
                state.touch()
            return {"seen": state.is_file()}
        if path == "/choose":
            return choose_file()
        if path == "/open":
            return self._open(payload)
        if path == "/new-window":
            if payload.get("demo"):
                return new_window(None)
            if "path" in payload:
                return new_window(data_path(payload["path"]))
        with self.lock:
            if self.closed:
                raise ValueError("当前工作区已关闭。")
            if path == "/list":
                return self._list()
            uid = payload.get("uid")
            if path == "/info" and uid is None:
                uid = self.active
            doc = self.documents.get(uid)
            if doc is None:
                if path == "/hover":
                    return None
                raise ValueError("此数据已关闭，请重新打开。")
            if path == "/activate":
                self.active = uid
                return doc.ds.info()
            if path == "/info":
                return doc.ds.info()
            if path == "/close":
                if len(self.documents) == 1:
                    demo = Document(None)
                    self.documents[demo.ds.uid] = demo
                del self.documents[uid]
                if self.active == uid:
                    self.active = next(reversed(self.documents))
        if path == "/close":
            doc.close()
            with self.lock:
                return self._list()
        if path == "/new-window":
            return new_window(doc.source)
        return doc.action(path, payload)


class LocalRequest(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send_data(self, status, data, mime):
        compress = (mime.startswith("application/json") and len(data) >= 64 * 1024 and
                    any(part.strip().lower() == "gzip"
                        for part in self.headers.get("Accept-Encoding","").split(",")))
        if compress:
            data = gzip.compress(data, compresslevel=1)
        self.send_response(status)
        if compress:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
            pass

    def reply(self, obj, status=200):
        self.send_data(status, json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf-8"),
                       "application/json; charset=utf-8")

    def do_GET(self):
        if (self.headers.get("Host") != self.server.host or self.path not in STATIC or
                not (ROOT / "ui" / STATIC[self.path][0]).is_file()):
            return self.send_error(404)
        file, mime = STATIC[self.path]
        self.send_data(200,asset(file,self.server.language),mime)

    def do_POST(self):
        set_language(self.server.language)
        if (self.headers.get("Host") != self.server.host or
            self.headers.get("Origin") not in (None, "http://"+self.server.host) or
            not secrets.compare_digest(self.headers.get("X-Studio",""), self.server.token)):
            return self.reply({"error":tr("窗口授权已过期，请使用启动器重新打开。")},403)
        try:
            n = int(self.headers.get("Content-Length","0"))
            if not 0 < n <= 2_000_000:
                raise ValueError("请求数据大小无效。")
            payload = json.loads(self.rfile.read(n))
            if self.path == "/language":
                lang = payload.get("language")
                save_language(lang)
                with self.server.studio.lock:
                    self.server.language = lang
                    self.server.resume = payload.get("workspace")
                return self.reply({"language":lang})
            if self.path == "/choose":
                return self.reply(choose_file(self.server.language))
            if self.path == "/quit":
                self.reply({})
                return self.server.shutdown()
            if self.path == "/alive":
                self.server.last_seen = time.monotonic()
                return self.reply({})
            self.server.last_seen = time.monotonic()
            try:
                value = self.server.studio.action(self.path, payload)
            finally:
                self.server.last_seen = time.monotonic()
            if self.path == "/list":
                with self.server.studio.lock:
                    value["resume"],self.server.resume=self.server.resume,None
            if isinstance(value,tuple):
                self.send_data(200,*value)
            else:
                self.reply(value)
        except Exception as e:
            if not isinstance(e,(ValueError,FileNotFoundError)):
                traceback.print_exc()
            self.reply({"error":tr(str(e) or "操作失败，请检查文件和所选字段。")},400)


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0, path=None):
        super().__init__(("127.0.0.1",port),LocalRequest)
        self.host = "127.0.0.1:"+str(self.server_port)
        self.token = secrets.token_urlsafe(28)
        self.language = default_language()
        self.resume = None
        set_language(self.language)
        self.url = "http://"+self.host+"/#"+self.token
        try:
            self.studio = Studio(path)
        except Exception:
            super().server_close()
            raise
        self.last_seen = time.monotonic()

    def server_close(self):
        super().server_close()
        if hasattr(self, "studio"):
            self.studio.close()


def monitor(server):
    while True:
        time.sleep(20)
        if time.monotonic() - server.last_seen > 240:
            with server.studio.lock:
                if server.studio.loading or time.monotonic() - server.last_seen <= 240:
                    continue
            server.shutdown()
            return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="*")
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--port",type=int,default=0)
    args = parser.parse_args()
    with LocalServer(args.port,args.files[0] if args.files else None) as server:
        if len(args.files)>1:
            primary = server.studio.active
            for path in args.files[1:]:
                server.studio.action("/open", {"path":path})
            server.studio.active = primary
        if server.language == "en":
            print("\nUMAP Studio · Local session\nKeep this window open. If needed, open the address below.\n"+
                  server.url+"\n\nTo quit, press Ctrl+C or choose Quit in Help.",flush=True)
        else:
            print("\nUMAP Studio · 仅在当前电脑运行\n请保持此窗口开启。若浏览器未打开，请复制以下地址。\n"+
                  server.url+"\n\n退出请按 Ctrl+C，或在软件帮助中点击“退出程序”。",flush=True)
        if not args.no_browser:
            threading.Thread(target=monitor,args=(server,), daemon=True).start()
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
