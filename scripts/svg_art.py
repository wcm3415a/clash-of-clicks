#!/usr/bin/env python3
# coding: utf-8
"""Illustrations vectorielles SVG haute précision (unités, turbolaser, fermes par Âge) -> RGBA."""

from __future__ import annotations

import io
import subprocess
from functools import lru_cache

from PIL import Image

RSVG_BIN = "/opt/homebrew/bin/rsvg-convert"
INK = "#141824"


@lru_cache(maxsize=8)
def _common_defs() -> str:
    return """
  <defs>
    <linearGradient id="teamBlue" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4A86F8"/>
      <stop offset="55%" stop-color="#2266E8"/>
      <stop offset="100%" stop-color="#163EA2"/>
    </linearGradient>
    <linearGradient id="teamBlueDark" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#2D62CC"/>
      <stop offset="100%" stop-color="#122F80"/>
    </linearGradient>
    <linearGradient id="goldGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FFF0A8"/>
      <stop offset="45%" stop-color="#F7C948"/>
      <stop offset="100%" stop-color="#9A6814"/>
    </linearGradient>
    <linearGradient id="steelGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#EDF3FC"/>
      <stop offset="45%" stop-color="#AAB8CC"/>
      <stop offset="100%" stop-color="#4B576C"/>
    </linearGradient>
    <linearGradient id="darkMetal" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#768298"/>
      <stop offset="50%" stop-color="#464E60"/>
      <stop offset="100%" stop-color="#232834"/>
    </linearGradient>
    <linearGradient id="skinLight" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FFE1C4"/>
      <stop offset="65%" stop-color="#F2BF94"/>
      <stop offset="100%" stop-color="#C98D60"/>
    </linearGradient>
    <linearGradient id="skinTan" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#F0C096"/>
      <stop offset="65%" stop-color="#D49566"/>
      <stop offset="100%" stop-color="#9A603B"/>
    </linearGradient>
    <linearGradient id="woodGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#B97F4B"/>
      <stop offset="55%" stop-color="#87542D"/>
      <stop offset="100%" stop-color="#4E2D15"/>
    </linearGradient>
    <linearGradient id="stoneGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#B8C0CC"/>
      <stop offset="55%" stop-color="#828B9A"/>
      <stop offset="100%" stop-color="#4E5564"/>
    </linearGradient>
    <linearGradient id="crimsonGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#E8423C"/>
      <stop offset="55%" stop-color="#B42020"/>
      <stop offset="100%" stop-color="#6E1012"/>
    </linearGradient>
    <linearGradient id="ivoryGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="65%" stop-color="#E6EAF2"/>
      <stop offset="100%" stop-color="#B7C0D0"/>
    </linearGradient>
    <radialGradient id="cyanOrb" cx="40%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#ECFDFF"/>
      <stop offset="45%" stop-color="#48E6FF"/>
      <stop offset="100%" stop-color="#0EA8CC"/>
    </radialGradient>
    <radialGradient id="greenOrb" cx="40%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#ECFFDE"/>
      <stop offset="50%" stop-color="#7AF64C"/>
      <stop offset="100%" stop-color="#2D9E1E"/>
    </radialGradient>
    <radialGradient id="fireOrb" cx="45%" cy="40%" r="65%">
      <stop offset="0%" stop-color="#FFFBE0"/>
      <stop offset="45%" stop-color="#FFB42E"/>
      <stop offset="100%" stop-color="#E84616"/>
    </radialGradient>
    <filter id="softGlow" x="-35%" y="-35%" width="170%" height="170%">
      <feGaussianBlur stdDeviation="8" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <filter id="tightGlow" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="4" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>"""


def _wrap_svg(body: str, width: int = 512, height: int = 512, extra_defs: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
        f"{_common_defs()}{extra_defs}{body}</svg>"
    )


def render_svg_to_image(svg_markup: str, size: int = 1024) -> Image.Image:
    """Rend une chaîne SVG en RGBA haute résolution via rsvg-convert."""
    res = subprocess.run(
        [RSVG_BIN, "-w", str(size), "-h", str(size)],
        input=svg_markup.encode("utf-8"),
        capture_output=True,
        check=True,
    )
    return Image.open(io.BytesIO(res.stdout)).convert("RGBA")


def _eye(cx: float, cy: float, rx: float, ry: float, iris: str, brow_col: str = INK, tilt: float = -3.0) -> str:
    ir = min(rx, ry) * 0.72
    pr = ir * 0.52
    sr = max(1.8, ir * 0.30)
    return (
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#F8FAFC" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="{cx + 1.2}" cy="{cy}" r="{ir:.1f}" fill="{iris}"/>'
        f'<circle cx="{cx + 1.4}" cy="{cy}" r="{pr:.1f}" fill="#10141C"/>'
        f'<circle cx="{cx - ir * 0.25:.1f}" cy="{cy - ir * 0.35:.1f}" r="{sr:.1f}" fill="#FFFFFF"/>'
        f'<path d="M{cx - rx - 3},{cy - ry - 3 + tilt} Q{cx},{cy - ry - 5} {cx + rx + 3},{cy - ry - 3 - tilt}" '
        f'fill="none" stroke="{brow_col}" stroke-width="{max(3.5, ry * 0.52):.1f}" stroke-linecap="round"/>'
    )


def _boots_pair(l_x: float, r_x: float, y: float, col: str = "url(#woodGrad)", cuff: str = "#9B683B", scale: float = 1.0) -> str:
    parts = []
    for bx in (l_x, r_x):
        w, h = 54 * scale, 28
        parts.append(
            f'<rect x="{bx - w * 0.34:.1f}" y="{y - 10:.1f}" width="{w * 0.76:.1f}" height="14" rx="5" fill="{cuff}" stroke="{INK}" stroke-width="3.5"/>'
            f'<rect x="{bx - w * 0.30:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="11" fill="{col}" stroke="{INK}" stroke-width="3.5"/>'
            f'<path d="M{bx - w * 0.22:.1f},{y + 6:.1f} L{bx + w * 0.45:.1f},{y + 6:.1f}" stroke="#FFFFFF" stroke-opacity="0.25" stroke-width="3" stroke-linecap="round"/>'
            f'<line x1="{bx - w * 0.28:.1f}" y1="{y + h - 3:.1f}" x2="{bx + w * 0.66:.1f}" y2="{y + h - 3:.1f}" stroke="#1E140E" stroke-width="4" stroke-linecap="round"/>'
        )
    return "".join(parts)


# ---------------------------------------------------------------------------
# 15 UNITÉS POP-CULTURE HAUTEMENT DÉTAILLÉES (SVG -> 1024px)
# ---------------------------------------------------------------------------

