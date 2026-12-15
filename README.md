# no-paywall-for-my-ears
###### record_aufnahme.py (de-version) 

> quick use: install dependens > run> python file.py --mp3 than chose 0 and have fun

Record what your computer plays, or what your sound card hears, to a local file.

One Python file. No cloud, no account, no subscription.

Made for digitizing cassettes and other analog sources, and for keeping a local copy of what your own PC plays.

## What it is, and what it is not

This tool is an audio recorder. It listens to the sound card of your own computer and saves what it hears, the same way a tape recorder or any audio software does.

The recording modes (loopback and tape mode) work with the sound card only:

- They record the **sound that is played on your computer** (loopback) or the **sound card input**.
- They do **not** log in to any website or service.
- They do **not** download, unlock, decrypt or change any file from a website.
- They do **not** bypass paywalls, accounts or copy protection. If a sound is not played on your computer, the tool cannot record it.

What you record, and what you may do with it, is up to you. Please read "Responsible use" below.

## Features

- **System output recording (WASAPI loopback, Windows only):** records whatever Windows plays, e.g. speakers, headphones, Bluetooth or the browser.
- **Tape mode:** record from the sound card input with a live level meter, split at pauses, normalize, and convert to mp3 or flac.
- **No Bluetooth headset microphone:** by default the tool never opens it, because that switches the headphones to phone quality and makes recordings sound dull. Only the explicit `--allow-headset` flag overrides this.
- **Signal check:** shows which device actually receives a signal.
- **Stream recording (separate mode):** see "Stream recording" below.

## Install

```
pip install sounddevice numpy PyAudioWPatch
```

`ffmpeg` is required for mp3, flac, splitting and normalizing. Put it in `C:\ffmpeg\bin\` or in your `PATH`. The tool remembers your last chosen device in `aufnahme_config.json` next to the script. Program messages are in German.

## Usage

```
python record_aufnahme.py --loopback         # record what Windows plays
python record_aufnahme.py --loopback --flac
python record_aufnahme.py --meter            # show where the signal arrives
python record_aufnahme.py --device line --monitor --split --mp3
```

Press Enter to stop the recording.

Quick start: install the requirements, run `python record_aufnahme.py --mp3`, and choose `0` (zero). This works if you hear sound through the speakers of your PC or laptop.

## Stream recording

Separate from the sound card modes above, the tool can save a stream URL directly (`--url`). In this mode the URL is handed to ffmpeg, which downloads the stream and saves it. With `--copy` the audio data is stored unchanged instead of being re-encoded. The tool itself adds no login, cookies, keys or other tricks, so it only works with streams that ffmpeg can open normally. Use it only for streams you have the right to save, for example your own or freely licensed ones. The tool does not try to work around any protection.

## Why this exists

I create short audio clips with online music generators and wanted a simple local copy for my own showcase. Some services allow downloads only on paid plans, and I did not want to depend on that. The recording modes of this tool are a plain audio recorder: they record the sound your own computer plays, like any other recording software.

## Responsible use

- Only record content you created yourself or have the right to record.
- Check the terms of service of the services you use. They may restrict recording or downloading, and the license for generated audio depends on the plan you use.
- Copyright law of your country applies. Keep recordings for personal use. Sharing or selling them is your responsibility.
- Do not use this tool to bypass copy protection (DRM) or access controls.

## Disclaimer

This software is provided "as is", without warranty of any kind. It is not affiliated with any website or service. Third-party packages (sounddevice, numpy, PyAudioWPatch, ffmpeg) have their own licenses.

## License

See the `LICENSE` file.

## Outro

Made at 3 a.m., fueled by gummy bears and rage.
No account, no paywall on this page.
To every wall that says "pay to hear your own sound":
fuck you, I'll just press record and turn it up loud.

Viva la Open Source.

*Opinion and attitude, aimed at no one in particular.*
