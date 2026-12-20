#!/usr/bin/env python3
"""Upload a capture to Mogsafe over tus, resumably.

  python mogsafe_upload.py upload PATH [--character NAME] [--retail true|false] [--timezone ZONE]
  python mogsafe_upload.py link

PATH is a .xicap file (format 5), a captain capture folder (manifest.txt and
PacketLogger/full.log, with SearchLog/search.log when there is one), or a Windower
PacketViewer folder (full.log, no manifest), which needs --retail and --timezone.

The token comes from MOGSAFE_TOKEN and is never printed. `link` gets a person one: it is
for the person's own terminal, never for an agent to run.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from typing import Any, Dict, List, Optional, Tuple

MOGSAFE = os.environ.get("MOGSAFE_URL", "https://mogsafe.sruon.dev").rstrip("/")
AGENT = "mogsafe-upload-skill"
# Cloudflare refuses bodies over 100 MB, so appends stay under it.
CHUNK = int(os.environ.get("MOGSAFE_CHUNK", 50_000_000))
# The first append stays small: Mogsafe checks a duplicate on the header and the 64 KiB after
# it, and a refusal should arrive before a 50 MB body is half sent into a closing connection.
FIRST = 256 * 1024
TRIES = 6
STATE = os.environ.get("MOGSAFE_STATE", os.path.join(os.path.expanduser("~"), ".cache", "mogsafe-upload.json"))
NO_TOKEN = (
    "MOGSAFE_TOKEN is not set: the person gets one by running `python mogsafe_upload.py link` "
    "in their own terminal and setting it where this shell sees it"
)
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
sleep = time.sleep  # tests replace it


def token() -> str:
    return os.environ.get("MOGSAFE_TOKEN", "")


class Answer:
    """One HTTP answer: its status, headers, and body, whether it was an error or not."""

    def __init__(self, status: int, headers: Dict[str, str], body: bytes) -> None:
        self.status = status
        self.headers = {k.lower(): v for k, v in headers.items()}
        self.body = body

    def header(self, name: str) -> str:
        return self.headers.get(name.lower(), "")

    def reason(self) -> str:
        return self.body.decode("utf-8", "replace").strip() or f"status {self.status}"


def call(method: str, url: str, headers: Dict[str, str], body: Optional[bytes] = None, auth: bool = True) -> Answer:
    """Send one request and return its answer; an HTTP error is an Answer, not an exception."""
    h = {"User-Agent": AGENT, "Tus-Resumable": "1.0.0", **headers}
    if auth:
        if not token():
            raise SystemExit(NO_TOKEN)
        h["Authorization"] = "Bearer " + token()
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return Answer(r.status, dict(r.headers.items()), r.read())
    except urllib.error.HTTPError as e:
        return Answer(e.code, dict(e.headers.items()), e.read())


# A capture to send: its kind, the files whose bytes go in order, and the upload's metadata.
class Capture:
    def __init__(self, kind: str, parts: List[str], meta: Dict[str, str], key: str) -> None:
        self.kind = kind
        self.parts = parts
        self.meta = meta
        self.key = key  # names the capture in the resume state
        self.size = sum(os.path.getsize(p) for p in parts)

    def read(self, offset: int, n: int) -> bytes:
        """The capture's bytes from offset on, at most n, across its parts."""
        out = b""
        at = 0
        for p in self.parts:
            size = os.path.getsize(p)
            if offset < at + size and len(out) < n:
                with open(p, "rb") as f:
                    f.seek(max(0, offset - at))
                    out += f.read(n - len(out))
            at += size
        return out

    def sha256(self) -> str:
        h = hashlib.sha256()
        for p in self.parts:
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
        return h.hexdigest()


def crc32_size(path: str) -> Tuple[str, str]:
    """A plain log's CRC-32 as 8 hex digits, and its length, for Mogsafe's import dedup."""
    crc = 0
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            crc = zlib.crc32(block, crc)
    return format(crc, "08x"), str(os.path.getsize(path))