def _svg_velociraptor() -> str:
    defs = """
    <defs>
      <linearGradient id="rapSkin" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#87B858"/>
        <stop offset="55%" stop-color="#538236"/>
        <stop offset="100%" stop-color="#315220"/>
      </linearGradient>
      <linearGradient id="rapBelly" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#E5E4A2"/>
        <stop offset="100%" stop-color="#B0B46C"/>
      </linearGradient>
    </defs>"""
    body = f"""
    <!-- Queue équilibrée rayée tigre -->
    <path d="M214,270 C150,248 92,226 38,200 C66,238 118,272 208,308 Z" fill="url(#rapSkin)" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <path d="M88,223 L102,228 L94,254 L78,246 Z M126,238 L142,244 L132,272 L116,265 Z M165,253 L182,260 L172,290 L154,282 Z" fill="#233818"/>
    <!-- Patte arrière gauche -->
    <path d="M222,306 C204,344 198,376 196,422 L176,436 L224,444 L232,430 C226,386 232,350 246,318 Z" fill="#3B5F26" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <path d="M210,432 C222,414 236,392 238,388 C236,412 228,430 222,438 Z" fill="#F6F2DF" stroke="{INK}" stroke-width="3"/>
    <!-- Bras arrière gauche (griffe) -->
    <path d="M206,264 C180,276 164,296 154,322 L170,330 L182,304 L218,282 Z" fill="#3B5F26" stroke="{INK}" stroke-width="3.5"/>
    <!-- Corps musclé & écailles + ventre crème -->
    <ellipse cx="246" cy="276" rx="74" ry="52" transform="rotate(-14 246 276)" fill="url(#rapSkin)" stroke="{INK}" stroke-width="4"/>
    <path d="M188,298 C218,328 282,318 308,286 C294,264 234,268 188,298 Z" fill="url(#rapBelly)" stroke="{INK}" stroke-width="2.5"/>
    <path d="M204,234 L228,230 L246,320 L220,322 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="221" y="266" width="22" height="16" rx="3" fill="url(#goldGrad)" stroke="{INK}" stroke-width="2.5"/>
    <!-- Crête dorsale plume/épines -->
    <path d="M206,226 L218,210 L232,222 L246,204 L260,216 L274,196 L286,212" fill="none" stroke="#243C1A" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <!-- Patte avant droite -->
    <path d="M270,308 C276,348 286,384 294,424 L274,438 L328,444 L330,428 C314,386 306,350 298,312 Z" fill="url(#rapSkin)" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <path d="M306,434 C322,412 338,390 342,386 C338,412 328,430 320,440 Z" fill="#F8F4E2" stroke="{INK}" stroke-width="3"/>
    <!-- Bras avant droit griffu -->
    <path d="M294,254 C322,262 344,274 362,292 L352,306 C332,292 314,282 288,278 Z" fill="url(#rapSkin)" stroke="{INK}" stroke-width="3.5"/>
    <path d="M358,288 L382,296 L358,304 Z M354,298 L374,312 L348,308 Z" fill="#F8F4E2" stroke="{INK}" stroke-width="2.5"/>
    <!-- Cou S musclé -->
    <path d="M272,246 C288,208 308,180 326,162 L362,186 C340,214 326,246 314,276 Z" fill="url(#rapSkin)" stroke="{INK}" stroke-width="4"/>
    <!-- Tête acérée + mâchoires entrouvertes + crocs + crête -->
    <path d="M318,162 C356,144 406,154 448,176 C444,196 424,202 356,198 L326,192 Z" fill="url(#rapSkin)" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <path d="M336,198 C374,208 408,218 430,232 C416,244 378,236 328,216 Z" fill="#3D6428" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <path d="M342,196 L350,210 L358,197 L366,211 L374,198 L384,212 L392,199 L402,211 L412,199 L422,210 L432,198" fill="#FAF6E4" stroke="{INK}" stroke-width="2"/>
    <ellipse cx="424" cy="172" rx="4" ry="2.5" fill="#1D2E14"/>
    {_eye(362, 174, 10, 9, "#FFB41E", "#1F3014", -4.5)}
    <ellipse cx="363.2" cy="174" rx="2.2" ry="6.2" fill="#10141C"/>
    """
    return _wrap_svg(body, extra_defs=defs)


def _svg_dilophosaure() -> str:
    defs = """
    <defs>
      <linearGradient id="diloSkin" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#38C4A8"/>
        <stop offset="60%" stop-color="#1D8776"/>
        <stop offset="100%" stop-color="#0F5249"/>
      </linearGradient>
      <radialGradient id="frillGrad" cx="45%" cy="48%" r="60%">
        <stop offset="0%" stop-color="#4A86F8"/>
        <stop offset="65%" stop-color="#2266E8"/>
        <stop offset="100%" stop-color="#163EA2"/>
      </radialGradient>
    </defs>"""
    body = f"""
    <!-- Aura & Jet de venin acide -->
    <g filter="url(#softGlow)">
      <path d="M366,184 C404,174 442,162 478,154 C466,186 446,214 362,202 Z" fill="url(#greenOrb)" opacity="0.88"/>
      <circle cx="468" cy="198" r="10" fill="#A2FF44"/>
      <circle cx="446" cy="222" r="7" fill="#82F22E"/>
    </g>
    <!-- Queue -->
    <path d="M214,284 C144,274 88,256 46,240 C66,274 114,306 218,324 Z" fill="#125C52" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <!-- Patte arrière & avant -->
    <path d="M206,318 L186,422 L168,438 L220,444 L224,424 L232,324 Z" fill="#125C52" stroke="{INK}" stroke-width="4"/>
    <path d="M266,318 L286,422 L272,438 L328,444 L328,424 L296,320 Z" fill="url(#diloSkin)" stroke="{INK}" stroke-width="4"/>
    <!-- Corps + collier tactique équipe -->
    <ellipse cx="246" cy="286" rx="68" ry="52" transform="rotate(-10 246 286)" fill="url(#diloSkin)" stroke="{INK}" stroke-width="4"/>
    <path d="M208,248 C236,240 268,242 288,252 L284,274 C260,264 234,264 206,270 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Bras -->
    <path d="M202,268 C174,282 158,302 150,326 L168,332 L180,308 L214,284 Z" fill="#125C52" stroke="{INK}" stroke-width="3.5"/>
    <path d="M286,262 C314,272 336,288 352,306 L340,318 L316,294 L282,282 Z" fill="url(#diloSkin)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Cou reliant la tête au buste -->
    <path d="M252,256 C258,224 270,202 292,184 L322,196 C306,216 296,238 288,262 Z" fill="url(#diloSkin)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Collerette plissée spectaculaire (équipe bleu + nervures or + points jaunes) -->
    <path d="M264,174 C228,136 226,88 264,70 C296,74 328,96 346,136 C362,172 350,214 314,236 C282,238 258,214 264,174 Z" fill="url(#frillGrad)" stroke="{INK}" stroke-width="4"/>
    <path d="M282,162 L248,104 M286,162 L278,84 M292,166 L316,102 M294,172 L338,144 M290,180 L328,198" stroke="url(#goldGrad)" stroke-width="5" stroke-linecap="round"/>
    <circle cx="256" cy="116" r="5" fill="#FFF0A8"/><circle cx="282" cy="96" r="5.5" fill="#FFF0A8"/><circle cx="314" cy="114" r="5" fill="#FFF0A8"/>
    <!-- Tête + double crête or + jet d'acide -->
    <path d="M284,158 C312,140 356,144 388,166 C382,182 354,190 296,192 Z" fill="url(#diloSkin)" stroke="{INK}" stroke-width="4"/>
    <path d="M294,152 C308,116 334,108 354,148 Z" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <path d="M302,190 C338,198 368,208 380,222 C362,232 326,222 294,206 Z" fill="#125C52" stroke="{INK}" stroke-width="3.5"/>
    <path d="M358,178 L466,160 L452,208 L354,200 Z" fill="url(#greenOrb)" stroke="#2A8A18" stroke-width="2.5"/>
    {_eye(338, 166, 9.5, 9, "#FFD824", "#0C4038", -3.5)}
    """
    return _wrap_svg(body, extra_defs=defs)


def _svg_trex() -> str:
    defs = """
    <defs>
      <linearGradient id="trexSkin" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#B0683C"/>
        <stop offset="55%" stop-color="#7E4224"/>
        <stop offset="100%" stop-color="#4A2312"/>
      </linearGradient>
      <linearGradient id="trexBelly" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#E6BF8A"/>
        <stop offset="100%" stop-color="#B58550"/>
      </linearGradient>
    </defs>"""
    body = f"""
    <!-- Lourde queue musclée -->
    <path d="M196,262 C134,244 74,218 28,186 C40,240 86,294 188,334 Z" fill="#5A2C16" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
    <!-- Patte arrière massive -->
    <path d="M198,308 C178,348 170,384 172,424 L144,442 L226,446 L232,422 C222,380 226,348 238,314 Z" fill="#5A2C16" stroke="{INK}" stroke-width="4.5"/>
    <!-- Torse colossal + plaques ventrales + harnais équipe -->
    <ellipse cx="242" cy="264" rx="96" ry="82" transform="rotate(-12 242 264)" fill="url(#trexSkin)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M182,306 C224,344 298,328 328,278 C306,256 232,262 182,306 Z" fill="url(#trexBelly)" stroke="{INK}" stroke-width="3"/>
    <path d="M174,208 C206,196 244,196 270,210 L276,288 C242,296 206,296 184,284 Z" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="4"/>
    <circle cx="228" cy="246" r="18" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Patte avant massive -->
    <path d="M266,306 C272,348 284,386 294,424 L274,442 L352,446 L348,422 C332,380 322,344 312,306 Z" fill="url(#trexSkin)" stroke="{INK}" stroke-width="4.5"/>
    <!-- Minuscules pattes avant -->
    <path d="M188,256 C168,270 156,288 152,306 L168,314 L182,290 L204,274 Z" fill="#5A2C16" stroke="{INK}" stroke-width="3.5"/>
    <path d="M312,248 C338,256 356,270 368,288 L354,300 L332,282 L302,272 Z" fill="url(#trexSkin)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Énorme tête de T-Rex rugissante -->
    <path d="M264,124 C296,92 376,94 456,120 C464,142 454,174 432,184 L298,186 Z" fill="url(#trexSkin)" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
    <!-- Intérieur gueule rouge + langue + mâchoire inférieure -->
    <path d="M306,184 L424,186 L404,228 L296,210 Z" fill="#8C2224" stroke="{INK}" stroke-width="3"/>
    <path d="M322,202 Q364,190 396,208 Q364,222 322,202 Z" fill="#D85858"/>
    <path d="M294,192 C334,212 386,226 426,232 C416,256 364,254 282,222 Z" fill="#5A2C16" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
    <!-- Rangées de grands crocs acérés -->
    <path d="M320,180 L332,208 L344,182 L356,210 L368,183 L382,212 L394,184 L408,210 L420,184 L434,206 L444,184" fill="#FCF7E4" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M332,226 L342,204 L352,228 L364,206 L376,230 L388,208 L400,232" fill="#FCF7E4" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>
    <!-- Crête sourcilière osseuse & œil -->
    <path d="M322,126 C342,116 370,122 384,136" fill="none" stroke="#421E0E" stroke-width="7" stroke-linecap="round"/>
    {_eye(352, 146, 12, 10, "#FFAE18", "#3B1B0D", -4.5)}
    <ellipse cx="353.5" cy="146" rx="2.6" ry="7" fill="#10141C"/>
    """
    return _wrap_svg(body, extra_defs=defs)


