#!/usr/bin/env python3
"""Generate the four 만칼라 sound effects from scratch (numpy -> wav -> mp3).

No samples are downloaded: every sound is synthesised here, so the files can be
rebuilt at any time.

    python3 tools/make_sounds.py            # writes sounds/*.mp3
    python3 tools/make_sounds.py --wav-only # keeps the intermediate wav files

`ffmpeg` must be on PATH (it is used only for the mp3 encode).
"""
import argparse
import pathlib
import subprocess
import sys
import tempfile
import wave

import numpy as np

SR = 44100
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "sounds"


# ---------------------------------------------------------------- helpers
def lowpass(x, cutoff):
    """One-pole low pass; enough to round off a click into wood."""
    a = np.exp(-2.0 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for n, v in enumerate(x):
        acc = (1.0 - a) * v + a * acc
        y[n] = acc
    return y


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def env_exp(t, decay):
    return np.exp(-t * decay)


def fade(x, ms_in=2.0, ms_out=12.0):
    n = len(x)
    a = max(1, int(SR * ms_in / 1000))
    b = max(1, int(SR * ms_out / 1000))
    x = x.copy()
    x[:a] *= np.linspace(0.0, 1.0, a)
    x[-b:] *= np.linspace(1.0, 0.0, b)
    return x


def norm(x, peak=0.9):
    m = float(np.max(np.abs(x))) or 1.0
    return x / m * peak


def write_wav(path, x):
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def to_mp3(wav_path, mp3_path):
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(wav_path),
            "-codec:a", "libmp3lame", "-b:a", "96k", "-ac", "1",
            "-ar", str(SR), str(mp3_path),
        ],
        check=True,
    )


# ---------------------------------------------------------------- sounds
def snd_drop():
    """A glass pebble dropping into a carved wooden pit."""
    dur = 0.19
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)

    body = (
        0.55 * np.sin(2 * np.pi * 392 * t)
        + 0.30 * np.sin(2 * np.pi * 587 * t)
        + 0.18 * np.sin(2 * np.pi * 941 * t) * env_exp(t, 90)
    ) * env_exp(t, 34)
    body = lowpass(body, 3200)

    click = highpass(rng.normal(0, 1, n) * env_exp(t, 320), 1800) * 0.35
    thud = np.sin(2 * np.pi * 150 * t) * env_exp(t, 55) * 0.20

    x = body * 0.85 + click + thud
    return norm(fade(x, 1.0, 20.0), 0.85)