def is_zstd(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(4) == ZSTD_MAGIC


def inside(folder: str, *names: str) -> Optional[str]:
    """The path of names under folder, matched in any letter case, or None."""
    at = folder
    for name in names:
        entries = {e.lower(): e for e in os.listdir(at)} if os.path.isdir(at) else {}
        if name.lower() not in entries:
            return None
        at = os.path.join(at, entries[name.lower()])
    return at


def find(path: str, character: str, retail: str, timezone: str) -> Capture:
    """Read what PATH is and build its upload: a .xicap file, a captain folder, or a PacketViewer folder."""
    path = os.path.abspath(path)
    if os.path.isfile(path) and path.lower().endswith(".xicap"):
        key = "|".join([path, str(os.path.getsize(path)), str(int(os.path.getmtime(path)))])
        return Capture("xicap", [path], {}, key)
    if not os.path.isdir(path):
        raise SystemExit(
            f"{path} is not a capture: expected a .xicap file, a captain folder "
            "(manifest.txt and PacketLogger/full.log), or a PacketViewer folder (full.log)"
        )
    manifest = inside(path, "manifest.txt")
    log = inside(path, "PacketLogger", "full.log")
    if manifest and log:
        return captain(path, manifest, log, character)
    log = inside(path, "full.log") or inside(path, "packetviewer", "full.log")
    if log:
        return packetviewer(path, log, character, retail, timezone)
    raise SystemExit(
        f"{path} holds no capture: a captain folder has manifest.txt and PacketLogger/full.log, "
        "and a PacketViewer folder has full.log"
    )


def log_key(path: str, folder: str) -> str:
    return "|".join([folder, path, str(os.path.getsize(path)), str(int(os.path.getmtime(path)))])


def captain(folder: str, manifest: str, log: str, character: str) -> Capture:
    with open(manifest, encoding="utf-8", errors="replace") as f:
        meta = {"format": "captain", "character": character or os.path.basename(folder), "manifest": f.read()}
    parts = [log]
    if not is_zstd(log):
        meta["crc32"], meta["size"] = crc32_size(log)
    search = inside(folder, "SearchLog", "search.log")
    if search and os.path.getsize(search) > 0 and not is_zstd(search):
        meta["search_crc32"], meta["search_size"] = crc32_size(search)
        meta["search_bytes"] = meta["search_size"]  # sent plain, so full.log starts where the plain log ends
        parts = [search, log]
    elif search and os.path.getsize(search) > 0:
        print("search.log is zstd-compressed, which this script does not send; uploading full.log alone", file=sys.stderr)
    return Capture("captain", parts, meta, log_key(log, folder))


def packetviewer(folder: str, log: str, character: str, retail: str, timezone: str) -> Capture:
    if retail not in ("true", "false"):
        raise SystemExit("a PacketViewer import needs --retail true|false: whether the log is from retail FFXI")
    if not timezone:
        raise SystemExit("a PacketViewer import needs --timezone, the recorder's IANA zone, such as America/Los_Angeles")
    meta = {
        "format": "packetviewer",
        "character": character or os.path.basename(folder),
        "retail": retail,
        "timezone": timezone,
    }
    if not is_zstd(log):
        meta["crc32"], meta["size"] = crc32_size(log)
    return Capture("packetviewer", [log], meta, log_key(log, folder))


def metadata(meta: Dict[str, str]) -> str:
    """The Upload-Metadata header: each value base64, as tus asks."""
    return ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in meta.items() if v)


def state() -> Dict[str, str]:
    try:
        with open(STATE, encoding="utf-8") as f:
            got = json.load(f)
            return {str(k): str(v) for k, v in got.items()} if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(key: str, url: Optional[str]) -> None:
    s = state()
    if url is None:
        s.pop(key, None)
    else:
        s[key] = url
    os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(s, f)


def already(a: Answer) -> Optional[Dict[str, Any]]:
    """The capture Mogsafe already holds, when the answer names one: count the file as uploaded."""
    if a.status == 409 and a.header("Mogsafe-Capture"):
        held = a.header("Mogsafe-Capture")
        return {"id": held, "url": f"{MOGSAFE}/captures/{held}", "already": True}
    return None


def refused(a: Answer) -> bool:
    """A refusal worth stopping for: 4xx apart from the two a retry can pass (409 wrong offset, 423 busy)."""
    return 400 <= a.status < 500 and a.status not in (409, 423)


def explain(a: Answer) -> str:
    why = a.reason()
    if a.status == 401:
        return (
            "Mogsafe does not know this token (401): it is wrong or revoked. The person gets a new one "
            "with `python mogsafe_upload.py link` in their own terminal and sets it as MOGSAFE_TOKEN."
        )
    if a.status == 410:
        return f"this upload has ended ({a.header('Mogsafe-Ended') or 'gone'}); never send its bytes again: {why}"
    return why


def replacing(a: Answer) -> str:
    """The capture this upload replaces, from Upload-Metadata, as a HEAD answers it."""
    for pair in a.header("Upload-Metadata").split(","):
        k, _, v = pair.strip().partition(" ")
        if k == "replaces" and v:
            return base64.b64decode(v).decode("utf-8", "replace")
    return ""


