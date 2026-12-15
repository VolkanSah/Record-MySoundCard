# Security Policy

The SoundCard-Record runs locally. It has no server, no account, no telemetry and opens no network connections of its own. The only network access happens in stream mode (`--url`), where the URL you give is passed to ffmpeg.

## Scope

Relevant reports, for example:

- command or argument injection through `--url`, `--out` or device names
- unsafe file handling (overwriting or writing outside the intended path)
- unsafe handling of `aufnahme_config.json`

Not security issues:

- recordings that contain sound you did not intend to record
- what you record and how you use it (see "Responsible use" in the README)
- vulnerabilities in third-party packages (sounddevice, numpy, PyAudioWPatch, ffmpeg); please report those upstream

## Reporting

Use GitHub's private vulnerability reporting (Security tab → "Report a vulnerability"). Please do not open a public issue for security problems. This is a hobby project: no response time is guaranteed, but reports are read.

## Supported versions

Only the latest version on the main branch.
