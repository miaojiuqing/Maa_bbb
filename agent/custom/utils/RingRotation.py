"""一客逍游 + 时序之律者 + 逆命魔龙·降临 的星之环循环。

每一帧只看画面提示决定下一步，不按固定时间盲按；时间只用作“提示一直不来”的兜底。

充能：主战武器技 -> 时序（条满长按攻击）-> 科拉莉（武器键变样后按）-> 主战（连携、长按、连携）
爆发：星之环 -> 按攻击提示 -> 主战连携 -> 主战大招 -> 时序（特殊武器技、长按、大招）
      -> 科拉莉（红色长按提示）-> 主战 -> 回到充能

decide() 不碰游戏，返回一个动作名：
  attack / weapon / ultimate / star_ring / hold / release / switch:角色 / wait
"""

MAIN, TIME, DRAGON = "一客逍游", "时序之律者", "逆命魔龙·降临"
TEAM = (MAIN, TIME, DRAGON)

GLOW_KEEP = 0.8        # 光圈会闪成白色，短时间内按亮着算
GAP = {"weapon": 0.45, "ultimate": 0.8, "star_ring": 0.8, "switch": 0.35, "attack": 0.2}
HOLD_MAX = {MAIN: 3.5, TIME: 2.5, DRAGON: 8.0}   # 等不到松手提示时的上限（秒）
PROMPT_AHEAD = 1.0     # 换人进场动作期间先不乱按
SWITCH_GIVE_UP = 4.0   # 一直换不上（冷却或阵亡）就先跳过此人
SKIP_FOR = 12.0


