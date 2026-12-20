#!/usr/bin/env python3
"""Tests for the Mogsafe upload skill's script, against a fake Mogsafe.

Runs under pytest or standalone: `python skills/mogsafe-upload/test_mogsafe_upload.py`.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, Iterator, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mogsafe_upload  # noqa: E402

# One upload the fake keeps: its metadata and the bytes received so far.
UPLOADS: Dict[str, Dict[str, Any]] = {}
# Log keys (crc32:size) the fake already holds, each naming its capture.
IMPORTED: Dict[str, str] = {}
# xicap bodies that start with this are "already in the archive" as this capture.
DUPE = b"DUPE"
# PATCHes to refuse with a wrong-offset 409 before accepting, to test the retry.
STUMBLES = 0


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a: Any) -> None:
        pass

    def reply(self, code: int, body: bytes = b"", headers: Dict[str, str] | None = None) -> None:
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authed(self) -> bool:
        if self.headers.get("Authorization") == "Bearer test-token" and self.headers.get("Tus-Resumable") == "1.0.0":
            return True
        self.reply(401, b"unknown uploader")
        return False

    def do_POST(self) -> None:
        if self.path == "/v1/link/start":
            self.reply(201, json.dumps({"code": "ABCD", "poll": "p0ll", "url": "http://x/link?code=ABCD", "interval": 0, "expires": 1}).encode())
            return
        if self.path == "/v1/link/poll":
            self.reply(200, json.dumps({"token": "fresh-token", "account": "clerk:u1"}).encode())
            return
        if not self.authed():
            return
        if self.path == "/v1/uploads/":
            meta = {}
            for pair in filter(None, self.headers.get("Upload-Metadata", "").split(",")):
                k, _, v = pair.strip().partition(" ")
                meta[k] = base64.b64decode(v).decode() if v else ""
            if self.headers.get("Upload-Defer-Length") != "1":
                self.reply(400, b"ERR_LENGTH_NOT_DEFERRED: create uploads with Upload-Defer-Length: 1")
                return
            if meta.get("format") == "packetviewer" and meta.get("retail") not in ("true", "false"):
                self.reply(400, b"ERR_BAD_IMPORT: a PacketViewer import needs retail set to true or false")
                return
            key = meta.get("crc32", "") + ":" + meta.get("size", "")
            if meta.get("crc32") and key in IMPORTED:
                self.reply(409, b"this log is already in Mogsafe as " + IMPORTED[key].encode(), {"Mogsafe-Capture": IMPORTED[key]})
                return
            uid = f"up{len(UPLOADS)}"
            UPLOADS[uid] = {"meta": meta, "bytes": bytearray(), "closed": False}
            self.reply(201, headers={"Location": f"/v1/uploads/{uid}"})  # relative, as a reverse proxy may answer
            return
        uid, _, action = self.path.removeprefix("/v1/uploads/").partition("/")
        if action == "close" and uid in UPLOADS:
            up = UPLOADS[uid]
            want = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}").get("sha256", "")
            got = hashlib.sha256(bytes(up["bytes"])).hexdigest()
            if want and want != got:
                self.reply(409, b"the stored bytes do not match the hash")
                return
            up["closed"] = True
            self.reply(200, json.dumps({"id": uid, "bytes": len(up["bytes"]), "sha256": got}).encode())
            return
        self.reply(404)

    def do_PATCH(self) -> None:
        global STUMBLES
        if not self.authed():
            return
        uid = self.path.removeprefix("/v1/uploads/")
        if uid not in UPLOADS:
            self.reply(404)
            return
        up = UPLOADS[uid]
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if STUMBLES > 0:
            STUMBLES -= 1
            self.reply(409, b"wrong offset")
            return
        if int(self.headers.get("Upload-Offset", "-1")) != len(up["bytes"]):
            self.reply(409, b"wrong offset")
            return
        if len(up["bytes"]) == 0 and up["meta"].get("format") is None and body.startswith(DUPE):
            self.reply(409, b"this recording is already in Mogsafe as cap_old; never send it again", {"Mogsafe-Capture": "cap_old"})
            return
        up["bytes"].extend(body)
        self.reply(204, headers={"Upload-Offset": str(len(up["bytes"]))})

    def do_HEAD(self) -> None:
        if not self.authed():
            return
        uid = self.path.removeprefix("/v1/uploads/")
        if uid not in UPLOADS:
            self.reply(404)
            return
        self.reply(200, headers={"Upload-Offset": str(len(UPLOADS[uid]["bytes"]))})


@contextlib.contextmanager
def served() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), Fake)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()


@contextlib.contextmanager
def env(tmp: str, url: str) -> Iterator[None]:
    old = dict(os.environ)
    os.environ.update(
        {"MOGSAFE_URL": url, "MOGSAFE_TOKEN": "test-token", "MOGSAFE_CHUNK": "10", "MOGSAFE_STATE": os.path.join(tmp, "state.json")}
    )
    before = (mogsafe_upload.MOGSAFE, mogsafe_upload.CHUNK, mogsafe_upload.STATE, mogsafe_upload.sleep)
    mogsafe_upload.MOGSAFE, mogsafe_upload.CHUNK, mogsafe_upload.STATE = url, 10, os.environ["MOGSAFE_STATE"]
    mogsafe_upload.sleep = lambda s: None
    UPLOADS.clear()
    IMPORTED.clear()
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(old)
        mogsafe_upload.MOGSAFE, mogsafe_upload.CHUNK, mogsafe_upload.STATE, mogsafe_upload.sleep = before


def run(argv: List[str]) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        mogsafe_upload.main(argv)
    return out.getvalue()


def fails(argv: List[str]) -> str:
    try:
        run(argv)
    except SystemExit as e:
        return str(e)
    raise AssertionError("expected SystemExit")


def captain_folder(tmp: str, name: str = "Pleco") -> str:
    folder = os.path.join(tmp, name)
    os.makedirs(os.path.join(folder, "PacketLogger"))
    os.makedirs(os.path.join(folder, "SearchLog"))
    with open(os.path.join(folder, "manifest.txt"), "w") as f:
        f.write("StartTime = 1700000000\nIsRetail = true\n")
    with open(os.path.join(folder, "PacketLogger", "full.log"), "wb") as f:
        f.write(b"[2023-11-14] full log bytes, enough to take several 10-byte appends")
    with open(os.path.join(folder, "SearchLog", "search.log"), "wb") as f:
        f.write(b"[2023-11-14] search")
    return folder


def test_xicap_upload() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        path = os.path.join(tmp, "cap.xicap")
        body = b"XICP" + bytes(range(256))
        with open(path, "wb") as f:
            f.write(body)
        got = json.loads(run(["upload", path]))
        up = UPLOADS[got["id"]]
        assert bytes(up["bytes"]) == body and up["closed"] and up["meta"] == {}
        assert got["bytes"] == len(body) and got["state"] == "archiving"
        assert got["url"].endswith("/captures/" + got["id"])
        assert not json.load(open(os.environ["MOGSAFE_STATE"]))  # forgotten once it is in


def test_captain_folder_with_search_log() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        folder = captain_folder(tmp)
        got = json.loads(run(["upload", folder]))
        up = UPLOADS[got["id"]]
        meta, search, full = up["meta"], b"[2023-11-14] search", b"[2023-11-14] full log bytes, enough to take several 10-byte appends"
        assert bytes(up["bytes"]) == search + full and up["closed"]
        assert meta["format"] == "captain" and meta["character"] == "Pleco" and "StartTime" in meta["manifest"]
        assert meta["size"] == str(len(full)) and len(meta["crc32"]) == 8
        assert meta["search_bytes"] == meta["search_size"] == str(len(search)) and len(meta["search_crc32"]) == 8
        assert got["state"] == "converting"


def test_packetviewer_needs_retail_and_timezone() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        folder = os.path.join(tmp, "Siknawz")
        os.makedirs(folder)
        with open(os.path.join(folder, "full.log"), "wb") as f:
            f.write(b"[2023-11-14] pv log")
        assert "--retail" in fails(["upload", folder])
        assert "--timezone" in fails(["upload", folder, "--retail", "true"])
        got = json.loads(run(["upload", folder, "--retail", "true", "--timezone", "America/Los_Angeles"]))
        meta = UPLOADS[got["id"]]["meta"]
        assert meta["format"] == "packetviewer" and meta["character"] == "Siknawz"
        assert meta["retail"] == "true" and meta["timezone"] == "America/Los_Angeles"


def test_duplicate_xicap_names_the_capture_it_holds() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        path = os.path.join(tmp, "again.xicap")
        with open(path, "wb") as f:
            f.write(DUPE + b" rest of a capture Mogsafe already keeps")
        got = json.loads(run(["upload", path]))
        assert got == {"id": "cap_old", "url": url + "/captures/cap_old", "already": True}


def test_duplicate_import_refused_at_create() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        folder = captain_folder(tmp)
        first = json.loads(run(["upload", folder]))
        meta = UPLOADS[first["id"]]["meta"]
        IMPORTED[meta["crc32"] + ":" + meta["size"]] = first["id"]
        again = json.loads(run(["upload", folder]))
        assert again == {"id": first["id"], "url": url + "/captures/" + first["id"], "already": True}


def test_resume_sends_only_what_is_missing() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        path = os.path.join(tmp, "half.xicap")
        body = b"XICP" + bytes(range(200))
        with open(path, "wb") as f:
            f.write(body)
        UPLOADS["up9"] = {"meta": {}, "bytes": bytearray(body[:37]), "closed": False}  # a try that died mid-send
        cap = mogsafe_upload.find(path, "", "", "")
        mogsafe_upload.remember(cap.key, url + "/v1/uploads/up9")
        got = json.loads(run(["upload", path]))
        assert got["id"] == "up9" and bytes(UPLOADS["up9"]["bytes"]) == body and UPLOADS["up9"]["closed"]


def test_wrong_offset_passes_after_a_new_head() -> None:
    global STUMBLES
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        path = os.path.join(tmp, "bump.xicap")
        body = b"XICP" + bytes(range(64))
        with open(path, "wb") as f:
            f.write(body)
        STUMBLES = 2
        got = json.loads(run(["upload", path]))
        assert bytes(UPLOADS[got["id"]]["bytes"]) == body and UPLOADS[got["id"]]["closed"]


def test_swept_upload_starts_over() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        path = os.path.join(tmp, "swept.xicap")
        body = b"XICP" + bytes(range(50))
        with open(path, "wb") as f:
            f.write(body)
        cap = mogsafe_upload.find(path, "", "", "")
        mogsafe_upload.remember(cap.key, url + "/v1/uploads/gone")  # Mogsafe swept it: HEAD answers 404
        got = json.loads(run(["upload", path]))
        assert got["id"] in UPLOADS and bytes(UPLOADS[got["id"]]["bytes"]) == body


def test_bad_token_says_how_to_get_one() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        os.environ["MOGSAFE_TOKEN"] = "revoked-secret-value"
        path = os.path.join(tmp, "x.xicap")
        with open(path, "wb") as f:
            f.write(b"XICP")
        why = fails(["upload", path])
        assert "401" in why and "link" in why and "revoked-secret-value" not in why  # the hint never echoes the token


def test_no_token_stops_before_any_request() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        del os.environ["MOGSAFE_TOKEN"]
        path = os.path.join(tmp, "x.xicap")
        with open(path, "wb") as f:
            f.write(b"XICP")
        assert "MOGSAFE_TOKEN is not set" in fails(["upload", path])


def test_not_a_capture() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        assert ".xicap" in fails(["upload", os.path.join(tmp, "nothing-here")])
        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)
        assert "manifest.txt" in fails(["upload", empty])


def test_link_prints_the_token_once() -> None:
    with tempfile.TemporaryDirectory() as tmp, served() as url, env(tmp, url):
        assert run(["link"]).strip() == "fresh-token"


def main() -> None:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"ok {name}")
    print(f"{len(tests)} passed")


if __name__ == "__main__":
    main()
