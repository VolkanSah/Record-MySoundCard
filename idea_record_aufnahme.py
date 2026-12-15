#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
record_aufnahme.py - Kassetten & Co. digitalisieren: nimmt von der Soundkarte auf.

Typischer Ablauf fuer Kassetten (Deck am Line-In der Soundkarte):
  python record_aufnahme.py --monitor --split --flac
    1. Quelle per Nummer waehlen (Line-In / "Stereomix" / Mikrofon der Soundkarte)
    2. Pegel am Windows-Eingang so einstellen, dass die Anzeige nie "UEBERSTEUERT" meldet
    3. Mit --monitor hoerst du im Kopfhoerer mit (Nachbarn schlafen :)
    4. Enter = Aufnahme beenden; --split schneidet an den Pausen in einzelne Titel

WICHTIG (Bluetooth): Mikrofone von Bluetooth-Kopfhoerern werden NIE geoeffnet.
Sobald ein Programm das Headset-Mikro oeffnet, schaltet Windows den Kopfhoerer auf das
Telefon-Profil (mono, 8-16 kHz) und der Ton wird stumpf. Diese Geraete sind gesperrt
(Ausnahme nur mit --allow-headset). Mithoeren ueber Bluetooth-Ausgang ist unkritisch.

Systemton aufnehmen (auch wenn die Musik ueber Bluetooth laeuft):
  pip install PyAudioWPatch
  python record_aufnahme.py --loopback        # Standard-Ausgang (z.B. BTS) passiv mitschneiden
  Kein Mikrofon, kein Profilwechsel, der Ton bleibt wie er ist.

Weitere Modi:
  --meter           zeigt live, welches Geraet ein Signal sieht (erster Schritt!)
  --list            alle Aufnahmegeraete anzeigen
  --device NAME     Quelle direkt waehlen (Namensteil), sonst Auswahl per Nummer
  --url URL         Stream-URL aufnehmen (--copy = bitgenau)
  --mp3 / --flac    Ergebnis umwandeln (nicht in Echtzeit)
  --norm            Lautstaerke auf -1 dB Spitze anheben
  --keep-wav        WAV-Original behalten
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
# Namen, die auf "was ich hoere"-Aufnahmen hinweisen
LOOPBACK_HINTS = ["stereomix", "stereo mix", "what u hear", "loopback", "stereo input"]
# Namen, die auf ein Mikrofon hinweisen (NICHT das Musiksignal!)
MIC_HINTS = ["mikrofon", "microphone", "mic input", "hands-free", "hands free",
             "bthhfenum", "headset", "input ("]
# Bluetooth-Headset-Mikrofone: oeffnen schaltet den Kopfhoerer auf Telefonqualitaet
HEADSET_NAME_HINTS = ("bthhfenum", "hands-free", "hands free", "freisprech")
HEADSET_WORDS = ("kopfh", "headset", "headphone")
FULL_SCALE = 32768.0
CLIP_LEVEL = 32700            # ab hier gilt ein Sample als uebersteuert (ca. 0 dB)
SILENT_DB = -50.0             # lauteste Stelle darunter = es kam kein Signal an (nur Rauschen)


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
        sys.exit("numpy fehlt  ->  pip install numpy")
    try:
        import sounddevice as sd
    except ImportError:
        sys.exit("sounddevice fehlt  ->  pip install sounddevice")
    return sd, np


def load_loopback():
    """PyAudioWPatch (WASAPI-Loopback fuer Windows) oder None."""
    try:
        import pyaudiowpatch
        return pyaudiowpatch
    except ImportError:
        return None


def find_loopback(pa_module, want=None):
    """Loopback-Geraet des Standard-Ausgangs (oder per Namensteil). -> (PyAudio-Objekt, Geraeteinfo)"""
    p = pa_module.PyAudio()
    try:
        host = p.get_host_api_info_by_type(pa_module.paWASAPI)
        speakers = p.get_device_info_by_index(host["defaultOutputDevice"])
        loopbacks = list(p.get_loopback_device_info_generator())
    except Exception as exc:
        p.terminate()
        sys.exit(f"WASAPI-Loopback nicht verfuegbar: {exc}")
    if not loopbacks:
        p.terminate()
        sys.exit("Kein Loopback-Geraet gefunden (nur unter Windows mit WASAPI).")
    key = (want or speakers["name"]).lower()
    hits = [d for d in loopbacks if key in d["name"].lower()]
    if not hits and not want:
        hits = loopbacks[:1]
    if not hits:
        p.terminate()
        sys.exit(f"Kein Loopback mit '{want}' im Namen. Vorhanden: " + ", ".join(d["name"] for d in loopbacks))
    return p, hits[0]