def snd_bonus():
    """Marimba-style rising arpeggio for the extra turn."""
    notes = [523.25, 659.25, 783.99, 1046.50]
    gap_s = 0.085
    tail = 0.42
    n = int(SR * (gap_s * (len(notes) - 1) + tail))
    x = np.zeros(n)
    for k, f in enumerate(notes):
        start = int(SR * gap_s * k)
        m = n - start
        t = np.arange(m) / SR
        tone = (
            np.sin(2 * np.pi * f * t) * 1.0
            + np.sin(2 * np.pi * f * 2 * t) * 0.35 * env_exp(t, 22)
            + np.sin(2 * np.pi * f * 3 * t) * 0.12 * env_exp(t, 40)
        ) * env_exp(t, 7.5)
        tone[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
        x[start:] += tone * (1.0 - 0.12 * k)
    shimmer = np.sin(2 * np.pi * 2637 * np.arange(n) / SR) * env_exp(np.arange(n) / SR, 11) * 0.06
    return norm(fade(x + shimmer, 3.0, 40.0), 0.82)


def snd_capture():
    """A quick upward swoop with a bell on top: seeds being snatched away."""
    dur = 0.62
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = 420.0 * np.exp(t * 2.6)
    phase = 2 * np.pi * np.cumsum(f) / SR
    sweep = np.sin(phase) * env_exp(t, 6.0)
    sweep *= 0.55 + 0.45 * np.sin(2 * np.pi * 19 * t)
    sweep[: int(0.006 * SR)] *= np.linspace(0, 1, int(0.006 * SR))

    start = int(SR * 0.20)
    m = n - start
    tt = np.arange(m) / SR
    bell = (
        np.sin(2 * np.pi * 1568 * tt) * env_exp(tt, 6.0)
        + np.sin(2 * np.pi * 2093 * tt) * 0.5 * env_exp(tt, 9.0)
        + np.sin(2 * np.pi * 3136 * tt) * 0.25 * env_exp(tt, 14.0)
    )
    x = sweep * 0.7
    x[start:] += bell * 0.45
    return norm(fade(x, 4.0, 60.0), 0.85)


def snd_win():
    """A short warm fanfare: C-E-G-C then a held C major chord."""
    total = 1.9
    n = int(SR * total)
    x = np.zeros(n)

    def add(freq, start_s, dur_s, amp, decay=4.0):
        start = int(SR * start_s)
        m = min(int(SR * dur_s), n - start)
        tt = np.arange(m) / SR
        tone = (
            np.sin(2 * np.pi * freq * tt) * 1.0
            + np.sin(2 * np.pi * freq * 2 * tt) * 0.28
            + np.sin(2 * np.pi * freq * 3 * tt) * 0.10
        ) * np.exp(-tt * decay)
        tone[: int(0.006 * SR)] *= np.linspace(0, 1, int(0.006 * SR))
        x[start:start + m] += tone * amp

    for k, (f, s) in enumerate([(523.25, 0.00), (659.25, 0.13), (783.99, 0.26)]):
        add(f, s, 0.55, 0.42 - 0.05 * k, 6.0)
    add(1046.50, 0.39, 0.60, 0.34, 5.0)

    chord = [523.25, 659.25, 783.99, 1046.50]
    for f in chord:
        add(f, 0.52, 1.35, 0.17, 2.4)
    add(261.63, 0.52, 1.35, 0.22, 2.0)
    add(1567.98, 0.60, 0.85, 0.07, 3.2)

    return norm(fade(x, 5.0, 120.0), 0.86)


def snd_bgm(tempo=80, bars=8):
    """A warm kalimba loop, 8 bars of 4 beats (24 s at 80 bpm).

    Everything is rendered into a buffer of exactly the loop length, and any
    note that rings past the end is wrapped around to the beginning, so the
    last sample flows straight into the first one: no click, no seam.
    """
    beat = 60.0 / tempo
    n = int(round(SR * bars * 4 * beat))
    buf = np.zeros(n)

    chords = {
        "C": [261.63, 329.63, 392.00],   # C4 E4 G4
        "Am": [220.00, 261.63, 329.63],  # A3 C4 E4
        "F": [174.61, 220.00, 261.63],   # F3 A3 C4
        "G": [196.00, 246.94, 293.66],   # G3 B3 D4
    }
    progression = ["C", "Am", "F", "G", "C", "Am", "F", "G"]
    melody_pattern = [0, 1, 2, 1, 0, 2, 1, 2]   # chord tones, one octave up

    def add(freq, start_s, length_s, amp, decay, harmonics):
        if freq * harmonics[-1][0] > SR / 2.0:
            return
        start = int(start_s * SR)
        m = int(length_s * SR)
        t = np.arange(m) / SR
        tone = np.zeros(m)
        for mult, weight in harmonics:
            tone += weight * np.sin(2 * np.pi * freq * mult * t + 0.37 * mult)
        env = np.exp(-t * decay)
        atk = max(1, int(0.008 * SR))
        env[:atk] *= np.linspace(0.0, 1.0, atk)
        sig = tone * env * amp

        end = start + m
        if end <= n:
            buf[start:end] += sig
        else:                              # ring over the loop point -> wrap to the start
            cut = n - start
            buf[start:] += sig[:cut]
            buf[:m - cut] += sig[cut:]

    kalimba = ((1, 1.0), (2, 0.30), (3, 0.10), (5.4, 0.045))
    bass = ((1, 1.0), (2, 0.22), (3, 0.06))
    bell = ((1, 1.0), (2.0, 0.18), (3.1, 0.05))

    for bar, name in enumerate(progression):
        chord = chords[name]
        bar_start = bar * 4 * beat
        # kalimba: eight eighths, alternating chord tones
        for k in range(8):
            tone = chord[melody_pattern[k]] * 2.0        # melody sits an octave above the chord
            amp = (0.30 if k % 4 == 0 else 0.22) * (1.0 - 0.05 * (k // 4))
            add(tone, bar_start + k * beat / 2.0 + 0.004 * (k % 3), 1.5, amp, 3.1, kalimba)
        # low thumb-piano bass on beats 1 and 3
        add(chord[0] / 2.0, bar_start, 2.4, 0.26, 1.5, bass)
        add(chord[2] / 2.0, bar_start + 2 * beat, 2.0, 0.18, 1.7, bass)
        # a soft bell sparkle at the end of every other bar
        if bar % 2 == 1:
            add(chord[2] * 4, bar_start + 3 * beat, 1.2, 0.06, 2.4, bell)

    # very quiet air so the loop never feels dead
    rng = np.random.default_rng(11)
    air = lowpass(rng.normal(0, 1, n), 900) * 0.012
    buf += air

    return norm(buf, 0.55)


SOUNDS = {
    "drop": snd_drop,
    "bonus": snd_bonus,
    "capture": snd_capture,
    "win": snd_win,
    "bgm": snd_bgm,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav-only", action="store_true", help="keep .wav instead of encoding mp3")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, fn in SOUNDS.items():
            x = fn()
            if args.wav_only:
                path = OUT / f"{name}.wav"
                write_wav(path, x)
                print(f"{path}  {len(x)/SR:.2f}s")
            else:
                wav = pathlib.Path(tmp) / f"{name}.wav"
                write_wav(wav, x)
                mp3 = OUT / f"{name}.mp3"
                to_mp3(wav, mp3)
                print(f"{mp3}  {mp3.stat().st_size/1024:.1f} KB  {len(x)/SR:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
