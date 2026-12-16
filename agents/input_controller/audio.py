#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

"""Playlist musicale atmosphérique (fondu enchaîné) & bruitages doux variés (pygame.mixer)."""

from __future__ import annotations

import array
import io
import math
import os
from pathlib import Path
import threading
import time
import wave
from typing import Any

import numpy as np
import pygame

_TWO_PI = 2.0 * math.pi
_REPO_ROOT = Path(__file__).resolve().parents[2]
_AUDIO_ASSETS_DIR = _REPO_ROOT / "assets" / "audio"
_PREFERRED_TRACK_NAMES = (
    "glorious_morning.mp3",
    "glorious_morning.ogg",
    "glorious_morning.wav",
)


def find_external_music_track(audio_dir: Path | None = None) -> Path | None:
    """Détecte une piste audio externe (ex. Glorious Morning CC BY-NC-SA) dans assets/audio/."""
    target_dir = audio_dir or _AUDIO_ASSETS_DIR
    if not target_dir.is_dir():
        return None
    for name in _PREFERRED_TRACK_NAMES:
        cand = target_dir / name
        if cand.is_file() and cand.stat().st_size > 1024:
            return cand
    for ext in ("*.mp3", "*.ogg", "*.wav"):
        matches = sorted(target_dir.glob(ext))
        for cand in matches:
            if cand.is_file() and cand.stat().st_size > 1024:
                return cand
    return None

MUSIC_THEMES = (
    "aube_du_village",
    "marche_des_batisseurs",
    "citadelle_etoilee",
)

SFX_VARIANTS_COUNT = 3

SFX_NAMES = (
    "click",
    "buy",
    "damage_taken",
    "enemy_deploy",
    "age_up",
    "victory",
    "defeat",
    "spell",
    "attack",
)


def _midi_to_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _lowpass_filter(samples: np.ndarray, cutoff_hz: float, sample_rate: int) -> np.ndarray:
    """Filtre passe-bas doux à double passe (supprime toute stridence sans déphasage)."""
    if samples.size < 8 or cutoff_hz >= sample_rate * 0.45:
        return samples
    half = max(1, int(round(sample_rate / max(80.0, 2.2 * cutoff_hz))))
    kernel = np.hanning(2 * half + 3)[1:-1]
    k_sum = float(kernel.sum())
    if k_sum <= 1e-9:
        return samples
    kernel = kernel / k_sum
    padded = np.pad(samples, pad_width=half, mode="edge")
    smoothed = np.convolve(padded, kernel, mode="valid")
    padded2 = np.pad(smoothed, pad_width=half, mode="edge")
    return np.convolve(padded2, kernel, mode="valid")


def _synth_pad(
    buf: np.ndarray,
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
    detune: float = 1.0035,
) -> None:
    end = min(buf.size, start_idx + dur_samples)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.28 * sr))
    rel = max(1, int(0.32 * sr))
    env = np.ones(n, dtype=np.float64)
    if att < n:
        env[:att] = 0.5 - 0.5 * np.cos(math.pi * np.arange(att) / att)
    if rel < n:
        env[-rel:] = 0.5 - 0.5 * np.cos(math.pi * np.arange(rel - 1, -1, -1) / rel)
    sig = (
        0.54 * np.sin(_TWO_PI * freq * t)
        + 0.34 * np.sin(_TWO_PI * (freq * detune) * t)
        + 0.12 * np.sin(_TWO_PI * (freq * 2.0) * t)
    )
    buf[start_idx:end] += amp * sig * env


def _synth_harp(
    buf: np.ndarray,
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
    decay: float = 3.2,
) -> None:
    end = min(buf.size, start_idx + dur_samples)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.012 * sr))
    env = np.exp(-decay * t)
    if att < n:
        env[:att] *= np.linspace(0.0, 1.0, att)
    sig = (
        0.74 * np.sin(_TWO_PI * freq * t)
        + 0.21 * np.sin(_TWO_PI * (freq * 2.0) * t) * np.exp(-5.0 * t)
        + 0.05 * np.sin(_TWO_PI * (freq * 3.0) * t) * np.exp(-8.0 * t)
    )
    buf[start_idx:end] += amp * sig * env