class LoopbackSource:
    """Mitschnitt des Ausgangs ueber PyAudioWPatch; ruft den gleichen callback wie sounddevice auf."""

    def __init__(self, pa_module, np, p, dev, callback):
        self.pa, self.np, self.p, self.dev, self.callback = pa_module, np, p, dev, callback
        self.channels = int(dev["maxInputChannels"])
        self.out_channels = min(2, self.channels)     # Surround-Ausgaenge: vorne links/rechts reichen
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
        print("ffmpeg:", " ".join(cmd))
    try:
        return subprocess.call(cmd)
    except KeyboardInterrupt:
        return 0  # ffmpeg schreibt den Header fertig


# ---------------------------------------------------------------- Geraete

def is_headset_mic(d):
    """True fuer Bluetooth-/Headset-Mikrofone (Hands-Free-Profil)."""
    name = d["name"].lower()
    if any(k in name for k in HEADSET_NAME_HINTS):
        return True
    channels = int(d["max_input_channels"])
    if channels == 1 and int(d["default_samplerate"]) <= 16000:
        return True
    return channels == 1 and any(k in name for k in HEADSET_WORDS)


def usable(sd, index, d):
    """Prueft ohne Oeffnen, ob PortAudio das Geraet als Eingang akzeptiert (Ausgaenge wie
    'PC-Lautsprecher' unter WDM-KS erscheinen als Eingang, lassen sich aber nicht oeffnen)."""
    try:
        sd.check_input_settings(device=index, channels=min(2, int(d["max_input_channels"])),
                                samplerate=int(d["default_samplerate"]), dtype="int16")
        return True
    except Exception:
        return False


def capture_devices(sd, allow_headset=False):
    """Alle nutzbaren Aufnahmegeraete, Duplikate bereinigt, Headset-Mikros ausgeschlossen."""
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
    """Wie gut passt dieses Geraet als 'was ich hoere'-Quelle zum Ausgang?"""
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
    """-> ('loopback', None) oder ('device', (index, info)). Ohne Argumente und mit PyAudioWPatch
    ist der Standard der Systemton: alles, was Windows abspielt, egal ueber welchen Ausgang."""
    devs = capture_devices(sd, allow_headset)
    if want:
        w = want.lower()
        hits = [(i, d) for i, d in devs if w in d["name"].lower()]
        if not hits:
            hint = ""
            if any(w in d["name"].lower() for d in sd.query_devices() if d["max_input_channels"] > 0):
                hint = "  (nicht nutzbar oder Bluetooth-Headset-Mikro: gesperrt, siehe --allow-headset)"
            sys.exit(f"Kein Geraet mit '{want}' im Namen.{hint}  --list / --meter nutzen.")
        return "device", hits[0]
    if not devs and not loopback_ok:
        sys.exit("Keine Aufnahmegeraete gefunden (Bluetooth-Headset-Mikros sind gesperrt).")

    out_name = default_output_name(sd)
    scores = [device_score(d["name"], out_name) for _, d in devs]
    best = max(range(len(devs)), key=lambda n: scores[n]) if devs else None
    if not sys.stdin.isatty():
        return ("loopback", None) if loopback_ok else ("device", devs[best])

    config = load_config()
    last = config.get("device", "")
    default = 0 if loopback_ok else next((n for n, (_, d) in enumerate(devs) if d["name"] == last), best) + 1
    print("Aufnahmequelle waehlen (Bluetooth-Headset-Mikros sind gesperrt: sie machen den Ton stumpf):")
    if loopback_ok:
        print("  0) SYSTEMTON: alles, was Windows abspielt, egal ob Boxen, Kopfhoerer, Bluetooth oder WLAN")
    else:
        print("  Tipp: pip install PyAudioWPatch  ->  dann gibt es 'Systemton' (nimmt Windows-Audio unabhaengig vom Ausgang auf)")
    for n, (i, d) in enumerate(devs, 1):
        mark = "   <- zuletzt benutzt" if d["name"] == last else ""
        print(f" {n:>2}) {d['name'][:54]:<54} ({host_name(sd, d)}, "
              f"{int(d['default_samplerate'])} Hz, {d['max_input_channels']} ch){mark}")
    while True:
        answer = input(f"Nummer waehlen [{default}]: ").strip()
        n = default if not answer else (int(answer) if answer.isdigit() else -1)
        if n == 0 and loopback_ok:
            return "loopback", None
        if 1 <= n <= len(devs):
            return "device", devs[n - 1]
        print("Bitte eine Nummer aus der Liste eingeben.")