def _svg_asterix() -> str:
    body = f"""
    <!-- Cape bleue flottante -->
    <path d="M214,224 C172,262 134,308 106,356 C158,366 212,358 248,342 L254,234 Z" fill="url(#teamBlueDark)" stroke="{INK}" stroke-width="4"/>
    <!-- Braies bleues + sandales -->
    <path d="M222,334 L196,422 L226,426 L248,344 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <path d="M270,334 L292,426 L322,420 L294,336 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    {_boots_pair(202, 304, 422, "url(#woodGrad)", "#B88450", 0.92)}
    <!-- Bras arrière + gourde de potion magique -->
    <path d="M204,244 C180,268 164,290 156,314 L178,324 C188,298 202,276 222,258 Z" fill="url(#skinLight)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="164" cy="318" r="14" fill="url(#skinLight)" stroke="{INK}" stroke-width="3.5"/>
    <ellipse cx="192" cy="336" rx="20" ry="23" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="186" y="308" width="12" height="10" rx="3" fill="url(#woodGrad)" stroke="{INK}" stroke-width="2.5"/>
    <!-- Glaive romain brillant tenu en avant -->
    <path d="M352,266 L448,170 L460,182 L364,278 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3.5"/>
    <line x1="362" y1="268" x2="448" y2="180" stroke="#FFFFFF" stroke-width="2.5"/>
    <rect x="338" y="258" width="32" height="13" rx="5" transform="rotate(-45 354 264)" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Bras droit -->
    <path d="M294,242 C318,256 336,270 352,284 L336,298 C318,284 302,272 282,262 Z" fill="url(#skinLight)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="348" cy="284" r="15" fill="url(#skinLight)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Tunique/Gilet noir gaulois + baudrier & ceinture jaune -->
    <ellipse cx="252" cy="282" rx="52" ry="60" fill="#2A2F3D" stroke="{INK}" stroke-width="4"/>
    <path d="M214,228 L236,224 L290,322 L270,328 Z" fill="url(#woodGrad)" stroke="{INK}" stroke-width="2.5"/>
    <rect x="200" y="314" width="104" height="22" rx="7" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="256" y="310" width="24" height="30" rx="5" fill="#D89A1C" stroke="{INK}" stroke-width="3"/>
    <!-- Tête + gros nez gaulois + grandes moustaches blondes -->
    <ellipse cx="256" cy="184" rx="52" ry="48" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    {_eye(244, 174, 10, 10, "#469CE0", "#C89820", -3.5)}
    {_eye(282, 174, 10, 10, "#469CE0", "#C89820", 3.5)}
    <ellipse cx="266" cy="191" rx="18" ry="13.5" fill="#F2AF88" stroke="{INK}" stroke-width="3"/>
    <path d="M266,204 C244,190 210,196 198,214 C220,236 248,228 266,214 C284,228 314,236 334,214 C322,196 288,190 266,204 Z" fill="#FFE068" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>
    <!-- Casque gaulois + grandes ailes sculptées -->
    <path d="M202,158 C202,114 310,114 310,158 C278,166 232,166 202,158 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="4"/>
    <path d="M208,144 C180,104 148,74 132,76 C140,108 164,142 204,158 Z" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="3.5"/>
    <path d="M298,144 C326,104 358,74 374,76 C366,108 342,142 302,158 Z" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="3.5"/>
    <line x1="150" y1="98" x2="196" y2="144" stroke="#B6C0D0" stroke-width="3"/>
    <line x1="356" y1="98" x2="310" y2="144" stroke="#B6C0D0" stroke-width="3"/>
    """
    return _wrap_svg(body)


def _svg_panoramix() -> str:
    body = f"""
    <!-- Lueur fiole potion magique -->
    <circle cx="380" cy="244" r="48" fill="#5EF47C" opacity="0.55" filter="url(#softGlow)"/>
    <!-- Grande cape de druide bleue -->
    <path d="M196,206 C158,266 136,348 128,426 C180,432 234,428 268,414 L272,216 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <!-- Longue robe blanche avec plis -->
    <path d="M196,210 L294,210 C312,286 322,362 326,434 L172,434 C178,362 184,286 196,210 Z" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="4"/>
    <path d="M226,232 L214,424 M268,232 L282,424" stroke="#BAC4D4" stroke-width="3" fill="none"/>
    {_boots_pair(204, 282, 424, "url(#woodGrad)", "#B88450", 0.95)}
    <rect x="194" y="298" width="104" height="20" rx="6" fill="url(#teamBlueDark)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Bras gauche tenant la serpe d'or -->
    <path d="M198,234 C178,258 162,284 156,312 L178,320 C186,294 198,272 214,252 Z" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="3.5"/>
    <path d="M158,314 C126,298 116,258 156,236 C138,264 148,292 168,302 Z" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="164" cy="316" r="14" fill="url(#skinLight)" stroke="{INK}" stroke-width="3"/>
    <!-- Bras droit levant fiole explosive verte -->
    <path d="M292,232 C318,244 342,254 362,262 L352,282 C330,274 306,264 282,254 Z" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="364" cy="272" r="14" fill="url(#skinLight)" stroke="{INK}" stroke-width="3"/>
    <ellipse cx="380" cy="242" rx="26" ry="28" fill="url(#greenOrb)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="372" y="198" width="16" height="20" rx="4" fill="#D8F4FF" stroke="{INK}" stroke-width="3"/>
    <circle cx="373" cy="234" r="5" fill="#FFFFFF" opacity="0.65"/>
    <!-- Tête + longue barbe blanche sculptée + capuche bleue -->
    <ellipse cx="254" cy="164" rx="44" ry="44" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <path d="M204,174 C204,242 222,306 254,344 C286,306 302,242 302,174 C282,188 232,188 204,174 Z" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="4"/>
    <path d="M234,202 C238,256 248,298 254,322 M272,202 C268,256 260,298 254,322" stroke="#C2CBD9" stroke-width="3" fill="none"/>
    {_eye(244, 154, 8.5, 8.5, "#4E9AE0", "#FFFFFF", -2.5)}
    {_eye(278, 154, 8.5, 8.5, "#4E9AE0", "#FFFFFF", 2.5)}
    <ellipse cx="262" cy="168" rx="12" ry="9" fill="#EFA882" stroke="{INK}" stroke-width="2.5"/>
    <path d="M202,148 C210,104 294,104 304,148 C278,136 228,136 202,148 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    """
    return _wrap_svg(body)