class Rotation:
    team = TEAM
    first = (TIME, DRAGON)       # 主战下场后的换人顺序
    after_dragon = (MAIN,)

    def __init__(self):
        self.phase = "充能"
        self.field = None
        self.entered = 0.0
        self.holding = None          # 正在长按时为开始时间
        self.hold_kind = ""
        self.acted = {}              # 动作 -> 上次时间
        self.glow_at = {}            # 角色 -> (时间, 颜色)
        self.skip = {}               # 角色 -> 在此之前不再尝试换上
        self.want = None             # (目标角色, 开始尝试的时间)
        self.helped = False          # 时序、科拉莉已经轮过，主战该打完整连招
        self.reason = ""
        self.red_at = 0.0
        self.red_done = False        # 本轮爆发里科拉莉的长按已完成
        self.back_at = 0.0           # 战斗界面最近一次重新出现的时间
        self.purple_at = 0.0         # 最近一次看到爆发期紫圈
        self.hidden = False
        self.ring_on = None          # 爆发中星之环仍亮着的开始时间
        self._visit()

    def _visit(self):
        self.held = self.pressed = self.drained_at = 0
        self.pressed_full = False    # 满条时的连携武器技已按
        self.ult_used = False
        self.ult_was_dark = False
        self.want = None

    # ---------- 辅助 ----------
    def _do(self, action, reason, now):
        """限制同一动作的重复频率；间隔没到就先等。"""
        kind = action.split(":")[0]
        if now - self.acted.get(kind, -9) < GAP.get(kind, 0):
            return "wait"
        self.acted[kind] = now
        self.reason = reason
        if kind == "weapon":
            self.pressed += 1
        return action

    def _hold(self, kind, reason, now):
        self.holding, self.hold_kind, self.reason = now, kind, reason
        self.held += 1
        return "hold"

    def lit(self, name, now):
        at, _ = self.glow_at.get(name, (-9, ""))
        return now - at < GLOW_KEEP

    def _switch(self, name, reason, now):
        if now < self.skip.get(name, 0):
            return None
        if not self.want or self.want[0] != name:
            self.want = (name, now)
        elif now - self.want[1] > SWITCH_GIVE_UP:
            self.skip[name] = now + SKIP_FOR
            self.want = None
            return None
        return self._do(f"switch:{name}", reason, now)

    def _idle(self, now, reason="没有新提示，普攻"):
        return self._do("attack", reason, now)

    # ---------- 决策 ----------
    def decide(self, c, now):
        if self.holding is not None:
            return self._while_holding(c, now)
        if c.long_press:
            if c.field == DRAGON or c.field is None:
                self.phase = "爆发"
                return self._hold("red", "出现长按提示", now)
        if c.prompt:
            self.phase = "爆发"
            return self._do("attack", "出现攻击键提示", now)
        if c.field is None:
            return "wait"
        if self.hidden:
            self.hidden, self.back_at = False, now
        for name, color in c.glow.items():
            if color:
                self.glow_at[name] = (now, color)
                if color == "purple":
                    self.purple_at = now
        if c.field != self.field:
            self._enter(c.field, now)
        stay = now - self.entered
        if self.phase == "爆发" and c.field != DRAGON and stay > 3 and now - self.back_at > 3 \
                and now - self.purple_at > 5 and any(c.glow.values()):
            self.phase, self.reason = "充能", "光圈已变回蓝色"      # 中途漏了步骤，按画面纠正
        self.ring_on = (self.ring_on or now) if c.ring and self.phase == "爆发" else None
        if self.ring_on and now - self.ring_on > 1.5:
            self.phase, self.ring_on = "充能", None      # 环还亮着，说明其实没开出来
        return self._play(c, now, stay)

    def _play(self, c, now, stay):
        return {MAIN: self._main, TIME: self._time, DRAGON: self._dragon}[c.field](c, now, stay)

    def _enter(self, field, now):
        last, self.field, self.entered = self.field, field, now
        self._visit()
        if field == MAIN and last == DRAGON:
            if self.phase == "爆发" and self.red_done:
                self.phase, self.red_done = "收尾", False      # 科拉莉长按完，主战打完满条就回到充能
            elif self.phase == "充能":
                self.helped = True

    def _while_holding(self, c, now):
        long = now - self.holding
        done = ""
        if self.hold_kind == "red":
            # 红圈会被特效短暂盖住，连续看不到才松手
            if c.long_press:
                self.red_at = now
            elif now - max(self.red_at, self.holding) > 0.4:
                done = "长按提示消失"
        elif self.hold_kind == TIME and c.field == TIME and c.silver < 0.5:
            done = "特殊条已消耗"
        elif self.hold_kind == MAIN and (c.charged or c.weapon == "chain"):
            done = "竹节条变色"
        if not done and c.field and c.field != self.field and self.hold_kind != "red":
            done = "已换人"
        if not done and long > HOLD_MAX.get(self.hold_kind, HOLD_MAX[DRAGON]):
            done = "长按到上限"
        if not done:
            return "wait"
        self.holding = None
        if self.hold_kind == "red":
            self.red_done = True
        self.drained_at = now
        self.reason = done
        return "release"

    def _main(self, c, now, stay):
        full = c.bamboo > 0.9
        if self.pressed_full and not full and now - self.acted.get("weapon", 0) > 0.3:
            self.helped = self.pressed_full = False       # 完整连招已打完
            self.held = 0
        if self.phase == "爆发":
            if c.weapon == "chain":
                return self._do("weapon", "连携武器技亮起", now)
            if full:
                # 收招动画里条还没清空；太久没动静再补一次普攻
                return "wait" if now - self.acted.get("weapon", self.entered) < 5 else self._idle(now)
            if c.ultimate and not self.ult_used and any(self.lit(n, now) for n in self.first):
                return self._do("ultimate", "队友头像亮起，先放主战大招", now)
            action = self._next(now, self.first, need_glow=stay < 6)
            if action:
                return action
            if stay > 30:
                self.phase = "充能"
            return self._idle(now)

        if full and c.weapon == "chain":
            return self._finisher(now)
        if full and not c.charged and self.held < 2 and self.phase != "收尾":
            return self._hold(MAIN, "竹节条已满，长按攻击", now)
        if full:
            since = now - max(self.acted.get("weapon", 0), self.drained_at, self.entered)
            if since > 6:
                self.held = 0            # 没蓄满就断了，重新长按
            return "wait" if since < 4 else self._idle(now)
        if self.phase == "收尾" and self.pressed:
            self.phase, self.helped = "充能", False
        if self.phase == "收尾" and stay > 6:
            self.phase = "充能"
        if c.ring and (not self.helped or stay > 5):
            if now - self.acted.get("switch", -9) < 1:
                return "wait"            # 换人可能已经生效，别和开环撞在一起
            return self._do("star_ring", "星之环已满", now)
        if self.helped:
            if c.weapon == "chain":
                return self._do("weapon", "连携武器技亮起", now)
            if stay > 9:
                self.helped = False
            return self._idle(now)
        if self.phase == "收尾":
            return "wait" if stay < 2 else self._idle(now)
        action = self._next(now, self.first, need_glow=True)
        if action:
            return action
        if c.weapon and (c.weapon == "normal" or stay > 3):
            return self._do("weapon", "武器技可用，触发队友 QTE", now)
        action = self._next(now, self.first, need_glow=False) if stay > 8 else None
        return action or self._idle(now)

    def _finisher(self, now):
        action = self._do("weapon", "满条，连携武器技亮起", now)
        if action == "weapon":
            self.pressed_full = True
        return action

    def _time(self, c, now, stay):
        burst = self.phase == "爆发"
        if c.weapon == "special":
            return self._do("weapon", "特殊武器技亮起", now)
        if c.silver > 0.9 and self.held < 2:
            return self._hold(TIME, "特殊条已满，长按攻击", now)
        after = now - self.drained_at if self.held else 0
        if burst:
            finished = self.held and self.pressed and now - self.acted.get("weapon", 0) > 0.6 and after > 1.2
            if (finished or stay > 9) and c.ultimate and not self.ult_used:
                return self._do("ultimate", "时序大招", now)
            # 动画刚结束时图标还没亮，稍等再判断大招能不能放
            if (finished or stay > 9) and now - self.back_at > 0.8:
                action = self._next(now, (DRAGON, MAIN), need_glow=stay < 15)
                if action:
                    return action
        elif (self.held and after > 1.0 and (self.lit(MAIN, now) or after > 2.5)) or stay > 7:
            action = self._next(now, (DRAGON, MAIN), need_glow=stay < 8)
            if action:
                return action
        if stay < PROMPT_AHEAD or (self.held and after < 1.5):
            return "wait"
        if not self.held and stay > 3 and c.weapon and self.pressed < 2:
            return self._do("weapon", "特殊条没满，补一次武器技", now)
        return self._idle(now)

    def _dragon(self, c, now, stay):
        if not c.ultimate:
            self.ult_was_dark = True
        if self.phase == "爆发":
            if self.red_done or stay > 5:
                action = self._next(now, self.after_dragon, need_glow=stay < 14)
                if action:
                    return action
            return "wait" if stay < 3 else self._idle(now)
        if c.weapon == "chain":
            return self._do("weapon", "武器键变样，充能", now)
        since = now - self.acted.get("weapon", 0)
        # 爆开后大招图标由禁用变亮，充能到此完成；大招不用放
        if self.pressed and since > 0.8 and ((c.ultimate and self.ult_was_dark) or since > 2.5):
            action = self._next(now, self.after_dragon, need_glow=stay < 7)
            if action:
                return action
        if stay > 10:
            action = self._next(now, self.after_dragon, need_glow=False)
            if action:
                return action
        if stay < 2 or self.pressed:
            return "wait"
        if c.weapon:
            return self._do("weapon", "等不到变样，直接用武器技", now)
        return self._idle(now)

    def _next(self, now, order, need_glow):
        for name in order:
            if now < self.skip.get(name, 0):
                continue
            if need_glow and not self.lit(name, now):
                return None              # 先等该角色的提示，不越级换下一位
            return self._switch(name, "头像亮起" if self.lit(name, now) else "提示没来，直接换人", now)
        return None

    def screen_lost(self, now):
        """战斗界面消失：刚按过大招说明已放出去。"""
        self.hidden = True
        if now - self.acted.get("ultimate", -9) < 2.0:
            self.ult_used = True
        if now - self.acted.get("star_ring", -9) < 2.5:
            self.phase, self.helped = "爆发", False
            self.red_done, self.purple_at = False, now
            self.field = None        # 回到画面后按重新进场计时
