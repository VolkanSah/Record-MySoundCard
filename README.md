# Just record "My SoundCard"

**Micro Python coding: one file, no cloud, no account.**

Record what your sound card hears, or what your computer plays, to a local file.

Made for digitizing cassettes and other analog sources, and for keeping a local copy of audio you have the right to record.

## What it is, and what it is not

An audio recorder. It listens to the sound card of your own computer and saves what it hears, like a tape recorder or any other audio software.

- Records the **sound card input** (line-in, e.g. a cassette deck) or the **sound your computer plays** (loopback).
- Does **not** log in to any website or service.
- Does **not** download, unlock, decrypt or modify files from a website.
- Does **not** bypass accounts, paywalls or copy protection. If a sound is not played on your computer, it cannot be recorded.

## Features

- **Menu** for users who do not want command-line flags, plus the full command line for everyone else.
- **Tape mode:** record from the sound card input with a live level meter and clipping warning, optional live monitoring in headphones, split into tracks at pauses, normalize, convert to FLAC or MP3 (320k).
- **System sound (WASAPI loopback, Windows only):** records what Windows plays, whether over speakers, headphones or Bluetooth.
- **Signal check:** shows which device actually receives a signal.
- **Silent-recording detection:** warns when only noise was recorded and keeps the file for inspection instead of processing it.
- **No Bluetooth headset microphone:** never opened by default, because Windows then switches the headphones to phone quality. Only `--allow-headset` overrides this.
- **Stream recording:** see below.
- **Languages:** German (default) and English via `--en`.

## Platform

Built for Windows. Many audio tools for Windows are old or outdated, this one is a small modern alternative.

- **Windows:** main target, everything works, including system sound via WASAPI loopback.
- **Linux / macOS:** not a target, untested. Recording from line-in may work, system sound (`--loopback`) does not.

## Install

```
pip install -r requirements.txt
```

| Package | Needed for |
|---|---|
| `numpy` | required |
| `sounddevice` | required |
| `PyAudioWPatch` | optional, system sound (`--loopback`, menu 2), Windows only |
| `imageio-ffmpeg` | optional, fallback if no ffmpeg is found |

