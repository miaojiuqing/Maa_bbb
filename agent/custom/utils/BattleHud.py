"""从桌面端 1280x720 战斗画面读取技能状态。"""

import re

import numpy as np

# 按钮中心与半径（纯键盘 / 键鼠布局相同）
WEAPON = (1119, 580, 20)
ULTIMATE = (1208, 555, 24)
STAR_RING = (1033, 617, 26)


def _patch(image, spot):
    x, y, r = spot
    return image[y - r:y + r, x - r:x + r].astype(np.int16)


def white(image, spot):
    """按钮内接近纯白的像素占比。"""
    return float((_patch(image, spot).min(axis=2) > 215).mean())


def ultimate_ready(image):
    """可用时图案白亮并带橙色底光；不可用时整体压暗。"""
    return white(image, ULTIMATE) > 0.10


def star_ring_ready(image):
    """可用时按钮是饱和的蓝紫色；禁用时是灰色圈斜杠。"""
    p = _patch(image, STAR_RING)          # BGR
    blue = (p[..., 0] > 170) & (p[..., 0] - p[..., 1] > 45)
    return float(blue.mean()) > 0.30


def weapon_lit(image):
    return white(image, WEAPON) > 0.05


def cooldown(text, score, image):
    """武器技倒数；图案会被低分误读成数字，需置信度高或中心确有粗体白字。"""
    if not re.fullmatch(r"\d{1,2}", text or ""):
        return 0
    x, y, _ = WEAPON
    centre = image[y - 10:y + 12, x - 6:x + 8].min(axis=2) > 215
    if score >= 0.5 or (score >= 0.25 and centre.mean() > 0.30):
        return int(text)
    return 0


def pair(text):
    """'8439/8439' -> (8439, 8439)；读错时返回 None。"""
    m = re.search(r"(\d{1,6})/(\d{2,6})", text or "")
    if not m:
        return None
    now, top = int(m[1]), int(m[2])
    return (now, top) if now <= top else None