def _svg_obelix() -> str:
    defs = """
    <defs>
      <pattern id="obeStripes" width="32" height="32" patternUnits="userSpaceOnUse">
        <rect width="16" height="32" fill="#F2F6FC"/>
        <rect x="16" width="16" height="32" fill="url(#teamBlue)"/>
      </pattern>
    </defs>"""
    body = f"""
    <!-- Énorme menhir porté à l'épaule -->
    <path d="M114,328 C98,236 116,134 174,76 C228,104 248,214 232,334 Z" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
    <path d="M148,144 L166,184 L144,224 M192,164 L178,244" stroke="#505664" stroke-width="4" fill="none" stroke-linecap="round"/>
    <!-- Jambes à rayures + bottes -->
    <path d="M196,352 L176,426 L224,430 L242,356 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <path d="M284,352 L298,428 L346,422 L322,352 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    {_boots_pair(186, 308, 422, "url(#woodGrad)", "#B88450", 1.15)}
    <!-- Bras gauche maintenant le menhir -->
    <path d="M192,202 C164,222 146,246 138,274 L168,284 C178,258 194,238 214,222 Z" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <!-- Ventre colossal à rayures équipe/blanches + ceinture verte -->
    <ellipse cx="264" cy="296" rx="100" ry="88" fill="url(#obeStripes)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M168,246 Q264,274 358,246 L354,272 Q264,298 170,272 Z" fill="#469A4A" stroke="{INK}" stroke-width="3.5"/>
    <rect x="272" y="252" width="28" height="28" rx="5" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Torse nu + gros bras droit -->
    <ellipse cx="262" cy="204" rx="64" ry="48" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <path d="M320,204 C350,226 372,256 382,292 L354,302 C344,272 326,248 302,226 Z" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <circle cx="378" cy="298" r="24" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <!-- Tête + tresses rousses + gros nez + moustache rousse + petit casque -->
    <ellipse cx="264" cy="134" rx="46" ry="44" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <path d="M214,136 C202,158 202,182 214,194 C224,182 224,158 218,136 Z" fill="#D4581E" stroke="{INK}" stroke-width="3.5"/>
    <path d="M312,136 C324,158 324,182 312,194 C302,182 302,158 308,136 Z" fill="#D4581E" stroke="{INK}" stroke-width="3.5"/>
    {_eye(252, 126, 8.5, 8.5, "#4E9AE0", "#A84414", -2.5)}
    {_eye(286, 126, 8.5, 8.5, "#4E9AE0", "#A84414", 2.5)}
    <ellipse cx="272" cy="140" rx="15" ry="11" fill="#EE9E7A" stroke="{INK}" stroke-width="2.5"/>
    <path d="M272,152 C254,142 232,148 224,162 C240,174 260,168 272,158 C284,168 304,174 320,162 C312,148 290,142 272,152 Z" fill="#D4581E" stroke="{INK}" stroke-width="3"/>
    <ellipse cx="264" cy="96" rx="34" ry="18" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3.5"/>
    """
    return _wrap_svg(body, extra_defs=defs)


def _svg_aragorn() -> str:
    body = f"""
    <!-- Cape de rôdeur verte sombre -->
    <path d="M204,202 C164,264 134,344 114,418 C174,424 236,418 268,402 L272,216 Z" fill="#2A4034" stroke="{INK}" stroke-width="4"/>
    <!-- Jambes blindées + bottes de cuir -->
    <path d="M222,334 L198,424 L232,428 L250,342 Z" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4"/>
    <path d="M270,334 L290,426 L322,422 L298,334 Z" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4"/>
    {_boots_pair(202, 298, 422, "url(#woodGrad)", "#6D4424", 1.0)}
    <!-- Bras gauche -->
    <path d="M200,236 C176,262 162,288 156,314 L178,322 C188,296 200,274 218,254 Z" fill="#324B3D" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="164" cy="316" r="14" fill="url(#skinTan)" stroke="{INK}" stroke-width="3"/>
    <!-- Grande épée Andúril en avant -->
    <path d="M352,276 L458,108 L468,120 L368,288 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3.5"/>
    <line x1="364" y1="274" x2="456" y2="118" stroke="#FFFFFF" stroke-width="2.8"/>
    <rect x="336" y="264" width="44" height="12" rx="4" transform="rotate(-55 358 270)" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Tunique Gondor + Arbre Blanc + ceinture -->
    <rect x="206" y="210" width="96" height="132" rx="22" fill="#2A2F3D" stroke="{INK}" stroke-width="4"/>
    <path d="M224,218 L284,218 L292,340 L218,340 Z" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="3"/>
    <!-- Arbre blanc stylisé -->
    <path d="M254,284 L254,244 M254,264 L240,252 M254,264 L268,252 M254,254 L244,242 M254,254 L264,242" stroke="#F8FAFC" stroke-width="3" stroke-linecap="round"/>
    <rect x="204" y="298" width="100" height="18" rx="6" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Épaulières cuir & bras droit -->
    <ellipse cx="206" cy="220" rx="24" ry="18" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3.5"/>
    <ellipse cx="298" cy="220" rx="24" ry="18" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3.5"/>
    <path d="M296,236 C318,250 336,266 350,282 L334,296 C316,280 300,266 282,254 Z" fill="#324B3D" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="346" cy="282" r="15" fill="url(#skinTan)" stroke="{INK}" stroke-width="3"/>
    <!-- Tête barbue + longs cheveux sombres -->
    <path d="M204,142 C188,168 184,202 194,226 L224,220 C222,194 226,168 232,146 Z" fill="#34241C" stroke="{INK}" stroke-width="3.5"/>
    <ellipse cx="256" cy="162" rx="44" ry="46" fill="url(#skinTan)" stroke="{INK}" stroke-width="4"/>
    <path d="M214,142 C226,104 288,104 298,142 C276,126 234,126 214,142 Z" fill="#34241C" stroke="{INK}" stroke-width="3.5"/>
    <path d="M214,166 C218,216 294,216 298,166 C284,182 268,186 256,186 C244,186 228,182 214,166 Z" fill="#34241C" stroke="{INK}" stroke-width="3"/>
    <path d="M236,174 C248,168 264,168 276,174 C264,180 248,180 236,174 Z" fill="#463228"/>
    <line x1="246" y1="184" x2="266" y2="184" stroke="#E0A882" stroke-width="2.5" stroke-linecap="round"/>
    {_eye(246, 156, 8.5, 8.5, "#5A8BB0", "#2A1C14", -3.0)}
    {_eye(280, 156, 8.5, 8.5, "#5A8BB0", "#2A1C14", 3.0)}
    """
    return _wrap_svg(body)


def _svg_legolas() -> str:
    body = f"""
    <!-- Carquois avec empennages sur le dos -->
    <rect x="180" y="182" width="38" height="114" rx="8" transform="rotate(-14 198 240)" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3.5"/>
    <path d="M174,174 L184,186 M188,168 L196,184 M202,172 L206,186" stroke="#F8FAFC" stroke-width="4" stroke-linecap="round"/>
    <!-- Jambes & bottes elfiques -->
    <path d="M226,330 L198,422 L226,426 L248,338 Z" fill="#3E5C38" stroke="{INK}" stroke-width="4"/>
    <path d="M270,330 L292,424 L320,420 L292,332 Z" fill="#3E5C38" stroke="{INK}" stroke-width="4"/>
    {_boots_pair(196, 298, 422, "#465E36", "url(#goldGrad)", 0.92)}
    <!-- Tunique elfique verte + écharpe équipe bleue + liseré or -->
    <rect x="212" y="206" width="80" height="128" rx="18" fill="#34683E" stroke="{INK}" stroke-width="4"/>
    <path d="M214,208 L244,208 L288,332 L258,334 Z" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="3"/>
    <!-- Bras bandant l'arc + Grand arc elfique recourbé doré -->
    <path d="M214,234 C244,234 274,234 302,236 L300,254 C272,254 244,254 214,254 Z" fill="#34683E" stroke="{INK}" stroke-width="3.5"/>
    <path d="M286,232 C314,232 340,234 362,236 L360,254 C336,254 310,254 286,252 Z" fill="#34683E" stroke="{INK}" stroke-width="3.5"/>
    <path d="M322,118 C382,158 386,312 322,354" fill="none" stroke="url(#goldGrad)" stroke-width="11" stroke-linecap="round"/>
    <path d="M322,118 C382,158 386,312 322,354" fill="none" stroke="{INK}" stroke-width="3"/>
    <line x1="322" y1="122" x2="322" y2="350" stroke="#E8F4FF" stroke-width="3"/>
    <!-- Flèche encochée -->
    <line x1="302" y1="238" x2="434" y2="238" stroke="url(#woodGrad)" stroke-width="5.5"/>
    <path d="M424,226 L458,238 L424,250 L432,238 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="2.5"/>
    <!-- Tête elfe + longs cheveux blonds fluides -->
    <path d="M214,132 C192,168 184,214 192,248 L224,244 C222,208 228,172 238,144 Z" fill="#FDE178" stroke="{INK}" stroke-width="3.5"/>
    <ellipse cx="256" cy="158" rx="40" ry="44" fill="url(#skinLight)" stroke="{INK}" stroke-width="4"/>
    <path d="M216,136 C228,104 284,104 296,136 C276,120 234,120 216,136 Z" fill="#FDE178" stroke="{INK}" stroke-width="3.5"/>
    <path d="M212,154 L194,148 L210,166 Z" fill="url(#skinLight)" stroke="{INK}" stroke-width="2.5"/>
    {_eye(248, 154, 8.5, 8.5, "#3E9EE2", "#C49624", -2.5)}
    {_eye(280, 154, 8.5, 8.5, "#3E9EE2", "#C49624", 2.5)}
    """
    return _wrap_svg(body)


