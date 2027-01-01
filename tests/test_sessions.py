"""Multi-document API tests. No actual picker or desktop window is launched."""
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np

import app


class SessionTests(unittest.TestCase):
    def setUp(self):
        files = TemporaryDirectory()
        self.directory = Path(files.name)
        self.addCleanup(files.cleanup)
        self.studio = app.Studio()
        self.addCleanup(self.studio.close)
        self.first = self.studio.active

    def request(self, endpoint, **payload):
        return self.studio.action("/" + endpoint, payload)

    def test_files_survive_open_failure_and_release_independently(self):
        import anndata as ad
        source = self.directory / "心脏 数据 & A.H5AD"
        sample = ad.AnnData(np.eye(3, dtype=float))
        sample.var_names = ["Clu", "Nppa", "Myl2"]
        sample.obs["library"] = ["A", "A", "B"]
        sample.obsm["X_umap"] = np.array([[2, 3], [1, 2], [4, 5]])
        sample.write_h5ad(source)
        a = self.request("open", path=f'"{source}"')["uid"]
        b = self.request("open", path=str(source))["uid"]
        self.assertNotEqual(a, b)
        self.assertEqual(self.request("info")["uid"], b)
        self.assertEqual(self.request("info", uid=a)["n"], 3)
        self.assertEqual(self.request("activate", uid=a)["uid"], a)
        self.assertEqual(self.request("genes", uid=b, source="X"), sample.var_names.tolist())
        self.assertEqual(len(self.request("levels", uid=a, field="library")), 2)
        with self.assertRaises(ValueError):
            self.request("open", path=str(self.directory / "invalid.rds"))
        state = self.request("list")
        self.assertEqual(state["active"], a)
        self.assertEqual([d["uid"] for d in state["datasets"]], [self.first, a, b])
        doc = self.studio.documents[b]
        self.assertEqual(self.request("close", uid=b)["active"], a)
        self.assertTrue(doc.closed)
        self.assertIsNone(doc.ds.reader._file)
        with self.assertRaises(ValueError):
            self.request("genes", uid=b, source="X")
        self.assertEqual(self.request("close", uid=a)["active"], self.first)
        result = self.request("close", uid=self.first)
        self.assertEqual(len(result["datasets"]), 1)
        self.assertEqual(result["datasets"][0]["kind"], "DEMO")
        self.assertNotEqual(result["active"], self.first)

    def test_preview_and_hover_are_per_document(self):
        a, b = self.first, self.request("open", demo=True)["uid"]
        left = self.request("plot", uid=a, options={"view": "cluster"})
        right = self.request("plot", uid=b, options={"view": "cluster", "group": "sample"})
        self.assertNotEqual(left["id"], right["id"])
        self.assertNotEqual(left["legend"], right["legend"])
        for preview in [left,right]:
            self.assertEqual(preview["mime"], "image/svg+xml")
            svg = ET.fromstring(b64decode(preview["image"]))
            self.assertTrue(svg.tag.endswith("svg"))
            self.assertFalse(svg.findall(".//{*}image"))
        doc = self.studio.documents[a]
        pos, indices, _, _ = doc.plot.locations[0]
        query = dict(id=left["id"], x=pos[0][0], y=pos[0][1], radius=5)
        self.assertIsNone(self.request("hover", uid=b, **query))
        self.assertEqual(self.request("hover", uid=a, **query)["cell"],
                         str(doc.ds.meta.index[indices[0]]))
        data, mime = self.request("export", uid=a, format="csv", options={"view":"composition"})
        self.assertTrue(data and mime.startswith("text/csv"))
        self.assertIsNotNone(self.request("hover", uid=a, **query))
        self.request("close", uid=a)
        self.assertIsNone(self.request("hover", uid=a, **query))

    def test_simultaneous_rds_workers(self):
        from r_reader import find_rscript
        try:
            exe = find_rscript()
        except FileNotFoundError as exc:
            self.skipTest(str(exc))
        fixture = self.directory / "make.R"
        fixture.write_text(r"""
            if (!requireNamespace("SeuratObject", quietly = TRUE)) quit(status=77)
            suppressPackageStartupMessages(library(SeuratObject))
            for (i in 1:2) {
                ids <- paste0("sample",i,"_",1:6)
                x <- matrix(1:12 + i*100, nrow=2, dimnames=list(c("Clu","Tnnt2"), ids))
                obj <- CreateSeuratObject(counts=CreateAssayObject(counts=x))
                xy <- matrix(1:12, ncol=2, dimnames=list(ids,c("UMAP_1","UMAP_2")))
                obj@reductions[["umap"]] <- CreateDimReducObject(embeddings=xy, key="UMAP_", assay="RNA")
                saveRDS(obj, paste0("样本 ",i,".rds"))
            }
        """, encoding="utf-8")
        env = os.environ.copy()
        if os.name == "nt":
            for key in ("LANG", "LC_ALL", "LC_CTYPE"):
                env.pop(key, None)
        proc = subprocess.run([exe, "--vanilla", fixture.name], cwd=self.directory,
                              env=env, timeout=120)
        if proc.returncode == 77:
            self.skipTest("SeuratObject not installed")
        proc.check_returncode()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.request, "open", path=str(self.directory/f"样本 {i}.rds"))
                    for i in [1, 2]]
            ids = [job.result(timeout=60)["uid"] for job in jobs]
        left, right = [self.studio.documents[uid] for uid in ids]
        procs = [doc.ds.reader._proc for doc in [left, right]]
        self.assertNotEqual(procs[0].pid, procs[1].pid)
        for i, uid in enumerate(ids, start=1):
            opts = dict(view="feature", genes=["Clu"], source="RNA / counts")
            preview = self.request("plot", uid=uid, options=opts)
            pos = self.studio.documents[uid].plot.locations[0][0][0]
            hit = self.request("hover", uid=uid, id=preview["id"], x=pos[0], y=pos[1], radius=1)
            self.assertTrue(hit["cell"].startswith(f"sample{i}_"))
            self.assertEqual(int(hit["value"]), 100*i+1)
        self.request("close", uid=ids[0])
        self.assertIsNotNone(procs[0].poll())
        self.assertIsNone(procs[1].poll())
        self.assertEqual(self.request("genes", uid=ids[1], source="RNA / counts"),["Clu","Tnnt2"])
        self.studio.close()
        self.assertIsNotNone(procs[1].poll())

    def test_picker_can_return_multiple_or_no_files(self):
        paths = ["D:/A B/C.h5ad", "D:/分析/结果.rds"]
        with patch("app.subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps(paths, ensure_ascii=False).encode("utf-8")
            self.assertEqual(self.request("choose"), {"paths":paths,"path":paths[0]})
            run.return_value.stdout = b"[]\r\n"
            self.assertEqual(self.request("choose"), {"paths":[],"path":""})
            run.return_value.returncode = 1
            with self.assertRaises(RuntimeError):
                self.request("choose")

    def test_new_window_uses_own_launcher_and_only_a_data_argument(self):
        root = self.directory / "app"
        root.mkdir()
        launcher = self.directory / "UMAP Studio.exe"
        launcher.touch()
        source = self.directory / "中文 & 我的文件.rds"
        source.touch()
        with patch.object(app, "ROOT", root), patch("app.subprocess.Popen") as launch:
            self.request("new-window", uid=self.first)
            self.assertEqual(launch.call_args.args[0], [sys.executable, "-B", "-X", "utf8",
                                                       str(root / "app.py")])
            (root / "bootstrap.py").touch()
            with patch("app.open_data", return_value=app.open_data()):
                uid = self.request("open", path=str(source))["uid"]
            for kwargs in ({"uid":uid}, {"uid": self.first, "path":str(source), "exe":"unused"}):
                self.assertTrue(self.request("new-window", **kwargs)["opened"])
                self.assertEqual(launch.call_args.args[0], [str(launcher), str(source)])
                self.assertEqual(launch.call_args.kwargs["stdout"], subprocess.DEVNULL)
                self.assertFalse(launch.call_args.kwargs.get("shell"))
            self.request("new-window", demo=True, uid=uid)
            self.assertEqual(launch.call_args.args[0], [str(launcher)])
            launch.reset_mock()
            for bad in ("", str(launcher), str(self.directory/"gone.h5ad")):
                with self.assertRaises(ValueError):
                    self.request("new-window", path=bad)
            launch.assert_not_called()
            launch.side_effect = OSError()
            with self.assertRaises(RuntimeError):
                self.request("new-window", uid=uid)
            self.assertEqual(self.request("list")["active"], uid)

    def test_open_does_not_hold_the_workspace_lock_or_survive_shutdown(self):
        begin, release = threading.Event(), threading.Event()
        pending = app.open_data()

        def delayed(*args):
            begin.set()
            if not release.wait(10):
                raise TimeoutError("test loader remained blocked")
            return pending

        first = self.studio.documents[self.first]
        with patch("app.open_data", side_effect=delayed), \
                patch.object(pending, "close", wraps=pending.close) as close, \
                ThreadPoolExecutor(max_workers=2) as pool:
            result = pool.submit(self.request, "open", demo=True)
            try:
                self.assertTrue(begin.wait(3))
                info = pool.submit(self.request,"list").result(timeout=3)
                self.assertEqual(info["active"], self.first)
                self.studio.close()
                self.assertTrue(first.closed)
            finally:
                release.set()
            with self.assertRaises(ValueError):
                result.result(timeout=3)
            close.assert_called_once_with()
        self.assertEqual(self.studio.loading, 0)
        self.assertFalse(self.studio.documents)


if __name__ == "__main__":
    unittest.main()
