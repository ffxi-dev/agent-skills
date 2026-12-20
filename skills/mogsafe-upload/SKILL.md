---
name: mogsafe-upload
description: >
  Upload an FFXI capture to Mogsafe's archive (mogsafe.sruon.dev): a .xicap file, a captain
  (Ashita v4 PacketLogger) capture folder, or a Windower PacketViewer folder, which Mogsafe
  converts to xicap. Use whenever asked to upload, import, archive, or send a capture to
  Mogsafe or Vault. `mogsafe_upload.py upload <path>` sends it over tus, resumes a cut-off
  send, recognises a capture the archive already holds, and returns the capture id and its
  mogsafe.sruon.dev/captures/<id> link. Retail captures only. Needs MOGSAFE_TOKEN; the
  scholar skill reads the archive, this one writes to it.
license: MIT
compatibility: Requires Python 3.9+ and network access to mogsafe.sruon.dev. Uploads need MOGSAFE_TOKEN, an upload token from Mogsafe's link flow.
---

# Mogsafe upload

Mogsafe (`https://mogsafe.sruon.dev`) archives retail FFXI captures; the `scholar` skill
reads them. This skill sends one in: a finished `.xicap`, or a captain or PacketViewer text
log, which Mogsafe converts to xicap format 5. Retail only: never upload private-server
data. The archive marks a capture whose packets came from a private server, and trust comes
from the token, so what you send is recorded under the person's account.

## The token

Every upload request carries `Authorization: Bearer $MOGSAFE_TOKEN`: an upload token tied
to the person's Mogsafe account (GitHub or Discord through Clerk; sign-up is invite-only).
The person gets one themselves, in their own terminal, never through you:

```bash
python mogsafe_upload.py link
```

That prints a `mogsafe.sruon.dev/link` URL and a code; they approve it there, signed in,
and the token prints once. They set it where your shell sees it: in Claude Code,
`"env": {"MOGSAFE_TOKEN": "..."}` in `~/.claude/settings.json`; elsewhere an `export` in
the shell profile. First time, they also accept the privacy policy and terms on that same
page (Memoria), or imports answer 403.

Never run `link` yourself: the token would land in the transcript. Never print the token,
put it in a command line, write it to a file, or commit it. The script reads it from the
environment and sends it only to `$MOGSAFE_URL` (default `https://mogsafe.sruon.dev`).

## Uploading

```bash
python mogsafe_upload.py upload Pleco.xicap
python mogsafe_upload.py upload "captures/Pleco/2023-11-14"                 # captain folder
python mogsafe_upload.py upload pv/Siknawz --retail true --timezone America/Los_Angeles
```

| Path | What it must hold | Notes |
| --- | --- | --- |
| a `.xicap` file | xicap format 5 | sent as it is |
| a captain folder | `manifest.txt` and `PacketLogger/full.log` | a non-empty `SearchLog/search.log` goes with it; the folder's name is the character, or pass `--character` |
| a PacketViewer folder | `full.log` (or `packetviewer/full.log`), no manifest | needs `--retail true|false` and `--timezone` (IANA, the recorder's); answer `--retail` truthfully |

The script speaks Mogsafe's tus protocol: it creates the upload, appends in chunks under
Cloudflare's 100 MB body limit, and closes with the SHA-256 of what it sent. Progress goes
to stderr; the receipt is one JSON object on stdout:

```json
{"id": "4XeETdWJE-rH", "url": "https://mogsafe.sruon.dev/captures/4XeETdWJE-rH", "bytes": 123456, "state": "converting"}
```

Give the person the `url`. `state` is `archiving` for a `.xicap` (complete, moving to R2)
or `converting` for a log import: Mogsafe converts imports one at a time, so the page may
show it waiting for a while. `"already": true` means the archive already holds this capture
(Mogsafe keeps each recording once, whoever sends it) and `id` names the one it keeps:
count the file as uploaded, nothing new was created. `"replaces"` names an archived captain
import of the same account that had no search log and now gains one.

A cut-off send resumes: the script remembers the upload (in `~/.cache/mogsafe-upload.json`,
or `$MOGSAFE_STATE`) and a rerun of the same command asks Mogsafe how much arrived and
sends the rest. Reruns are safe; so is re-sending a file that is already archived.

## Errors the person can act on

| Answer | What it means | What to do |
| --- | --- | --- |
| `MOGSAFE_TOKEN is not set`, or 401 | no token, or it is wrong or revoked | the person runs `mogsafe_upload.py link` in their own terminal and sets `MOGSAFE_TOKEN` |
| 403 `accept the privacy policy and terms` | the account has not accepted the current version | they open `mogsafe.sruon.dev/link` signed in and accept |
| `"already": true` in the receipt | the archive holds this capture; `id` names it | nothing: the link is the answer |
| 422 at the first bytes | not a capture Mogsafe takes: a `.xicap` must be format 5, a log must start like `full.log` or a zstd frame | check the file is what its name says |
| 400 `ERR_BAD_IMPORT` | import metadata is wrong (bad manifest, missing retail or timezone) | fix the flags; the message says which |
| 413 | past the 8 GiB upload limit | split the capture, or ask the owner |
| 429 | too many imports, or 5 GiB imported in 24 h | wait and rerun; the message says which limit |
| 507 | Mogsafe is short of disk | try again later |

The script retries network failures, wrong offsets, and busy uploads six times on its own,
and starts a new upload when Mogsafe no longer holds the old one, so a plain rerun of the
same command is the fix for anything transient.
