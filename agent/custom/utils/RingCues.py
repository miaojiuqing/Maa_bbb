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
ULT_HOLD = (1140, 560, 40)               # 月下爆发进场：界面只剩一个「长按！」大招键
MECH = (1150, 611, 28)                   # 孖遗千星星环爆发开场：界面只剩这一个大攻击键
LONG_PRESS = (1150, 611, 82)             # 红色长按提示的圆心与外径
GAUGE = (slice(628, 650), slice(555, 706))  # 孖遗千星的灵识条
MECH_MAIN, LUNA = "孖遗千星", "月下"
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


def gauge(image):
    """灵识条充满的比例。已充的部分有颜色（随皮肤变），没充的是浅灰色，所以只看有没有颜色。"""
    part = image[GAUGE].astype(np.int16)
    top = part.max(axis=2)
    row, col = top.argmax(axis=0), np.arange(top.shape[1])
    bright, color = top[row, col], (top - part.min(axis=2))[row, col]
    return float(((bright > 150) & (color > 40)).mean())


def alive(image, slot):
    """队友头像左下侧的血条弧线；阵亡后整条消失，冷却时只是变暗。"""
    y, x = np.mgrid[-44:44, -44:44]
    d, a = np.hypot(y, x), np.degrees(np.arctan2(y, x))
    p = _box(image, (*SLOTS[slot], 44)).astype(np.int16)
    b, g, r = p[..., 0], p[..., 1], p[..., 2]
    blue = (b > 80) & (b > 1.7 * r) & (b - g > 8)
    side = (a > 70) | (a < -150)
    return max(float(blue[(d >= k) & (d < k + 4) & side].mean()) for k in (29, 31, 33, 35)) > 0.1


def ring_left(image):
    """星环爆发剩余时间：星之环按钮外圈蓝色弧线的比例。"""
    y, x = np.mgrid[-44:44, -44:44]
    d, a = np.hypot(y, x), np.arctan2(y, x)
    p = _box(image, (*STAR_RING[:2], 44)).astype(np.int16)
    blue = (p[..., 0] > 170) & (p[..., 0] - p[..., 2] > 45) & (d > 34) & (d < 42)
    return sum(bool(blue[(a >= lo) & (a < lo + np.pi / 12)].mean() > 0.03)
               for lo in np.arange(24) * np.pi / 12 - np.pi) / 24


class Reader:
    """cues 目录：face_角色[@皮肤].png、weapon_角色_样式.png、ult_角色_样式.png、prompt_名称.png。

    team 为本场三名角色；只拿他们的图来比对。
    """

    def __init__(self, folder, team):
        from PIL import Image
        self.team, self.mech, self.luna = tuple(team), MECH_MAIN in team, LUNA in team
        self.faces, self.weapons, self.ults, self.prompts = [], {}, {}, {}
        self.clock, self.started = None, False   # 右上角战斗计时：开始走了才有敌人
        self.unknown = None                  # 连续认不出的头像，用来学新皮肤
        for path in sorted(Path(folder).glob("*.png")):
            patch = np.asarray(Image.open(path).convert("RGB"))[:, :, ::-1]
            kind, _, name = path.stem.partition("_")
            who = name.split("@")[0].rsplit("_", 1)[0]
            if kind != "prompt" and who not in self.team:
                continue
            if kind == "face":
                self.faces.append((who, _face(patch)))
            elif kind == "weapon":
                self.weapons[tuple(name.rsplit("_", 1))] = _icon(patch)
            elif kind == "ult":
                self.ults[tuple(name.rsplit("_", 1))] = _icon(patch)
            elif kind == "prompt":
                self.prompts[name] = _icon(patch)
        if {n for n, _ in self.faces} != set(self.team) or not self.weapons \
                or set(self.prompts) != {*PROMPTS, "mech", "hold"}:
            raise FileNotFoundError(f"提示图不完整：{folder}")

    def _started(self, image):
        """敌人血条要打到才显示，所以看计时：离开 00:00 就是敌人已出现。"""
        if not self.started:
            now = image[20:42, 1092:1146].min(axis=2).astype(np.int16)
            if self.clock is None and (now > 200).mean() > 0.05:
                self.clock = now
            self.started = self.clock is not None and float(np.abs(now - self.clock).mean()) > 30
        return self.started

    def _who(self, image, slot):
        sign = _face(_box(image, (*SLOTS[slot], 24)))
        score, name = max((float((sign * f).sum()), n) for n, f in self.faces)
        return name if score >= FACE_OK else None

    def read(self, image):
        c = SimpleNamespace()
        c.slots = [self._who(image, i) for i in (0, 1)]
        if self.mech:
            self._guess(image, c)
        known = all(c.slots) and c.slots[0] != c.slots[1]
        rest = set(self.team) - set(c.slots)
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

        c.started = self._started(image) if c.field else self.started
        c.gone = [n for i, n in enumerate(c.slots) if n and not alive(image, i)] if c.field else []
        if self.mech:
            return self._read_mech(image, c)
        c.long_press = "attack" if self._red_ring(image) else ""
        c.prompt = "" if c.field else next(
            (n for n, spot in PROMPTS.items() if _match(image, spot, self.prompts[n]) >= PROMPT_OK), "")
        if self.luna and not c.field and not c.prompt \
                and _match(image, ULT_HOLD, self.prompts["hold"]) >= PROMPT_OK:
            c.long_press = "ultimate"
        return c

    # ---------- 孖遗千星队 ----------
    def _read_mech(self, image, c):
        c.long_press, c.prompt = "", ""
        if _match(image, MECH, self.prompts["mech"]) >= ICON_OK:
            c.prompt = "mech"
        c.form, c.gauge, c.ring_left = "", 0.0, 0.0
        if c.field and not c.prompt:
            (name, style), score = self._ult(image)
            if score >= (0.6 if name == MECH_MAIN else ICON_OK) and name == c.field:
                if name == MECH_MAIN:
                    c.form = style
                else:
                    c.ultimate = True        # 科拉莉的大招亮起时偏褐色，按图标认
            if c.field == MECH_MAIN:
                c.gauge = gauge(image)
        if c.prompt or c.form == "burst":
            c.ring_left = ring_left(image)
        return c

    def _ult(self, image):
        score, key = max((_match(image, ULTIMATE, s), k) for k, s in self.ults.items())
        return key, score

    def _guess(self, image, c):
        """换了皮肤的头像认不出时，用技能图标反推在场的是谁，并记住这张新头像。"""
        if sum(map(bool, c.slots)) != 1:
            return
        index = 0 if c.slots[1] else 1
        score, (name, _) = max((_match(image, WEAPON, s), k) for k, s in self.weapons.items())
        if score < 0.9:
            (name, _), score = self._ult(image)
        if score < 0.9 or name in c.slots:
            return
        c.slots[index] = next(n for n in self.team if n not in c.slots and n != name)
        sign = _face(_box(image, (*SLOTS[index], 24)))
        who, seen, last = self.unknown or ("", 0, sign)
        same = who == c.slots[index] and float((last * sign).sum()) > 0.9
        self.unknown = (c.slots[index], seen + 1 if same else 1, sign)
        if same and seen >= 4:
            self.faces.append((who, sign))
            self.unknown = None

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