def _svg_troll() -> str:
    body = f"""
    <!-- Jambes colossales grises -->
    <path d="M192,340 L166,434 L224,438 L244,348 Z" fill="#4A505E" stroke="{INK}" stroke-width="4.5"/>
    <path d="M278,340 L300,438 L356,432 L326,340 Z" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5"/>
    <rect x="148" y="416" width="76" height="30" rx="10" fill="#424854" stroke="{INK}" stroke-width="4"/>
    <rect x="294" y="416" width="76" height="30" rx="10" fill="#424854" stroke="{INK}" stroke-width="4"/>
    <!-- Bras gauche massif -->
    <path d="M168,214 C136,246 118,284 114,324 L152,334 C160,296 176,266 198,242 Z" fill="#4A505E" stroke="{INK}" stroke-width="4.5"/>
    <circle cx="132" cy="330" r="28" fill="#4A505E" stroke="{INK}" stroke-width="4"/>
    <!-- Corps bossu rocailleux + pagne bleu + chaîne fer -->
    <ellipse cx="250" cy="256" rx="106" ry="98" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M174,302 L326,302 L310,366 L190,366 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <path d="M180,214 Q252,276 322,226" fill="none" stroke="url(#darkMetal)" stroke-width="10" stroke-dasharray="12 6"/>
    <!-- Énorme massue cloutée + bras droit -->
    <path d="M356,302 L434,116 L472,134 L390,318 Z" fill="url(#woodGrad)" stroke="{INK}" stroke-width="4.5"/>
    <circle cx="424" cy="146" r="10" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <circle cx="452" cy="166" r="10" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <circle cx="408" cy="196" r="10" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <path d="M320,218 C348,242 368,270 380,300 L350,314 C336,286 318,262 296,242 Z" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5"/>
    <circle cx="372" cy="306" r="26" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4"/>
    <!-- Tête trapue avec crocs & sourcils massifs -->
    <ellipse cx="258" cy="150" rx="54" ry="48" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M222,182 L234,154 L244,182 Z M276,182 L288,154 L298,182 Z" fill="#FCF6E0" stroke="{INK}" stroke-width="3"/>
    {_eye(244, 144, 9.5, 8.5, "#FF9E1E", "#3B404C", -4.5)}
    {_eye(284, 144, 9.5, 8.5, "#FF9E1E", "#3B404C", 4.5)}
    """
    return _wrap_svg(body)


def _svg_captain_america() -> str:
    body = f"""
    <!-- Jambes tactiques bleues + bottes rouges -->
    <path d="M222,332 L198,422 L232,426 L248,342 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <path d="M270,332 L292,426 L324,422 L298,334 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    {_boots_pair(202, 298, 422, "url(#crimsonGrad)", "#E23838", 1.0)}
    <!-- Bras gauche -->
    <path d="M198,232 C172,258 158,284 152,310 L176,318 C184,292 198,270 214,250 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="162" cy="312" r="14" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Torse blindé étoilé + bandes blanches/rouges + ceinture utilitaire -->
    <rect x="202" y="206" width="102" height="130" rx="24" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <rect x="206" y="282" width="94" height="32" fill="#F4F7FC"/>
    <rect x="218" y="282" width="14" height="32" fill="url(#crimsonGrad)"/>
    <rect x="246" y="282" width="14" height="32" fill="url(#crimsonGrad)"/>
    <rect x="274" y="282" width="14" height="32" fill="url(#crimsonGrad)"/>
    <polygon points="253,226 258,240 273,240 261,249 266,263 253,254 240,263 245,249 233,240 248,240" fill="#F8FAFC" stroke="{INK}" stroke-width="2"/>
    <rect x="202" y="308" width="102" height="18" rx="5" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Casque avec A & petites ailes blanches -->
    <ellipse cx="256" cy="154" rx="44" ry="46" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4"/>
    <path d="M226,160 C236,154 278,154 288,160 C288,194 272,202 256,202 C240,202 226,194 226,160 Z" fill="url(#skinLight)" stroke="{INK}" stroke-width="3"/>
    {_eye(244, 158, 8.5, 8.5, "#4E9AE0", "#163EA2", -3.0)}
    {_eye(276, 158, 8.5, 8.5, "#4E9AE0", "#163EA2", 3.0)}
    <path d="M214,140 L198,128 L212,148 Z M296,140 L312,128 L298,148 Z" fill="#F8FAFC" stroke="{INK}" stroke-width="2.5"/>
    <text x="256" y="138" text-anchor="middle" font-family="sans-serif" font-weight="bold" font-size="22" fill="#F8FAFC">A</text>
    <!-- Bras droit + Grand Bouclier Vibranium métallisé -->
    <path d="M294,234 C318,246 336,258 350,270 L334,288 C316,274 298,262 282,254 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <g transform="translate(358,268)">
      <ellipse cx="0" cy="0" rx="64" ry="68" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="4.5"/>
      <ellipse cx="0" cy="0" rx="48" ry="51" fill="url(#ivoryGrad)" stroke="{INK}" stroke-width="3"/>
      <ellipse cx="0" cy="0" rx="32" ry="34" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="3"/>
      <ellipse cx="0" cy="0" rx="18" ry="19" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3"/>
      <polygon points="0,-15 4,-4 15,-4 6,3 10,14 0,7 -10,14 -6,3 -15,-4 -4,-4" fill="#FFFFFF"/>
      <path d="M-42,-36 C-20,-54 14,-54 34,-36" fill="none" stroke="#FFFFFF" stroke-opacity="0.38" stroke-width="6" stroke-linecap="round"/>
    </g>
    """
    return _wrap_svg(body)


def _svg_iron_man() -> str:
    body = f"""
    <!-- Lueurs Cyan Réacteur & Répulseurs -->
    <circle cx="392" cy="236" r="44" fill="#46E8FF" opacity="0.65" filter="url(#softGlow)"/>
    <circle cx="254" cy="248" r="30" fill="#46E8FF" opacity="0.55" filter="url(#tightGlow)"/>
    <!-- Flammes des propulseurs aux bottes (vol) -->
    <polygon points="204,408 182,478 232,422" fill="url(#fireOrb)"/>
    <polygon points="296,408 318,478 268,422" fill="url(#fireOrb)"/>
    <!-- Jambes blindées rouge & or -->
    <path d="M222,324 L202,412 L236,412 L248,330 Z" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="4"/>
    <path d="M270,324 L282,412 L316,412 L298,324 Z" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="4"/>
    <rect x="196" y="384" width="42" height="28" rx="8" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="274" y="384" width="42" height="28" rx="8" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Bras gauche + gantelet or -->
    <path d="M196,222 C170,248 154,274 146,300 L172,310 C180,284 196,260 214,242 Z" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="158" cy="306" r="14" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Plastron Mark 85 rouge/or + Épaulières équipe bleues + Réacteur Arc cyan -->
    <rect x="200" y="196" width="108" height="132" rx="24" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M214,218 L294,218 L276,296 L232,296 Z" fill="#9A1818" stroke="url(#goldGrad)" stroke-width="3"/>
    <ellipse cx="202" cy="214" rx="26" ry="22" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="3.5"/>
    <ellipse cx="306" cy="214" rx="26" ry="22" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="3.5"/>
    <polygon points="254,226 278,242 268,268 240,268 230,242" fill="url(#cyanOrb)" stroke="url(#goldGrad)" stroke-width="3.5"/>
    <!-- Bras droit or tendu tirant au répulseur -->
    <path d="M308,220 C338,224 364,226 384,228 L382,250 C358,250 330,248 304,244 Z" fill="url(#goldGrad)" stroke="{INK}" stroke-width="4"/>
    <circle cx="392" cy="238" r="20" fill="url(#cyanOrb)" stroke="url(#goldGrad)" stroke-width="3.5"/>
    <!-- Casque rouge & masque or + yeux cyan lumineux -->
    <rect x="214" y="106" width="80" height="92" rx="28" fill="url(#crimsonGrad)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M226,120 L282,120 C286,154 278,184 254,188 C230,184 222,154 226,120 Z" fill="url(#goldGrad)" stroke="{INK}" stroke-width="3"/>
    <rect x="232" y="144" width="21" height="9" rx="3" fill="#70F2FF" stroke="{INK}" stroke-width="1.5"/>
    <rect x="261" y="144" width="21" height="9" rx="3" fill="#70F2FF" stroke="{INK}" stroke-width="1.5"/>
    <line x1="240" y1="176" x2="270" y2="176" stroke="#8C5A10" stroke-width="3.5" stroke-linecap="round"/>
    """
    return _wrap_svg(body)


