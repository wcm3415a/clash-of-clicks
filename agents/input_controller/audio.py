#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

"""Générateur procédural de musique épique style 'Age of War' (Python pur + pygame.mixer)."""

from __future__ import annotations

import array
import io
import math
import os
import threading
import time
import wave
from typing import Any

import pygame

_TWO_PI = 2.0 * math.pi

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


def _mix_lead(
    buf: list[float],
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
    cache: dict[tuple[str, int, int], list[float]],
    midi: int,
) -> None:
    key = ("lead", midi, dur_samples)
    wave_seg = cache.get(key)
    if wave_seg is None:
        attack = max(1, int(0.018 * sr))
        release = max(1, int(0.055 * sr))
        inv_sr = 1.0 / sr
        w1 = _TWO_PI * freq
        w2 = _TWO_PI * (freq * 2.0)
        w3 = _TWO_PI * (freq * 3.0)
        vib_w = _TWO_PI * 5.2
        wave_seg = [0.0] * dur_samples
        for i in range(dur_samples):
            t = i * inv_sr
            env = 1.0
            if i < attack:
                env = i / attack
            elif i > dur_samples - release:
                env = max(0.0, (dur_samples - i) / release)
            vib = 0.004 * math.sin(vib_w * t) if i > attack else 0.0
            phase_mul = 1.0 + vib
            val = (
                0.62 * math.sin(w1 * t * phase_mul)
                + 0.26 * math.sin(w2 * t * phase_mul)
                + 0.12 * math.sin(w3 * t * phase_mul)
            )
            wave_seg[i] = val * env
        cache[key] = wave_seg

    end = min(len(buf), start_idx + dur_samples)
    for idx in range(start_idx, end):
        buf[idx] += amp * wave_seg[idx - start_idx]


def _mix_strings(
    buf: list[float],
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
    cache: dict[tuple[str, int, int], list[float]],
    midi: int,
) -> None:
    key = ("str", midi, dur_samples)
    wave_seg = cache.get(key)
    if wave_seg is None:
        attack = max(1, int(0.06 * sr))
        release = max(1, int(0.08 * sr))
        inv_sr = 1.0 / sr
        w1 = _TWO_PI * freq
        w1_det = _TWO_PI * (freq * 1.0045)
        w2 = _TWO_PI * (freq * 2.0)
        wave_seg = [0.0] * dur_samples
        for i in range(dur_samples):
            t = i * inv_sr
            env = 1.0
            if i < attack:
                env = i / attack
            elif i > dur_samples - release:
                env = max(0.0, (dur_samples - i) / release)
            val = (
                0.48 * math.sin(w1 * t)
                + 0.36 * math.sin(w1_det * t)
                + 0.16 * math.sin(w2 * t)
            )
            wave_seg[i] = val * env
        cache[key] = wave_seg

    end = min(len(buf), start_idx + dur_samples)
    for idx in range(start_idx, end):
        buf[idx] += amp * wave_seg[idx - start_idx]


def _mix_bass(
    buf: list[float],
    start_idx: int,
    dur_samples: int,
    freq: float,
    amp: float,
    sr: int,
    cache: dict[tuple[str, int, int], list[float]],
    midi: int,
) -> None:
    key = ("bass", midi, dur_samples)
    wave_seg = cache.get(key)
    if wave_seg is None:
        attack = max(1, int(0.008 * sr))
        inv_sr = 1.0 / sr
        w1 = _TWO_PI * freq
        w2 = _TWO_PI * (freq * 2.0)
        wave_seg = [0.0] * dur_samples
        for i in range(dur_samples):
            t = i * inv_sr
            env = (i / attack) if i < attack else math.exp(-3.4 * t)
            val = 0.72 * math.sin(w1 * t) + 0.28 * math.sin(w2 * t)
            wave_seg[i] = val * env
        cache[key] = wave_seg

    end = min(len(buf), start_idx + dur_samples)
    for idx in range(start_idx, end):
        buf[idx] += amp * wave_seg[idx - start_idx]


