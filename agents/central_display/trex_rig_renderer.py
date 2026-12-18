from __future__ import annotations

import colorsys
import json
import math
from collections import OrderedDict
from pathlib import Path
from typing import Any

from PIL import Image

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]


def recolor_j1_blue_to_j2_red(
    img_rgba: Image.Image, sat_threshold: float = 0.30
) -> Image.Image:
    """Recolore la bande bleue J1 (H in [195, 250], S > sat_threshold) vers le rouge J2 (H ~ 2 deg)."""
    rgba = img_rgba.convert("RGBA")
    s_thr = float(sat_threshold)
    if np is not None:
        arr = np.array(rgba, dtype=np.float32)
        r, g, b, a = (
            arr[..., 0] / 255.0,
            arr[..., 1] / 255.0,
            arr[..., 2] / 255.0,
            arr[..., 3],
        )
        cmax = np.maximum(np.maximum(r, g), b)
        cmin = np.minimum(np.minimum(r, g), b)
        delta = cmax - cmin + 1e-8
        sat = np.where(cmax > 1e-5, delta / (cmax + 1e-8), 0.0)

        hue = np.zeros_like(cmax)
        m_r = cmax == r
        m_g = (cmax == g) & (~m_r)
        m_b = (~m_r) & (~m_g)
        hue[m_r] = 60.0 * (((g[m_r] - b[m_r]) / delta[m_r]) % 6.0)
        hue[m_g] = 60.0 * (((b[m_g] - r[m_g]) / delta[m_g]) + 2.0)
        hue[m_b] = 60.0 * (((r[m_b] - g[m_b]) / delta[m_b]) + 4.0)

        mask = (a > 0) & (hue >= 195.0) & (hue <= 250.0) & (sat > s_thr)
        if np.any(mask):
            new_h = 2.0 / 60.0
            v = cmax[mask]
            s = np.clip(sat[mask] * 1.04, 0.0, 1.0)
            c = v * s
            x = c * (1.0 - abs((new_h % 2.0) - 1.0))
            m = v - c
            arr[mask, 0] = np.clip((c + m) * 255.0, 0, 255)
            arr[mask, 1] = np.clip((x + m) * 255.0, 0, 255)
            arr[mask, 2] = np.clip((0.0 + m) * 255.0, 0, 255)
        return Image.fromarray(arr.astype(np.uint8), mode="RGBA")

    out = rgba.copy()
    px = out.load()
    if px is None:
        return out
    for y in range(out.height):
        for x_pos in range(out.width):
            ri, gi, bi, ai = px[x_pos, y]
            if ai <= 0:
                continue
            h, s, v = colorsys.rgb_to_hsv(ri / 255.0, gi / 255.0, bi / 255.0)
            h_deg = h * 360.0
            if 195.0 <= h_deg <= 250.0 and s > s_thr:
                nr, ng, nb = colorsys.hsv_to_rgb(2.0 / 360.0, min(1.0, s * 1.04), v)
                px[x_pos, y] = (int(round(nr * 255.0)), int(round(ng * 255.0)), int(round(nb * 255.0)), ai)
    return out