def _svg_hulk() -> str:
    defs = """
    <defs>
      <linearGradient id="hulkSkin" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#6DD658"/>
        <stop offset="55%" stop-color="#3E9E36"/>
        <stop offset="100%" stop-color="#216322"/>
      </linearGradient>
    </defs>"""
    body = f"""
    <!-- Jambes colossales -->
    <path d="M190,342 L166,436 L224,440 L242,350 Z" fill="#2A742B" stroke="{INK}" stroke-width="4.5"/>
    <path d="M286,342 L308,440 L364,434 L334,342 Z" fill="url(#hulkSkin)" stroke="{INK}" stroke-width="4.5"/>
    <!-- Bras gauche colossal -->
    <path d="M162,196 C126,232 106,274 102,320 L146,332 C154,292 172,258 194,228 Z" fill="#2A742B" stroke="{INK}" stroke-width="4.5"/>
    <circle cx="118" cy="328" r="34" fill="#2A742B" stroke="{INK}" stroke-width="4.5"/>
    <!-- Short déchiré équipe bleu + Torse hyper musclé -->
    <path d="M158,296 L352,296 L334,368 L296,356 L264,370 L226,354 L176,368 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="4.5"/>
    <ellipse cx="256" cy="236" rx="112" ry="92" fill="url(#hulkSkin)" stroke="{INK}" stroke-width="4.5"/>
    <!-- Définition pectoraux / abdos -->
    <path d="M206,220 Q236,236 256,220 Q276,236 306,220 M256,222 L256,294 M232,250 Q256,256 280,250 M234,274 Q256,280 278,274" fill="none" stroke="#1F561E" stroke-width="4" stroke-linecap="round"/>
    <!-- Bras droit énorme + poing -->
    <path d="M340,196 C374,230 396,268 408,308 L364,322 C352,286 332,256 306,228 Z" fill="url(#hulkSkin)" stroke="{INK}" stroke-width="4.5"/>
    <circle cx="394" cy="316" r="38" fill="url(#hulkSkin)" stroke="{INK}" stroke-width="4.5"/>
    <!-- Tête enragée + cheveux ébouriffés + dents serrées -->
    <rect x="206" y="98" width="100" height="94" rx="24" fill="url(#hulkSkin)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M204,126 L218,78 L242,92 L262,74 L286,92 L308,82 L306,126 L256,114 Z" fill="#18201C" stroke="{INK}" stroke-width="3.5"/>
    {_eye(242, 138, 9, 8, "#38B048", "#18201C", -5.5)}
    {_eye(278, 138, 9, 8, "#38B048", "#18201C", 5.5)}
    <rect x="230" y="160" width="56" height="16" rx="4" fill="#F8FAFC" stroke="{INK}" stroke-width="3"/>
    <line x1="244" y1="160" x2="244" y2="176" stroke="{INK}" stroke-width="2"/>
    <line x1="258" y1="160" x2="258" y2="176" stroke="{INK}" stroke-width="2"/>
    <line x1="272" y1="160" x2="272" y2="176" stroke="{INK}" stroke-width="2"/>
    """
    return _wrap_svg(body, extra_defs=defs)


def _svg_jedi() -> str:
    body = f"""
    <!-- Halo lumineux du Sabre Laser (royal blue -> recoloré rouge Sith en P2 !) -->
    <line x1="354" y1="268" x2="452" y2="112" stroke="#2266E8" stroke-width="28" stroke-linecap="round" opacity="0.68" filter="url(#softGlow)"/>
    <!-- Cape à capuche Jedi -->
    <path d="M196,196 C158,262 132,344 122,424 C178,430 232,424 268,408 L272,208 Z" fill="url(#teamBlueDark)" stroke="{INK}" stroke-width="4"/>
    <!-- Tunique Jedi + Tabard équipe bleu -->
    <path d="M202,212 L296,212 L322,434 L178,434 Z" fill="#DACAB0" stroke="{INK}" stroke-width="4"/>
    <path d="M224,214 L278,214 L290,420 L216,420 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3"/>
    {_boots_pair(204, 282, 424, "url(#woodGrad)", "#7E502B", 0.95)}
    <rect x="200" y="298" width="100" height="18" rx="5" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Bras gauche -->
    <path d="M202,236 C178,262 164,288 158,314 L180,322 C188,296 202,274 218,254 Z" fill="#DACAB0" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="166" cy="316" r="14" fill="url(#skinLight)" stroke="{INK}" stroke-width="3"/>
    <!-- Bras droit + Sabre laser chromé + lame plasma -->
    <path d="M292,234 C318,248 336,264 352,280 L336,296 C318,280 302,266 282,254 Z" fill="#DACAB0" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="348" cy="282" r="14" fill="url(#skinLight)" stroke="{INK}" stroke-width="3"/>
    <rect x="342" y="266" width="16" height="34" rx="4" transform="rotate(32 350 282)" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <line x1="354" y1="268" x2="452" y2="112" stroke="#2266E8" stroke-width="15" stroke-linecap="round"/>
    <line x1="354" y1="268" x2="452" y2="112" stroke="#F4FAFF" stroke-width="6" stroke-linecap="round"/>
    <!-- Capuche Jedi + Visage ombré -->
    <path d="M196,192 C202,118 242,82 252,82 C264,82 308,118 310,186 C296,214 212,216 196,192 Z" fill="url(#teamBlueDark)" stroke="{INK}" stroke-width="4"/>
    <ellipse cx="258" cy="162" rx="38" ry="40" fill="url(#skinLight)" stroke="{INK}" stroke-width="3.5"/>
    {_eye(248, 156, 8, 8, "#3B94E0", "#3D2614", -3.0)}
    {_eye(278, 156, 8, 8, "#3B94E0", "#3D2614", 3.0)}
    <path d="M248,180 Q264,186 278,180" fill="none" stroke="#8C5E40" stroke-width="3" stroke-linecap="round"/>
    """
    return _wrap_svg(body)


def _svg_mandalorien() -> str:
    body = f"""
    <!-- Flamme Jetpack (vol) -->
    <polygon points="164,284 140,378 194,292" fill="url(#fireOrb)" filter="url(#tightGlow)"/>
    <!-- Jetpack Beskar -->
    <rect x="152" y="192" width="48" height="92" rx="10" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4"/>
    <rect x="160" y="182" width="14" height="22" rx="4" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Jambes blindées -->
    <path d="M224,324 L204,412 L236,414 L248,332 Z" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4"/>
    <path d="M270,324 L286,414 L318,410 L298,324 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="4"/>
    {_boots_pair(204, 294, 408, "url(#woodGrad)", "#5C687C", 0.95)}
    <!-- Bras gauche -->
    <path d="M202,226 C182,250 172,272 168,296 L192,302 C198,280 206,260 220,242 Z" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Cuirasse Beskar + Épaulières équipe bleues -->
    <rect x="204" y="200" width="98" height="128" rx="20" fill="url(#steelGrad)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M216,216 L290,216 L282,272 L224,272 Z" fill="#8C99AE" stroke="{INK}" stroke-width="2.5"/>
    <ellipse cx="204" cy="214" rx="26" ry="22" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <ellipse cx="304" cy="214" rx="26" ry="22" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Bras droit + Fusil Blaster pointé à droite -->
    <path d="M298,228 C322,238 342,248 358,258 L344,276 C324,266 304,256 284,248 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="332" y="242" width="118" height="22" rx="5" fill="#2A2F3D" stroke="{INK}" stroke-width="3.5"/>
    <rect x="360" y="246" width="54" height="7" rx="2" fill="#6E7B90"/>
    <circle cx="448" cy="253" r="9" fill="#FF5638" filter="url(#tightGlow)"/>
    <!-- Casque Beskar iconique + Visière en T noire + antenne télémètre -->
    <rect x="210" y="106" width="88" height="92" rx="34" fill="url(#steelGrad)" stroke="{INK}" stroke-width="4.5"/>
    <rect x="209" y="82" width="6" height="68" rx="2" fill="#3A4252" stroke="{INK}" stroke-width="2"/>
    <rect x="206" y="76" width="14" height="9" rx="2" fill="#F7C948" stroke="{INK}" stroke-width="2"/>
    <path d="M226,138 L292,138 L292,156 L266,156 L266,194 L248,194 L248,156 L226,156 Z" fill="#12151E"/>
    <path d="M232,144 L286,144" stroke="#FFFFFF" stroke-opacity="0.28" stroke-width="2"/>
    """
    return _wrap_svg(body)


