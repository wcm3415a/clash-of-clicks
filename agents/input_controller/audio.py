#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

"""Lecteur bande-son MP3 (Age of War) et effets sonores de combat (pygame.mixer)."""

from __future__ import annotations

import os
from pathlib import Path
import threading
import time
from typing import Any

import pygame

_REPO_ROOT = Path(__file__).resolve().parents[2]
_AUDIO_SEARCH_DIRS = (
    _REPO_ROOT / "assets" / "audio" / "age_of_war",
    _REPO_ROOT / "assets" / "audio",
    _REPO_ROOT / "Piste_age_of_wars",
)
_PREFERRED_TRACK_NAMES = (
    "01. Age of War - Theme Song.mp3",
    "glorious_morning.mp3",
    "glorious_morning.ogg",
    "glorious_morning.wav",
)
_MIN_MUSIC_BYTES = 50 * 1024

SFX_FILE_MAP: dict[str, tuple[str, ...]] = {
    "click": ("07. 269.mp3",),
    "buy": ("12. 342.mp3", "15. 470.mp3"),
    "damage_taken": ("03. 235.mp3", "05. 239.mp3", "04. 240.mp3"),
    "enemy_deploy": ("02. 234.mp3",),
    "enemy_deploy_cavalry": ("16. 451 (Horse Crying).mp3",),
    "enemy_deploy_heavy": ("18. 316.mp3",),
    "age_up": ("25. 745.mp3", "15. 470.mp3"),
    "victory": ("22. 591.mp3",),
    "defeat": ("10. 242.mp3", "22. 591.mp3"),
    "spell": ("22. 591.mp3", "20. 680.mp3"),
    "spell_arrows": ("14. 382.mp3", "07. 269.mp3"),
    "spell_heal": ("25. 745.mp3",),
    "spell_lightning": ("24. 733.mp3", "20. 680.mp3"),
    "spell_meteor": ("22. 591.mp3", "13. A large shot by a cannon..mp3"),
    "attack": ("08. Sword Slice 1.mp3", "09. Knife SLash 1.mp3", "03. 235.mp3", "02. 234.mp3"),
    "attack_arrow": ("14. 382.mp3", "07. 269.mp3"),
    "attack_magic": ("20. 680.mp3", "25. 745.mp3"),
    "attack_dragon": ("18. 316.mp3",),
    "attack_cannon": ("23. cannon.mp3", "13. A large shot by a cannon..mp3"),
    "attack_inferno": ("24. 733.mp3",),
    "unit_death": ("04. 240.mp3", "05. 239.mp3", "06. 243.mp3", "10. 242.mp3", "11. 241.mp3"),
    "horse_death": ("16. 451 (Horse Crying).mp3",),
}

SFX_GAIN_MAP: dict[str, float] = {
    "click": 0.75,
    "buy": 0.85,
    "damage_taken": 0.85,
    "enemy_deploy": 0.75,
    "enemy_deploy_cavalry": 0.70,
    "enemy_deploy_heavy": 0.60,
    "age_up": 0.95,
    "victory": 1.0,
    "defeat": 0.95,
    "spell": 0.90,
    "spell_arrows": 0.90,
    "spell_heal": 0.85,
    "spell_lightning": 0.90,
    "spell_meteor": 0.95,
    "attack": 0.80,
    "attack_arrow": 0.75,
    "attack_magic": 0.80,
    "attack_dragon": 0.60,
    "attack_cannon": 0.85,
    "attack_inferno": 0.75,
    "unit_death": 0.80,
    "horse_death": 0.75,
}

SFX_NAMES: tuple[str, ...] = tuple(SFX_FILE_MAP.keys())


def _iter_search_dirs(audio_dir: Path | None = None) -> list[Path]:
    if audio_dir is not None:
        return [Path(audio_dir)]
    return [d for d in _AUDIO_SEARCH_DIRS if d.is_dir()]


def find_music_track(audio_dir: Path | None = None) -> Path | None:
    """Recherche la piste musicale réelle (> 50 Ko) sans synthèse procédurale."""
    dirs = _iter_search_dirs(audio_dir)
    for target_dir in dirs:
        if not target_dir.is_dir():
            continue
        for name in _PREFERRED_TRACK_NAMES:
            cand = target_dir / name
            if cand.is_file() and cand.stat().st_size > _MIN_MUSIC_BYTES:
                return cand
    for target_dir in dirs:
        if not target_dir.is_dir():
            continue
        for ext in ("*.mp3", "*.ogg", "*.wav"):
            for cand in sorted(target_dir.glob(ext)):
                low = cand.name.lower()
                if ("theme" in low or "glorious" in low) and cand.is_file():
                    if cand.stat().st_size > _MIN_MUSIC_BYTES:
                        return cand
    return None


