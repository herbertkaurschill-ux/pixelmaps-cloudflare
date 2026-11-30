#!/usr/bin/env python3
"""Kostenloser, selbst synthetisierter Techno-Beat fuer PixelMaps-Shorts.

Keine Samples, keine Downloads, keine Lizenzkosten: Kick, Clap, Hats, Subbass
und kurze Stabs werden mit NumPy erzeugt und als 44.1-kHz-WAV geschrieben.
Ziel: ein gleichmaessiger 4/4-Puls, der Energie gibt, aber nicht nervt
(keine hohen Dauer-Plucks, kein die ganze Zeit laufendes Pad).
"""
import math
import os
import tempfile
import wave

import numpy as np

SR = 44100


def _fft_lowpass(x, cutoff):
    """Schneller Einpol-Tiefpass ueber FFT (reicht fuer Bass/Clap)."""
    n = len(x)
    if n == 0:
        return x
    X = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    X[freqs > cutoff] = 0
    return np.fft.irfft(X, n)


def _fft_highpass(x, cutoff):
    n = len(x)
    if n == 0:
        return x
    X = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    X[freqs < cutoff] = 0
    return np.fft.irfft(X, n)


def _place(buf, start, sig, gain=1.0):
    i = int(start * SR)
    j = min(len(buf), i + len(sig))
    if i >= len(buf) or j <= i:
        return
    buf[i:j] += sig[: j - i] * gain


def synth_techno(dur=9.0, bpm=126, seed=17):
    """Gibt (left, right) als float64 zurueck, peak-normalisiert auf 0.72."""
    dur = max(0.5, float(dur))
    n = int(dur * SR)
    beat = 60.0 / bpm
    rng = np.random.default_rng(seed)

    kick = np.zeros(n)
    kick_env = np.zeros(n)
    other_l = np.zeros(n)
    other_r = np.zeros(n)

    # --- Kick: 4/4, weicher Pitch-Drop, kurzer Transient ------------------
    k = 0
    while k * beat < dur:
        t0 = k * beat
        ln = min(n - int(t0 * SR), int(0.34 * SR))
        if ln <= 0:
            break
        tt = np.arange(ln) / SR
        f = 46.0 + 118.0 * np.exp(-tt * 28.0)
        phase = 2.0 * np.pi * np.cumsum(f) / SR
        body = np.sin(phase) * np.exp(-tt * 10.0)
        click = rng.standard_normal(ln) * np.exp(-tt * 190.0)
        sig = body + 0.16 * click
        i = int(t0 * SR)
        kick[i:i + ln] += sig * 0.92
        kick_env[i:i + ln] += np.exp(-tt * 16.0)
        k += 1

    # --- Subbass: Viertelnoten, auf 2/4 etwas hoeher ----------------------
    bass_seq = [55.0, 55.0, 65.41, 49.0]
    k = 0
    while k * beat < dur:
        f = bass_seq[(k // 4) % len(bass_seq)]
        t0 = k * beat + (0.5 if k % 2 else 0.0) * beat
        ln = min(n - int(t0 * SR), int(0.44 * beat * SR))
        if ln > 0:
            tt = np.arange(ln) / SR
            raw = np.sign(np.sin(2.0 * np.pi * f * tt))
            sub = _fft_lowpass(raw, 170.0)
            env = np.clip(tt / 0.012, 0, 1) * np.exp(-tt * 4.2)
            sig = sub * env * 0.34
            _place(other_l, t0, sig)
            _place(other_r, t0, sig * 0.96)
        k += 1

    # --- Hats: Achtel, leicht geswingt, leise -----------------------------
    k = 0
    while k * beat / 2.0 < dur:
        t0 = k * beat / 2.0 + (0.012 if k % 2 else 0.0)
        ln = min(n - int(t0 * SR), int(0.055 * SR))
        if ln > 0:
            tt = np.arange(ln) / SR
            noise = rng.standard_normal(ln)
            hat = _fft_highpass(noise, 6200.0) * np.exp(-tt * 68.0)
            g = 0.085 if k % 2 == 0 else 0.052
            pan = 0.22 if k % 2 == 0 else -0.22
            _place(other_l, t0, hat * g * (1.0 + pan))
            _place(other_r, t0, hat * g * (1.0 - pan))
        k += 1

    # --- Clap auf 2 und 4 -------------------------------------------------
    k = 0
    while k * beat < dur:
        if k % 4 in (1, 3):
            t0 = k * beat
            ln = min(n - int(t0 * SR), int(0.26 * SR))
            if ln > 0:
                tt = np.arange(ln) / SR
                noise = rng.standard_normal(ln)
                body = _fft_highpass(noise, 1200.0)
                body = _fft_lowpass(body, 5200.0)
                # drei dicht gestaffelte Bursts = Clap statt Snare
                bursts = np.zeros(ln)
                for d in (0.0, 0.013, 0.027):
                    i = int(d * SR)
                    if i < ln:
                        bursts[i:] += np.exp(-(tt[:ln - i]) * 105.0) * 0.55
                sig = body * bursts * np.exp(-tt * 9.0)
                _place(other_l, t0, sig * 0.24)
                _place(other_r, t0, sig * 0.22)
        k += 1

    # --- Kurzer Moll-Stab zu Beginn chaque Bar ----------------------------
    bar = 0
    while bar * 4 * beat < dur:
        t0 = bar * 4 * beat
        ln = min(n - int(t0 * SR), int(0.34 * SR))
        if ln > 0:
            tt = np.arange(ln) / SR
            stab = np.zeros(ln)
            for f in (110.0, 130.81, 164.81):
                stab += np.sin(2.0 * np.pi * f * tt)
            stab = _fft_lowpass(stab, 900.0) * np.exp(-tt * 11.0)
            _place(other_l, t0, stab * 0.075)
            _place(other_r, t0, stab * 0.065)
        bar += 1

    # --- Sidechain: alles ausser Kick duckt kurz weg ----------------------
    duck = 1.0 - 0.38 * np.clip(kick_env, 0, 1)
    left = kick + other_l * duck
    right = kick + other_r * duck

    # --- Fades + Peak-Normalisierung --------------------------------------
    fi = min(int(0.05 * SR), n // 4)
    fo = min(int(0.45 * SR), n // 3)
    if fi > 1:
        w = np.linspace(0, 1, fi)
        left[:fi] *= w
        right[:fi] *= w
    if fo > 1:
        w = np.linspace(1, 0, fo)
        left[-fo:] *= w
        right[-fo:] *= w
    mix = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(mix)))
    if peak > 0:
        mix = mix / peak * 0.72
    return mix[:, 0], mix[:, 1]


def write_techno(path, dur=9.0, bpm=126, seed=17):
    left, right = synth_techno(dur, bpm, seed)
    pcm = np.stack([left, right], axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(pcm, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


def temp_techno(dur=9.0, bpm=126, seed=17):
    path = os.path.join(tempfile.gettempdir(), "pixelmaps_techno.wav")
    return write_techno(path, dur, bpm, seed)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/techno.wav")
    ap.add_argument("--duration", type=float, default=9.0)
    ap.add_argument("--bpm", type=int, default=126)
    a = ap.parse_args()
    print(write_techno(a.out, a.duration, a.bpm))
