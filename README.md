> Want to download a music clip what I create and they want money for download?

# WTF
#### FUCK YOU! FUCK YOU SO MUCH! 
Need Solution!, cause I hate paywalls, after i pay!

My solution without cracking DRM. Just record what the sound card plays.
No DRM is decrypted, nothing is patched. We press record on what you already hear. Fuck off 😃

## The list: AI music sites that want money for your files

Checked in December 2026. Pricing changes all the time, the game does not.

| Site | Downloads |
|---|---|
| Suno | Free plan: no downloads. WAV and stems: paid only. |
| Udio | Downloads switched off on all plans since November 2026. |
| Boomy | Free plan: no downloads at all. |
| AIVA | Free: non-commercial, limited. Owning your score: 33 EUR per month. |
| Soundraw | Generate free, pay for the file. |
| Mubert | Download and license: paid plans. |
| Loudly | Download and license: paid plans. |
| Stable Audio | Free tier: limited, non-commercial. |
| ElevenLabs Music | Free tier: non-commercial, download limits. |
| Beatoven.ai, Ecrett, CassetteAI and the rest | Same game, different logo. |


#### Fuck off you all, Show me how you can block my sound card, you scammers!

## record_aufnahme.py

One file. No cloud, no account, no subscription.

- Records the system output (WASAPI loopback). Everything Windows plays: speakers, headphones, Bluetooth, browser
- Tape mode: record from the sound card input with a live meter, split at pauses, normalize, convert to mp3 or flac
- Never opens a Bluetooth headset mic. That is what makes the sound dull
- Shows which device sees the signal
- Records a stream URL directly, with --copy bit perfect

## Run

    pip install sounddevice numpy PyAudioWPatch
    # ffmpeg needed for mp3, flac, split and norm

    python record_aufnahme.py --loopback         # what Windows plays
    python record_aufnahme.py --loopback --flac
    python record_aufnahme.py --meter            # where does the signal arrive
    python record_aufnahme.py --device line --monitor --split --mp3

Enter stops the recording.

## The boring part

This records what you can already hear. Keep the files personal. Redistribution is on you.



> Quick start: Install requiments open Terminal put  python record_aufnahme.py --mp3 than chose 0 (zero) thats fine if you hear with soundsystems on you PC/Laptop


##### Soon in english, sorry ( you knowi craft always first in german) 
