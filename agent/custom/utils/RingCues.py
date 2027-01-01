"""星之环循环用到的画面提示：队友头像、头像光圈、武器键样式、特殊条、按键提示。

只依赖 numpy / Pillow，图像为 1280x720 的 BGR 数组，方便拿录像离线核对。
"""

from pathlib import Path
from types import SimpleNamespace

import numpy as np

SLOTS = [(1207, 285), (1207, 385)]        # 队友头像中心，从上到下对应切人键 1、2
WEAPON = (1119, 583, 24)
ULTIMATE = (1208, 555, 24)
STAR_RING = (1033, 617, 26)
PROMPTS = {"sword": (1037, 566, 52), "avatar": (1075, 462, 48)}   # 都是按攻击键
LONG_PRESS = (1150, 611, 82)             # 红色长按提示的圆心与外径
FACE_OK, ICON_OK, PROMPT_OK = 0.55, 0.80, 0.55


def _box(image, spot):
    x, y, r = spot
    return image[y - r:y + r, x - r:x + r]


def _ring_mask(r0, r1):
    y, x = np.mgrid[-r1:r1, -r1:r1]
    d = np.hypot(y, x)
    return (d >= r0) & (d < r1)


_GLOW = _ring_mask(43, 54)
_yy, _xx = np.mgrid[:12, :12]
_FACE = ((_yy - 5.5) ** 2 + (_xx - 5.5) ** 2 < 34)[..., None]


def _face(patch):
    s = patch.astype(np.float32).reshape(12, 4, 12, 4, 3).mean(axis=(1, 3))
    s = (s - (s * _FACE).sum(axis=(0, 1)) / _FACE.sum()) * _FACE
    return s / (np.linalg.norm(s) + 1e-6)


def _icon(patch):
    g = patch.astype(np.float32).min(axis=2)
    h, w = g.shape[0] // 2, g.shape[1] // 2
    g = g[:h * 2, :w * 2].reshape(h, 2, w, 2).mean(axis=(1, 3))
    g -= g.mean()
    return g / (np.linalg.norm(g) + 1e-6)


def _match(image, spot, sign):
    """允许 2 像素偏移的相似度。"""
    x, y, r = spot
    return max(float((_icon(_box(image, (x + dx, y + dy, r))) * sign).sum())
               for dy in (-2, 0, 2) for dx in (-2, 0, 2))


def glow(image, slot):
    """头像外圈：'blue' 普通 QTE，'purple' 星之环期间的 QTE，'' 没亮。"""
    p = _box(image, (*SLOTS[slot], 54)).astype(np.int16)[_GLOW]
    b, g, r = p[:, 0], p[:, 1], p[:, 2]
    on = (b > 145) & (b - np.minimum(g, r) > 55)
    if on.mean() < 0.30:
        return ""
    return "blue" if np.median(g[on] - r[on]) > 25 else "purple"


class Reader:
    """cues 目录：face_角色.png、weapon_角色_样式.png、prompt_名称.png。"""

    def __init__(self, folder):
        from PIL import Image
        self.faces, self.weapons, self.prompts = {}, {}, {}
        for path in sorted(Path(folder).glob("*.png")):
            patch = np.asarray(Image.open(path).convert("RGB"))[:, :, ::-1]
            kind, _, name = path.stem.partition("_")
            if kind == "face":
                self.faces[name] = _face(patch)
            elif kind == "weapon":
                self.weapons[tuple(name.rsplit("_", 1))] = _icon(patch)
            elif kind == "prompt":
                self.prompts[name] = _icon(patch)
        if len(self.faces) < 3 or not self.weapons or set(self.prompts) != set(PROMPTS):
            raise FileNotFoundError(f"提示图不完整：{folder}")

    def _who(self, image, slot):
        sign = _face(_box(image, (*SLOTS[slot], 24)))
        score, name = max((float((sign * f).sum()), n) for n, f in self.faces.items())
        return name if score >= FACE_OK else None

    def read(self, image):
        c = SimpleNamespace()
        c.slots = [self._who(image, i) for i in (0, 1)]
        known = all(c.slots) and c.slots[0] != c.slots[1]
        rest = set(self.faces) - set(c.slots)
        # 在场的人 = 三人中头像不在右侧的那个
        c.field = rest.pop() if known and len(rest) == 1 else None
        c.glow = {n: glow(image, i) for i, n in enumerate(c.slots)} if c.field else {}

        c.weapon = ""
        if float((_box(image, (WEAPON[0], WEAPON[1], 20)).min(axis=2) > 190).mean()) > 0.05:
            score, (name, style) = max((_match(image, WEAPON, s), k) for k, s in self.weapons.items())
            # 特殊样式带流光，相似度会被压低，放宽一些
            if score >= (0.40 if style == "special" else ICON_OK) and name == (c.field or name):
                c.weapon = style

        u = _box(image, ULTIMATE).astype(np.int16)
        c.ultimate = float(((u[..., 2] > 170) & (u[..., 2] - u[..., 0] > 45)).mean()) > 0.35
        z = _box(image, STAR_RING).astype(np.int16)
        c.ring = float(((z[..., 0] > 170) & (z[..., 0] - z[..., 1] > 45)).mean()) > 0.30

        bar = image[634:648, 532:690].astype(np.int16)
        green = (bar[..., 1] > 140) & (bar[..., 1] - np.minimum(bar[..., 0], bar[..., 2]) > 25)
        c.bamboo = float((green.mean(axis=0) > 0.3).mean())
        # 条满后由黄绿变成青绿，说明长按蓄力已完成
        c.charged = c.bamboo > 0.9 and float(np.median((bar[..., 0] - bar[..., 2])[green])) > 0
        c.silver = float(((image[637:645, 556:668].min(axis=2) > 165).mean(axis=0) > 0.5).mean())

        c.long_press = self._red_ring(image)
        c.prompt = "" if c.field else next(
            (n for n, s in self.prompts.items() if _match(image, PROMPTS[n], s) >= PROMPT_OK), "")
        return c

    @staticmethod
    def _red_ring(image):
        """长按提示是一整圈红色；要求各个方向都有红，排除单侧的红色特效。"""
        r = LONG_PRESS[2]
        y, x = np.mgrid[-r:r, -r:r]
        d, a = np.hypot(y, x), np.arctan2(y, x)
        p = _box(image, LONG_PRESS).astype(np.int16)
        red = (p[..., 2] > 150) & (p[..., 2] - np.maximum(p[..., 0], p[..., 1]) > 50)
        hits = 0
        for k in range(12):
            lo = -np.pi + k * np.pi / 6
            hits += bool(red[(d > 36) & (d < r) & (a >= lo) & (a < lo + np.pi / 6)].mean() > 0.10)
        return hits >= 10