def _synth_flute(
    buf: np.ndarray,
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
    warmth: float = 0.16,
) -> None:
    end = min(buf.size, start_idx + dur_samples)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.065 * sr))
    rel = max(1, int(0.11 * sr))
    env = np.ones(n, dtype=np.float64)
    if att < n:
        env[:att] = 0.5 - 0.5 * np.cos(math.pi * np.arange(att) / att)
    if rel < n:
        env[-rel:] = 0.5 - 0.5 * np.cos(math.pi * np.arange(rel - 1, -1, -1) / rel)
    vib = 0.0035 * np.sin(_TWO_PI * 4.3 * t) * np.minimum(1.0, t / 0.22)
    phase = _TWO_PI * freq * t * (1.0 + vib)
    sig = (1.0 - warmth) * np.sin(phase) + warmth * np.sin(phase * 2.0)
    buf[start_idx:end] += amp * sig * env


def _synth_bass_warm(
    buf: np.ndarray,
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
) -> None:
    end = min(buf.size, start_idx + dur_samples)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.018 * sr))
    env = np.exp(-2.6 * t)
    if att < n:
        env[:att] *= np.linspace(0.0, 1.0, att)
    sig = 0.84 * np.sin(_TWO_PI * freq * t) + 0.16 * np.sin(_TWO_PI * (freq * 2.0) * t)
    buf[start_idx:end] += amp * sig * env


def _synth_soft_drum(buf: np.ndarray, start_idx: int, sr: int, base_hz: float, amp: float) -> None:
    n_len = int(0.22 * sr)
    end = min(buf.size, start_idx + n_len)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.006 * sr))
    env = np.exp(-13.0 * t)
    if att < n:
        env[:att] *= np.linspace(0.0, 1.0, att)
    sweep = base_hz + 36.0 * np.exp(-24.0 * t)
    buf[start_idx:end] += amp * np.sin(_TWO_PI * sweep * t) * env


def _synth_spiccato_strings(
    buf: np.ndarray,
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
) -> None:
    """Cordes nerveuses façon ostinato symphonique (attaque rapide + richesse d'archet)."""
    end = min(buf.size, start_idx + dur_samples)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.010 * sr))
    env = np.exp(-9.5 * t)
    if att < n:
        env[:att] *= np.linspace(0.0, 1.0, att)
    sig = (
        0.54 * np.sin(_TWO_PI * freq * t)
        + 0.26 * np.sin(_TWO_PI * (freq * 2.0) * t)
        + 0.13 * np.sin(_TWO_PI * (freq * 3.0) * t)
        + 0.07 * np.sin(_TWO_PI * (freq * 1.004) * t)
    )
    buf[start_idx:end] += amp * sig * env


def _synth_epic_brass(
    buf: np.ndarray,
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
) -> None:
    """Cuivres & violons héroïques doublés à l'octave avec vibrato expressif."""
    end = min(buf.size, start_idx + dur_samples)
    n = end - max(0, start_idx)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float64) / float(sr)
    att = max(1, int(0.042 * sr))
    rel = max(1, int(0.085 * sr))
    env = np.ones(n, dtype=np.float64)
    if att < n:
        env[:att] = 0.5 - 0.5 * np.cos(math.pi * np.arange(att) / att)
    if rel < n:
        env[-rel:] = 0.5 - 0.5 * np.cos(math.pi * np.arange(rel - 1, -1, -1) / rel)
    vib = 0.0042 * np.sin(_TWO_PI * 5.2 * t) * np.minimum(1.0, t / 0.16)
    ph = _TWO_PI * freq * t * (1.0 + vib)
    sig = (
        0.48 * np.sin(ph)
        + 0.28 * np.sin(ph * 2.0)
        + 0.15 * np.sin(ph * 3.0) * np.exp(-1.2 * t)
        + 0.09 * np.sin(ph * 4.0) * np.exp(-2.2 * t)
    )
    buf[start_idx:end] += amp * sig * env


def _apply_hall_reverb(buf: np.ndarray, sr: int) -> np.ndarray:
    """Ajoute une réverbération de salle symphonique légère (échos courts amortis)."""
    out = buf.copy()
    for delay_s, gain in ((0.085, 0.20), (0.165, 0.13), (0.275, 0.08)):
        d_idx = int(round(delay_s * sr))
        if 0 < d_idx < out.size:
            out[d_idx:] += gain * buf[:-d_idx]
    return out


