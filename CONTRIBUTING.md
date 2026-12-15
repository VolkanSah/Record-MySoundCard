# Contributing

Small project, small rules.

## Principles

- **One file.** `record.py` stays a single file with no new dependencies unless there is a strong reason. New dependencies must be called out in the pull request.
- **Local only.** No cloud, accounts, tracking or telemetry.
- **No circumvention.** No features that bypass DRM, logins, paywalls or access controls. Such pull requests will be closed.

## Code

- Match the existing style: plain functions, no frameworks.
- Comments explain why, not what.
- User-facing text goes into `STRINGS` in both `de` and `en`. A new language is a new block there.
- Handle errors. No placeholder code.
- Windows is the main target. Linux/macOS fixes are welcome, but must not break Windows.

## Pull requests

1. Open an issue first for larger changes.
2. Keep one topic per pull request.
3. Say what you tested: OS, Python version, device type (line-in, loopback, stream).
4. Update the README if you add or change an option.

## Bug reports

Include: OS, Python version, the exact command, and the output of `python record.py --list`.
