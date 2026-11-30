import base64
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

STORE = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(STORE.name) / "tests.db")

from fastapi.testclient import TestClient

from app.main import app
from app.scanner import MODEL, compare
from ml.train import predict


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


class Workbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager = TestClient(app)
        cls.manager.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.manager.__exit__(None, None, None)

    def setUp(self):
        self.client = TestClient(app)
        creds = {
            "name": "Reviewer",
            "email": self._testMethodName + "@example.test",
            "password": "review-samples-123",
        }
        self.creds = creds
        self.assertEqual(self.client.post("/api/register", json=creds).status_code, 201)
        self.pid = self.client.post(
            "/api/projects", json={"name": "Test project"}
        ).json()["id"]
        self.base = f"/api/projects/{self.pid}/scans"

    def submit(self, body):
        response = self.client.post(self.base, json=body)
        self.assertEqual(response.status_code, 201, response.text)
        sid = response.json()["id"]
        return self.client.get(f"{self.base}/{sid}").json()

    def test_review_cycle(self):
        source = "import requests\nrequests.get('https://example.test', verify=False)\n"
        first = self.submit({"files": {"client.py": source}})
        finding = next(f for f in first["findings"] if f["rule"] == "NF101")
        self.assertEqual(finding["line"], 2)
        self.assertIn("Bandit", finding["engines"])
        detail = f"{self.base}/{first['id']}"
        target = f"{detail}/findings/{finding['id']}"
        self.client.post(target, json={"action": "dismiss"}).raise_for_status()
        self.assertEqual(
            self.client.get(detail).json()["decisions"][str(finding["id"])], "dismissed"
        )
        fixed = self.client.post(target, json={"action": "apply"})
        fixed.raise_for_status()
        self.assertEqual(
            self.client.post(target, json={"action": "apply"}).json(), fixed.json()
        )
        after = self.client.get(f"{self.base}/{fixed.json()['id']}").json()
        self.assertIn("verify=True", after["files"]["client.py"])
        self.assertEqual(after["delta"]["cleared"], 1)
        diff = self.client.get(f"{self.base}/{after['id']}/changes").json()
        self.assertEqual(diff["cleared"][0]["rule"], "NF101")
        zipped = self.client.get(f"{self.base}/{after['id']}/source.zip").content
        with zipfile.ZipFile(io.BytesIO(zipped)) as z:
            self.assertIn(b"verify=True", z.read("client.py"))
        self.assertEqual(self.client.get(detail).json()["files"]["client.py"], source)
        response = self.client.get(f"{detail}/report.pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertEqual(len(self.client.get(self.base).json()), 2)
        other = TestClient(app)
        other.post(
            "/api/register", json={**self.creds, "email": "different@example.test"}
        ).raise_for_status()
        for suffix in ("", f"/{first['id']}", f"/{first['id']}/report.pdf"):
            self.assertEqual(other.get(self.base + suffix).status_code, 404)
        self.assertEqual(other.post(target, json={"action": "apply"}).status_code, 404)
        self.client.post("/api/logout").raise_for_status()
        self.assertEqual(self.client.get(detail).status_code, 401)
        self.client.post("/api/login", json=self.creds).raise_for_status()
        self.assertEqual(self.client.get(detail).status_code, 200)

    def test_zip_ast_and_input_bounds(self):
        src = "const marker = '😀'; node.innerHTML = description;\n"
        blob = archive({"src/view.js": src, "notes.txt": "ignored"})
        s = self.submit({"archive": base64.b64encode(blob).decode()})
        self.assertIn("1 unsupported", s["warnings"][0])
        f = next(f for f in s["findings"] if f["rule"] == "NF201")
        changed = self.client.post(
            f"{self.base}/{s['id']}/findings/{f['id']}", json={"action": "apply"}
        ).json()
        updated = self.client.get(f"{self.base}/{changed['id']}").json()
        self.assertIn("node.textContent", updated["files"]["src/view.js"])
        for body in (
            {"files": {"../bad.py": ""}},
            {"files": {"big.js": "a" * 128001}},
            {"files": {}},
            {"archive": "not base64"},
        ):
            self.assertEqual(self.client.post(self.base, json=body).status_code, 422)
        self.assertEqual(
            self.client.post(
                self.base,
                json={"files": {"ok.py": "pass"}},
                headers={"Origin": "https://outside.test"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(self.base, content=b" " * 3000001).status_code, 413
        )

    def test_manual_rescan_and_parse_diagnostics(self):
        initial = self.submit(
            {"files": {"a.py": "def broken(\n", "b.js": "export function {\n"}}
        )
        self.assertTrue(any("Python parsing" in w for w in initial["warnings"]))
        self.assertTrue(any("JavaScript parsing" in w for w in initial["warnings"]))
        second = self.submit(
            {
                "files": {"a.py": "x = 1\n", "b.js": "export const value = 1;\n"},
                "parent": initial["id"],
            }
        )
        self.assertEqual(second["parent"], initial["id"])
        self.assertFalse(second["warnings"])
        self.assertEqual(second["findings"], [])

    def test_archive_import(self):
        from contextlib import contextmanager

        import httpx

        payload = archive({"repo-main/src/util.js": "export const ok = true;"})

        @contextmanager
        def mock_stream(method, url, **kwargs):
            self.assertEqual(
                url, "https://codeload.github.com/example/repo/zip/refs/heads/main"
            )
            yield httpx.Response(
                200, content=payload, request=httpx.Request(method, url)
            )

        with patch("app.sources.httpx.stream", mock_stream):
            s = self.submit({"repository": "example/repo", "branch": "main"})
            self.assertEqual(list(s["files"]), ["src/util.js"])
        self.assertEqual(
            self.client.post(
                self.base, json={"repository": "https://example.test/anything"}
            ).status_code,
            422,
        )

    def test_fingerprints_and_model(self):
        a = {"fingerprint": "a"}
        b = {"fingerprint": "b"}
        self.assertEqual(
            compare([a, a, b], [b, a]), {"added": 0, "cleared": 1, "persistent": 2}
        )
        self.assertGreater(
            predict(MODEL, "node.innerHTML = html"),
            predict(MODEL, "node.textContent = label"),
        )
        self.assertEqual(
            sum(MODEL["evaluation"]["confusion"].values()),
            MODEL["evaluation"]["holdout"],
        )


if __name__ == "__main__":
    unittest.main()
