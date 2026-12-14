#!/usr/bin/env python3
"""Generate 만칼라's sound effects from scratch (numpy -> wav -> mp3).

No samples are downloaded: every sound is synthesised here, so the files can be
rebuilt at any time.

    python3 tools/make_sounds.py                 # writes every sounds/*.mp3
    python3 tools/make_sounds.py --only drop,bonus
    python3 tools/make_sounds.py --wav-only       # keeps the intermediate wav files

`ffmpeg` must be on PATH (it is used only for the mp3 encode).

The stones on the board are cut gems, so the clink is built from what a small
piece of crystal does when it lands in a wooden bowl: a bright inharmonic set
of partials (glass rings in ratios that are not whole numbers), a tiny noise
tick where it touches, a warm wooden body under it, and one small bounce.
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


def place(dst, src, at_s):
    """Add src into dst at at_s seconds."""
    i = int(round(at_s * SR))
    if i >= len(dst):
        return dst
    j = min(len(dst), i + len(src))
    dst[i:j] += src[: j - i]
    return dst


def fade(x, ms_in=1.5, ms_out=12.0):
    n = len(x)
    a = min(n // 2, max(1, int(SR * ms_in / 1000)))
    b = min(n // 2, max(1, int(SR * ms_out / 1000)))
    x = x.copy()
    x[:a] *= np.linspace(0.0, 1.0, a)
    x[-b:] *= np.linspace(1.0, 0.0, b)
    return x


def norm(x, peak=0.9):
    m = float(np.max(np.abs(x))) or 1.0
    return x / m * peak


def reverb(x, taps=((0.023, 0.26), (0.047, 0.19), (0.081, 0.13), (0.127, 0.08), (0.193, 0.05)),
           tail=0.12):
    """A tiny room: a handful of delayed copies, so the clink has air around it."""
    n = len(x) + int(SR * tail)
    out = np.zeros(n)
    out[: len(x)] += x
    for d, g in taps:
        i = int(SR * d)
        if i < n:
            out[i: i + len(x)] += x[: n - i] * g
    return out


def gem_hit(base, amp=1.0, dur=0.34, wood=176.0, seed=1, bright=1.0):
    """One faceted stone landing in a wooden bowl."""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.arange(n) / SR

    # the moment of contact: a very short, very bright tick
    tick = highpass(rng.normal(0, 1, n) * env_exp(t, 760), 3600) * 0.30 * bright

    # the crystal: inharmonic partials, each dying faster than the one below it
    body = np.zeros(n)
    partials = ((1.00, 1.00, 30.0), (2.34, 0.52, 44.0), (3.93, 0.30, 62.0),
                (5.66, 0.15, 84.0), (8.31, 0.07, 108.0))
    for mult, gain, decay in partials:
        f = base * mult
        if f >= SR / 2.0 - 100:
            continue
        body += gain * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi)) * env_exp(t, decay)
    # a second, very slightly detuned copy makes the ring shimmer
    shimmer = 0.13 * np.sin(2 * np.pi * base * 1.0012 * t) * env_exp(t, 26.0)
    # and a slow upper-air tone so it does not sound synthetic
    air = 0.05 * np.sin(2 * np.pi * base * 13.7 * t) * env_exp(t, 150.0)
    crystal = (body + shimmer + air) * 0.62

    # the wooden bowl under the stone
    bowl = (np.sin(2 * np.pi * wood * t) * 0.9
            + np.sin(2 * np.pi * wood * 2.74 * t) * 0.22 * env_exp(t, 46.0)
            + np.sin(2 * np.pi * wood * 4.6 * t) * 0.07 * env_exp(t, 70.0)) * env_exp(t, 21.0)
    bowl = lowpass(bowl, 1800) * 0.34

    x = (crystal + tick + bowl) * amp

    # one small bounce, a hair later and a touch higher
    bt = np.arange(int(SR * 0.16)) / SR
    bounce = (np.sin(2 * np.pi * base * 1.26 * bt) * 0.8
              + np.sin(2 * np.pi * base * 2.9 * bt) * 0.35 * env_exp(bt, 70.0)) * env_exp(bt, 52.0)
    bounce += highpass(rng.normal(0, 1, len(bt)) * env_exp(bt, 620), 3800) * 0.18
    x = place(x, bounce * 0.26 * amp, 0.031 + rng.uniform(0.0, 0.012))

    return x


# ---------------------------------------------------------------- sounds
def snd_drop():
    """A ruby: the warmest, lowest of the stones."""
    return norm(fade(reverb(gem_hit(1512.0, wood=158.0, seed=3), tail=0.10), 1.0, 26.0), 0.86)


def snd_drop2():
    """A sapphire: a little higher and glassier."""
    return norm(fade(reverb(gem_hit(1834.0, wood=186.0, seed=7), tail=0.10), 1.0, 26.0), 0.86)


def snd_drop3():
    """An emerald: bright, with a shorter ring."""
    return norm(fade(reverb(gem_hit(2064.0, wood=204.0, seed=11, bright=1.1), tail=0.09), 1.0, 24.0), 0.84)


def snd_drop4():
    """A diamond: the clearest, highest clink."""
    return norm(fade(reverb(gem_hit(2418.0, wood=226.0, seed=17, bright=1.2), tail=0.09), 1.0, 22.0), 0.82)


def snd_pickup():
    """Stones gathered out of a pit: a soft wooden knock with a stone tick."""
    dur = 0.22
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(23)
    knock = (np.sin(2 * np.pi * 246 * t) * 0.8 + np.sin(2 * np.pi * 402 * t) * 0.3 * env_exp(t, 60)) * env_exp(t, 42)
    knock = lowpass(knock, 2200) * 0.55
    tick = highpass(rng.normal(0, 1, n) * env_exp(t, 300), 2600) * 0.22
    stone = np.sin(2 * np.pi * 1750 * t) * env_exp(t, 40) * 0.20
    return norm(fade(reverb(knock + tick + stone, tail=0.06), 1.0, 18.0), 0.62)


def snd_bonus():
    """한 번 더! — a rising shower of sparkling stones."""
    dur = 1.15
    n = int(SR * dur)
    x = np.zeros(n)
    # C5 E5 G5 A5 C6 E6 — a pentatonic rise, each stone a little brighter
    notes = [523.25, 659.25, 783.99, 880.00, 1046.50, 1318.51]
    for k, f in enumerate(notes):
        hit = gem_hit(f * 1.9, amp=0.5 - 0.045 * k, dur=0.5, wood=200.0, seed=40 + k, bright=1.1)
        place(x, hit, 0.028 + k * 0.062)
    # a last high sparkle
    spark = np.sin(2 * np.pi * 3520 * np.arange(int(SR * 0.4)) / SR) * env_exp(np.arange(int(SR * 0.4)) / SR, 9.0)
    place(x, spark * 0.10, 0.40)
    return norm(fade(reverb(x, tail=0.20), 2.0, 60.0), 0.86)


def snd_capture():
    """가로채기 — a sweep of stones being snatched up, then a bright chord."""
    dur = 1.0
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(31)

    # the swipe: noise pushed through a moving resonant filter, faked by a swept sine stack
    sweep_env = np.clip(1.0 - t / 0.42, 0.0, 1.0) ** 1.6
    sweep = np.zeros(n)
    for mult in (1.0, 1.5, 2.2):
        f = (420.0 * mult) * np.exp(t * 3.1)
        phase = 2 * np.pi * np.cumsum(f) / SR
        sweep += np.sin(phase) * mult ** -0.8
    sweep = sweep * sweep_env * 0.22
    air = highpass(rng.normal(0, 1, n) * sweep_env ** 2, 2200) * 0.10

    x = sweep + air
    # a handful of stones tumbling after it
    for k in range(7):
        f = 1500.0 * (1.06 ** k) * rng.uniform(0.94, 1.08)
        place(x, gem_hit(f, amp=0.30 + 0.03 * k, dur=0.42, wood=190.0, seed=60 + k),
              max(0.0, 0.16 + k * 0.055 + rng.uniform(-0.02, 0.02)))
    # and the payoff: a bright stacked chord
    for k, f in enumerate((1046.50, 1318.51, 1567.98, 2093.00)):
        m = int(SR * 0.62)
        tt = np.arange(m) / SR
        tone = (np.sin(2 * np.pi * f * tt) * 0.8
                + np.sin(2 * np.pi * f * 2.01 * tt) * 0.3 * env_exp(tt, 14)
                + np.sin(2 * np.pi * f * 3.02 * tt) * 0.12 * env_exp(tt, 22)) * env_exp(tt, 7.0)
        place(x, tone * (0.13 - 0.018 * k), 0.42)
    return norm(fade(reverb(x, tail=0.22), 3.0, 70.0), 0.88)


def snd_win():
    """A warm fanfare, then a rain of little stones."""
    total = 2.3
    n = int(SR * total)
    x = np.zeros(n)

    def add(freq, start_s, dur_s, amp, decay=4.0):
        m = min(int(SR * dur_s), n - int(SR * start_s))
        if m <= 0:
            return
        tt = np.arange(m) / SR
        tone = (np.sin(2 * np.pi * freq * tt) * 1.0
                + np.sin(2 * np.pi * freq * 2.01 * tt) * 0.30 * env_exp(tt, 9.0)
                + np.sin(2 * np.pi * freq * 3.02 * tt) * 0.12 * env_exp(tt, 14.0)) * np.exp(-tt * decay)
        atk = max(1, int(0.006 * SR))
        tone[:atk] *= np.linspace(0, 1, atk)
        place(x, tone * amp, start_s)

    for k, (f, s) in enumerate([(523.25, 0.00), (659.25, 0.13), (783.99, 0.26)]):
        add(f, s, 0.55, 0.40 - 0.05 * k, 6.0)
    add(1046.50, 0.39, 0.62, 0.32, 5.0)

    for f in (523.25, 659.25, 783.99, 1046.50):
        add(f, 0.52, 1.4, 0.16, 2.3)
    add(261.63, 0.52, 1.4, 0.20, 1.9)
    add(1567.98, 0.60, 0.9, 0.06, 3.0)

    # the stones raining down over the last chord
    rng = np.random.default_rng(91)
    for k in range(10):
        f = 1400.0 * rng.uniform(0.72, 1.9)
        place(x, gem_hit(f, amp=0.10 + rng.uniform(0.0, 0.05), dur=0.40, wood=200.0, seed=80 + k),
              0.64 + rng.uniform(0.0, 0.62))
    return norm(fade(reverb(x, tail=0.26), 5.0, 150.0), 0.88)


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
    "drop2": snd_drop2,
    "drop3": snd_drop3,
    "drop4": snd_drop4,
    "pickup": snd_pickup,
    "bonus": snd_bonus,
    "capture": snd_capture,
    "win": snd_win,
    "bgm": snd_bgm,
}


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
            "-codec:a", "libmp3lame", "-b:a", "112k", "-ac", "1",
            "-ar", str(SR), str(mp3_path),
        ],
        check=True,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav-only", action="store_true", help="keep .wav instead of encoding mp3")
    ap.add_argument("--only", default="", help="comma separated sound names (default: all)")
    args = ap.parse_args()

    wanted = [s.strip() for s in args.only.split(",") if s.strip()] or list(SOUNDS)
    for name in wanted:
        if name not in SOUNDS:
            raise SystemExit("unknown sound: " + name)

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name in wanted:
            x = SOUNDS[name]()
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