def _mix_kick(buf: list[float], start_idx: int, sr: int, kick_wave: list[float], amp: float) -> None:
    end = min(len(buf), start_idx + len(kick_wave))
    for idx in range(start_idx, end):
        buf[idx] += amp * kick_wave[idx - start_idx]


def _mix_snare(buf: list[float], start_idx: int, sr: int, snare_wave: list[float], amp: float) -> None:
    del sr
    end = min(len(buf), start_idx + len(snare_wave))
    for idx in range(start_idx, end):
        buf[idx] += amp * snare_wave[idx - start_idx]


def _encode_wav(buf: list[float], sample_rate: int, peak_ratio: float = 0.86) -> bytes:
    total_samples = len(buf)
    peak = max((abs(x) for x in buf), default=1.0)
    scale = (peak_ratio * 32767.0) / max(peak, 1e-6)
    fade_samples = min(220, max(1, total_samples // 10))
    pcm = array.array("h", [0] * total_samples)
    for i, val in enumerate(buf):
        env = 1.0
        if i < fade_samples:
            env = i / fade_samples
        elif i >= total_samples - fade_samples:
            env = (total_samples - 1 - i) / fade_samples
        sample_int = int(round(val * scale * env))
        if sample_int > 32767:
            sample_int = 32767
        elif sample_int < -32767:
            sample_int = -32767
        pcm[i] = sample_int

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return out.getvalue()


def generate_sfx_wav(sfx_name: str, sample_rate: int = 22050) -> bytes:
    """Génère un bruitage court en Python pur (WAV PCM 16-bit mono)."""
    if sfx_name not in SFX_NAMES:
        raise ValueError(f"Effet sonore inconnu: {sfx_name}")

    inv_sr = 1.0 / sample_rate

    if sfx_name == "click":
        n = int(0.065 * sample_rate)
        buf = [
            (
                0.7 * math.sin(_TWO_PI * (920.0 + 480.0 * math.exp(-55.0 * (i * inv_sr))) * (i * inv_sr))
                + 0.3 * math.sin(_TWO_PI * 1840.0 * (i * inv_sr))
            )
            * math.exp(-42.0 * (i * inv_sr))
            for i in range(n)
        ]
        return _encode_wav(buf, sample_rate, 0.80)

    if sfx_name == "buy":
        n = int(0.15 * sample_rate)
        half = n // 2
        buf = [0.0] * n
        for i in range(n):
            t = i * inv_sr
            freq = 660.0 if i < half else 990.0
            local_t = t if i < half else (i - half) * inv_sr
            env = math.exp(-18.0 * local_t)
            buf[i] = (0.72 * math.sin(_TWO_PI * freq * t) + 0.28 * math.sin(_TWO_PI * freq * 2.0 * t)) * env
        return _encode_wav(buf, sample_rate, 0.82)

    if sfx_name == "damage_taken":
        n = int(0.19 * sample_rate)
        buf: list[float] = [0.0] * n
        rng_state = 987654
        for i in range(n):
            t = i * inv_sr
            rng_state = (1103515245 * rng_state + 12345) & 0x7FFFFFFF
            noise = (rng_state / 0x3FFFFFFF) - 1.0
            thud = math.sin(_TWO_PI * (145.0 - 70.0 * min(1.0, t / 0.14)) * t)
            buf[i] = (0.72 * thud + 0.28 * noise) * math.exp(-14.0 * t)
        return _encode_wav(buf, sample_rate, 0.86)

    if sfx_name == "enemy_deploy":
        # Cor de guerre grave + cliquetis métallique
        n = int(0.24 * sample_rate)
        buf = [0.0] * n
        for i in range(n):
            t = i * inv_sr
            horn = 0.58 * math.sin(_TWO_PI * 220.0 * t) + 0.26 * math.sin(_TWO_PI * 330.0 * t)
            clank = 0.32 * math.sin(_TWO_PI * 1120.0 * t) * math.exp(-26.0 * t)
            env = min(1.0, t / 0.02) * math.exp(-7.5 * t)
            buf[i] = horn * env + clank
        return _encode_wav(buf, sample_rate, 0.82)

    if sfx_name == "spell":
        n = int(0.30 * sample_rate)
        buf = [
            (
                0.6 * math.sin(_TWO_PI * (420.0 + 780.0 * (i / n)) * (i * inv_sr))
                + 0.4 * math.sin(_TWO_PI * (630.0 + 1170.0 * (i / n)) * (i * inv_sr))
            )
            * min(1.0, (i * inv_sr) / 0.03)
            * math.exp(-5.0 * (i * inv_sr))
            for i in range(n)
        ]
        return _encode_wav(buf, sample_rate, 0.82)

    if sfx_name == "attack":
        n = int(0.11 * sample_rate)
        buf = [0.0] * n
        rng_state = 135791
        for i in range(n):
            t = i * inv_sr
            rng_state = (1103515245 * rng_state + 12345) & 0x7FFFFFFF
            noise = (rng_state / 0x3FFFFFFF) - 1.0
            clash = math.sin(_TWO_PI * (360.0 + 280.0 * math.exp(-32.0 * t)) * t)
            buf[i] = (0.62 * clash + 0.38 * noise) * math.exp(-26.0 * t)
        return _encode_wav(buf, sample_rate, 0.78)

    if sfx_name == "age_up":
        notes = [(0.0, 0.14, 523.25), (0.11, 0.14, 659.25), (0.22, 0.24, 783.99)]
        n = int(0.46 * sample_rate)
    elif sfx_name == "victory":
        notes = [
            (0.0, 0.15, 523.25),
            (0.12, 0.15, 659.25),
            (0.24, 0.15, 783.99),
            (0.36, 0.28, 1046.50),
        ]
        n = int(0.64 * sample_rate)
    else:  # defeat
        notes = [
            (0.0, 0.18, 392.00),
            (0.16, 0.18, 349.23),
            (0.32, 0.26, 293.66),
        ]
        n = int(0.58 * sample_rate)

    buf = [0.0] * n
    for start_s, dur_s, freq in notes:
        s0 = int(start_s * sample_rate)
        dn = min(n - s0, int(dur_s * sample_rate))
        for j in range(dn):
            t = j * inv_sr
            env = min(1.0, t / 0.015) * math.exp(-5.5 * t)
            buf[s0 + j] += (
                0.66 * math.sin(_TWO_PI * freq * t)
                + 0.24 * math.sin(_TWO_PI * freq * 2.0 * t)
                + 0.10 * math.sin(_TWO_PI * freq * 3.0 * t)
            ) * env
    return _encode_wav(buf, sample_rate, 0.84)


def generate_epic_loop_wav(sample_rate: int = 22050) -> bytes:
    """Génère une boucle WAV héroïque style 'Age of War' (Ré mineur, 132 BPM, 8 mesures)."""
    bpm = 132.0
    beat_sec = 60.0 / bpm
    total_beats = 32  # 8 mesures en 4/4 (~14.55 s)
    total_samples = int(round(total_beats * beat_sec * sample_rate))
    buf = [0.0] * total_samples
    cache: dict[tuple[str, int, int], list[float]] = {}

    # Progression épique en Ré mineur : Dm - Bb - F - C - Gm - Dm - A - Dm
    chords = [
        (50, (62, 65, 69)),  # Dm
        (46, (58, 62, 65)),  # Bb
        (53, (65, 69, 72)),  # F
        (48, (60, 64, 67)),  # C
        (43, (55, 58, 62)),  # Gm
        (50, (62, 65, 69)),  # Dm
        (45, (57, 61, 64)),  # A
        (50, (62, 65, 69)),  # Dm
    ]

    # Pré-calcul percussion (kick + snare déterministe)
    kick_len = int(0.14 * sample_rate)
    kick_wave = [
        math.sin(_TWO_PI * (45.0 + 75.0 * math.exp(-26.0 * (i / sample_rate))) * (i / sample_rate))
        * math.exp(-16.0 * (i / sample_rate))
        for i in range(kick_len)
    ]
    snare_len = int(0.09 * sample_rate)
    rng_state = 1234567
    snare_wave: list[float] = []
    for i in range(snare_len):
        rng_state = (1103515245 * rng_state + 12345) & 0x7FFFFFFF
        noise = ((rng_state / 0x3FFFFFFF) - 1.0)
        t = i / sample_rate
        body = math.sin(_TWO_PI * 195.0 * t) * math.exp(-22.0 * t)
        snare_wave.append((0.68 * noise + 0.32 * body) * math.exp(-24.0 * t))

    # 1. Nappes cordes + ostinato basse + batterie martiale sur les 8 mesures
    for bar_idx, (bass_midi, triad) in enumerate(chords):
        bar_start_beat = bar_idx * 4.0
        bar_start = int(round(bar_start_beat * beat_sec * sample_rate))
        bar_dur = int(round(4.0 * beat_sec * sample_rate))

        for note_midi in triad:
            _mix_strings(
                buf, bar_start, bar_dur, _midi_to_hz(note_midi), 0.11, sample_rate, cache, note_midi
            )

        # Basse galopante à la croche (8 croches par mesure)
        eighth_dur = int(round(0.5 * beat_sec * sample_rate))
        for step in range(8):
            pos = int(round((bar_start_beat + step * 0.5) * beat_sec * sample_rate))
            midi_b = bass_midi if step % 2 == 0 else bass_midi + 12
            _mix_bass(
                buf, pos, eighth_dur, _midi_to_hz(midi_b - 12), 0.24 if step % 2 == 0 else 0.15, sample_rate, cache, midi_b - 12
            )

        # Batterie épique (Kick sur 1, 2.5, 3 ; Snare sur 2, 4)
        for kb in (0.0, 1.5, 2.0):
            _mix_kick(buf, int(round((bar_start_beat + kb) * beat_sec * sample_rate)), sample_rate, kick_wave, 0.36)
        for sb in (1.0, 3.0, 3.75):
            _mix_snare(buf, int(round((bar_start_beat + sb) * beat_sec * sample_rate)), sample_rate, snare_wave, 0.20 if sb < 3.5 else 0.11)

    # 2. Mélodie héroïque principale (style Age of War : montées épiques & arpèges)
    melody: list[tuple[float, float, int]] = [
        # Bar 1 (Dm)
        (0.0, 0.75, 74), (0.75, 0.25, 76), (1.0, 1.0, 77), (2.0, 0.5, 76), (2.5, 0.5, 74), (3.0, 1.0, 69),
        # Bar 2 (Bb)
        (4.0, 0.75, 70), (4.75, 0.25, 74), (5.0, 1.0, 77), (6.0, 1.0, 74), (7.0, 1.0, 70),
        # Bar 3 (F)
        (8.0, 0.75, 72), (8.75, 0.25, 74), (9.0, 1.0, 77), (10.0, 0.5, 81), (10.5, 0.5, 79), (11.0, 1.0, 77),
        # Bar 4 (C)
        (12.0, 1.5, 76), (13.5, 0.5, 74), (14.0, 1.0, 72), (15.0, 1.0, 79),
        # Bar 5 (Gm)
        (16.0, 0.75, 79), (16.75, 0.25, 77), (17.0, 1.0, 74), (18.0, 0.5, 70), (18.5, 0.5, 74), (19.0, 1.0, 79),
        # Bar 6 (Dm)
        (20.0, 0.75, 77), (20.75, 0.25, 76), (21.0, 1.0, 74), (22.0, 0.5, 72), (22.5, 0.5, 74), (23.0, 1.0, 69),
        # Bar 7 (A)
        (24.0, 1.0, 69), (25.0, 0.5, 73), (25.5, 0.5, 76), (26.0, 1.0, 81), (27.0, 1.0, 79),
        # Bar 8 (Dm - résolution épique vers la boucle)
        (28.0, 2.0, 74), (30.0, 0.5, 76), (30.5, 0.5, 77), (31.0, 1.0, 81),
    ]
    for start_b, dur_b, midi_m in melody:
        s_idx = int(round(start_b * beat_sec * sample_rate))
        d_smp = max(64, int(round(dur_b * beat_sec * sample_rate)))
        _mix_lead(buf, s_idx, d_smp, _midi_to_hz(midi_m), 0.34, sample_rate, cache, midi_m)

    # Normalisation douce + fondu court aux bords pour boucle sans clic
    return _encode_wav(buf, sample_rate, 0.86)


class EpicMusicPlayer:
    """Lecteur de musique de fond + effets sonores procéduraux avec Mute [M]."""

    def __init__(
        self,
        enabled: bool | None = None,
        volume: float = 0.32,
        sfx_volume: float = 0.55,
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
        self._sound: Any = None
        self._channel: Any = None
        self._sfx_sounds: dict[str, Any] = {}
        self._sfx_history: list[str] = []
        self._last_sfx_time: dict[str, float] = {}
        self._stop_requested = False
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
    def sfx_history(self) -> list[str]:
        with self._lock:
            return list(self._sfx_history)

    def _apply_volumes_locked(self) -> None:
        vol = 0.0 if (self._muted or not self._music_enabled) else self._volume
        sfx_vol = 0.0 if (self._muted or not self._sfx_enabled) else self._sfx_volume
        if self._sound is not None:
            try:
                self._sound.set_volume(vol)
            except pygame.error:
                pass
        if self._channel is not None:
            try:
                self._channel.set_volume(vol)
            except pygame.error:
                pass
        for snd in self._sfx_sounds.values():
            try:
                snd.set_volume(sfx_vol)
            except pygame.error:
                pass

    def start(self) -> None:
        with self._lock:
            if not self._enabled or self._thread is not None:
                return
            self._stop_requested = False
            self._thread = threading.Thread(target=self._init_and_play, daemon=True)
            self._thread.start()

    def _init_and_play(self) -> None:
        try:
            wav_bytes = generate_epic_loop_wav()
            sfx_bytes = {name: generate_sfx_wav(name) for name in SFX_NAMES}
            with self._lock:
                if self._stop_requested:
                    return
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=1024)
            sound = pygame.mixer.Sound(file=io.BytesIO(wav_bytes))
            sfx_loaded = {
                name: pygame.mixer.Sound(file=io.BytesIO(raw))
                for name, raw in sfx_bytes.items()
            }
            with self._lock:
                if self._stop_requested:
                    return
                self._sound = sound
                self._sfx_sounds = sfx_loaded
                self._available = True
                self._apply_volumes_locked()
                self._channel = sound.play(loops=-1)
                self._apply_volumes_locked()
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
            snd = self._sfx_sounds.get(name)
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
            channel = self._channel
            sound = self._sound
            sfx_sounds = list(self._sfx_sounds.values())
            self._channel = None
            self._sound = None
            self._sfx_sounds.clear()
            self._available = False
        if channel is not None:
            try:
                channel.stop()
            except pygame.error:
                pass
        if sound is not None:
            try:
                sound.stop()
            except pygame.error:
                pass
        for snd in sfx_sounds:
            try:
                snd.stop()
            except pygame.error:
                pass
        if pygame.mixer.get_init():
            try:
                pygame.mixer.quit()
            except pygame.error:
                pass