class TRexSkeletalRig:
    """Moteur de rendu squelettique 2D cut-out (unités & bases HD CGI, 11 os + rig.json)."""

    def __init__(
        self,
        rig_dir: Path | str,
        cache_max_size: int = 512,
        sat_threshold: float | None = None,
    ) -> None:
        self.rig_dir = Path(rig_dir)
        rig_path = self.rig_dir / "rig.json"
        with rig_path.open("r", encoding="utf-8") as fp:
            self.data: dict[str, Any] = json.load(fp)

        self.meta: dict[str, Any] = self.data["meta"]
        self.bones: dict[str, dict[str, Any]] = self.data["bones"]
        self.animations: dict[str, dict[str, Any]] = self.data["animations"]

        if sat_threshold is not None:
            self.sat_threshold: float = float(sat_threshold)
        else:
            hint = str(self.meta.get("faction_j2_recolor_hint", ""))
            self.sat_threshold = 0.25 if "0.25" in hint else 0.30

        canvas_ref = self.meta.get("canvas_reference", {})
        self.ref_width: float = float(canvas_ref.get("width", 390.0))
        self.ref_height: float = float(canvas_ref.get("height", 275.0))
        self.ref_ground_y: float = float(
            canvas_ref.get("ground_y", self.ref_height - 12.0)
        )
        self.ground_offset_px: float = self.ref_ground_y - float(
            canvas_ref.get("root_y", 134.0)
        )
        self.fps: int = int(self.meta.get("fps", 15))
        self.impact_frame: int = int(
            self.animations.get("attacking", {}).get("impact_frame", 8)
        )

        self.topo_order: list[str] = self._topo_sort()
        self.draw_order: list[str] = sorted(
            self.bones.keys(), key=lambda name: int(self.bones[name]["z_index"])
        )

        self.sprites_j1: dict[str, Image.Image] = {
            name: Image.open(self.rig_dir / bone["image"]).convert("RGBA")
            for name, bone in self.bones.items()
        }
        self.sprites_j2: dict[str, Image.Image] = {
            name: recolor_j1_blue_to_j2_red(im, sat_threshold=self.sat_threshold)
            for name, im in self.sprites_j1.items()
        }

        self._cache_max_size = max(16, int(cache_max_size))
        self._frame_cache: OrderedDict[
            tuple[int, str, float, float], tuple[Image.Image, float, float, float]
        ] = OrderedDict()
        self._scaled_bones_cache: dict[
            tuple[int, float], dict[str, tuple[Image.Image, float, float]]
        ] = {}

    def _topo_sort(self) -> list[str]:
        ordered: list[str] = []
        visited: set[str] = set()

        def _visit(name: str) -> None:
            if name in visited:
                return
            parent = self.bones[name]["parent"]
            if parent is not None:
                _visit(str(parent))
            visited.add(name)
            ordered.append(name)

        for bone_name in self.bones:
            _visit(bone_name)
        return ordered

    def get_pose(self, anim_name: str, frame_float: float) -> dict[str, dict[str, float]]:
        """Interpole linéairement les keyframes (15 FPS) pour tout temps fractionnaire."""
        resolved = anim_name if anim_name in self.animations else "idle"
        anim = self.animations[resolved]
        kfs = anim["keyframes"]
        n = len(kfs)
        f = float(frame_float) % n
        i0 = int(math.floor(f)) % n
        i1 = (i0 + 1) % n
        t = f - math.floor(f)
        b0 = kfs[i0]["bones"]
        b1 = kfs[i1]["bones"]
        pose: dict[str, dict[str, float]] = {}
        for name in self.bones:
            k0 = b0[name]
            k1 = b1[name]
            pose[name] = {
                "angle": float(k0["angle"]) + (float(k1["angle"]) - float(k0["angle"])) * t,
                "dx": float(k0["dx"]) + (float(k1["dx"]) - float(k0["dx"])) * t,
                "dy": float(k0["dy"]) + (float(k1["dy"]) - float(k0["dy"])) * t,
            }
        return pose

    def compute_world(
        self,
        pose: dict[str, dict[str, float]],
        root_xy: tuple[float, float],
        scale: float = 1.0,
    ) -> dict[str, tuple[float, float, float]]:
        """Applique la cinématique directe (parent -> enfant) en degrés horaires."""
        world: dict[str, tuple[float, float, float]] = {}
        rx, ry = float(root_xy[0]), float(root_xy[1])
        sc = float(scale)
        for name in self.topo_order:
            b = self.bones[name]
            k = pose[name]
            parent = b["parent"]
            if parent is None:
                wx = rx + k["dx"] * sc
                wy = ry + k["dy"] * sc
                wang = k["angle"]
            else:
                px, py, pang = world[str(parent)]
                rad = math.radians(pang)
                c, s = math.cos(rad), math.sin(rad)
                lx = (float(b["offset_x"]) + k["dx"]) * sc
                ly = (float(b["offset_y"]) + k["dy"]) * sc
                wx = px + lx * c - ly * s
                wy = py + lx * s + ly * c
                wang = pang + k["angle"]
            world[name] = (wx, wy, wang)
        return world

    def _get_scaled_bones(
        self, owner_key: int, work_sc: float
    ) -> dict[str, tuple[Image.Image, float, float]]:
        cache_key = (owner_key, round(work_sc, 3))
        cached = self._scaled_bones_cache.get(cache_key)
        if cached is not None:
            return cached
        src_sprites = self.sprites_j2 if owner_key == 2 else self.sprites_j1
        scaled: dict[str, tuple[Image.Image, float, float]] = {}
        for name, im in src_sprites.items():
            b = self.bones[name]
            px, py = float(b["pivot_x"]), float(b["pivot_y"])
            if work_sc < 0.98:
                nw = max(2, int(round(im.width * work_sc)))
                nh = max(2, int(round(im.height * work_sc)))
                sim = im.resize((nw, nh), Image.Resampling.LANCZOS)
                sx = nw / float(im.width)
                sy = nh / float(im.height)
                scaled[name] = (sim, px * sx, py * sy)
            else:
                scaled[name] = (im, px, py)
        if len(self._scaled_bones_cache) > 16:
            self._scaled_bones_cache.clear()
        self._scaled_bones_cache[cache_key] = scaled
        return scaled

    def render_sprite(
        self,
        anim_name: str,
        frame_float: float,
        scale: float = 1.0,
        owner: int = 1,
    ) -> tuple[Image.Image, float, float, float]:
        """Retourne (img_rgba, local_root_x, local_ground_y, top_y_in_local)."""
        resolved = anim_name if anim_name in self.animations else "idle"
        sc = max(0.05, float(scale))
        owner_key = 1 if int(owner) == 1 else 2
        n = len(self.animations[resolved]["keyframes"])
        q_frame = round((float(frame_float) % n) * 2.0) / 2.0
        if q_frame >= n:
            q_frame = 0.0
        key = (owner_key, resolved, q_frame, round(sc, 3))
        cached = self._frame_cache.get(key)
        if cached is not None:
            self._frame_cache.move_to_end(key)
            return cached

        cw = max(32, (int(math.ceil(self.ref_width * sc)) // 2) * 2)
        ch = max(32, int(math.ceil(self.ref_height * sc)))
        local_root_x = cw / 2.0
        local_ground_y = self.ref_ground_y * sc
        local_root_y = local_ground_y - self.ground_offset_px * sc

        ss = 2 if (sc < 0.65 and cw < 150) else 1
        work_w = cw * ss
        work_h = ch * ss
        work_sc = sc * ss
        work_root = (local_root_x * ss, local_root_y * ss)

        pose = self.get_pose(resolved, q_frame)
        world = self.compute_world(pose, work_root, scale=work_sc)
        scaled_bones = self._get_scaled_bones(owner_key, work_sc)
        canvas = Image.new("RGBA", (work_w, work_h), (0, 0, 0, 0))
        inv_s = 1.0 if work_sc < 0.98 else (1.0 / work_sc)
        fwd_s = 1.0 if work_sc < 0.98 else work_sc

        for name in self.draw_order:
            wx, wy, wang = world[name]
            im, px, py = scaled_bones[name]
            rad_fwd = math.radians(wang)
            cf, sf = math.cos(rad_fwd) * fwd_s, math.sin(rad_fwd) * fwd_s
            iw, ih = float(im.width), float(im.height)
            c_xs = (
                wx + (-px) * cf - (-py) * sf,
                wx + (iw - px) * cf - (-py) * sf,
                wx + (iw - px) * cf - (ih - py) * sf,
                wx + (-px) * cf - (ih - py) * sf,
            )
            c_ys = (
                wy + (-px) * sf + (-py) * cf,
                wy + (iw - px) * sf + (-py) * cf,
                wy + (iw - px) * sf + (ih - py) * cf,
                wy + (-px) * sf + (ih - py) * cf,
            )
            x0 = max(0, int(math.floor(min(c_xs))) - 2)
            y0 = max(0, int(math.floor(min(c_ys))) - 2)
            x1 = min(work_w, int(math.ceil(max(c_xs))) + 2)
            y1 = min(work_h, int(math.ceil(max(c_ys))) + 2)
            bw, bh = x1 - x0, y1 - y0
            if bw <= 0 or bh <= 0:
                continue

            rad = math.radians(-wang)
            c = math.cos(rad) * inv_s
            s = math.sin(rad) * inv_s
            rel_wx = wx - x0
            rel_wy = wy - y0
            affine = (c, -s, px - c * rel_wx + s * rel_wy, s, c, py - s * rel_wx - c * rel_wy)
            warped = im.transform(
                (bw, bh),
                Image.Transform.AFFINE,
                affine,
                resample=Image.Resampling.BILINEAR,
            )
            canvas.alpha_composite(warped, dest=(x0, y0))

        if ss > 1:
            canvas = canvas.resize((cw, ch), Image.Resampling.LANCZOS)

        bbox = canvas.getbbox()
        if bbox is not None:
            half_w = int(math.ceil(max(local_root_x - bbox[0], bbox[2] - local_root_x))) + 1
            cx0 = max(0, int(round(local_root_x)) - half_w)
            cx1 = min(cw, int(round(local_root_x)) + half_w)
            cy0 = max(0, bbox[1])
            cy1 = min(ch, bbox[3])
            if cx1 > cx0 and cy1 > cy0:
                canvas = canvas.crop((cx0, cy0, cx1, cy1))
                local_root_x -= cx0
                local_ground_y -= cy0
            top_y_in_local = 0.0
        else:
            top_y_in_local = 0.0

        if owner_key == 2:
            canvas = canvas.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        result = (canvas, local_root_x, local_ground_y, top_y_in_local)
        self._frame_cache[key] = result
        if len(self._frame_cache) > self._cache_max_size:
            self._frame_cache.popitem(last=False)
        return result


SkeletalCutoutRig = TRexSkeletalRig
