"""超弦空间编队页（有「开始战斗」的那页）只显示立绘，这里按立绘认角色。"""

from pathlib import Path

import numpy as np

# 三张角色卡的立绘区域（1280x720），避开王冠、提示气泡、评级星星
CARDS = [(62, 200, 130, 165), (241, 200, 130, 165), (421, 200, 130, 165)]
SAME = 0.90


def crop(image, index):
    x, y, w, h = CARDS[index]
    return image[y:y + h, x:x + w]


def _signature(patch):
    """缩小并去均值，使整体明暗变化不影响比较。"""
    h, w = patch.shape[0] // 5 * 5, patch.shape[1] // 5 * 5
    small = patch[:h, :w].astype(np.float32).reshape(h // 5, 5, w // 5, 5, 3).mean(axis=(1, 3))
    small -= small.mean(axis=(0, 1))
    return small / (np.linalg.norm(small) + 1e-6)


def load(folder):
    from PIL import Image
    known = {}
    for path in sorted(Path(folder).glob("*.png")):
        known[path.stem] = _signature(np.asarray(Image.open(path).convert("RGB"))[:, :, ::-1])
    return known


def identify(image, known):
    """返回 [(角色名或 None, 相似度)] * 3。"""
    result = []
    for index in range(3):
        sign = _signature(crop(image, index))
        scores = {n: float((sign * k).sum()) for n, k in known.items() if k.shape == sign.shape}
        name = max(scores, key=scores.get, default=None)
        score = scores.get(name, 0.0)
        result.append((name if score >= SAME else None, score))
    return result
