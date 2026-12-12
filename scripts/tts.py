#!/usr/bin/env python3
"""Kostenlose Sprachausgabe fuer die Clips.

Primaer edge-tts (neuronale Microsoft-Stimmen, kein API-Key, kein Konto).
Fallback: macOS `say`, falls edge-tts offline oder nicht installiert ist.

    from tts import speak
    speak("Ein Euro. Einmal zahlen.", "de", "/tmp/v.wav")
"""
import asyncio
import os
import shutil
import subprocess
import tempfile

SR = 44100
FF = shutil.which("ffmpeg") or "ffmpeg"

# Stimme je Sprache. `say` ist nur der Offline-Fallback.
VOICES = {
    "de": dict(edge="de-DE-TanjaNeural",          say="Anna",     rate="-4%",  pitch="-1Hz"),
    "en": dict(edge="en-GB-SoniaNeural",          say="Daniel",   rate="-3%",  pitch="-1Hz"),
    "fr": dict(edge="fr-FR-YvetteNeural",         say="Flo",      rate="-4%",  pitch="-1Hz"),
    "es": dict(edge="es-ES-ElviraNeural",         say="Flo",      rate="-4%",  pitch="-1Hz"),
    "it": dict(edge="it-IT-ElsaNeural",           say="Alice",    rate="-4%",  pitch="-1Hz"),
    "nl": dict(edge="nl-NL-ColetteNeural",        say="Xander",   rate="-4%",  pitch="-1Hz"),
    "pl": dict(edge="pl-PL-ZofiaNeural",          say="Zosia",    rate="-4%",  pitch="-1Hz"),
    "pt": dict(edge="pt-PT-RaquelNeural",         say="Joana",    rate="-4%",  pitch="-1Hz"),
    "tr": dict(edge="tr-TR-EmelNeural",           say="Yelda",    rate="-4%",  pitch="-1Hz"),
    "ru": dict(edge="ru-RU-SvetlanaNeural",       say="Milena",   rate="-4%",  pitch="-1Hz"),
    "zh": dict(edge="zh-CN-XiaoxiaoNeural",       say="Tingting", rate="-2%",  pitch="-1Hz"),
    "hi": dict(edge="hi-IN-SwaraNeural",          say="Lekha",    rate="-3%",  pitch="-1Hz"),
}


def _to_wav(src, dst):
    subprocess.run([FF, "-y", "-v", "error", "-i", src, "-ar", str(SR),
                    "-ac", "2", dst], check=True)


def _voice_cfg(lang):
    """Stimme je Sprache, per Umgebungsvariablen fuer Tests ueberschreibbar."""
    v = dict(VOICES[lang])
    v["edge"] = os.environ.get("PM_TTS_VOICE", v["edge"])
    v["rate"] = os.environ.get("PM_TTS_RATE", v["rate"])
    v["pitch"] = os.environ.get("PM_TTS_PITCH", v["pitch"])
    return v


def _edge(text, lang, dst, tmpdir):
    import edge_tts  # lazy: Fallback bleibt moeglich, wenn Paket fehlt
    import time
    v = _voice_cfg(lang)
    mp3 = os.path.join(tmpdir, "voice.mp3")
    com = None
    last = None
    for attempt in range(3):
        try:
            com = edge_tts.Communicate(text, v["edge"], rate=v["rate"], pitch=v["pitch"])
            asyncio.run(com.save(mp3))
            if os.path.exists(mp3) and os.path.getsize(mp3) >= 2000:
                _to_wav(mp3, dst)
                return
            raise RuntimeError("edge-tts lieferte keine Audiodatei")
        except Exception as e:
            last = e
            if os.path.exists(mp3):
                os.remove(mp3)
            time.sleep(2 + attempt * 3)
    raise RuntimeError(last)


def _say(text, lang, dst, tmpdir):
    v = VOICES[lang]
    aiff = os.path.join(tmpdir, "voice.aiff")
    subprocess.run(["say", "-v", v["say"], "-o", aiff, text], check=True)
    _to_wav(aiff, dst)


def speak(text, lang, dst):
    """Schreibt die gesprochene Zeile als 44,1-kHz-Stereo-WAV nach dst."""
    lang = lang if lang in VOICES else "en"
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    mode = os.environ.get("PM_TTS", "edge").lower()
    with tempfile.TemporaryDirectory() as tmpdir:
        if mode != "say":
            try:
                _edge(text, lang, dst, tmpdir)
                return "edge"
            except Exception as e:  # Netz/Paket weg -> offline weiter
                print(f"  TTS edge fehlgeschlagen ({e}); nutze say", flush=True)
        _say(text, lang, dst, tmpdir)
        return "say"
