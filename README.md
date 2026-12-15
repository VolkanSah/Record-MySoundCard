# SoundCard-Record

Record what your sound card hears, or what your computer plays, to a local file.

One Python file. No cloud, no account, no subscription.

Made for digitizing cassettes and other analog sources, and for keeping a local copy of audio you have the right to record.

## What it is, and what it is not

An audio recorder. It listens to the sound card of your own computer and saves what it hears, like a tape recorder or any other audio software.

- Records the **sound card input** (line-in, e.g. a cassette deck) or the **sound your computer plays** (loopback).
- Does **not** log in to any website or service.
- Does **not** download, unlock, decrypt or modify files from a website.
- Does **not** bypass accounts, paywalls or copy protection. If a sound is not played on your computer, it cannot be recorded.

## Features

- **Menu:** run without arguments for a simple menu (cassette / system sound / stream / level test / device list). Made for users who do not want to deal with command-line flags.
- **Tape mode:** record from the sound card input with a live level meter and clipping warning, optional live monitoring in headphones, split into tracks at pauses, normalize, convert to FLAC or MP3 (320k).
- **System sound (WASAPI loopback, Windows only):** records what Windows plays, whether over speakers, headphones or Bluetooth.
- **Signal check (`--meter`):** shows which device actually receives a signal.
- **Silent-recording detection:** warns when only noise was recorded.
- **No Bluetooth headset microphone:** never opened by default, because Windows then switches the headphones to phone quality. Only `--allow-headset` overrides this.
- **Stream recording:** see below.
- **Languages:** German (default) and English via `--en`.

## Install

```
pip install sounddevice numpy PyAudioWPatch
```

`PyAudioWPatch` is only needed for system sound recording. `ffmpeg` is required for FLAC, MP3, splitting and normalizing: put it in `C:\ffmpeg\bin\` or in your `PATH`. The last chosen device is remembered in `aufnahme_config.json` next to the script.

## Usage

Menu:

```
python record_aufnahme.py
python record_aufnahme.py --en       # English
```

Command line:

```
python record_aufnahme.py --meter                              # where does the signal arrive?
python record_aufnahme.py --monitor --split --flac             # cassette via line-in
python record_aufnahme.py --device line --monitor --split --mp3
python record_aufnahme.py --loopback --flac                    # system sound
python record_aufnahme.py --list                               # list devices
```

Press Enter to stop recording. Add `--en` anywhere for English output.

| Option | Meaning |
|---|---|
| `--meter` | live level of all devices |
| `--list` | list recording devices |
| `--device NAME` | choose source by part of its name |
| `--loopback [OUTPUT]` | record system sound |
| `--monitor [OUTPUT]` | listen live in headphones |
| `--split` | split into tracks at pauses (`--silence-db`, `--silence-sec`) |
| `--norm` | raise peak to -1 dB |
| `--mp3` / `--flac` | output format (default WAV) |
| `--keep-wav` | keep the WAV original |
| `--out FILE` | output file |
| `--rate HZ` | sample rate |
| `--allow-headset` | open Bluetooth headset mics anyway |
| `--url URL` / `--copy` | stream recording |
| `--en` | English output |

## Stream recording

`--url` hands a stream URL to ffmpeg, which downloads and saves it. With `--copy` the audio data is stored unchanged. The tool adds no login, cookies, keys or other tricks, so it only works with streams ffmpeg can open normally. Use it only for streams you have the right to save, for example your own radio stream or freely licensed ones.

## Responsible use

- Only record content you created yourself or have the right to record.
- Check the terms of service of the services you use. They may restrict recording or downloading.
- Copyright law of your country applies. Keep recordings for personal use. Sharing or selling them is your responsibility.
- Do not use this tool to bypass copy protection (DRM) or access controls.

## Disclaimer

This software is provided "as is", without warranty of any kind. It is not affiliated with any website or service. Third-party packages (sounddevice, numpy, PyAudioWPatch, ffmpeg) have their own licenses.

## License

See the `LICENSE` file.