def meter(sd, np, allow_headset=False):
    """Live-Pegel aller (sicheren) Aufnahmegeraete: zeigt, welches Geraet Signal sieht."""
    devs = capture_devices(sd, allow_headset)
    levels, opened = {}, []

    def make_cb(idx):
        def cb(ind, frames, ti, status):
            levels[idx] = float(np.sqrt(np.mean(ind ** 2))) if ind.size else 0.0
        return cb

    print("Oeffne Geraete (Bluetooth-Headset-Mikros werden bewusst nicht geoeffnet) ...")
    for i, d in devs:
        try:
            st = sd.InputStream(samplerate=int(d["default_samplerate"]), device=i,
                                channels=min(2, int(d["max_input_channels"])),
                                dtype="float32", callback=make_cb(i))
            st.start()
            opened.append((i, d, st))
        except Exception:
            pass  # Geraet gerade nicht nutzbar -> ueberspringen

    print("\nMeter laeuft - jetzt Kassette/Musik abspielen!  (Strg+C zum Beenden)\n")
    try:
        while True:
            sd.sleep(700)
            print("-" * 72)
            for i, d, _ in opened:
                db = 20.0 * math.log10(max(levels.get(i, 0.0), 1e-9))
                bar = "#" * min(40, int(max(0, (db + 60) / 1.5)))
                flag = "   <<< HIER KOMMT SIGNAL AN" if db > -45 else ""
                print(f"[{i:>3}] {d['name'][:44]:<44} {db:7.1f} dB {bar}{flag}")
    except KeyboardInterrupt:
        print()
    finally:
        for _, _, st in opened:        # sonst bleiben die Geraete bis zum Programmende offen
            try:
                st.stop()
                st.close()
            except Exception:
                pass


def list_devices(sd):
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            tag = "   [gesperrt: Bluetooth-Headset-Mikro]" if is_headset_mic(d) else ""
            print(f"[{i:>3}] {d['name']}  ({host_name(sd, d)}, "
                  f"{int(d['default_samplerate'])} Hz, {d['max_input_channels']} ch){tag}")


# ---------------------------------------------------------------- Mithoeren

class Monitor:
    """Spielt das Eingangssignal live auf einem Ausgang mit (Kopfhoerer). Nur Ausgabe,
    das Headset-Mikro wird nie geoeffnet."""

    def __init__(self, sd, np, device, samplerate, channels):
        self.np, self.channels = np, channels
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.limit = samplerate * channels * 2          # max. 1 s Puffer: Latenz waechst nie weiter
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
    """Ausgabegeraet fuers Mithoeren: Standard-Ausgang oder per Namensteil. Hands-Free-Ausgaenge
    sind tabu (gleiche Telefon-Umschaltung)."""
    devices = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] > 0]
    if want and want is not True:
        hits = [(i, d) for i, d in devices if want.lower() in d["name"].lower()]
        if not hits:
            sys.exit(f"Kein Ausgabegeraet mit '{want}' im Namen.")
        index, dev = hits[0]
    else:
        try:
            dev = sd.query_devices(kind="output")
            index = next(i for i, d in devices if d["name"] == dev["name"])
        except Exception:
            sys.exit("Kein Standard-Ausgabegeraet gefunden.")
    if any(k in dev["name"].lower() for k in HEADSET_NAME_HINTS):
        sys.exit("Dieser Ausgang ist das Bluetooth-Telefonprofil (Hands-Free) und wuerde den Ton "
                 "stumpf machen. Bitte den normalen Kopfhoerer-Ausgang waehlen.")
    return index, dev


