#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
record.py - Kassetten & Co. digitalisieren: nimmt von der Soundkarte auf.

Ohne Argumente startet ein Menue. Mit Argumenten laeuft die CLI wie gewohnt.
Sprache: Deutsch (Standard), mit --en Englisch.

Typischer Ablauf fuer Kassetten (Deck am Line-In der Soundkarte):
  python record.py --monitor --split --flac

WICHTIG (Bluetooth): Mikrofone von Bluetooth-Kopfhoerern werden NIE geoeffnet
(Windows schaltet sonst auf Telefonqualitaet). Ausnahme nur mit --allow-headset.

Systemton (auch ueber Bluetooth):  pip install PyAudioWPatch ; --loopback
Weitere Modi: --meter, --list, --device NAME, --url URL (--copy), --mp3/--flac,
              --norm, --keep-wav
"""

import argparse
import difflib
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from datetime import datetime

FFMPEG_CANDIDATES = [r"C:\ffmpeg\bin\ffmpeg.exe", "ffmpeg"]
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aufnahme_config.json")
LOOPBACK_HINTS = ["stereomix", "stereo mix", "what u hear", "loopback", "stereo input"]
MIC_HINTS = ["mikrofon", "microphone", "mic input", "hands-free", "hands free",
             "bthhfenum", "headset", "input ("]
HEADSET_NAME_HINTS = ("bthhfenum", "hands-free", "hands free", "freisprech")
HEADSET_WORDS = ("kopfh", "headset", "headphone")
FULL_SCALE = 32768.0
CLIP_LEVEL = 32700
SILENT_DB = -50.0

# ---------------------------------------------------------------- Sprache

LANG = "de"

STRINGS = {
    "de": {
        "numpy_missing": "numpy fehlt  ->  pip install numpy",
        "sd_missing": "sounddevice fehlt  ->  pip install sounddevice",
        "loopback_unavail": "WASAPI-Loopback nicht verfuegbar: {exc}",
        "loopback_none": "Kein Loopback-Geraet gefunden (nur unter Windows mit WASAPI).",
        "loopback_name_miss": "Kein Loopback mit '{want}' im Namen. Vorhanden: {names}",
        "ffmpeg_cmd": "ffmpeg:",
        "locked_tag": "   [gesperrt: Bluetooth-Headset-Mikro]",
        "dev_not_found": "Kein Geraet mit '{want}' im Namen.{hint}  --list / --meter nutzen.",
        "dev_hint_locked": "  (nicht nutzbar oder Bluetooth-Headset-Mikro: gesperrt, siehe --allow-headset)",
        "no_devices": "Keine Aufnahmegeraete gefunden (Bluetooth-Headset-Mikros sind gesperrt).",
        "choose_title": "Aufnahmequelle waehlen (Bluetooth-Headset-Mikros sind gesperrt: sie machen den Ton stumpf):",
        "choose_loopback": "  0) SYSTEMTON: alles, was Windows abspielt, egal ob Boxen, Kopfhoerer, Bluetooth oder WLAN",
        "choose_tip": "  Tipp: pip install PyAudioWPatch  ->  dann gibt es 'Systemton' (nimmt Windows-Audio unabhaengig vom Ausgang auf)",
        "last_used": "   <- zuletzt benutzt",
        "choose_prompt": "Nummer waehlen [{default}]: ",
        "choose_invalid": "Bitte eine Nummer aus der Liste eingeben.",
        "meter_open": "Oeffne Geraete (Bluetooth-Headset-Mikros werden bewusst nicht geoeffnet) ...",
        "meter_running": "\nMeter laeuft - jetzt Kassette/Musik abspielen!  (Strg+C zum Beenden)\n",
        "meter_hit": "   <<< HIER KOMMT SIGNAL AN",
        "monitor_nodev": "Kein Ausgabegeraet mit '{want}' im Namen.",
        "monitor_nodefault": "Kein Standard-Ausgabegeraet gefunden.",
        "monitor_hf": "Dieser Ausgang ist das Bluetooth-Telefonprofil (Hands-Free) und wuerde den Ton "
                      "stumpf machen. Bitte den normalen Kopfhoerer-Ausgang waehlen.",
        "rec_status": "\nHinweis:",
        "rec_over": "  UEBERSTEUERT - Eingangspegel senken!",
        "rec_running": "Aufnahme laeuft ... Enter druecken zum Stoppen.",
        "rec_saved": "\nGespeichert: {path}",
        "rec_stats": "Dauer {dur}, hoechster Pegel {peak:.1f} dB, uebersteuerte Samples: {clips}",
        "rec_silent": "\n  *** DIE AUFNAHME IST STUMM: es kam kein Signal an, nur Rauschen. ***\n"
                      "  Moegliche Ursachen: falsche Quelle gewaehlt (mit --meter pruefen, welches Geraet\n"
                      "  beim Abspielen 'HIER KOMMT SIGNAL AN' zeigt), 'Stereomix' bei Kopfhoerer/Bluetooth-Ausgang,\n"
                      "  Eingang in Windows stummgeschaltet oder Pegel ganz unten (Soundeinstellungen > Aufnahme).",
        "rec_clipped": "  -> Es wurde uebersteuert (Knackser). Eingangspegel in Windows senken und neu aufnehmen.",
        "rec_quiet": "  -> Sehr leise aufgenommen. Eingangspegel anheben oder --norm benutzen.",
        "norm_skip": "Normalisieren: nicht noetig (Spitze {peak} dB).",
        "norm_gain": "Normalisieren: +{gain:.1f} dB",
        "split_none": "Keine Pausen gefunden: Aufnahme bleibt eine Datei (--silence-db / --silence-sec anpassen).",
        "split_track": "  Titel {n:02d}: {start} - {end}  ->  {target}",
        "no_ffmpeg_url": "ffmpeg nicht gefunden (erwartet in C:\\ffmpeg\\bin\\ffmpeg.exe).",
        "no_ffmpeg": "ffmpeg nicht gefunden (fuer --mp3/--flac/--split/--norm noetig).",
        "no_pa": "PyAudioWPatch fehlt  ->  pip install PyAudioWPatch  (Systemton-Aufnahme)",
        "url_rec": "Zeichne Stream auf: {url}   (Stoppen mit Strg+C)",
        "url_done": "fertig. Gespeichert: {out}",
        "url_rc": "ffmpeg beendet mit Code {rc}",
        "src_loopback": "Quelle: SYSTEMTON  {name}  ({rate} Hz, {ch} ch)",
        "src_loopback_info": "Was Windows gerade abspielt, wird mitgeschnitten (Wiedergabe jetzt starten).",
        "monitor_unneeded": "(--monitor wird nicht gebraucht: der Ton laeuft ja schon ueber deinen Ausgang.)",
        "src_device": "Quelle: [{idx}] {name}  ({host})",
        "headset_warn": "ACHTUNG: Bluetooth-Headset-Mikro gewaehlt. Der Kopfhoerer schaltet auf Telefonqualitaet!",
        "stereomix_hint": "HINWEIS: Der Ton geht ueber Bluetooth. 'Stereomix' erfasst dann STILLE, weil er nicht\n"
                          "ueber die Soundkarte laeuft. Nimm den Systemton (PyAudioWPatch) oder einen echten\n"
                          "Eingang (Line-In/Mikrofon der Soundkarte, wenn das Kassettendeck dort steckt).",
        "monitor_via": "Mithoeren ueber: [{idx}] {name}",
        "open_fail": "\nDieses Geraet laesst sich nicht oeffnen: {exc}",
        "pick_other": "Bitte eine andere Nummer waehlen.\n",
        "silent_keep": "Nicht weiterverarbeitet (--norm wuerde nur das Rauschen lauter machen). "
                       "Die Datei bleibt zur Kontrolle liegen: {wav}",
        # Argparse
        "desc": "Kassetten & Co. von der Soundkarte aufnehmen.",
        "h_meter": "Live-Pegel aller Geraete: zeigt, wo Signal ankommt",
        "h_device": "Quelle waehlen (Namensteil, z.B. 'line' oder 'stereomix')",
        "h_loopback": "Systemton aufnehmen (alles, was Windows abspielt; braucht PyAudioWPatch)",
        "h_headset": "Bluetooth-Headset-Mikros trotzdem oeffnen (macht den Ton stumpf!)",
        "h_monitor": "live im Kopfhoerer mithoeren (optional: Namensteil des Ausgangs)",
        "h_split": "an Pausen in einzelne Titel teilen",
        "h_silence_db": "Pegel, unter dem Stille ist (Default -50)",
        "h_silence_sec": "Mindestlaenge einer Pause (Default 2 s)",
        "h_norm": "Spitze auf -1 dB anheben",
        "h_keep": "WAV-Original behalten",
        "h_url": "Stream-URL direkt aufnehmen (statt Soundkarte)",
        "h_copy": "Stream unveraendert reinschreiben (bitgenau, nur mit --url)",
        "h_mp3": "Ergebnis als MP3 320k",
        "h_flac": "Ergebnis als FLAC (verlustfrei)",
        "h_out": "Zieldatei (Default: aufnahme_<zeitstempel>.<fmt>)",
        "h_rate": "Samplerate (Default: Geraete-Default)",
        "h_list": "Aufnahmegeraete auflisten",
        "h_en": "English output",
        # Menue
        "yn": "J/n",
        "yn_no": "j/N",
        "yes_words": ("j", "ja", "y", "yes"),
        "no_words": ("n", "nein", "no"),
        "menu_title": "\n=== Kassetten-Recorder ===",
        "m_tape": " 1) Kassette / Line-In aufnehmen",
        "m_system": " 2) Systemton aufnehmen (alles, was der PC abspielt)",
        "m_url": " 3) Internet-Radio / Stream aufnehmen",
        "m_meter": " 4) Pegel testen (welcher Eingang hat Signal?)",
        "m_list": " 5) Geraete anzeigen",
        "m_lang": " 6) Language: English",
        "m_quit": " 0) Beenden",
        "menu_prompt": "Auswahl: ",
        "menu_invalid": "Bitte eine Zahl aus dem Menue eingeben.",
        "ask_format": "Format - 1) FLAC (verlustfrei)  2) MP3  3) WAV  [1]: ",
        "ask_split": "An Pausen in einzelne Titel teilen?",
        "ask_norm": "Lautstaerke angleichen (normalisieren)?",
        "ask_monitor": "Im Kopfhoerer mithoeren?",
        "ask_url": "Stream-URL: ",
        "menu_no_pa": "Systemton braucht:  pip install PyAudioWPatch",
        "menu_bye": "Tschuess.",
        "menu_back": "\nZurueck im Menue.",
        "menu_need_ffmpeg": "Hinweis: Fuer dieses Format/diese Option wird ffmpeg gebraucht.",
        "m_adv": " 7) Erweiterte Optionen",
        "ask_out": "Dateiname (Enter = automatisch): ",
        "ask_copy": "Stream unveraendert speichern (bitgenau, ohne Umwandlung)?",
        "adv_title": "\n--- Erweiterte Optionen (gelten fuer alle Aufnahmen dieser Sitzung) ---",
        "adv_headset": "Bluetooth-Headset-Mikros erlauben (Ton wird stumpf!)",
        "adv_keep": "WAV-Original behalten",
        "adv_sdb": "Stille-Schwelle in dB (Titeltrennung)",
        "adv_ssec": "Mindestlaenge einer Pause in Sekunden",
        "adv_rate": "Samplerate in Hz (leer = Geraete-Standard)",
        "adv_mon": "Mithoer-Ausgang (Namensteil, leer = Standard)",
        "adv_loop": "Systemton-Ausgang (Namensteil, leer = Standard)",
        "adv_prompt": "Nummer zum Aendern (Enter = zurueck): ",
        "adv_value": "Neuer Wert: ",
        "adv_bad": "Ungueltiger Wert.",
        "on": "an",
        "off": "aus",
    },
    "en": {
        "numpy_missing": "numpy missing  ->  pip install numpy",
        "sd_missing": "sounddevice missing  ->  pip install sounddevice",
        "loopback_unavail": "WASAPI loopback unavailable: {exc}",
        "loopback_none": "No loopback device found (Windows with WASAPI only).",
        "loopback_name_miss": "No loopback with '{want}' in its name. Available: {names}",
        "ffmpeg_cmd": "ffmpeg:",
        "locked_tag": "   [blocked: Bluetooth headset mic]",
        "dev_not_found": "No device with '{want}' in its name.{hint}  Use --list / --meter.",
        "dev_hint_locked": "  (unusable or Bluetooth headset mic: blocked, see --allow-headset)",
        "no_devices": "No recording devices found (Bluetooth headset mics are blocked).",
        "choose_title": "Choose recording source (Bluetooth headset mics are blocked: they make the sound dull):",
        "choose_loopback": "  0) SYSTEM SOUND: everything Windows plays, whether speakers, headphones, Bluetooth or WiFi",
        "choose_tip": "  Tip: pip install PyAudioWPatch  ->  adds 'System sound' (records Windows audio regardless of output)",
        "last_used": "   <- last used",
        "choose_prompt": "Choose number [{default}]: ",
        "choose_invalid": "Please enter a number from the list.",
        "meter_open": "Opening devices (Bluetooth headset mics are deliberately not opened) ...",
        "meter_running": "\nMeter running - play the cassette/music now!  (Ctrl+C to quit)\n",
        "meter_hit": "   <<< SIGNAL ARRIVES HERE",
        "monitor_nodev": "No output device with '{want}' in its name.",
        "monitor_nodefault": "No default output device found.",
        "monitor_hf": "This output is the Bluetooth telephone profile (Hands-Free) and would make the sound "
                      "dull. Please choose the regular headphone output.",
        "rec_status": "\nNote:",
        "rec_over": "  CLIPPING - lower the input level!",
        "rec_running": "Recording ... press Enter to stop.",
        "rec_saved": "\nSaved: {path}",
        "rec_stats": "Duration {dur}, peak level {peak:.1f} dB, clipped samples: {clips}",
        "rec_silent": "\n  *** THE RECORDING IS SILENT: no signal arrived, only noise. ***\n"
                      "  Possible causes: wrong source (use --meter to see which device shows\n"
                      "  'SIGNAL ARRIVES HERE' during playback), 'Stereo Mix' with headphone/Bluetooth output,\n"
                      "  input muted in Windows or level at minimum (Sound settings > Recording).",
        "rec_clipped": "  -> Clipping occurred (crackles). Lower the input level in Windows and record again.",
        "rec_quiet": "  -> Very quiet recording. Raise the input level or use --norm.",
        "norm_skip": "Normalize: not needed (peak {peak} dB).",
        "norm_gain": "Normalize: +{gain:.1f} dB",
        "split_none": "No pauses found: recording stays a single file (adjust --silence-db / --silence-sec).",
        "split_track": "  Track {n:02d}: {start} - {end}  ->  {target}",
        "no_ffmpeg_url": "ffmpeg not found (expected at C:\\ffmpeg\\bin\\ffmpeg.exe).",
        "no_ffmpeg": "ffmpeg not found (required for --mp3/--flac/--split/--norm).",
        "no_pa": "PyAudioWPatch missing  ->  pip install PyAudioWPatch  (system sound recording)",
        "url_rec": "Recording stream: {url}   (stop with Ctrl+C)",
        "url_done": "Done. Saved: {out}",
        "url_rc": "ffmpeg exited with code {rc}",
        "src_loopback": "Source: SYSTEM SOUND  {name}  ({rate} Hz, {ch} ch)",
        "src_loopback_info": "Whatever Windows is playing gets recorded (start playback now).",
        "monitor_unneeded": "(--monitor is not needed: the sound already plays through your output.)",
        "src_device": "Source: [{idx}] {name}  ({host})",
        "headset_warn": "WARNING: Bluetooth headset mic selected. The headphones will switch to phone quality!",
        "stereomix_hint": "NOTE: Sound goes over Bluetooth. 'Stereo Mix' then captures SILENCE because it does not\n"
                          "pass through the sound card. Use system sound (PyAudioWPatch) or a real\n"
                          "input (line-in/mic of the sound card, if the cassette deck is plugged in there).",
        "monitor_via": "Monitoring via: [{idx}] {name}",
        "open_fail": "\nThis device cannot be opened: {exc}",
        "pick_other": "Please choose another number.\n",
        "silent_keep": "Not processed further (--norm would only amplify the noise). "
                       "File kept for inspection: {wav}",
        "desc": "Record cassettes & co. from the sound card.",
        "h_meter": "Live level of all devices: shows where signal arrives",
        "h_device": "Choose source (part of name, e.g. 'line' or 'stereomix')",
        "h_loopback": "Record system sound (everything Windows plays; needs PyAudioWPatch)",
        "h_headset": "Open Bluetooth headset mics anyway (makes the sound dull!)",
        "h_monitor": "monitor live in headphones (optional: part of the output name)",
        "h_split": "split into single tracks at pauses",
        "h_silence_db": "Level below which counts as silence (default -50)",
        "h_silence_sec": "Minimum pause length (default 2 s)",
        "h_norm": "Raise peak to -1 dB",
        "h_keep": "Keep original WAV",
        "h_url": "Record stream URL directly (instead of sound card)",
        "h_copy": "Write stream unchanged (bit-exact, only with --url)",
        "h_mp3": "Output as MP3 320k",
        "h_flac": "Output as FLAC (lossless)",
        "h_out": "Output file (default: aufnahme_<timestamp>.<fmt>)",
        "h_rate": "Sample rate (default: device default)",
        "h_list": "List recording devices",
        "h_en": "English output",
        "yn": "Y/n",
        "yn_no": "y/N",
        "yes_words": ("y", "yes", "j", "ja"),
        "no_words": ("n", "no", "nein"),
        "menu_title": "\n=== Cassette Recorder ===",
        "m_tape": " 1) Record cassette / line-in",
        "m_system": " 2) Record system sound (everything the PC plays)",
        "m_url": " 3) Record internet radio / stream",
        "m_meter": " 4) Test levels (which input has signal?)",
        "m_list": " 5) Show devices",
        "m_lang": " 6) Sprache: Deutsch",
        "m_quit": " 0) Quit",
        "menu_prompt": "Choice: ",
        "menu_invalid": "Please enter a number from the menu.",
        "ask_format": "Format - 1) FLAC (lossless)  2) MP3  3) WAV  [1]: ",
        "ask_split": "Split into single tracks at pauses?",
        "ask_norm": "Even out volume (normalize)?",
        "ask_monitor": "Monitor in headphones?",
        "ask_url": "Stream URL: ",
        "menu_no_pa": "System sound needs:  pip install PyAudioWPatch",
        "menu_bye": "Bye.",
        "menu_back": "\nBack to menu.",
        "menu_need_ffmpeg": "Note: this format/option needs ffmpeg.",
        "m_adv": " 7) Advanced options",
        "ask_out": "File name (Enter = automatic): ",
        "ask_copy": "Save stream unchanged (bit-exact, no conversion)?",
        "adv_title": "\n--- Advanced options (apply to all recordings this session) ---",
        "adv_headset": "Allow Bluetooth headset mics (sound gets dull!)",
        "adv_keep": "Keep original WAV",
        "adv_sdb": "Silence threshold in dB (track splitting)",
        "adv_ssec": "Minimum pause length in seconds",
        "adv_rate": "Sample rate in Hz (empty = device default)",
        "adv_mon": "Monitor output (part of name, empty = default)",
        "adv_loop": "System sound output (part of name, empty = default)",
        "adv_prompt": "Number to change (Enter = back): ",
        "adv_value": "New value: ",
        "adv_bad": "Invalid value.",
        "on": "on",
        "off": "off",
    },
}


def t(key, **kw):
    text = STRINGS.get(LANG, {}).get(key)
    if text is None:
        text = STRINGS["en"][key]
    return text.format(**kw) if kw else text


# ---------------------------------------------------------------- Helfer

def find_ffmpeg():
    for cand in FFMPEG_CANDIDATES:
        if os.path.isfile(cand):
            return cand
        p = shutil.which(cand)
        if p:
            return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def load_sd():
    try:
        import numpy as np
    except ImportError:
        sys.exit(t("numpy_missing"))
    try:
        import sounddevice as sd
    except ImportError:
        sys.exit(t("sd_missing"))
    return sd, np


def load_loopback():
    """PyAudioWPatch (WASAPI-Loopback fuer Windows) oder None."""
    try:
        import pyaudiowpatch
        return pyaudiowpatch
    except ImportError:
        return None


def find_loopback(pa_module, want=None):
    p = pa_module.PyAudio()
    try:
        host = p.get_host_api_info_by_type(pa_module.paWASAPI)
        speakers = p.get_device_info_by_index(host["defaultOutputDevice"])
        loopbacks = list(p.get_loopback_device_info_generator())
    except Exception as exc:
        p.terminate()
        sys.exit(t("loopback_unavail", exc=exc))
    if not loopbacks:
        p.terminate()
        sys.exit(t("loopback_none"))
    key = (want or speakers["name"]).lower()
    hits = [d for d in loopbacks if key in d["name"].lower()]
    if not hits and not want:
        hits = loopbacks[:1]
    if not hits:
        p.terminate()
        sys.exit(t("loopback_name_miss", want=want, names=", ".join(d["name"] for d in loopbacks)))
    return p, hits[0]


class LoopbackSource:
    """Mitschnitt des Ausgangs ueber PyAudioWPatch; ruft den gleichen callback wie sounddevice auf."""

    def __init__(self, pa_module, np, p, dev, callback):
        self.pa, self.np, self.p, self.dev, self.callback = pa_module, np, p, dev, callback
        self.channels = int(dev["maxInputChannels"])
        self.out_channels = min(2, self.channels)     # Surround: vorne links/rechts reichen
        self.rate = int(dev["defaultSampleRate"])
        self.stream = None

    def __enter__(self):
        def stream_callback(in_data, frame_count, time_info, status):
            samples = self.np.frombuffer(in_data, dtype=self.np.int16).reshape(-1, self.channels)
            self.callback(self.np.ascontiguousarray(samples[:, :self.out_channels]), frame_count, time_info, status)
            return (None, self.pa.paContinue)

        self.stream = self.p.open(format=self.pa.paInt16, channels=self.channels, rate=self.rate,
                                  frames_per_buffer=1024, input=True,
                                  input_device_index=self.dev["index"], stream_callback=stream_callback)
        return self

    def __exit__(self, *exc):
        try:
            self.stream.stop_stream()
            self.stream.close()
        finally:
            self.p.terminate()


def load_config():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_config(**values):
    config = load_config()
    config.update(values)
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def to_db(peak):
    return 20.0 * math.log10(max(peak / FULL_SCALE, 1e-9))


def run_ffmpeg(ffmpeg, args, quiet=False):
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error" if quiet else "warning", "-y"] + args
    if not quiet:
        print(t("ffmpeg_cmd"), " ".join(cmd))
    try:
        return subprocess.call(cmd)
    except KeyboardInterrupt:
        return 0  # ffmpeg schreibt den Header fertig


# ---------------------------------------------------------------- Geraete

def is_headset_mic(d):
    name = d["name"].lower()
    if any(k in name for k in HEADSET_NAME_HINTS):
        return True
    channels = int(d["max_input_channels"])
    if channels == 1 and int(d["default_samplerate"]) <= 16000:
        return True
    return channels == 1 and any(k in name for k in HEADSET_WORDS)


def usable(sd, index, d):
    try:
        sd.check_input_settings(device=index, channels=min(2, int(d["max_input_channels"])),
                                samplerate=int(d["default_samplerate"]), dtype="int16")
        return True
    except Exception:
        return False


def capture_devices(sd, allow_headset=False):
    out, seen = [], set()
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] < 1:
            continue
        if not allow_headset and is_headset_mic(d):
            continue
        if not usable(sd, i, d):
            continue
        key = d["name"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append((i, d))
    return out


def host_name(sd, d):
    try:
        return sd.query_hostapis(d["hostapi"])["name"]
    except Exception:
        return "?"


def device_score(name, out_name):
    n = name.lower()
    s = difflib.SequenceMatcher(None, out_name.lower(), n).ratio() if out_name else 0.0
    if any(k in n for k in LOOPBACK_HINTS):
        s += 0.6
    if "output" in n or "stereo input" in n:
        s += 0.3
    if any(k in n for k in MIC_HINTS):
        s -= 0.6
    return s


def default_output_name(sd):
    try:
        return sd.query_devices(kind="output")["name"]
    except Exception:
        return ""


def choose_source(sd, want=None, allow_headset=False, loopback_ok=False):
    devs = capture_devices(sd, allow_headset)
    if want:
        w = want.lower()
        hits = [(i, d) for i, d in devs if w in d["name"].lower()]
        if not hits:
            hint = ""
            if any(w in d["name"].lower() for d in sd.query_devices() if d["max_input_channels"] > 0):
                hint = t("dev_hint_locked")
            sys.exit(t("dev_not_found", want=want, hint=hint))
        return "device", hits[0]
    if not devs and not loopback_ok:
        sys.exit(t("no_devices"))

    out_name = default_output_name(sd)
    scores = [device_score(d["name"], out_name) for _, d in devs]
    best = max(range(len(devs)), key=lambda n: scores[n]) if devs else None
    if not sys.stdin.isatty():
        return ("loopback", None) if loopback_ok else ("device", devs[best])

    config = load_config()
    last = config.get("device", "")
    default = 0 if loopback_ok else next((n for n, (_, d) in enumerate(devs) if d["name"] == last), best) + 1
    print(t("choose_title"))
    if loopback_ok:
        print(t("choose_loopback"))
    else:
        print(t("choose_tip"))
    for n, (i, d) in enumerate(devs, 1):
        mark = t("last_used") if d["name"] == last else ""
        print(f" {n:>2}) {d['name'][:54]:<54} ({host_name(sd, d)}, "
              f"{int(d['default_samplerate'])} Hz, {d['max_input_channels']} ch){mark}")
    while True:
        answer = input(t("choose_prompt", default=default)).strip()
        n = default if not answer else (int(answer) if answer.isdigit() else -1)
        if n == 0 and loopback_ok:
            return "loopback", None
        if 1 <= n <= len(devs):
            return "device", devs[n - 1]
        print(t("choose_invalid"))


def meter(sd, np, allow_headset=False):
    devs = capture_devices(sd, allow_headset)
    levels, opened = {}, []

    def make_cb(idx):
        def cb(ind, frames, ti, status):
            levels[idx] = float(np.sqrt(np.mean(ind ** 2))) if ind.size else 0.0
        return cb

    print(t("meter_open"))
    for i, d in devs:
        try:
            st = sd.InputStream(samplerate=int(d["default_samplerate"]), device=i,
                                channels=min(2, int(d["max_input_channels"])),
                                dtype="float32", callback=make_cb(i))
            st.start()
            opened.append((i, d, st))
        except Exception:
            pass

    print(t("meter_running"))
    try:
        while True:
            sd.sleep(700)
            print("-" * 72)
            for i, d, _ in opened:
                db = 20.0 * math.log10(max(levels.get(i, 0.0), 1e-9))
                bar = "#" * min(40, int(max(0, (db + 60) / 1.5)))
                flag = t("meter_hit") if db > -45 else ""
                print(f"[{i:>3}] {d['name'][:44]:<44} {db:7.1f} dB {bar}{flag}")
    except KeyboardInterrupt:
        print()
    finally:
        for _, _, st in opened:
            try:
                st.stop()
                st.close()
            except Exception:
                pass


def list_devices(sd):
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            tag = t("locked_tag") if is_headset_mic(d) else ""
            print(f"[{i:>3}] {d['name']}  ({host_name(sd, d)}, "
                  f"{int(d['default_samplerate'])} Hz, {d['max_input_channels']} ch){tag}")


# ---------------------------------------------------------------- Mithoeren

class Monitor:
    def __init__(self, sd, np, device, samplerate, channels):
        self.np, self.channels = np, channels
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.limit = samplerate * channels * 2
        self.stream = sd.OutputStream(samplerate=samplerate, device=device, channels=channels,
                                      dtype="int16", callback=self._callback)

    def feed(self, raw):
        with self.lock:
            self.buf += raw
            if len(self.buf) > self.limit:
                del self.buf[:len(self.buf) - self.limit]

    def _callback(self, outdata, frames, time_info, status):
        need = frames * self.channels * 2
        with self.lock:
            chunk = bytes(self.buf[:need])
            del self.buf[:need]
        if len(chunk) < need:
            chunk += b"\0" * (need - len(chunk))
        outdata[:] = self.np.frombuffer(chunk, dtype=self.np.int16).reshape(-1, self.channels)

    def start(self):
        self.stream.start()

    def close(self):
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass


def pick_monitor_output(sd, want):
    devices = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] > 0]
    if want and want is not True:
        hits = [(i, d) for i, d in devices if want.lower() in d["name"].lower()]
        if not hits:
            sys.exit(t("monitor_nodev", want=want))
        index, dev = hits[0]
    else:
        try:
            dev = sd.query_devices(kind="output")
            index = next(i for i, d in devices if d["name"] == dev["name"])
        except Exception:
            sys.exit(t("monitor_nodefault"))
    if any(k in dev["name"].lower() for k in HEADSET_NAME_HINTS):
        sys.exit(t("monitor_hf"))
    return index, dev


# ---------------------------------------------------------------- Aufnahme

def format_clock(seconds):
    seconds = int(seconds)
    return f"{seconds // 3600:d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60:02d}:{seconds % 60:02d}"


def record_device(sd, np, device_index, samplerate, channels, out_wav, monitor=None, source=None):
    q = queue.Queue()
    warned = threading.Event()
    lock = threading.Lock()
    stats = {"peak": 0, "clips": 0, "frames": 0, "max_peak": 0, "total_clips": 0}

    def callback(indata, frames, time_info, status):
        if status and not warned.is_set():
            warned.set()
            print(t("rec_status"), status, file=sys.stderr)
        raw = indata.tobytes()
        q.put(raw)
        if monitor is not None:
            monitor.feed(raw)
        magnitude = np.abs(indata.astype(np.int32))
        peak = int(magnitude.max()) if magnitude.size else 0
        clips = int(np.count_nonzero(magnitude >= CLIP_LEVEL))
        with lock:
            stats["peak"] = max(stats["peak"], peak)
            stats["max_peak"] = max(stats["max_peak"], peak)
            stats["clips"] += clips
            stats["total_clips"] += clips
            stats["frames"] += frames

    wf = wave.open(out_wav, "wb")
    wf.setnchannels(channels)
    wf.setsampwidth(2)
    wf.setframerate(samplerate)

    done = threading.Event()

    def writer():
        while True:
            try:
                chunk = q.get(timeout=0.2)
            except queue.Empty:
                if done.is_set():
                    break
                continue
            wf.writeframes(chunk)

    def display():
        while not done.wait(0.25):
            with lock:
                peak, clips, frames = stats["peak"], stats["clips"], stats["frames"]
                stats["peak"], stats["clips"] = 0, 0
            db = to_db(peak)
            bar = "#" * min(30, int(max(0, (db + 60) / 2)))
            flag = t("rec_over") if clips else ""
            sys.stdout.write(f"\r  {format_clock(frames / samplerate)}  [{bar:<30}] {db:6.1f} dB{flag:<40}")
            sys.stdout.flush()

    threads = [threading.Thread(target=writer, daemon=True), threading.Thread(target=display, daemon=True)]
    for th in threads:
        th.start()

    try:
        if monitor is not None:
            monitor.start()
        stream = source(callback) if source else sd.InputStream(
            samplerate=samplerate, device=device_index, channels=channels, dtype="int16",
            blocksize=0, callback=callback)
        with stream:
            print(t("rec_running"))
            try:
                input()
            except KeyboardInterrupt:
                print()
    finally:
        done.set()
        for th in threads:
            th.join(timeout=3)
        if monitor is not None:
            monitor.close()
        wf.close()
        if not stats["frames"] and os.path.exists(out_wav):
            os.remove(out_wav)

    print(t("rec_saved", path=out_wav))
    seconds = stats["frames"] / samplerate if samplerate else 0
    print(t("rec_stats", dur=format_clock(seconds), peak=to_db(stats["max_peak"]), clips=stats["total_clips"]))
    stats["silent"] = bool(stats["frames"]) and to_db(stats["max_peak"]) < SILENT_DB
    if stats["silent"]:
        print(t("rec_silent"))
    elif stats["total_clips"]:
        print(t("rec_clipped"))
    elif stats["frames"] and to_db(stats["max_peak"]) < -20:
        print(t("rec_quiet"))
    return stats


# ---------------------------------------------------------------- Nachbearbeitung

def encode_args(fmt, src):
    if fmt == "wav":
        return ["-i", src, "-vn", "-c:a", "pcm_s16le"]
    if fmt == "flac":
        return ["-i", src, "-vn", "-c:a", "flac"]
    return ["-i", src, "-vn", "-c:a", "libmp3lame", "-b:a", "320k"]


def wav_seconds(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def detect_peak_db(ffmpeg, path):
    result = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", path, "-af", "volumedetect",
                             "-f", "null", "-"], capture_output=True, text=True)
    match = re.search(r"max_volume:\s*(-?[\d.]+) dB", result.stderr)
    return float(match.group(1)) if match else None


def normalize_peak(ffmpeg, src, dst, target_db=-1.0):
    peak = detect_peak_db(ffmpeg, src)
    gain = 0.0 if peak is None else target_db - peak
    if gain < 0.1:
        print(t("norm_skip", peak=peak))
        return src
    print(t("norm_gain", gain=gain))
    run_ffmpeg(ffmpeg, ["-i", src, "-af", f"volume={gain:.2f}dB", "-c:a", "pcm_s16le", dst], quiet=True)
    return dst if os.path.isfile(dst) else src


def find_tracks(ffmpeg, path, silence_db=-50.0, silence_sec=2.0, min_track=5.0):
    total = wav_seconds(path)
    result = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", path, "-af",
                             f"silencedetect=noise={silence_db}dB:d={silence_sec}", "-f", "null", "-"],
                            capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", result.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", result.stderr)]
    silences = []
    for n, start in enumerate(starts):
        silences.append((max(0.0, start), ends[n] if n < len(ends) else total))
    tracks, cursor = [], 0.0
    pad = 0.4
    for start, end in silences:
        if start - cursor >= min_track:
            tracks.append((max(0.0, cursor - pad), min(total, start + pad)))
        cursor = max(cursor, end)
    if total - cursor >= min_track:
        tracks.append((max(0.0, cursor - pad), total))
    return tracks


def finish(ffmpeg, wav, out, fmt, norm=False, split=False, silence_db=-50.0, silence_sec=2.0,
           keep_wav=False):
    source, extras = wav, []
    if norm:
        normalized = os.path.splitext(wav)[0] + "_norm.wav"
        source = normalize_peak(ffmpeg, wav, normalized)
        if source != wav:
            extras.append(source)
    results = []
    if split:
        tracks = find_tracks(ffmpeg, source, silence_db, silence_sec)
        if not tracks:
            print(t("split_none"))
        base = os.path.splitext(out)[0]
        for n, (start, end) in enumerate(tracks, 1):
            target = f"{base}_{n:02d}.{fmt}"
            args = ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}"] + encode_args(fmt, source) + [target]
            run_ffmpeg(ffmpeg, args, quiet=True)
            results.append(target)
            print(t("split_track", n=n, start=format_clock(start), end=format_clock(end), target=target))
    if not results:
        if fmt == "wav" and source == wav and os.path.abspath(wav) == os.path.abspath(out):
            results = [out]
        else:
            run_ffmpeg(ffmpeg, encode_args(fmt, source) + [out])
            results = [out]
    keep = {os.path.abspath(r) for r in results}
    for temp in [wav] + extras:
        if os.path.abspath(temp) not in keep and (temp != wav or not keep_wav):
            try:
                os.remove(temp)
            except OSError:
                pass
    return results


# ---------------------------------------------------------------- CLI

def build_parser():
    ap = argparse.ArgumentParser(description=t("desc"))
    ap.add_argument("--en", action="store_true", help=t("h_en"))
    ap.add_argument("--meter", action="store_true", help=t("h_meter"))
    ap.add_argument("--device", help=t("h_device"))
    ap.add_argument("--loopback", nargs="?", const=True, default=None, metavar="OUTPUT", help=t("h_loopback"))
    ap.add_argument("--allow-headset", action="store_true", help=t("h_headset"))
    ap.add_argument("--monitor", nargs="?", const=True, metavar="OUTPUT", help=t("h_monitor"))
    ap.add_argument("--split", action="store_true", help=t("h_split"))
    ap.add_argument("--silence-db", type=float, default=-50.0, help=t("h_silence_db"))
    ap.add_argument("--silence-sec", type=float, default=2.0, help=t("h_silence_sec"))
    ap.add_argument("--norm", action="store_true", help=t("h_norm"))
    ap.add_argument("--keep-wav", action="store_true", help=t("h_keep"))
    ap.add_argument("--url", help=t("h_url"))
    ap.add_argument("--copy", action="store_true", help=t("h_copy"))
    ap.add_argument("--mp3", action="store_true", help=t("h_mp3"))
    ap.add_argument("--flac", action="store_true", help=t("h_flac"))
    ap.add_argument("--out", help=t("h_out"))
    ap.add_argument("--rate", type=int, help=t("h_rate"))
    ap.add_argument("--list", action="store_true", help=t("h_list"))
    return ap


def run(args):
    fmt = "flac" if args.flac else ("mp3" if args.mp3 else "wav")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = args.out or f"aufnahme_{stamp}.{fmt}"
    ffmpeg = find_ffmpeg()

    if args.url:
        if not ffmpeg:
            sys.exit(t("no_ffmpeg_url"))
        if args.copy and not args.out:
            out = f"aufnahme_{stamp}.mp3"
        ff_args = (["-i", args.url, "-vn", "-c:a", "copy"] if args.copy
                   else encode_args(fmt, args.url))
        print(t("url_rec", url=args.url))
        rc = run_ffmpeg(ffmpeg, ff_args + [out])
        print(t("url_done", out=out) if rc == 0 else t("url_rc", rc=rc))
        return

    sd, np = load_sd()
    pa_module = load_loopback()

    if args.list:
        list_devices(sd)
        return
    if args.meter:
        meter(sd, np, args.allow_headset)
        return

    needs_ffmpeg = fmt != "wav" or args.split or args.norm
    if needs_ffmpeg and not ffmpeg:
        sys.exit(t("no_ffmpeg"))
    wav = out if (fmt == "wav" and not args.split and not args.norm) else f"aufnahme_{stamp}.wav"
    interactive = sys.stdin.isatty() and not args.device and args.loopback is None

    while True:
        if args.loopback is not None:
            if pa_module is None:
                sys.exit(t("no_pa"))
            kind = "loopback"
        else:
            kind, picked = choose_source(sd, args.device, args.allow_headset, pa_module is not None)

        monitor, source_factory, idx, dev = None, None, None, None
        if kind == "loopback":
            p, ldev = find_loopback(pa_module, args.loopback if isinstance(args.loopback, str) else None)
            channels, rate = min(2, int(ldev["maxInputChannels"])), int(ldev["defaultSampleRate"])
            source_factory = lambda cb, p=p, ldev=ldev: LoopbackSource(pa_module, np, p, ldev, cb)
            print(t("src_loopback", name=ldev["name"], rate=rate, ch=channels))
            print(t("src_loopback_info"))
            if args.monitor:
                print(t("monitor_unneeded"))
        else:
            idx, dev = picked
            print(t("src_device", idx=idx, name=dev["name"], host=host_name(sd, dev)))
            if is_headset_mic(dev):
                print(t("headset_warn"))
            out_name = default_output_name(sd).lower()
            if "stereomix" in dev["name"].lower() and any(
                    k in out_name for k in ("kopfh", "headset", "jbl", "bluetooth", "bts")):
                print(t("stereomix_hint"))
            channels = min(2, int(dev["max_input_channels"]))
            rate = args.rate or int(dev["default_samplerate"])
            if args.monitor:
                out_index, out_dev = pick_monitor_output(sd, args.monitor)
                print(t("monitor_via", idx=out_index, name=out_dev["name"]))
                monitor = Monitor(sd, np, out_index, rate, channels)

        try:
            stats = record_device(sd, np, idx, rate, channels, wav, monitor, source_factory)
        except sd.PortAudioError as exc:
            print(t("open_fail", exc=exc))
            if interactive:
                print(t("pick_other"))
                continue
            sys.exit(1)
        break

    if stats["silent"]:
        print(t("silent_keep", wav=wav))
        return
    save_config(device=dev["name"] if kind == "device" else "", source=kind)
    if needs_ffmpeg:
        results = finish(ffmpeg, wav, out, fmt, args.norm, args.split,
                         args.silence_db, args.silence_sec, args.keep_wav)
        for path in results:
            print(t("rec_saved", path=path).lstrip("\n"))


# ---------------------------------------------------------------- Menue

def ask_yes_no(key, default=False):
    hint = t("yn_no") if not default else t("yn")
    while True:
        answer = input(f"{t(key)} [{hint}]: ").strip().lower()
        if not answer:
            return default
        if answer in t("yes_words"):
            return True
        if answer in t("no_words"):
            return False


def ask_format(args):
    answer = input(t("ask_format")).strip()
    args.flac, args.mp3 = answer in ("", "1"), answer == "2"


def ask_out(args):
    name = input(t("ask_out")).strip()
    if not name:
        return
    if not os.path.splitext(name)[1]:
        ext = "flac" if args.flac else ("mp3" if args.mp3 or args.copy else "wav")
        name = f"{name}.{ext}"
    args.out = name


def new_advanced():
    return {"allow_headset": False, "keep_wav": False, "silence_db": -50.0, "silence_sec": 2.0,
            "rate": None, "monitor_dev": None, "loopback_dev": None}


def advanced_menu(adv):
    toggles = {"1": "allow_headset", "2": "keep_wav"}
    numbers = {"3": ("silence_db", float), "4": ("silence_sec", float), "5": ("rate", int)}
    texts = {"6": "monitor_dev", "7": "loopback_dev"}
    labels = {"allow_headset": "adv_headset", "keep_wav": "adv_keep", "silence_db": "adv_sdb",
              "silence_sec": "adv_ssec", "rate": "adv_rate", "monitor_dev": "adv_mon",
              "loopback_dev": "adv_loop"}
    order = ["allow_headset", "keep_wav", "silence_db", "silence_sec", "rate", "monitor_dev", "loopback_dev"]
    while True:
        print(t("adv_title"))
        for n, key in enumerate(order, 1):
            value = adv[key]
            shown = (t("on") if value else t("off")) if isinstance(value, bool) else ("-" if value is None else value)
            print(f" {n}) {t(labels[key])}: {shown}")
        choice = input(t("adv_prompt")).strip()
        if choice in ("", "0"):
            return
        if choice in toggles:
            adv[toggles[choice]] = not adv[toggles[choice]]
        elif choice in numbers:
            key, cast = numbers[choice]
            raw = input(t("adv_value")).strip()
            if not raw and key == "rate":
                adv[key] = None
                continue
            try:
                adv[key] = cast(raw)
            except ValueError:
                print(t("adv_bad"))
        elif choice in texts:
            adv[texts[choice]] = input(t("adv_value")).strip() or None


def apply_advanced(args, adv):
    args.allow_headset = adv["allow_headset"]
    args.keep_wav = adv["keep_wav"]
    args.silence_db = adv["silence_db"]
    args.silence_sec = adv["silence_sec"]
    args.rate = adv["rate"]
    if args.monitor is True and adv["monitor_dev"]:
        args.monitor = adv["monitor_dev"]
    if args.loopback is True and adv["loopback_dev"]:
        args.loopback = adv["loopback_dev"]


def menu():
    global LANG
    adv = new_advanced()
    while True:
        print(t("menu_title"))
        for key in ("m_tape", "m_system", "m_url", "m_meter", "m_list", "m_lang", "m_adv", "m_quit"):
            print(t(key))
        try:
            choice = input(t("menu_prompt")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if choice == "0":
            print(t("menu_bye"))
            return
        if choice == "6":
            LANG = "en" if LANG == "de" else "de"
            continue
        if choice == "7":
            advanced_menu(adv)
            continue
        if choice not in {"1", "2", "3", "4", "5"}:
            print(t("menu_invalid"))
            continue

        args = build_parser().parse_args([])
        try:
            if choice == "1":
                ask_format(args)
                args.split = ask_yes_no("ask_split", True)
                args.norm = ask_yes_no("ask_norm", False)
                args.monitor = True if ask_yes_no("ask_monitor", False) else None
                ask_out(args)
            elif choice == "2":
                if load_loopback() is None:
                    print(t("menu_no_pa"))
                    continue
                args.loopback = True
                ask_format(args)
                args.split = ask_yes_no("ask_split", False)
                args.norm = ask_yes_no("ask_norm", False)
                ask_out(args)
            elif choice == "3":
                args.url = input(t("ask_url")).strip()
                if not args.url:
                    continue
                args.copy = ask_yes_no("ask_copy", False)
                if not args.copy:
                    ask_format(args)
                ask_out(args)
            elif choice == "4":
                args.meter = True
            elif choice == "5":
                args.list = True
            apply_advanced(args, adv)
            run(args)
        except SystemExit as exc:
            if isinstance(exc.code, str):
                print(exc.code)
        except (EOFError, KeyboardInterrupt):
            print()
        print(t("menu_back"))


def main(argv=None):
    global LANG
    argv = sys.argv[1:] if argv is None else argv
    if "--en" in argv:
        LANG = "en"
    args = build_parser().parse_args(argv)
    if not argv and sys.stdin.isatty():
        menu()
        return
    run(args)


if __name__ == "__main__":
    main()
