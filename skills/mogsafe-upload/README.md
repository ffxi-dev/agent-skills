# mogsafe-upload

Upload an FFXI capture to Mogsafe's archive (mogsafe.sruon.dev): a .xicap file, a captain (Ashita v4 PacketLogger) capture folder, or a Windower PacketViewer folder, which Mogsafe converts to xicap. Use whenever asked to upload, import, archive, or send a capture to Mogsafe or Vault. `mogsafe_upload.py upload <path>` sends it over tus, resumes a cut-off send, recognises a capture the archive already holds, and returns the capture id and its mogsafe.sruon.dev/captures/<id> link. Retail captures only. Needs MOGSAFE_TOKEN; the scholar skill reads the archive, this one writes to it.

See [SKILL.md](SKILL.md) for the full instructions, and the [repo README](../../README.md) for how skills are installed.

**Requirements:** Requires Python 3.9+ and network access to mogsafe.sruon.dev. Uploads need MOGSAFE_TOKEN, an upload token from Mogsafe's link flow.

<!-- generated from SKILL.md by tools/gen_skill_readmes.py; do not edit -->
