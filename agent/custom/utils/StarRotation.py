"""孖遗千星（掌中度星）+ 逆命魔龙·降临 + 时序之律者 的循环。

依据官方教学「基础队伍循环」「星环爆发循环」，每一步看画面提示，时间只作兜底。

基础：孖遗大招变身 -> 科拉莉（武器变样后按、大招）-> 时序（长按攻击）
      -> 孖遗（灵识满长按、武器键变样后按、灵识满长按、大招）
爆发：星之环 -> 连点攻击 -> 两次（武器技、连点攻击、灵识满长按）-> 大招；全程不换人

选哪套：孖遗在场且星之环亮着时开爆发；正在打基础流程的后半段就先打完再开。
"""

try:
    from .RingRotation import DRAGON, TIME, Rotation as Base
except ImportError:                     # 离线核对时直接导入
    from RingRotation import DRAGON, TIME, Rotation as Base

MAIN = "孖遗千星"
TEAM = (MAIN, DRAGON, TIME)
FULL, FULL_FOR = 0.97, 0.12      # 灵识条满；特效会让条闪一下，要连续满一小会儿才算
NEAR, NEAR_FOR = 0.93, 2.0       # 差一点满时会停在 0.95 左右；一直不动就也当作满
HOLD_CAP = 1.8                   # 长按的上限（秒），正常由灵识条清空或动画开始来松手
CHAIN_WAIT = 4.0                 # 星环盈余时，分支后等武器键变样（溢出能级足够）的时间
SHOW_ULT = 3.0                   # 科拉莉大招的伤害打完再换人
GONE_FOR = 1.5                   # 头像血条消失这么久才当作阵亡
ENEMY_WAIT = 10.0                # 战斗还没开始计时，变身触发不了 QTE，最多等这么久


