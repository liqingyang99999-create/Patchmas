"""Browser contract tests over a private loopback session."""
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from unittest import TestCase
from unittest.mock import patch

from patchmas.agent import Agent
from patchmas.server import main, server


class Loopback(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=TemporaryDirectory(dir=Path.cwd())
        cls.app=Agent(cls.temp.name)
        cls.http=server(cls.app)
        cls.url="http://127.0.0.1:"+str(cls.http.server_port)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join()
        cls.http.server_close()
        cls.temp.cleanup()

    def call(self,path,method="GET",body=None,headers=None):
        c=HTTPConnection("127.0.0.1",self.http.server_port,timeout=3)
        try:
            c.request(method,path,body=body,headers=headers or {})
            response=c.getresponse()
            return response.status,response.read(),response.headers
        finally:
            c.close()

    def post(self,payload,**overrides):
        headers={"Content-Type":"application/json","Origin":self.url,
                 "X-Patchmas":self.http.guard,**overrides}
        return self.call("/api/action","POST",json.dumps(payload),headers)

    def test_loopback_binding_and_default_headers(self):
        self.assertEqual(self.http.server_address[0],"127.0.0.1")
        status,body,headers=self.call("/")
        self.assertEqual(status,200)
        self.assertIn(b"Patchmas",body)
        self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
        self.assertEqual(headers["Referrer-Policy"],"no-referrer")
        self.assertEqual(headers["Cache-Control"],"no-store")

    def test_cross_origin_requests_denied(self):
        for header in ({"Host":"outside.invalid"}, {"Sec-Fetch-Site":"cross-site"}):
            self.assertEqual(self.call("/api/state",headers=header)[0],403)
        for header in ({"Origin":"https://outside.invalid"},{"X-Patchmas":""},
                       {"Content-Type":"text/plain"},{"Host":"localhost:0"}):
            self.assertEqual(self.post({"action":"review"},**header)[0],403)

    def test_files_not_in_public_manifest_denied(self):
        for path in ("/.patchmas/demo.sqlite3","/github.py","/data/excerpts.json","/api/settings"):
            self.assertEqual(self.call(path)[0],404)

    def test_reject_unsupported_or_large_requests(self):
        self.assertEqual(self.post({"action":"scan","data":"Z"*4100})[0],400)
        self.assertEqual(self.post([])[0],400)
        revision=self.app.read()["revision"]
        self.assertEqual(self.post({"action":"publish","revision":revision})[0],422)

    def test_stale_decision_conflict(self):
        doc=self.app.read()
        payload=dict(action="scan",revision=doc["revision"])
        status,body,_=self.post(payload)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["last"]["calls"],0)
        self.assertEqual(self.post(payload)[0],409)

    def test_exports_are_local_downloads_without_controls(self):
        for path in ("/api/brief","/api/receipt"):
            status,body,headers=self.call(path)
            self.assertEqual(status,200)
            self.assertIn("attachment",headers["Content-Disposition"])
            self.assertNotIn(self.http.guard.encode(),body)
            self.assertIn(b"HTTPX",body)


class CommandLine(TestCase):
    def test_live_modes_need_explicit_switch(self):
        for mode in ("public","sprite"):
            with redirect_stderr(StringIO()),self.assertRaises(SystemExit) as got:
                main(["--source",mode,"--once"])
            self.assertEqual(got.exception.code,2)

    def test_single_scan_does_not_launch_browser(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp, patch("patchmas.server.webbrowser.open") as launch:
            output=StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["--state-dir",temp,"--once"]),0)
            launch.assert_not_called()
            self.assertIn("Offline replay",output.getvalue())

    def test_live_failure_never_claims_connection(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp,patch.dict("os.environ",{"PATCHMAS_CONNECTOR_ID":""}):
            output=StringIO()
            err=StringIO()
            with redirect_stdout(output),redirect_stderr(err):
                code=main(["--source","sprite","--approved-public-read","--once","--state-dir",temp])
            self.assertEqual(code,2)
            self.assertEqual(output.getvalue(),"")
            self.assertIn("pin its ID",err.getvalue())