# ---------------------------------------------------------------- Aufnahme

def format_clock(seconds):
    seconds = int(seconds)
    return f"{seconds // 3600:d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60:02d}:{seconds % 60:02d}"


def record_device(sd, np, device_index, samplerate, channels, out_wav, monitor=None, source=None):
    """Nimmt auf, zeigt den Pegel live und meldet Uebersteuerung. Enter beendet."""
    q = queue.Queue()
    warned = threading.Event()
    lock = threading.Lock()
    stats = {"peak": 0, "clips": 0, "frames": 0, "max_peak": 0, "total_clips": 0}

    def callback(indata, frames, time_info, status):
        if status and not warned.is_set():
            warned.set()
            print("\nHinweis:", status, file=sys.stderr)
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
    wf.setsampwidth(2)  # int16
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
            flag = "  UEBERSTEUERT - Eingangspegel senken!" if clips else ""
            sys.stdout.write(f"\r  {format_clock(frames / samplerate)}  [{bar:<30}] {db:6.1f} dB{flag:<40}")
            sys.stdout.flush()

    threads = [threading.Thread(target=writer, daemon=True), threading.Thread(target=display, daemon=True)]
    for t in threads:
        t.start()

    try:
        if monitor is not None:
            monitor.start()
        stream = source(callback) if source else sd.InputStream(
            samplerate=samplerate, device=device_index, channels=channels, dtype="int16",
            blocksize=0, callback=callback)
        with stream:
            print("Aufnahme laeuft ... Enter druecken zum Stoppen.")
            try:
                input()
            except KeyboardInterrupt:
                print()
    finally:
        done.set()
        for t in threads:
            t.join(timeout=3)
        if monitor is not None:
            monitor.close()
        wf.close()
        if not stats["frames"] and os.path.exists(out_wav):
            os.remove(out_wav)          # Geraet liess sich nicht oeffnen: keine leere Datei zuruecklassen

    print(f"\nGespeichert: {out_wav}")
    seconds = stats["frames"] / samplerate if samplerate else 0
    print(f"Dauer {format_clock(seconds)}, hoechster Pegel {to_db(stats['max_peak']):.1f} dB, "
          f"uebersteuerte Samples: {stats['total_clips']}")
    stats["silent"] = bool(stats["frames"]) and to_db(stats["max_peak"]) < SILENT_DB
    if stats["silent"]:
        print("\n  *** DIE AUFNAHME IST STUMM: es kam kein Signal an, nur Rauschen. ***\n"
              "  Moegliche Ursachen: falsche Quelle gewaehlt (mit --meter pruefen, welches Geraet\n"
              "  beim Abspielen 'HIER KOMMT SIGNAL AN' zeigt), 'Stereomix' bei Kopfhoerer/Bluetooth-Ausgang,\n"
              "  Eingang in Windows stummgeschaltet oder Pegel ganz unten (Soundeinstellungen > Aufnahme).")
    elif stats["total_clips"]:
        print("  -> Es wurde uebersteuert (Knackser). Eingangspegel in Windows senken und neu aufnehmen.")
    elif stats["frames"] and to_db(stats["max_peak"]) < -20:
        print("  -> Sehr leise aufgenommen. Eingangspegel anheben oder --norm benutzen.")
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
    """Hoechster Pegel in dB laut ffmpeg (volumedetect), None wenn nicht lesbar."""
    result = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", path, "-af", "volumedetect",
                             "-f", "null", "-"], capture_output=True, text=True)
    match = re.search(r"max_volume:\s*(-?[\d.]+) dB", result.stderr)
    return float(match.group(1)) if match else None