def _svg_at_st() -> str:
    body = f"""
    <!-- Patte articulée arrière (gauche) -->
    <path d="M214,234 L164,330 L212,426 L236,420 L190,330 L234,244 Z" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <rect x="192" y="414" width="66" height="28" rx="6" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4"/>
    <!-- Patte articulée avant (droite) -->
    <path d="M276,234 L228,330 L294,426 L320,420 L256,330 L298,244 Z" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
    <rect x="272" y="414" width="68" height="28" rx="6" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4"/>
    <!-- Vérins hydrauliques & bloc hanche -->
    <rect x="206" y="220" width="98" height="44" rx="10" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4"/>
    <circle cx="232" cy="242" r="12" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <circle cx="282" cy="242" r="12" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <!-- Lance-grenades latéral -->
    <rect x="148" y="154" width="48" height="36" rx="7" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Cabine blindée AT-ST + bande d'équipe bleue -->
    <path d="M178,224 L196,94 L344,108 L356,224 Z" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
    <path d="M196,94 L344,108 L350,144 L188,138 Z" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
    <!-- Visières blindées cockpit -->
    <rect x="260" y="152" width="40" height="22" rx="4" fill="#181C24" stroke="{INK}" stroke-width="3"/>
    <rect x="308" y="152" width="36" height="22" rx="4" fill="#181C24" stroke="{INK}" stroke-width="3"/>
    <!-- Canons lasers jumelés au menton -->
    <rect x="342" y="196" width="96" height="16" rx="4" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="438" cy="204" r="9" fill="url(#greenOrb)" filter="url(#tightGlow)"/>
    """
    return _wrap_svg(body)


def _svg_turbolaser_sw() -> str:
    body = f"""
    <circle cx="446" cy="204" r="46" fill="#4CF66C" opacity="0.58" filter="url(#softGlow)"/>
    <!-- Socle octogonal blindé + évents verts -->
    <path d="M110,424 L144,328 L360,328 L396,424 Z" fill="url(#darkMetal)" stroke="{INK}" stroke-width="4.5"/>
    <rect x="100" y="402" width="306" height="46" rx="12" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5"/>
    <rect x="130" y="366" width="244" height="22" rx="5" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3"/>
    <rect x="174" y="340" width="32" height="16" rx="4" fill="url(#greenOrb)" stroke="{INK}" stroke-width="2.5"/>
    <rect x="238" y="340" width="32" height="16" rx="4" fill="url(#greenOrb)" stroke="{INK}" stroke-width="2.5"/>
    <rect x="302" y="340" width="32" height="16" rx="4" fill="url(#greenOrb)" stroke="{INK}" stroke-width="2.5"/>
    <!-- Tourelle blindée rotative -->
    <path d="M134,328 L156,172 L320,164 L348,328 Z" fill="url(#stoneGrad)" stroke="{INK}" stroke-width="4.5"/>
    <path d="M164,184 L310,178 L324,248 L154,248 Z" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3"/>
    <path d="M182,258 L296,258 L284,312 L194,312 Z" fill="url(#teamBlue)" stroke="#DCE6F5" stroke-width="3"/>
    <!-- Canons jumelés turbolaser -->
    <rect x="308" y="182" width="136" height="24" rx="6" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
    <rect x="308" y="220" width="136" height="24" rx="6" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
    <circle cx="446" cy="194" r="9" fill="url(#greenOrb)"/>
    <circle cx="446" cy="232" r="9" fill="url(#greenOrb)"/>
    <!-- Antenne capteur -->
    <line x1="208" y1="170" x2="184" y2="96" stroke="#C8D6EA" stroke-width="8" stroke-linecap="round"/>
    <circle cx="184" cy="92" r="14" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3"/>
    """
    return _wrap_svg(body)


_UNIT_SVG_BUILDERS = {
    "velociraptor": _svg_velociraptor,
    "dilophosaure": _svg_dilophosaure,
    "trex": _svg_trex,
    "asterix": _svg_asterix,
    "panoramix": _svg_panoramix,
    "obelix": _svg_obelix,
    "aragorn": _svg_aragorn,
    "legolas": _svg_legolas,
    "troll": _svg_troll,
    "captain_america": _svg_captain_america,
    "iron_man": _svg_iron_man,
    "hulk": _svg_hulk,
    "jedi": _svg_jedi,
    "mandalorien": _svg_mandalorien,
    "at_st": _svg_at_st,
}


def build_unit_svg(unit_id: str) -> str:
    builder = _UNIT_SVG_BUILDERS.get(unit_id)
    if builder is None:
        return _wrap_svg(f'<circle cx="256" cy="256" r="120" fill="url(#teamBlue)" stroke="{INK}" stroke-width="5"/>')
    return builder()


def build_turret_svg(turret_id: str) -> str:
    if turret_id == "turbolaser_sw":
        return _svg_turbolaser_sw()
    return _wrap_svg(f'<rect x="136" y="136" width="240" height="240" rx="28" fill="url(#teamBlue)" stroke="{INK}" stroke-width="5"/>')


# ---------------------------------------------------------------------------
# 30 BÂTIMENTS DE RESSOURCES ADAPTÉS PAR ÂGE (6 bâtiments × 5 âges, 432x432)
# ---------------------------------------------------------------------------

