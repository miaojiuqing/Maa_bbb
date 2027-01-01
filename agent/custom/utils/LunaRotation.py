"""一客逍游 + 逆命魔龙·降临 + 月下 的星之环循环。

主战和科拉莉的打法沿用 RingRotation，只是时序换成月下，并改成科拉莉先上。

充能：主战武器技 -> 科拉莉（武器键变样后按）-> 月下（大招）-> 主战（连携、长按、连携、大招）
爆发：星之环 -> 按攻击提示 -> 主战连携 -> 科拉莉（红色长按提示）
      -> 月下（大招键长按提示、大招）-> 主战（连携、大招）-> 回到充能
"""

try:
    from .RingRotation import DRAGON, MAIN, Rotation as Base
except ImportError:                     # 离线核对时直接导入
    from RingRotation import DRAGON, MAIN, Rotation as Base

LUNA = "月下"
TEAM = (MAIN, DRAGON, LUNA)
SHOW_ULT = 3.0           # 月下大招最后一击打完再换人
RED_END = 1.5            # 科拉莉松手后还有一段爆炸
CLOSING = 5.0            # 满条连携收尾后，这段时间内接主战大招
LAST_HIT = 2.5           # 按下收尾连携到最后一击打完
ENEMY_WAIT = 10.0        # 战斗还没开始计时，武器技触发不了 QTE，最多等这么久
ICON_LATE = 0.8          # 大招动画结束后，星之环图标过一会儿才亮
GONE_FOR = 1.5           # 头像血条消失这么久才当作阵亡


class Rotation(Base):
    team = TEAM
    first = (DRAGON, LUNA)
    after_dragon = (LUNA, MAIN)

    def __init__(self):
        super().__init__()
        self.gone_at = {}            # 队友 -> 头像血条消失的时间
        self.closed_at = -9.0        # 主战满条连携收尾的时间
        self.hold_seen = 0.0
        self.red_end = -9.0          # 科拉莉长按松手的时间

    def _visit(self):
        super()._visit()
        self.saw_at = 0.0            # 月下大招放出的时间

    def decide(self, c, now):
        for name, color in c.glow.items():
            if color:
                self.skip.pop(name, None)        # 头像亮了就一定换得上
        self.gone_at = {n: self.gone_at.get(n, now) for n in c.gone if not c.glow.get(n)}
        for name, at in self.gone_at.items():
            if now - at > GONE_FOR:
                self.skip[name] = now + 2
        if self.holding is None:
            if c.long_press == "ultimate":
                self.phase, self.hold_seen = "爆发", now
                self._hold("luna", "出现大招键长按提示", now)
                return "hold:ultimate"
            if c.long_press and self.red_done:
                c.long_press = ""                # 月下的动画里有大片红色
        return super().decide(c, now)

    def _while_holding(self, c, now):
        if self.hold_kind != "luna":
            action = super()._while_holding(c, now)
            if action == "release" and self.hold_kind == "red":
                self.red_end = now
            return action
        if c.long_press == "ultimate":
            self.hold_seen = now
        if now - self.hold_seen < 0.4 and now - self.holding < 8:
            return "wait"
        self.holding, self.reason = None, "长按提示消失"
        return "release"

    def _enter(self, field, now):
        last, self.field, self.entered = self.field, field, now
        self._visit()
        if field == MAIN and last in self.first:
            if self.phase == "爆发":
                self.phase, self.red_done = "收尾", False
            elif self.phase == "充能":
                self.helped = True

    def _play(self, c, now, stay):
        if c.field == LUNA:
            return self._luna(c, now, stay)
        if c.field == DRAGON and self.red_done and now - self.red_end < RED_END:
            return "wait"
        return super()._play(c, now, stay)

    def _main(self, c, now, stay):
        if self.pressed_full and c.bamboo <= 0.9 and now - self.acted.get("weapon", 0) > 0.3 \
                and self.phase != "爆发":
            self.phase, self.closed_at = "充能", now
            self.helped = self.pressed_full = False
            self.held = 0
        if self.phase == "充能" and not self.ult_used and now - self.closed_at < CLOSING and c.ultimate:
            if now - self.acted.get("weapon", 0) < LAST_HIT:
                return "wait"
            return self._do("ultimate", "满条连招已打完，接大招", now)
        if self.phase == "充能" and not c.started and not self.helped and not self.pressed and not c.ring \
                and not any(self.lit(n, now) for n in self.first) \
                and now - max(self.entered, self.back_at) < ENEMY_WAIT:
            return "wait"
        if self.phase == "充能" and not self.helped and not c.ring and now - self.back_at < ICON_LATE:
            return "wait"
        return super()._main(c, now, stay)

    def _luna(self, c, now, stay):
        if c.weapon == "saw" and not self.saw_at:
            self.saw_at = now                    # 大招放出后武器键变成链锯
        if self.saw_at:
            after = now - self.saw_at
            return after > SHOW_ULT and self._next(now, (MAIN,), need_glow=after < 6) or self._idle(now)
        if c.ultimate:
            return self._do("ultimate", "大招亮起", now)
        if stay > 8:                             # 能量一直不够，不再等
            return self._next(now, (MAIN, DRAGON), need_glow=stay < 11) or self._idle(now)
        if stay < 1 or now - self.acted.get("ultimate", -9) < 1:
            return "wait"
        if c.weapon and stay > 3 and not self.pressed:
            return self._do("weapon", "大招能量不够，补一次武器技", now)
        return self._idle(now)