def _encode_wav(buf: np.ndarray | list[float], sample_rate: int, peak_ratio: float = 0.78) -> bytes:
    arr = np.asarray(buf, dtype=np.float64)
    total_samples = arr.size
    if total_samples == 0:
        arr = np.zeros(256, dtype=np.float64)
        total_samples = 256
    peak = float(np.max(np.abs(arr)))
    scale = (peak_ratio * 32767.0) / max(peak, 1e-6)
    fade_samples = min(320, max(2, total_samples // 12))
    env = np.ones(total_samples, dtype=np.float64)
    ramp_in = 0.5 - 0.5 * np.cos(math.pi * np.arange(fade_samples) / fade_samples)
    ramp_out = ramp_in[::-1]
    env[:fade_samples] = ramp_in
    env[-fade_samples:] = np.minimum(env[-fade_samples:], ramp_out)
    pcm_vals = np.clip(np.rint(arr * scale * env), -32767, 32767).astype("<i2")
    pcm = array.array("h", pcm_vals.tolist())

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return out.getvalue()


def generate_sfx_wav(
    sfx_name: str, sample_rate: int = 22050, variant: int = 0
) -> bytes:
    """Génère un bruitage doux et varié (enveloppes souples + filtrage passe-bas)."""
    if sfx_name not in SFX_NAMES:
        raise ValueError(f"Effet sonore inconnu: {sfx_name}")

    v_idx = int(variant) % SFX_VARIANTS_COUNT
    pitch_mul = (0.95, 1.0, 1.06)[v_idx]
    decay_mul = (1.06, 1.0, 0.94)[v_idx]

    if sfx_name == "click":
        # Petit tapotement boisé / pièce feutrée sans cliquetis aigu
        n = int(0.075 * sample_rate)
        t = np.arange(n, dtype=np.float64) / float(sample_rate)
        f0 = 490.0 * pitch_mul
        freq = f0 + 180.0 * np.exp(-65.0 * t)
        env = np.minimum(1.0, t / 0.005) * np.exp(-38.0 * decay_mul * t)
        buf = (0.78 * np.sin(_TWO_PI * freq * t) + 0.22 * np.sin(_TWO_PI * f0 * 1.5 * t)) * env
        buf = _lowpass_filter(buf, 1650.0, sample_rate)
        return _encode_wav(buf, sample_rate, 0.64)

    if sfx_name == "buy":
        # Quinte douce de harpe / bois (pas d'harmoniques stridentes)
        n = int(0.18 * sample_rate)
        buf = np.zeros(n, dtype=np.float64)
        base_f = 440.0 * pitch_mul
        _synth_harp(buf, 0, int(0.12 * sample_rate), base_f, 0.72, sample_rate, decay=16.0)
        _synth_harp(buf, int(0.055 * sample_rate), n - int(0.055 * sample_rate), base_f * 1.5, 0.85, sample_rate, decay=14.0)
        buf = _lowpass_filter(buf, 2300.0, sample_rate)
        return _encode_wav(buf, sample_rate, 0.68)

    if sfx_name == "damage_taken":
        # Coup sourd grave et boisé (enveloppe ronde, zéro souffle strident)
        n = int(0.20 * sample_rate)
        t = np.arange(n, dtype=np.float64) / float(sample_rate)
        f_base = 112.0 * pitch_mul
        freq = f_base - 52.0 * np.minimum(1.0, t / 0.14)
        env = np.minimum(1.0, t / 0.010) * np.exp(-15.0 * decay_mul * t)
        thud = 0.82 * np.sin(_TWO_PI * freq * t) + 0.18 * np.sin(_TWO_PI * (freq * 1.9) * t)
        buf = _lowpass_filter(thud * env, 720.0, sample_rate)
        return _encode_wav(buf, sample_rate, 0.72)

    if sfx_name == "enemy_deploy":
        # Cor de guerre velouté grave
        n = int(0.26 * sample_rate)
        t = np.arange(n, dtype=np.float64) / float(sample_rate)
        f0 = 185.0 * pitch_mul
        env = np.minimum(1.0, t / 0.028) * np.exp(-8.5 * decay_mul * t)
        horn = (
            0.68 * np.sin(_TWO_PI * f0 * t)
            + 0.24 * np.sin(_TWO_PI * (f0 * 1.5) * t)
            + 0.08 * np.sin(_TWO_PI * (f0 * 2.0) * t)
        )
        buf = _lowpass_filter(horn * env, 1150.0, sample_rate)
        return _encode_wav(buf, sample_rate, 0.66)

    if sfx_name == "spell":
        # Accord cristallin doux montant
        n = int(0.34 * sample_rate)
        buf = np.zeros(n, dtype=np.float64)
        f0 = 392.0 * pitch_mul
        for step_i, ratio in enumerate((1.0, 1.25, 1.5, 2.0)):
            s0 = int(step_i * 0.032 * sample_rate)
            _synth_harp(buf, s0, n - s0, f0 * ratio, 0.42, sample_rate, decay=7.5)
        buf = _lowpass_filter(buf, 2250.0, sample_rate)
        return _encode_wav(buf, sample_rate, 0.70)

    if sfx_name == "attack":
        # Impact court et feutré (sans bruit blanc agressif)
        n = int(0.12 * sample_rate)
        t = np.arange(n, dtype=np.float64) / float(sample_rate)
        f0 = 260.0 * pitch_mul
        env = np.minimum(1.0, t / 0.006) * np.exp(-28.0 * decay_mul * t)
        body = (
            0.68 * np.sin(_TWO_PI * (f0 + 130.0 * np.exp(-36.0 * t)) * t)
            + 0.32 * np.sin(_TWO_PI * (f0 * 1.48) * t)
        )
        buf = _lowpass_filter(body * env, 1350.0, sample_rate)
        return _encode_wav(buf, sample_rate, 0.62)

    if sfx_name == "age_up":
        notes = [(0.0, 0.18, 392.0), (0.11, 0.18, 493.88), (0.22, 0.28, 587.33)]
        n = int(0.50 * sample_rate)
    elif sfx_name == "victory":
        notes = [
            (0.0, 0.18, 392.0),
            (0.12, 0.18, 493.88),
            (0.24, 0.18, 587.33),
            (0.36, 0.32, 783.99),
        ]
        n = int(0.68 * sample_rate)
    else:  # defeat
        notes = [
            (0.0, 0.22, 329.63),
            (0.17, 0.22, 293.66),
            (0.34, 0.30, 246.94),
        ]
        n = int(0.64 * sample_rate)

    buf = np.zeros(n, dtype=np.float64)
    for start_s, dur_s, freq in notes:
        s0 = int(start_s * sample_rate)
        dn = min(n - s0, int(dur_s * sample_rate))
        _synth_flute(buf, s0, dn, freq * pitch_mul, 0.58, sample_rate, warmth=0.22)
    buf = _lowpass_filter(buf, 2200.0 if sfx_name != "defeat" else 1450.0, sample_rate)
    return _encode_wav(buf, sample_rate, 0.72)


def _render_theme_buffer(theme_index: int, sample_rate: int = 22050) -> np.ndarray:
    idx = int(theme_index) % len(MUSIC_THEMES)
    if idx == 0:
        # Thème 0 : Assaut de l'Aube (Ré Mineur symphonique façon Age of War, 130 BPM, ~14.8s)
        bpm = 130.0
        chords = [
            (38, (50, 57, 62, 65)),  # Dm
            (34, (46, 53, 58, 62)),  # Bb
            (36, (48, 55, 60, 64)),  # C
            (33, (45, 52, 57, 61)),  # A
            (38, (50, 57, 62, 65)),  # Dm
            (34, (46, 53, 58, 62)),  # Bb
            (36, (48, 55, 60, 64)),  # C
            (38, (50, 57, 62, 69)),  # Dm
        ]
        melody = [
            (0.0, 1.5, 62), (1.5, 0.5, 65), (2.0, 1.0, 69), (3.0, 1.0, 67),
            (4.0, 1.5, 65), (5.5, 0.5, 67), (6.0, 2.0, 69),
            (8.0, 1.0, 72), (9.0, 1.0, 74), (10.0, 1.0, 72), (11.0, 1.0, 69),
            (12.0, 1.5, 67), (13.5, 0.5, 65), (14.0, 2.0, 64),
            (16.0, 1.5, 62), (17.5, 0.5, 65), (18.0, 1.0, 69), (19.0, 1.0, 74),
            (20.0, 1.5, 72), (21.5, 0.5, 70), (22.0, 2.0, 69),
            (24.0, 1.0, 67), (25.0, 1.0, 69), (26.0, 1.0, 72), (27.0, 1.0, 74),
            (28.0, 3.0, 74), (31.0, 1.0, 69),
        ]
        cutoff = 3400.0
    elif idx == 1:
        # Thème 1 : Marche des Bâtisseurs (Sol Mineur épique, 124 BPM, ~15.5s)
        bpm = 124.0
        chords = [
            (43, (55, 58, 62, 67)),  # Gm
            (39, (51, 55, 58, 63)),  # Eb
            (41, (53, 57, 60, 65)),  # F
            (38, (50, 54, 57, 62)),  # D
            (43, (55, 58, 62, 67)),  # Gm
            (39, (51, 55, 58, 63)),  # Eb
            (41, (53, 57, 60, 65)),  # F
            (43, (55, 58, 62, 67)),  # Gm
        ]
        melody = [
            (0.0, 1.0, 67), (1.0, 1.0, 70), (2.0, 1.5, 74), (3.5, 0.5, 72),
            (4.0, 1.5, 70), (5.5, 0.5, 67), (6.0, 2.0, 65),
            (8.0, 1.0, 69), (9.0, 1.0, 72), (10.0, 1.0, 75), (11.0, 1.0, 74),
            (12.0, 2.0, 70), (14.0, 2.0, 69),
            (16.0, 1.0, 67), (17.0, 1.0, 70), (18.0, 1.0, 74), (19.0, 1.0, 79),
            (20.0, 1.5, 77), (21.5, 0.5, 75), (22.0, 2.0, 74),
            (24.0, 1.0, 72), (25.0, 1.0, 74), (26.0, 2.0, 75),
            (28.0, 3.0, 74), (31.0, 1.0, 70),
        ]
        cutoff = 3300.0
    else:
        # Thème 2 : Citadelle Étoilée (La Mineur héroïque, 120 BPM, ~16.0s)
        bpm = 120.0
        chords = [
            (33, (45, 52, 57, 60)),  # Am
            (41, (53, 57, 60, 65)),  # F
            (36, (48, 52, 55, 60)),  # C
            (43, (50, 55, 59, 62)),  # G
            (38, (50, 53, 57, 62)),  # Dm
            (33, (45, 52, 57, 60)),  # Am
            (40, (52, 56, 59, 64)),  # E
            (33, (45, 52, 57, 64)),  # Am
        ]
        melody = [
            (0.0, 1.5, 69), (1.5, 0.5, 71), (2.0, 1.0, 72), (3.0, 1.0, 76),
            (4.0, 2.0, 74), (6.0, 1.0, 72), (7.0, 1.0, 69),
            (8.0, 1.5, 72), (9.5, 0.5, 74), (10.0, 2.0, 76),
            (12.0, 2.0, 79), (14.0, 2.0, 74),
            (16.0, 1.5, 74), (17.5, 0.5, 72), (18.0, 1.0, 71), (19.0, 1.0, 69),
            (20.0, 2.0, 72), (22.0, 2.0, 69),
            (24.0, 1.5, 68), (25.5, 0.5, 71), (26.0, 1.0, 74), (27.0, 1.0, 76),
            (28.0, 3.0, 72), (31.0, 1.0, 69),
        ]
        cutoff = 3150.0

    beat_sec = 60.0 / bpm
    total_beats = 32
    total_samples = int(round(total_beats * beat_sec * sample_rate))
    buf = np.zeros(total_samples, dtype=np.float64)

    for bar_idx, (bass_midi, chord_notes) in enumerate(chords):
        bar_beat = bar_idx * 4.0
        bar_s0 = int(round(bar_beat * beat_sec * sample_rate))
        bar_dur = int(round(4.0 * beat_sec * sample_rate))

        # Nappes orchestrales larges en fond
        for n_midi in chord_notes[:3]:
            _synth_pad(buf, bar_s0, bar_dur, _midi_to_hz(n_midi), 0.11, sample_rate)

        # Basse marquée sur les 4 temps (élan martial Age of War)
        for b_step, b_amp in ((0.0, 0.28), (1.0, 0.16), (2.0, 0.24), (3.0, 0.18)):
            pos = int(round((bar_beat + b_step) * beat_sec * sample_rate))
            dur = int(round(0.85 * beat_sec * sample_rate))
            _synth_bass_warm(buf, pos, dur, _midi_to_hz(bass_midi), b_amp, sample_rate)

        # Ostinato de cordes spiccato en doubles-croches / croches (moteur rythmique)
        spic_dur = int(round(0.42 * beat_sec * sample_rate))
        for step in range(8):
            pos = int(round((bar_beat + step * 0.5) * beat_sec * sample_rate))
            n_midi = chord_notes[step % len(chord_notes)]
            _synth_spiccato_strings(
                buf,
                pos,
                spic_dur,
                _midi_to_hz(n_midi + (12 if step % 2 == 1 else 0)),
                0.15 if step % 2 == 0 else 0.10,
                sample_rate,
            )

        # Percussions de bataille (grosse caisse sur 1 & 3, caisse/tom sur 2 & 4)
        for beat_off, base_hz, d_amp in ((0.0, 62.0, 0.30), (1.0, 108.0, 0.16), (2.0, 66.0, 0.26), (3.0, 114.0, 0.18), (3.5, 96.0, 0.12)):
            pos = int(round((bar_beat + beat_off) * beat_sec * sample_rate))
            _synth_soft_drum(buf, pos, sample_rate, base_hz, d_amp)

    for start_b, dur_b, midi_m in melody:
        s0 = int(round(start_b * beat_sec * sample_rate))
        dn = max(128, int(round(dur_b * beat_sec * sample_rate)))
        _synth_epic_brass(buf, s0, dn, _midi_to_hz(midi_m), 0.24, sample_rate)
        _synth_flute(buf, s0, dn, _midi_to_hz(midi_m + 12), 0.12, sample_rate, warmth=0.22)

    buf = _apply_hall_reverb(buf, sample_rate)
    return _lowpass_filter(buf, cutoff, sample_rate)


def generate_theme_wav(theme_index: int = 0, sample_rate: int = 22050) -> bytes:
    """Génère l'un des 3 thèmes musicaux doux et atmosphériques en WAV PCM 16-bit mono."""
    buf = _render_theme_buffer(theme_index, sample_rate=sample_rate)
    return _encode_wav(buf, sample_rate, 0.74)


def generate_epic_loop_wav(sample_rate: int = 22050) -> bytes:
    """Génère le thème principal doux (> 10s, compatible boucle infinie et fondu)."""
    return generate_theme_wav(0, sample_rate=sample_rate)


class EpicMusicPlayer:
    """Lecteur playlist multi-thèmes (fondu enchaîné) + SFX variés + Mute [M]."""

    def __init__(
        self,
        enabled: bool | None = None,
        volume: float = 0.30,
        sfx_volume: float = 0.50,
    ) -> None:
        if enabled is None:
            enabled = os.environ.get("SDL_VIDEODRIVER", "").lower() != "dummy"
        self._enabled = bool(enabled)
        self._volume = max(0.0, min(1.0, float(volume)))
        self._sfx_volume = max(0.0, min(1.0, float(sfx_volume)))
        self._music_enabled = True
        self._sfx_enabled = True
        self._muted = False
        self._available = False
        self._using_external_music = False
        self._external_track_path: Path | None = None
        self._theme_sounds: list[Any] = []
        self._theme_durations: list[float] = []
        self._current_theme_idx: int = 0
        self._active_channels: list[Any] = []
        self._sfx_sounds: dict[str, list[Any]] = {}
        self._sfx_variant_idx: dict[str, int] = {}
        self._sfx_history: list[str] = []
        self._last_sfx_time: dict[str, float] = {}
        self._stop_requested = False
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    @property
    def muted(self) -> bool:
        with self._lock:
            return self._muted

    @property
    def music_enabled(self) -> bool:
        with self._lock:
            return self._music_enabled

    @property
    def sfx_enabled(self) -> bool:
        with self._lock:
            return self._sfx_enabled

    @property
    def music_volume(self) -> float:
        with self._lock:
            return self._volume

    @property
    def sfx_volume(self) -> float:
        with self._lock:
            return self._sfx_volume

    @property
    def available(self) -> bool:
        with self._lock:
            return self._available

    @property
    def current_theme_name(self) -> str:
        with self._lock:
            return MUSIC_THEMES[self._current_theme_idx % len(MUSIC_THEMES)]

    @property
    def sfx_history(self) -> list[str]:
        with self._lock:
            return list(self._sfx_history)

    def _apply_volumes_locked(self) -> None:
        vol = 0.0 if (self._muted or not self._music_enabled) else self._volume
        sfx_vol = 0.0 if (self._muted or not self._sfx_enabled) else self._sfx_volume
        if self._using_external_music:
            try:
                pygame.mixer.music.set_volume(vol)
            except pygame.error:
                pass
        for snd in self._theme_sounds:
            try:
                snd.set_volume(vol)
            except pygame.error:
                pass
        for ch in self._active_channels:
            if ch is not None:
                try:
                    ch.set_volume(vol)
                except pygame.error:
                    pass
        for variants in self._sfx_sounds.values():
            for snd in variants:
                try:
                    snd.set_volume(sfx_vol)
                except pygame.error:
                    pass

    def start(self) -> None:
        with self._lock:
            if not self._enabled or self._thread is not None:
                return
            self._stop_requested = False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._init_and_play, daemon=True)
            self._thread.start()

    def _init_and_play(self) -> None:
        try:
            ext_track = find_external_music_track()
            sfx_bytes_map = {
                name: [generate_sfx_wav(name, variant=v) for v in range(SFX_VARIANTS_COUNT)]
                for name in SFX_NAMES
            }
            with self._lock:
                if self._stop_requested:
                    return
            if not pygame.mixer.get_init():
                if ext_track is not None:
                    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
                else:
                    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=1024)
            pygame.mixer.set_num_channels(16)

            sfx_loaded: dict[str, list[Any]] = {
                name: [pygame.mixer.Sound(file=io.BytesIO(raw)) for raw in raw_list]
                for name, raw_list in sfx_bytes_map.items()
            }

            if ext_track is not None:
                try:
                    pygame.mixer.music.load(str(ext_track))
                    with self._lock:
                        if self._stop_requested:
                            return
                        self._using_external_music = True
                        self._external_track_path = ext_track
                        self._sfx_sounds = sfx_loaded
                        self._available = True
                        self._apply_volumes_locked()
                        pygame.mixer.music.play(-1, fade_ms=1400)
                        self._apply_volumes_locked()
                    return
                except pygame.error:
                    with self._lock:
                        self._using_external_music = False
                        self._external_track_path = None

            theme0_bytes = generate_theme_wav(0)
            snd0 = pygame.mixer.Sound(file=io.BytesIO(theme0_bytes))
            with self._lock:
                if self._stop_requested:
                    return
                self._theme_sounds = [snd0]
                self._theme_durations = [max(4.0, float(snd0.get_length()))]
                self._sfx_sounds = sfx_loaded
                self._available = True
                self._apply_volumes_locked()
                ch0 = snd0.play(fade_ms=1400)
                if ch0 is not None:
                    self._active_channels = [ch0]
                self._apply_volumes_locked()

            # Pré-charger les 2 autres thèmes atmosphériques en arrière-plan
            extra_sounds: list[Any] = []
            extra_durs: list[float] = []
            for t_idx in range(1, len(MUSIC_THEMES)):
                if self._stop_event.is_set():
                    return
                raw_t = generate_theme_wav(t_idx)
                s_t = pygame.mixer.Sound(file=io.BytesIO(raw_t))
                extra_sounds.append(s_t)
                extra_durs.append(max(4.0, float(s_t.get_length())))
            with self._lock:
                if self._stop_requested:
                    return
                self._theme_sounds.extend(extra_sounds)
                self._theme_durations.extend(extra_durs)
                self._apply_volumes_locked()

            # Boucle d'enchaînement en fondu enchaîné (crossfade 1.8s)
            crossfade_sec = 1.8
            track_started = time.monotonic()
            while not self._stop_event.wait(0.2):
                with self._lock:
                    if self._stop_requested or not self._theme_sounds:
                        return
                    cur_dur = self._theme_durations[self._current_theme_idx]
                    n_themes = len(self._theme_sounds)
                if time.monotonic() - track_started >= max(2.0, cur_dur - crossfade_sec):
                    with self._lock:
                        if self._stop_requested or not self._theme_sounds:
                            return
                        prev_channels = list(self._active_channels)
                        self._current_theme_idx = (self._current_theme_idx + 1) % n_themes
                        nxt_snd = self._theme_sounds[self._current_theme_idx]
                        vol = 0.0 if (self._muted or not self._music_enabled) else self._volume
                        nxt_snd.set_volume(vol)
                        nxt_ch = nxt_snd.play(fade_ms=int(crossfade_sec * 1000))
                        self._active_channels = [nxt_ch] if nxt_ch is not None else []
                        self._apply_volumes_locked()
                    for old_ch in prev_channels:
                        if old_ch is not None:
                            try:
                                old_ch.fadeout(int(crossfade_sec * 1000))
                            except pygame.error:
                                pass
                    track_started = time.monotonic()
        except (pygame.error, OSError, RuntimeError):
            with self._lock:
                self._available = False

    def play_sfx(self, name: str, cooldown_sec: float = 0.06) -> bool:
        if name not in SFX_NAMES:
            return False
        now = time.monotonic()
        with self._lock:
            if self._muted or not self._sfx_enabled or self._sfx_volume <= 0.0:
                return False
            last_t = self._last_sfx_time.get(name, -999.0)
            if now - last_t < cooldown_sec:
                return False
            self._last_sfx_time[name] = now
            self._sfx_history.append(name)
            variants = self._sfx_sounds.get(name, [])
            v_idx = self._sfx_variant_idx.get(name, 0) % max(1, len(variants))
            self._sfx_variant_idx[name] = (v_idx + 1) % max(1, len(variants))
            snd = variants[v_idx] if variants else None
            eff_sfx_vol = self._sfx_volume
        if snd is not None:
            try:
                snd.set_volume(eff_sfx_vol)
                snd.play()
            except pygame.error:
                pass
        return True

    def set_music_enabled(self, enabled: bool) -> bool:
        with self._lock:
            self._music_enabled = bool(enabled)
            self._apply_volumes_locked()
            return self._music_enabled

    def toggle_music(self) -> bool:
        with self._lock:
            self._music_enabled = not self._music_enabled
            self._apply_volumes_locked()
            return self._music_enabled

    def set_sfx_enabled(self, enabled: bool) -> bool:
        with self._lock:
            self._sfx_enabled = bool(enabled)
            self._apply_volumes_locked()
            return self._sfx_enabled

    def toggle_sfx(self) -> bool:
        with self._lock:
            self._sfx_enabled = not self._sfx_enabled
            self._apply_volumes_locked()
            return self._sfx_enabled

    def set_music_volume(self, volume: float) -> float:
        with self._lock:
            self._volume = max(0.0, min(1.0, float(volume)))
            self._apply_volumes_locked()
            return self._volume

    def set_sfx_volume(self, volume: float) -> float:
        with self._lock:
            self._sfx_volume = max(0.0, min(1.0, float(volume)))
            self._apply_volumes_locked()
            return self._sfx_volume

    def set_muted(self, muted: bool) -> None:
        with self._lock:
            self._muted = bool(muted)
            self._apply_volumes_locked()

    def toggle_mute(self) -> bool:
        with self._lock:
            new_state = not self._muted
        self.set_muted(new_state)
        return new_state

    def stop(self) -> None:
        with self._lock:
            self._stop_requested = True
            self._stop_event.set()
            was_external = self._using_external_music
            self._using_external_music = False
            self._external_track_path = None
            channels = list(self._active_channels)
            themes = list(self._theme_sounds)
            sfx_lists = [list(vs) for vs in self._sfx_sounds.values()]
            self._active_channels.clear()
            self._theme_sounds.clear()
            self._theme_durations.clear()
            self._sfx_sounds.clear()
            self._available = False
        if was_external and pygame.mixer.get_init():
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass
        for ch in channels:
            if ch is not None:
                try:
                    ch.stop()
                except pygame.error:
                    pass
        for snd in themes:
            try:
                snd.stop()
            except pygame.error:
                pass
        for vs in sfx_lists:
            for snd in vs:
                try:
                    snd.stop()
                except pygame.error:
                    pass
        if pygame.mixer.get_init():
            try:
                pygame.mixer.quit()
            except pygame.error:
                pass