def normalize_peak(ffmpeg, src, dst, target_db=-1.0):
    """Hebt die Aufnahme so an, dass der lauteste Punkt bei target_db liegt (nie absenken)."""
    peak = detect_peak_db(ffmpeg, src)
    gain = 0.0 if peak is None else target_db - peak
    if gain < 0.1:
        print(f"Normalisieren: nicht noetig (Spitze {peak} dB).")
        return src
    print(f"Normalisieren: +{gain:.1f} dB")
    run_ffmpeg(ffmpeg, ["-i", src, "-af", f"volume={gain:.2f}dB", "-c:a", "pcm_s16le", dst], quiet=True)
    return dst if os.path.isfile(dst) else src


def find_tracks(ffmpeg, path, silence_db=-50.0, silence_sec=2.0, min_track=5.0):
    """Titelgrenzen an Pausen: [(start, ende), ...] in Sekunden."""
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
    """WAV -> Zieldatei(en): optional normalisieren, an Pausen teilen, umwandeln."""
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
            print("Keine Pausen gefunden: Aufnahme bleibt eine Datei (--silence-db / --silence-sec anpassen).")
        base = os.path.splitext(out)[0]
        for n, (start, end) in enumerate(tracks, 1):
            target = f"{base}_{n:02d}.{fmt}"
            args = ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}"] + encode_args(fmt, source) + [target]
            run_ffmpeg(ffmpeg, args, quiet=True)
            results.append(target)
            print(f"  Titel {n:02d}: {format_clock(start)} - {format_clock(end)}  ->  {target}")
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kassetten & Co. von der Soundkarte aufnehmen.")
    ap.add_argument("--meter", action="store_true",
                    help="Live-Pegel aller Geraete: zeigt, wo Signal ankommt")
    ap.add_argument("--device", help="Quelle waehlen (Namensteil, z.B. 'line' oder 'stereomix')")
    ap.add_argument("--loopback", nargs="?", const=True, default=None, metavar="AUSGANG",
                    help="Systemton aufnehmen (alles, was Windows abspielt, egal ueber welchen Ausgang; "
                         "braucht PyAudioWPatch)")
    ap.add_argument("--allow-headset", action="store_true",
                    help="Bluetooth-Headset-Mikros trotzdem oeffnen (macht den Ton stumpf!)")
    ap.add_argument("--monitor", nargs="?", const=True, metavar="AUSGANG",
                    help="live im Kopfhoerer mithoeren (optional: Namensteil des Ausgangs)")
    ap.add_argument("--split", action="store_true", help="an Pausen in einzelne Titel teilen")
    ap.add_argument("--silence-db", type=float, default=-50.0, help="Pegel, unter dem Stille ist (Default -50)")
    ap.add_argument("--silence-sec", type=float, default=2.0, help="Mindestlaenge einer Pause (Default 2 s)")
    ap.add_argument("--norm", action="store_true", help="Spitze auf -1 dB anheben")
    ap.add_argument("--keep-wav", action="store_true", help="WAV-Original behalten")
    ap.add_argument("--url", help="Stream-URL direkt aufnehmen (statt Soundkarte)")
    ap.add_argument("--copy", action="store_true",
                    help="Stream unveraendert reinschreiben (bitgenau, nur mit --url)")
    ap.add_argument("--mp3", action="store_true", help="Ergebnis als MP3 320k")
    ap.add_argument("--flac", action="store_true", help="Ergebnis als FLAC (verlustfrei)")
    ap.add_argument("--out", help="Zieldatei (Default: aufnahme_<zeitstempel>.<fmt>)")
    ap.add_argument("--rate", type=int, help="Samplerate (Default: Geraete-Default)")
    ap.add_argument("--list", action="store_true", help="Aufnahmegeraete auflisten")
    args = ap.parse_args(argv)

    fmt = "flac" if args.flac else ("mp3" if args.mp3 else "wav")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = args.out or f"aufnahme_{stamp}.{fmt}"
    ffmpeg = find_ffmpeg()

    # ---- Stream-URL-Modus ----
    if args.url:
        if not ffmpeg:
            sys.exit("ffmpeg nicht gefunden (erwartet in C:\\ffmpeg\\bin\\ffmpeg.exe).")
        if args.copy and not args.out:
            out = f"aufnahme_{stamp}.mp3"
        ff_args = (["-i", args.url, "-vn", "-c:a", "copy"] if args.copy
                   else encode_args(fmt, args.url))
        print(f"Zeichne Stream auf: {args.url}   (Stoppen mit Strg+C)")
        rc = run_ffmpeg(ffmpeg, ff_args + [out])
        print(f"fertig. Gespeichert: {out}" if rc == 0 else f"ffmpeg beendet mit Code {rc}")
        return

    # ---- Soundkarten-Modus ----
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
        sys.exit("ffmpeg nicht gefunden (fuer --mp3/--flac/--split/--norm noetig).")
    wav = out if (fmt == "wav" and not args.split and not args.norm) else f"aufnahme_{stamp}.wav"
    interactive = sys.stdin.isatty() and not args.device and args.loopback is None

    while True:
        if args.loopback is not None:
            if pa_module is None:
                sys.exit("PyAudioWPatch fehlt  ->  pip install PyAudioWPatch  (Systemton-Aufnahme)")
            kind = "loopback"
        else:
            kind, picked = choose_source(sd, args.device, args.allow_headset, pa_module is not None)

        monitor, source_factory, idx = None, None, None
        if kind == "loopback":
            p, ldev = find_loopback(pa_module, args.loopback if isinstance(args.loopback, str) else None)
            channels, rate = min(2, int(ldev["maxInputChannels"])), int(ldev["defaultSampleRate"])
            source_factory = lambda cb, p=p, ldev=ldev: LoopbackSource(pa_module, np, p, ldev, cb)
            print(f"Quelle: SYSTEMTON  {ldev['name']}  ({rate} Hz, {channels} ch)")
            print("Was Windows gerade abspielt, wird mitgeschnitten (Wiedergabe jetzt starten).")
            if args.monitor:
                print("(--monitor wird nicht gebraucht: der Ton laeuft ja schon ueber deinen Ausgang.)")
        else:
            idx, dev = picked
            print(f"Quelle: [{idx}] {dev['name']}  ({host_name(sd, dev)})")
            if is_headset_mic(dev):
                print("ACHTUNG: Bluetooth-Headset-Mikro gewaehlt. Der Kopfhoerer schaltet auf Telefonqualitaet!")
            out_name = default_output_name(sd).lower()
            if "stereomix" in dev["name"].lower() and any(
                    k in out_name for k in ("kopfh", "headset", "jbl", "bluetooth", "bts")):
                print("HINWEIS: Der Ton geht ueber Bluetooth. 'Stereomix' erfasst dann STILLE, weil er nicht\n"
                      "ueber die Soundkarte laeuft. Nimm den Systemton (PyAudioWPatch) oder einen echten\n"
                      "Eingang (Line-In/Mikrofon der Soundkarte, wenn das Kassettendeck dort steckt).")
            channels = min(2, int(dev["max_input_channels"]))
            rate = args.rate or int(dev["default_samplerate"])
            if args.monitor:
                out_index, out_dev = pick_monitor_output(sd, args.monitor)
                print(f"Mithoeren ueber: [{out_index}] {out_dev['name']}")
                monitor = Monitor(sd, np, out_index, rate, channels)

        try:
            stats = record_device(sd, np, idx, rate, channels, wav, monitor, source_factory)
        except sd.PortAudioError as exc:
            print(f"\nDieses Geraet laesst sich nicht oeffnen: {exc}")
            if interactive:
                print("Bitte eine andere Nummer waehlen.\n")
                continue
            sys.exit(1)
        break

    if not stats["silent"]:
        save_config(device=dev["name"] if kind == "device" else "", source=kind)
    else:
        print(f"Nicht weiterverarbeitet (--norm wuerde nur das Rauschen lauter machen). "
              f"Die Datei bleibt zur Kontrolle liegen: {wav}")
        return
    if needs_ffmpeg:
        results = finish(ffmpeg, wav, out, fmt, args.norm, args.split,
                         args.silence_db, args.silence_sec, args.keep_wav)
        for path in results:
            print(f"Gespeichert: {path}")


if __name__ == "__main__":
    main()