def upload(cap: Capture) -> Dict[str, Any]:
    """Send one capture and return its receipt; a failed try resumes the same upload."""
    url, tries = state().get(cap.key), 0
    while True:
        try:
            if not url:
                headers = {"Upload-Defer-Length": "1"}
                if cap.meta:
                    headers["Upload-Metadata"] = metadata(cap.meta)
                a = call("POST", MOGSAFE + "/v1/uploads/", headers)
                if (held := already(a)) is not None:
                    return held
                if refused(a):
                    raise SystemExit("Mogsafe refused the upload: " + explain(a))
                if a.status != 201 or not a.header("Location"):
                    raise OSError(explain(a))
                url = urllib.parse.urljoin(MOGSAFE + "/v1/uploads/", a.header("Location"))
                remember(cap.key, url)
                print("upload " + url, file=sys.stderr)
            head = call("HEAD", url, {})
            if head.status in (404, 410):
                remember(cap.key, None)  # ended or swept: a new upload duplicates nothing Mogsafe keeps
                url = None
                continue
            if head.status != 200:
                if refused(head):
                    raise SystemExit("Mogsafe refused the upload: " + explain(head))
                raise OSError(explain(head))
            offset = int(head.header("Upload-Offset") or "0")
            replaces = replacing(head)
            stopped = patch_all(cap, url, offset)
            a = stopped or call("POST", url + "/close", {"Content-Type": "application/json"}, json.dumps({"sha256": cap.sha256()}).encode())
            if a.status == 200:
                remember(cap.key, None)
                receipt: Dict[str, Any] = json.loads(a.body)
                out = {"id": receipt["id"], "url": f"{MOGSAFE}/captures/{receipt['id']}", "bytes": receipt["bytes"]}
                out["state"] = "converting" if cap.kind in ("captain", "packetviewer") else "archiving"
                if replaces:
                    out["replaces"] = replaces
                return out
            if (held := already(a)) is not None:
                remember(cap.key, None)
                return held
            # 409 is a wrong offset and 423 a busy upload: both pass once the next HEAD answers.
            if refused(a):
                raise SystemExit("Mogsafe refused the upload: " + explain(a))
            raise OSError(explain(a))
        except (urllib.error.URLError, OSError) as err:
            tries += 1
            if tries > TRIES:
                raise SystemExit(f"stopped after {TRIES} failed tries: {err}") from None
            sleep(min(60, 2**tries))


def patch_all(cap: Capture, url: str, offset: int) -> Optional[Answer]:
    """Append the capture from offset on, in chunks under Cloudflare's limit; a refused append is returned."""
    while offset < cap.size:
        body = cap.read(offset, min(CHUNK, FIRST) if offset == 0 else CHUNK)
        headers = {"Upload-Offset": str(offset), "Content-Type": "application/offset+octet-stream"}
        a = call("PATCH", url, headers, body)
        if a.status != 204:
            return a
        offset += len(body)
        print(f"sent {offset}/{cap.size} bytes", file=sys.stderr)
    return None


def link() -> None:
    """Get a person an upload token: approve a code on Mogsafe's link page, signed in there."""
    a = call("POST", MOGSAFE + "/v1/link/start", {}, auth=False)
    if a.status != 201:
        raise SystemExit("Mogsafe did not start a link: " + a.reason())
    start: Dict[str, Any] = json.loads(a.body)
    print(f"Open {start['url']} and approve code {start['code']} (it expires in {start['expires']} s).", file=sys.stderr)
    body = json.dumps({"poll": start["poll"]}).encode()
    interval = max(1, int(start["interval"]))
    for _ in range(int(start["expires"]) // interval + 1):
        a = call("POST", MOGSAFE + "/v1/link/poll", {"Content-Type": "application/json"}, body, auth=False)
        got: Dict[str, str] = json.loads(a.body) if a.body else {}
        if a.status == 200:
            print("Your upload token, shown once. Set it as MOGSAFE_TOKEN; never paste it into a chat:", file=sys.stderr)
            print(got["token"])
            return
        if a.status != 202:
            raise SystemExit(f"the link was not approved: {got.get('reason') or got.get('status') or a.reason()}")
        sleep(interval)
    raise SystemExit("the code expired before it was approved")


def main(argv: List[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    up = sub.add_parser("upload", help="send a capture and print its receipt as JSON")
    up.add_argument("path", help="a .xicap file, a captain folder, or a PacketViewer folder")
    up.add_argument("--character", default="", help="the recording character; the folder's name otherwise")
    up.add_argument("--retail", default="", help="PacketViewer only: true when the log is from retail FFXI")
    up.add_argument("--timezone", default="", help="PacketViewer only: the recorder's IANA zone")
    sub.add_parser("link", help="get an upload token: for the person's own terminal, never an agent's")
    args = parser.parse_args(argv)
    if args.command == "link":
        link()
        return
    print(json.dumps(upload(find(args.path, args.character, args.retail, args.timezone)), indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