Without `PyAudioWPatch` everything except system sound works. `ffmpeg` is required for FLAC, MP3, splitting and normalizing: put it in `C:\ffmpeg\bin\`, in your `PATH` (`winget install ffmpeg`), or let `imageio-ffmpeg` provide it. Plain WAV recording needs none of this.

The last chosen device is remembered in `aufnahme_config.json` next to the script.

## Quick start

```
python record.py            # menu (German)
python record.py --en       # menu (English)
```

Press Enter to stop a recording. After it finishes you are back in the menu.

## The menu

Starts when the script is run without arguments.

| # | Entry | What it does |
|---|---|---|
| 1 | Record cassette / line-in | Pick the input from a numbered list, then answer a few questions: format (FLAC / MP3 / WAV), split into tracks at pauses, normalize, monitor in headphones, file name. |
| 2 | Record system sound | Records whatever the PC plays (needs `PyAudioWPatch`). Same questions, without monitoring. |
| 3 | Record internet radio / stream | Asks for the URL, whether to save it unchanged (`--copy`) or convert it, and the file name. |
| 4 | Test levels | Live meter of all inputs; the one that shows a signal while you play is your source. Do this first. |
| 5 | Show devices | Lists all recording devices. |
| 6 | Language | Switches German / English. |
| 7 | Advanced options | See next section. |
| 0 | Quit | |

Every question has a default: just press Enter if unsure. Enter at the file name creates `aufnahme_<timestamp>`.

### Advanced options (menu 7)

Settings apply to all recordings of the current session.

| Option | Command line | Meaning |
|---|---|---|
| Allow Bluetooth headset mics | `--allow-headset` | Opens headset mics anyway. The headphones switch to phone quality. |
| Keep original WAV | `--keep-wav` | Keeps the uncompressed recording after conversion. |
| Silence threshold (dB) | `--silence-db` | Level below which the tool counts the signal as silence. Default `-50`. |
| Minimum pause length (s) | `--silence-sec` | How long a pause must last to split tracks. Default `2`. |
| Sample rate (Hz) | `--rate` | Empty = device default. |
| Monitor output | `--monitor NAME` | Output used for live listening (part of its name). |
| System sound output | `--loopback NAME` | Output to record (part of its name). |

#### Tuning track splitting

Splitting (`--split`) cuts where the signal stays below the silence threshold for at least the minimum pause length. Cassettes differ, so adjust both values to the tape:

| Problem | Fix |
|---|---|
| Tracks are not separated, one big file | Pauses are too short or too noisy: lower the minimum pause (e.g. `1`) or raise the threshold (e.g. `-40`, a noisy tape's "silence" is louder than -50 dB). |
| Songs are cut in the middle | Quiet passages count as pauses: raise the minimum pause (e.g. `3` or `4`) or lower the threshold (e.g. `-55`). |
| Too many tiny tracks | Same as above; tracks shorter than 5 seconds are discarded automatically. |

If no pause is found, the recording stays a single file and the tool tells you.

## Command line

Everything the menu can do works with flags too, and flags can be combined freely. Any flag except `--en` disables the menu. Add `--en` anywhere for English output. `Ctrl+C` or Enter stops a recording.

### Menu entry → command

| Menu | Command |
|---|---|
| 1 Cassette / line-in | `python record.py --monitor --split --flac` |
| 2 System sound | `python record.py --loopback --flac` |
| 3 Stream | `python record.py --url URL --copy` or `python record.py --url URL --mp3` |
| 4 Test levels | `python record.py --meter` |
| 5 Show devices | `python record.py --list` |
| 6 Language | `--en` |
| 7 Advanced options | see table below |

Without `--device`, the source is picked from a numbered list (in line-in mode). With `--device NAME` it is chosen directly by part of its name, so the command can run without any questions, e.g. in a script.

### Menu 7 → flags

| Menu 7 option | Flag | Example |
|---|---|---|
| Allow Bluetooth headset mics | `--allow-headset` | `python record.py --device headset --allow-headset` |
| Keep original WAV | `--keep-wav` | `python record.py --flac --keep-wav` |
| Silence threshold (dB) | `--silence-db` | `python record.py --split --silence-db -40` |
| Minimum pause length (s) | `--silence-sec` | `python record.py --split --silence-sec 1` |
| Sample rate (Hz) | `--rate` | `python record.py --rate 44100` |
| Monitor output | `--monitor NAME` | `python record.py --monitor "Speakers"` |
| System sound output | `--loopback NAME` | `python record.py --loopback "Speakers"` |

The file name (asked in the menu) is `--out FILE`, for example `python record.py --flac --out tape1.flac`. If `--out` is missing, the file is named `aufnahme_<timestamp>`.

### Recipes

```
python record.py --meter                                       # 1st step: where does the signal arrive?
python record.py --device line --monitor --split --flac        # cassette, no questions asked
python record.py --split --silence-db -40 --silence-sec 1      # noisy tape, pauses are short
python record.py --split --silence-sec 4                       # songs get cut: require longer pauses
python record.py --norm --mp3 --out side_a.mp3                 # raise volume, one MP3 file
python record.py --loopback --flac                             # whatever Windows plays
python record.py --loopback "Speakers" --split --flac          # system sound of a specific output
python record.py --url http://example.com/stream --copy        # stream, stored unchanged
python record.py --url http://example.com/stream --mp3         # stream, converted to MP3
python record.py --en --list                                   # English output
```

### All options

| Option | Meaning |
|---|---|
| `--en` | English output |
| `--meter` | live level of all devices |
| `--list` | list recording devices |
| `--device NAME` | choose source by part of its name |
| `--loopback [OUTPUT]` | record system sound (optionally a specific output) |
| `--monitor [OUTPUT]` | listen live in headphones (optionally a specific output) |
| `--split` | split into tracks at pauses |
| `--silence-db DB` | silence threshold for `--split` (default -50) |
| `--silence-sec SEC` | minimum pause length for `--split` (default 2) |
| `--norm` | raise peak to -1 dB |
| `--mp3` / `--flac` | output format (default WAV) |
| `--keep-wav` | keep the WAV original |
| `--out FILE` | output file |
| `--rate HZ` | sample rate (default: device default) |
| `--allow-headset` | open Bluetooth headset mics anyway |
| `--url URL` | record a stream instead of the sound card |
| `--copy` | with `--url`: store the audio unchanged (saved as MP3 unless `--out` says otherwise) |

Notes: `--mp3`, `--flac`, `--split` and `--norm` need ffmpeg. `--loopback` needs `PyAudioWPatch` and Windows. `--monitor` is not needed with `--loopback`, because the sound already plays through your output.

## Recording tips

1. Run the meter (menu 4 / `--meter`) while playing. The device marked "signal arrives here" is the source to pick.
2. Set the input level in the Windows sound settings so the display never shows "clipping". Too loud sounds worse than too quiet, which `--norm` can fix afterwards.
3. Use `--monitor` with headphones to listen while recording. Bluetooth output is fine for listening; only the headset microphone is blocked.
4. "Stereo Mix" captures silence when the sound plays over Bluetooth. Use system sound (loopback) or a real input instead.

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

AGPLv.3 and later - See the `LICENSE` file.