class Rotation(Base):
    team = TEAM

    def __init__(self):
        super().__init__()
        self.form, self.form_seen = "normal", ("", 0.0)
        self.full_at = self.near_at = None
        self.ring_tries, self.ring_off = 0, 0.0
        self.gone_at = {}            # 队友 -> 头像血条消失的时间
        self._cycle("基础")

    def _cycle(self, phase):
        """开始新一轮。"""
        self.phase = phase
        self.visited = set()         # 本轮已经上过场的队友
        self.branches = 0            # 主力本轮放出的分支次数
        self.branch_at = 0.0
        self.done = False            # 基础流程已打完
        self.ult_at = 0.0
        self.low_at = None
        self.fresh = True            # 下一次轮到主力决策时记下本轮开始时间

    # ---------- 画面 ----------
    def decide(self, c, now):
        if self.holding is not None:
            return self._while_holding(c, now)
        if c.prompt == "mech":
            if self.phase != "爆发":
                self._cycle("爆发")
            self.hidden = False
            return self._do("attack", "爆发开场，连点攻击", now)
        if c.field is None:
            return "wait"
        if self.hidden:
            self.hidden, self.back_at = False, now
        for name, color in c.glow.items():
            if color:
                self.glow_at[name] = (now, color)
                self.skip.pop(name, None)    # 头像亮了就一定换得上
        self.gone_at = {n: self.gone_at.get(n, now) for n in c.gone if not self.lit(n, now)}
        if c.field != self.field:
            self.field, self.entered = c.field, now
            self.full_at = self.near_at = None
            self._visit()
            if c.field != MAIN:
                self.visited.add(c.field)
        if self.fresh:
            self.fresh, self.begun = False, now
        stay = now - self.entered
        if c.field == MAIN:
            self._look(c, now)
            return self._burst(c, now) if self.phase == "爆发" else self._basic(c, now, stay)
        return (self._dragon if c.field == DRAGON else self._time)(c, now, stay)

    def _look(self, c, now):
        """更新主力形态和灵识状态。"""
        if c.form:
            if c.form != self.form_seen[0]:
                self.form_seen = (c.form, now)
            elif now - self.form_seen[1] > 0.25 and c.form != self.form:
                old, self.form = self.form, c.form
                if c.form == "burst" and self.phase != "爆发":
                    self._cycle("爆发")
                elif old == "burst" and self.phase == "爆发":
                    self._cycle("基础")           # 大招放完或爆发时间到
        self.full_at = (self.full_at or now) if c.gauge >= FULL else None
        self.near_at = (self.near_at or now) if c.gauge >= NEAR else None

    def out(self, name, now):
        """暂时别换此人：阵亡，或刚才一直换不上。"""
        return now - self.gone_at.get(name, now) > GONE_FOR or now < self.skip.get(name, 0)

    def full(self, now):
        return bool(self.full_at and now - self.full_at >= FULL_FOR
                    or self.near_at and now - self.near_at >= NEAR_FOR)

    def _while_holding(self, c, now):
        long, done = now - self.holding, ""
        if self.hold_kind == TIME:
            if c.field == TIME and c.silver < 0.5:
                done = "特殊条已消耗"
        elif c.field is None and long > 0.5:
            done = "分支动画开始"
        elif c.field == MAIN and c.gauge < 0.5 and long > 0.35:
            done = "灵识已消耗"
        ok = bool(done)
        if not done and c.field and c.field != self.field:
            done = "已换人"
        if not done and long > HOLD_CAP:
            done = "长按到上限"
        if not done:
            return "wait"
        if ok and self.hold_kind == MAIN:
            self.branches += 1
            self.branch_at = now
        self.holding, self.drained_at, self.reason = None, now, done
        self.full_at = self.near_at = None
        return "release"

    def screen_lost(self, now):
        """战斗界面消失：刚按过星之环或大招，说明已经放出去。"""
        if self.hidden:
            return
        self.hidden = True
        if now - self.acted.get("star_ring", -9) < 2.5:
            self._cycle("爆发")
            self.ring_tries = 0
        elif now - self.acted.get("ultimate", -9) < 2.0:
            self.ult_used, self.ult_at = True, now
            if self.field == MAIN and self.phase == "基础" and self.form == "mech":
                self.done = True

    # ---------- 主力 ----------
    def _burst(self, c, now):
        if c.ring_left and c.ring_left < 0.15:
            self.low_at = self.low_at or now
        else:
            self.low_at = None
        ending = self.low_at is not None and now - self.low_at > 0.3 and self.branches
        if c.ultimate and (self.branches >= 2 or ending):
            return self._do("ultimate", "两次分支已完成" if self.branches >= 2 else "爆发快结束", now)
        if self.full(now):
            return self._hold(MAIN, "灵识已满，长按攻击", now)
        if c.weapon and self.branches < 2:
            return self._do("weapon", "武器技可用", now)
        return self._idle(now, "攒灵识，连点攻击")

    def _open_ring(self, now):
        if now < self.ring_off:
            return None
        if self.ring_tries >= 6:             # 按了没反应，先去打别的
            self.ring_tries, self.ring_off = 0, now + 10
            return None
        action = self._do("star_ring", "星之环已满，开启爆发", now)
        self.ring_tries += action == "star_ring"
        return action

    def _basic(self, c, now, stay):
        mates = [n for n in (DRAGON, TIME) if n not in self.visited and not self.out(n, now)]
        middle = self.form == "mech" and self.visited and not self.done
        if c.ring and not middle:
            action = self._open_ring(now)
            if action:
                return action
        if self.done:
            self._cycle("基础")              # 星之环没满，接着打下一轮
            return "wait"
        if self.form != "mech":
            if c.ultimate:
                if not c.started and now - max(self.entered, self.begun, self.back_at) < ENEMY_WAIT:
                    return "wait"
                return self._do("ultimate", "变身，触发队友 QTE", now)
            if now - self.acted.get("ultimate", -9) < 1.2:
                return "wait"                # 变身动作还没完
            if now - max(self.entered, self.begun) > 12 and mates:          # 能量一直不够，让队友上来
                return self._switch(mates[0], "大招一直没好，先换人", now) or self._idle(now)
            return self._idle(now, "大招没好，普攻攒能量")
        if mates:
            waited = now - max(self.entered, self.acted.get("ultimate", 0), self.back_at)
            if self.lit(mates[0], now) or waited > 5:
                return self._switch(mates[0], "头像亮起" if self.lit(mates[0], now) else "提示没来，直接换人", now) \
                    or "wait"
            return "wait" if waited < 2 else self._idle(now)
        return self._finish(c, now, stay)

    def _finish(self, c, now, stay):
        """队友都上过场：分支 -> 武器 -> 分支 -> 大招。"""
        if self.full(now):
            return self._hold(MAIN, "灵识已满，长按攻击", now)
        if self.branches < 2 and c.weapon == "chain":
            return self._do("weapon", "武器键变样，溢出能级足够", now)
        since = now - self.branch_at
        charged = self.branches and self.acted.get("weapon", 0) > self.branch_at
        if self.branches == 1 and not charged and c.ring and since < CHAIN_WAIT:
            return "wait"
        if charged and self.branches == 1 and now - self.acted["weapon"] < 3:
            return "wait"                    # 武器技会把灵识充满
        if not self.branches and stay < 10:
            return "wait" if stay < 1 else self._idle(now, "攒灵识，普攻")
        if c.ultimate:
            return self._do("ultimate", "收尾大招", now)
        if now - max(self.branch_at, self.entered) > 10:
            self.done = True                 # 能量不够放大招，不再干等
        return self._idle(now, "等大招能量，普攻")

    # ---------- 队友 ----------
    def _leave(self, now, need_glow):
        for name in (DRAGON, TIME, MAIN):
            if name == self.field or name in self.visited or self.out(name, now):
                continue
            if need_glow and not self.lit(name, now):
                return None
            return self._switch(name, "头像亮起" if self.lit(name, now) else "提示没来，直接换人", now)
        return None

    def _dragon(self, c, now, stay):
        if self.ult_used:
            after = now - self.ult_at
            if after > SHOW_ULT:
                return self._leave(now, after < 6) or "wait"
            return "wait"
        if c.ultimate:
            if self.acted.get("ultimate", -9) > self.entered and now - self.acted["ultimate"] > 1.5:
                self.acted["ultimate"] = -9          # 上一下没生效，再按
            return self._do("ultimate", "大招亮起", now)
        last = self.acted.get("ultimate", -9)
        if last > self.entered and now - last > 1.0:
            self.ult_used, self.ult_at = True, last  # 没看到黑屏，但图标已经灭了
            return "wait"
        if c.weapon == "chain" or (c.weapon and stay > 2.5 and not self.pressed):
            return self._do("weapon", "武器键变样" if c.weapon == "chain" else "等不到变样，直接用武器技", now)
        if stay > 9:
            return self._leave(now, False) or self._idle(now)
        return "wait" if stay < 2.5 or (self.pressed and stay < 6) else self._idle(now)

    def _time(self, c, now, stay):
        if not self.held:
            if c.silver > 0.9 or stay > 2.5:
                return self._hold(TIME, "特殊条已满，长按攻击" if c.silver > 0.9 else "进场后长按攻击", now)
            return "wait"
        after = now - self.drained_at
        if after > 0.5 and (self.lit(MAIN, now) or after > 3):
            return self._leave(now, after < 3) or self._idle(now)
        return "wait" if after < 2 else self._idle(now)
