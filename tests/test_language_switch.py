"""The locale switch must not replace user data or close open documents."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import patch

from app import LocalServer
from languages import asset, default_language, save_language
from messages import set_language


class Languages(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        env=patch.dict(os.environ,{"LOCALAPPDATA":work.name})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(set_language,"zh")

    def test_english_templates_preserve_ids(self):
        for name in ("index.html","tour.js","workspace.js","colors.js","spatial.js","viewport.js","app.js"):
            zh=asset(name,"zh").decode()
            en=asset(name,"en").decode()
            self.assertNotEqual(zh,en)
            if name=="index.html":
                self.assertIn('<html lang="en">',en)
                self.assertIn('lang="zh-CN">中文',en)
                self.assertIn('id="language" lang="en">English',zh)
                self.assertEqual(re.findall(r'\bid="([^"]+)"',zh),re.findall(r'\bid="([^"]+)"',en))
                en=en.replace('>中文<','><')
            if name=="app.js":
                # Accept both Chinese and ASCII list delimiters and sample names.
                en='\n'.join(t for t in en.splitlines()
                    if not any(s in t for s in ('clean.split(', 'onpaste=', '样本|分组')))
            self.assertNotRegex(en,r"[\u4e00-\u9fff]")

    def test_choice_and_open_documents(self):
        save_language("zh")
        self.assertEqual(default_language(),"zh")
        with self.assertRaises(ValueError):
            save_language("unrecognized")
        with LocalServer() as service:
            t=threading.Thread(target=service.serve_forever,daemon=True)
            t.start()
            try:
                def request(path, **params):
                    conn=HTTPConnection("127.0.0.1",service.server_port,timeout=15)
                    try:
                        conn.request("POST",path,json.dumps(params),{"X-Studio":service.token})
                        response=conn.getresponse()
                        return response.status,json.load(response)
                    finally:
                        conn.close()
                _, state=request("/list")
                doc=state["active"]
                _,second=request("/open",demo=True)
                snapshot={"uid":doc,"records":{doc:{"options":{"title":"心肌", "genes":["Clu"]}}}}
                self.assertEqual(request("/language",language="en",workspace=snapshot)[0],200)
                self.assertEqual(default_language(),"en")
                status, state=request("/list")
                self.assertEqual(status,200)
                self.assertEqual(state["resume"],snapshot)
                self.assertEqual([d["uid"] for d in state["datasets"]],[doc,second["uid"]])
                self.assertEqual(state["datasets"][0]["name"],"Heart cell atlas")
                status,bad=request("/open",path="not-an-object.txt")
                self.assertEqual(status,400)
                self.assertIn("H5AD",bad["error"].upper())
                self.assertIsNone(request("/list")[1]["resume"])
            finally:
                service.shutdown()
                t.join(4)


if __name__=="__main__":
    unittest.main()