find_external_music_track = find_music_track


def resolve_sfx_paths(sfx_name: str, audio_dir: Path | None = None) -> list[Path]:
    """Résout les chemins MP3 existants pour une catégorie d'effet sonore donnée."""
    filenames = SFX_FILE_MAP.get(sfx_name)
    if not filenames:
        raise ValueError(f"Effet sonore inconnu: {sfx_name}")
    dirs = _iter_search_dirs(audio_dir)
    resolved: list[Path] = []
    for fname in filenames:
        for target_dir in dirs:
            cand = target_dir / fname
            if cand.is_file() and cand.stat().st_size > 0:
                resolved.append(cand)
                break
    return resolved


class EpicMusicPlayer:
    """Lecteur bande-son MP3 réelle + SFX de combat variés + Mute [M]."""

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
        self._music_loaded = False
        self._music_track_path: Path | None = None
        self._sfx_sounds: dict[str, list[tuple[Any, float]]] = {}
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
    def music_track_path(self) -> Path | None:
        with self._lock:
            return self._music_track_path

    @property
    def current_theme_name(self) -> str:
        with self._lock:
            if self._music_track_path is not None:
                return self._music_track_path.stem
            return ""

    @property
    def sfx_history(self) -> list[str]:
        with self._lock:
            return list(self._sfx_history)

    def _apply_volumes_locked(self) -> None:
        vol = 0.0 if (self._muted or not self._music_enabled) else self._volume
        sfx_vol = 0.0 if (self._muted or not self._sfx_enabled) else self._sfx_volume
        if self._music_loaded and pygame.mixer.get_init():
            try:
                pygame.mixer.music.set_volume(vol)
            except pygame.error:
                pass
        for variants in self._sfx_sounds.values():
            for snd, gain in variants:
                try:
                    snd.set_volume(max(0.0, min(1.0, sfx_vol * gain)))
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
            music_track = find_music_track()
            sfx_paths_map = {name: resolve_sfx_paths(name) for name in SFX_NAMES}
            with self._lock:
                if self._stop_requested:
                    return
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
            pygame.mixer.set_num_channels(24)

            sound_cache: dict[Path, Any] = {}
            sfx_loaded: dict[str, list[tuple[Any, float]]] = {}
            for name, paths in sfx_paths_map.items():
                gain = float(SFX_GAIN_MAP.get(name, 1.0))
                entries: list[tuple[Any, float]] = []
                for path in paths:
                    snd = sound_cache.get(path)
                    if snd is None:
                        try:
                            snd = pygame.mixer.Sound(str(path))
                        except pygame.error:
                            continue
                        sound_cache[path] = snd
                    entries.append((snd, gain))
                sfx_loaded[name] = entries

            music_ok = False
            if music_track is not None:
                try:
                    pygame.mixer.music.load(str(music_track))
                    music_ok = True
                except pygame.error:
                    music_ok = False

            with self._lock:
                if self._stop_requested:
                    return
                self._sfx_sounds = sfx_loaded
                self._music_loaded = music_ok
                self._music_track_path = music_track if music_ok else None
                self._available = music_ok or any(bool(v) for v in sfx_loaded.values())
                self._apply_volumes_locked()
                if music_ok:
                    pygame.mixer.music.play(-1, fade_ms=1200)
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
            variants = self._sfx_sounds.get(name, [])
            if not variants:
                return True
            v_idx = self._sfx_variant_idx.get(name, 0) % len(variants)
            self._sfx_variant_idx[name] = (v_idx + 1) % len(variants)
            snd, gain = variants[v_idx]
            eff_sfx_vol = max(0.0, min(1.0, self._sfx_volume * gain))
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
            was_music = self._music_loaded
            self._music_loaded = False
            self._music_track_path = None
            sfx_lists = [list(vs) for vs in self._sfx_sounds.values()]
            self._sfx_sounds.clear()
            self._available = False
        if was_music and pygame.mixer.get_init():
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass
        for vs in sfx_lists:
            for snd, _gain in vs:
                try:
                    snd.stop()
                except pygame.error:
                    pass
        if pygame.mixer.get_init():
            try:
                pygame.mixer.quit()
            except pygame.error:
                pass