def build_farm_svg(building_id: str, age: int) -> str:
    """Construit le SVG détaillé (432x432) d'un bâtiment de ressource adapté à l'âge 1..5."""
    age_clamped = max(1, min(5, int(age)))
    # Palettes architecturales par âge
    wall_pal = {
        1: ("#7D6D5D", "#54473A", "#A86C3A", "#FFB82E"),  # Jurassic : roche volcanique, bois tropical, ambre
        2: ("#948C78", "#645D4E", "#D49B46", "#E6B84C"),  # Astérix : pierre calcaire, chaume doré
        3: ("#B4BCC8", "#6E7786", "#425878", "#F7C948"),  # LOTR : pierre Gondor blanche, ardoise royale
        4: ("#DCE4F0", "#6B7B94", "#2266E8", "#48E6FF"),  # Marvel : verre/titane, énergie Arc cyan
        5: ("#4A5364", "#242A36", "#1C2434", "#5CF87A"),  # Star Wars : duracier sombre, plasma vert/cyan
    }[age_clamped]
    stone_hi, stone_dk, trim_col, glow_col = wall_pal

    # Socle universel discret
    base_plate = f'<ellipse cx="216" cy="366" rx="146" ry="22" fill="{stone_dk}" opacity="0.55"/>'

    if building_id == "mine_or_1":
        crystal = (
            '<polygon points="108,324 126,278 144,324" fill="#FFB82E" stroke="#141824" stroke-width="3"/>'
            if age_clamped == 1
            else (
                '<polygon points="310,330 330,272 350,330" fill="#48E6FF" stroke="#141824" stroke-width="3"/>'
                if age_clamped >= 4
                else '<ellipse cx="328" cy="328" rx="20" ry="12" fill="url(#goldGrad)" stroke="#141824" stroke-width="3"/>'
            )
        )
        roof_extra = (
            '<path d="M168,144 L216,96 L264,144 Z" fill="#D49B46" stroke="#141824" stroke-width="3.5"/>'
            if age_clamped == 2
            else (
                '<rect x="150" y="138" width="132" height="22" rx="6" fill="url(#teamBlue)" stroke="#141824" stroke-width="3"/>'
                if age_clamped >= 4
                else ""
            )
        )
        body = f"""
        {base_plate}
        <path d="M56,364 L98,184 L184,124 L260,122 L346,178 L378,364 Z" fill="{stone_hi}" stroke="{INK}" stroke-width="4.5"/>
        <path d="M260,122 L346,178 L378,364 L292,364 L288,202 Z" fill="{stone_dk}"/>
        {roof_extra}
        <rect x="134" y="208" width="164" height="156" rx="44" fill="#1C1A26" stroke="{INK}" stroke-width="4"/>
        <rect x="122" y="202" width="188" height="24" rx="6" fill="{trim_col}" stroke="{INK}" stroke-width="3.5"/>
        <circle cx="164" cy="248" r="13" fill="{glow_col}" stroke="{INK}" stroke-width="2.5" filter="url(#tightGlow)"/>
        <rect x="200" y="294" width="114" height="68" rx="10" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
        <circle cx="230" cy="292" r="14" fill="url(#goldGrad)" stroke="{INK}" stroke-width="2.5"/>
        <circle cx="256" cy="284" r="15" fill="url(#goldGrad)" stroke="{INK}" stroke-width="2.5"/>
        <circle cx="282" cy="292" r="14" fill="url(#goldGrad)" stroke="{INK}" stroke-width="2.5"/>
        {crystal}
        <polygon points="320,128 320,224 374,162 320,182" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
        """
    elif building_id == "ferme_clics":
        if age_clamped >= 4:
            # Éolienne Stark / Turbine ionique Star Wars
            blade_col = "#F4F8FF" if age_clamped == 4 else "#8B96AA"
            body = f"""
            {base_plate}
            <polygon points="168,366 196,170 236,170 264,366" fill="{stone_hi}" stroke="{INK}" stroke-width="4.5"/>
            <rect x="184" y="286" width="64" height="80" rx="10" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
            <circle cx="216" cy="176" r="22" fill="{glow_col}" stroke="{INK}" stroke-width="3.5" filter="url(#tightGlow)"/>
            <polygon points="216,176 202,68 230,68" fill="{blade_col}" stroke="{INK}" stroke-width="3.5"/>
            <polygon points="216,176 318,236 304,258" fill="{blade_col}" stroke="{INK}" stroke-width="3.5"/>
            <polygon points="216,176 114,236 128,258" fill="{blade_col}" stroke="{INK}" stroke-width="3.5"/>
            """
        else:
            roof_col = "#D49B46" if age_clamped <= 2 else "url(#teamBlue)"
            body = f"""
            {base_plate}
            <polygon points="138,366 160,186 272,186 294,366" fill="{stone_hi}" stroke="{INK}" stroke-width="4.5"/>
            <polygon points="130,194 216,108 302,194" fill="{roof_col}" stroke="{INK}" stroke-width="4.5"/>
            <rect x="188" y="288" width="56" height="78" rx="18" fill="url(#woodGrad)" stroke="{INK}" stroke-width="3.5"/>
            <g stroke="url(#woodGrad)" stroke-width="9" stroke-linecap="round">
              <line x1="120" y1="110" x2="312" y2="294"/>
              <line x1="312" y1="110" x2="120" y2="294"/>
            </g>
            <rect x="126" y="114" width="38" height="74" rx="5" transform="rotate(-44 145 151)" fill="#F4ECDA" stroke="{INK}" stroke-width="3"/>
            <rect x="268" y="220" width="38" height="74" rx="5" transform="rotate(-44 287 257)" fill="#F4ECDA" stroke="{INK}" stroke-width="3"/>
            <circle cx="216" cy="202" r="15" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
            """
    elif building_id == "cabane_ouvrier":
        roof_fill = "#708C46" if age_clamped == 1 else ("#D49B46" if age_clamped == 2 else ("#3E587A" if age_clamped == 3 else "url(#teamBlue)"))
        body = f"""
        {base_plate}
        <rect x="98" y="222" width="236" height="144" rx="14" fill="{stone_hi}" stroke="{INK}" stroke-width="4.5"/>
        <rect x="262" y="112" width="38" height="94" rx="4" fill="{stone_dk}" stroke="{INK}" stroke-width="3.5"/>
        <circle cx="282" cy="86" r="18" fill="{glow_col}" opacity="0.65" filter="url(#tightGlow)"/>
        <polygon points="78,228 216,124 354,228" fill="{roof_fill}" stroke="{INK}" stroke-width="4.5"/>
        <rect x="150" y="276" width="66" height="90" rx="12" fill="{stone_dk}" stroke="{INK}" stroke-width="3.5"/>
        <rect x="238" y="268" width="62" height="44" rx="8" fill="{glow_col}" stroke="{INK}" stroke-width="3.5"/>
        <rect x="296" y="328" width="62" height="32" rx="6" fill="url(#steelGrad)" stroke="{INK}" stroke-width="3.5"/>
        """
    elif building_id == "mine_or_avancee":
        derrick_col = "url(#goldGrad)" if age_clamped <= 3 else "url(#steelGrad)"
        body = f"""
        {base_plate}
        <rect x="86" y="230" width="260" height="136" rx="16" fill="{stone_dk}" stroke="{INK}" stroke-width="4.5"/>
        <path d="M134,244 L216,96 L298,244" fill="none" stroke="{derrick_col}" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
        <line x1="216" y1="96" x2="338" y2="128" stroke="{derrick_col}" stroke-width="11" stroke-linecap="round"/>
        <line x1="334" y1="128" x2="334" y2="244" stroke="#E4EEF8" stroke-width="5"/>
        <rect x="298" y="242" width="70" height="54" rx="9" fill="url(#darkMetal)" stroke="{INK}" stroke-width="3.5"/>
        <ellipse cx="333" cy="244" rx="28" ry="11" fill="{glow_col}" stroke="{INK}" stroke-width="2.5"/>
        <rect x="156" y="284" width="118" height="82" rx="12" fill="url(#teamBlue)" stroke="{INK}" stroke-width="3.5"/>
        <circle cx="216" cy="102" r="16" fill="{glow_col}" stroke="{INK}" stroke-width="3" filter="url(#tightGlow)"/>
        """
    elif building_id == "tresorerie_imperiale":
        dome_col = "#D49B46" if age_clamped <= 2 else ("url(#goldGrad)" if age_clamped == 3 else (glow_col if age_clamped == 4 else "url(#darkMetal)"))
        body = f"""
        {base_plate}
        <rect x="74" y="342" width="284" height="28" rx="6" fill="{stone_dk}" stroke="{INK}" stroke-width="3.5"/>
        <rect x="94" y="212" width="244" height="132" rx="10" fill="{stone_hi}" stroke="{INK}" stroke-width="4.5"/>
        <ellipse cx="216" cy="198" rx="92" ry="74" fill="{dome_col}" stroke="{INK}" stroke-width="4.5"/>
        <line x1="216" y1="78" x2="216" y2="126" stroke="{glow_col}" stroke-width="9" stroke-linecap="round"/>
        <rect x="114" y="224" width="20" height="118" rx="4" fill="{trim_col}" stroke="{INK}" stroke-width="2.5"/>
        <rect x="154" y="224" width="20" height="118" rx="4" fill="{trim_col}" stroke="{INK}" stroke-width="2.5"/>
        <rect x="258" y="224" width="20" height="118" rx="4" fill="{trim_col}" stroke="{INK}" stroke-width="2.5"/>
        <rect x="298" y="224" width="20" height="118" rx="4" fill="{trim_col}" stroke="{INK}" stroke-width="2.5"/>
        <rect x="190" y="264" width="52" height="80" rx="14" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="3.5"/>
        """
    else:  # banque_clan
        body = f"""
        {base_plate}
        <rect x="86" y="150" width="260" height="216" rx="26" fill="{stone_dk}" stroke="{INK}" stroke-width="4.5"/>
        <rect x="106" y="170" width="220" height="190" rx="18" fill="{stone_hi}" stroke="{INK}" stroke-width="3.5"/>
        <circle cx="216" cy="264" r="72" fill="{trim_col}" stroke="{INK}" stroke-width="4.5"/>
        <circle cx="216" cy="264" r="46" fill="url(#teamBlue)" stroke="{glow_col}" stroke-width="4"/>
        <line x1="176" y1="264" x2="256" y2="264" stroke="{glow_col}" stroke-width="6"/>
        <line x1="216" y1="224" x2="216" y2="304" stroke="{glow_col}" stroke-width="6"/>
        <polygon points="174,150 216,84 258,150" fill="url(#teamBlue)" stroke="url(#goldGrad)" stroke-width="4"/>
        """
    return _wrap_svg(body, width=432, height=432)
