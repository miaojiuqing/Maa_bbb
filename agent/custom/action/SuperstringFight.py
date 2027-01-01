"""桌面端超弦空间智能出招：截图读状态 -> 选第一个满足条件的动作 -> 执行。"""

import json
import re
import shutil
import time
from pathlib import Path

from maa.custom_action import CustomAction

from ..utils import BattleHud, LunaRotation, RingCues, RingRotation, StarRotation, TeamPortraits
from ..utils.CombatStrategy import BattleState, Strategy, load_all, match_table

ROOT = Path(__file__).resolve().parents[1] / "profiles" / "superstring" / "strategies"
PORTRAITS = ROOT.parent / "portraits"
CUES = ROOT.parent / "cues"
TRACE_ROOT = Path(__file__).resolve().parents[3] / "development-notes" / "superstring"
HUD_NODE = "超弦智能-战斗中"
# 这些画面交回流水线处理
END_NODES = ("超弦空间-死人了退出任务", "超弦空间-战斗结束-胜利", "超弦空间-战斗结束-失败")
FLOW_LOST_S = 10.0        # 专用流程：星之环动画约 7.5 秒没有界面，期间还要按提示
HUD_LOST_S = 1.5          # 大招动画会短暂隐藏界面；先等一等再交回
SAME_BATTLE_S = 25        # 交回后又回来，间隔不长就算同一场
BATTLE_MAX_S = 600
KEY = "角色战斗-按键-"
ATTACK_GAP = 0.12
AUTO = "按队伍自动匹配"
FALLBACK = "通用三人轮换"
ROTATIONS = {"星之环循环": RingRotation.Rotation, "掌中度星循环": StarRotation.Rotation,
             "月下循环": LunaRotation.Rotation}
LINEUP = []               # 编队页认出的角色，按站位从左到右；不认识的是 None
LINEUP_RUNS = [0]         # 每点一次「开始战斗」加一，用来判断是不是新的一场
TRACE_EVERY_S, TRACE_MAX = 3.0, 150
TRACE_KEEP = 10           # 只保留最近几场的画面和日志


class SuperstringLineup(CustomAction):
    """编队页点「开始战斗」前，先认出队里是谁。认不出不影响开战。"""

    def run(self, context, argv):
        LINEUP_RUNS[0] += 1
        LINEUP.clear()
        try:
            image = context.tasker.controller.post_screencap().wait().get()
            for error in load_all(ROOT)[1]:
                print(f"[超弦] 出招表有误，已跳过：{error}", flush=True)
            cards = TeamPortraits.identify(image, TeamPortraits.load(PORTRAITS))
            LINEUP.extend(name for name, _ in cards)
            print("[超弦] 队伍：" + "、".join(
                f"{i}号 {name or '不认识'}({score:.2f})" for i, (name, score) in enumerate(cards, 1)
            ), flush=True)
            self._save(image)
        except Exception as exc:
            print(f"[超弦] 识别队伍失败：{type(exc).__name__}: {exc}", flush=True)
        box = argv.box
        x, y = int(box[0] + box[2] / 2), int(box[1] + box[3] / 2)
        return bool(context.tasker.controller.post_click(x, y).wait().succeeded)

    @staticmethod
    def _save(image):
        """留下编队页；不认识的角色把立绘存出来，改名放进 portraits 即可识别。"""
        from PIL import Image
        TRACE_ROOT.mkdir(parents=True, exist_ok=True)
        Image.fromarray(image[:, :, ::-1]).save(TRACE_ROOT / "最近编队页.png")
        for index, name in enumerate(LINEUP):
            if not name:
                patch = TeamPortraits.crop(image, index)
                Image.fromarray(patch[:, :, ::-1]).save(TRACE_ROOT / f"不认识的{index + 1}号位.png")


class SuperstringFight(CustomAction):
    def __init__(self):
        super().__init__()
        self.state = None
        self.seen_at = 0.0
        self.lineup_run = 0
        self.trace_dir = None
        self.strategy = None
        self.rotation = None

    def run(self, context, argv):
        try:
            return self._run(context, argv)
        except Exception as exc:
            # 异常不能越过回调边界
            self._log(f"已停止：{type(exc).__name__}: {exc}")
            return False

    # ---------- 画面 ----------
    @staticmethod
    def _shot(context):
        return context.tasker.controller.post_screencap().wait().get()

    @staticmethod
    def _hit(context, node, image):
        result = context.run_recognition(node, image)
        return bool(result and result.hit)

    @staticmethod
    def _text(context, node, image):
        result = context.run_recognition(node, image)
        return "".join(r.text for r in result.all_results) if result and result.all_results else ""

    def _read(self, context, image):
        hud = {
            "ultimate": BattleHud.ultimate_ready(image),
            "star_ring": BattleHud.star_ring_ready(image),
        }
        result = context.run_recognition("超弦智能-武器技冷却", image)
        digit = result.best_result if result and result.hit else None
        hud["weapon_cd"] = BattleHud.cooldown(digit.text, digit.score, image) if digit else 0
        hud["weapon"] = not hud["weapon_cd"] and BattleHud.weapon_lit(image)
        hp = BattleHud.pair(self._text(context, "超弦智能-生命", image))
        if hp:
            hud["max_hp"], hud["hp_percent"] = hp[1], hp[0] * 100 // hp[1]
        sp = BattleHud.pair(self._text(context, "超弦智能-能量", image))
        if sp:
            hud["sp"] = sp[0]
        return hud

    # ---------- 记录 ----------
    def _log(self, message):
        print(f"[超弦] {message}", flush=True)
        if self.trace_dir:
            try:
                with (self.trace_dir / "events.log").open("a", encoding="utf-8") as out:
                    out.write(f"{time.strftime('%H:%M:%S')} {message}\n")
            except OSError:
                pass

    def _pick(self, name):
        """选出招表：指定名字就用它，否则按编队页认出的角色匹配。"""
        if name != AUTO:
            if Path(name).name != name:
                raise ValueError(f"策略名不合法：{name}")
            path = next((p for p in (ROOT / f"{name}.txt", ROOT / f"{name}.json") if p.is_file()), None)
            if not path:
                raise FileNotFoundError(f"没有出招表：{name}")
            return Strategy.load(path).bind(LINEUP)
        found = match_table(load_all(ROOT)[0], LINEUP)
        if not found:
            print(f"[超弦] 没有匹配当前队伍的出招表，改用{FALLBACK}", flush=True)
            return Strategy.load(ROOT / f"{FALLBACK}.json").bind([])
        path, table, hits = found
        if hits < 3:
            print(f"[超弦] 只匹配到 {hits} 名角色，站位按出招表里的顺序：{'、'.join(table.team)}", flush=True)
        print(f"[超弦] 匹配出招表：{path.stem}", flush=True)
        return table.bind(LINEUP)

    def _new_battle(self, now, strategy):
        self.state = BattleState(now)
        self.trace_at, self.trace_count = 0.0, 0
        self.trace_dir = TRACE_ROOT / time.strftime("%Y%m%d-%H%M%S")
        try:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.trace_dir = None
        self._prune()
        self.rotation = ROTATIONS[strategy.flow]() if strategy.flow else None
        self._log(f"开始战斗，策略：{strategy.name}")

    @staticmethod
    def _prune():
        """清理较早的战斗记录；只动本脚本按时间命名的目录。"""
        try:
            old = sorted(
                p for p in TRACE_ROOT.iterdir()
                if p.is_dir() and re.fullmatch(r"\d{8}-\d{6}", p.name)
            )[:-TRACE_KEEP]
        except OSError:
            return
        for path in old:
            shutil.rmtree(path, ignore_errors=True)

    def _trace(self, image, now):
        if not self.trace_dir or self.trace_count >= TRACE_MAX or now - self.trace_at < TRACE_EVERY_S:
            return
        self.trace_at, self.trace_count = now, self.trace_count + 1
        try:
            from PIL import Image
            Image.fromarray(image[:, :, ::-1]).save(
                self.trace_dir / f"{int(now - self.state.started):03d}s.jpg", quality=88
            )
        except Exception as exc:
            self.trace_count = TRACE_MAX
            self._log(f"画面记录已关闭：{exc}")

    # ---------- 出招 ----------
    @staticmethod
    def _wait(context, seconds):
        end = time.monotonic() + seconds
        while not context.tasker.stopping:
            left = end - time.monotonic()
            if left <= 0:
                return True
            time.sleep(min(left, 0.1))
        return False

    def _switch(self, context, member):
        """换人，并用血量上限确认是否真的换成功。"""
        state = self.state
        if member == state.field:
            return True
        if not state.can_switch(member):
            return False
        before = state.hud.get("max_hp")
        key = state.slots.index(member) + 1
        for _ in range(3):
            context.run_action(f"{KEY}support_{key}")
            if not self._wait(context, 0.35):
                return False
            hp = BattleHud.pair(self._text(context, "超弦智能-生命", self._shot(context)))
            if hp and hp[1] != before:
                state.now = time.monotonic()
                if hp[1] != state.max_hp.get(member) and hp[1] in state.max_hp.values():
                    # 上来的是别人：换人途中有人阵亡，游戏自动换了人
                    state.hud = {"max_hp": hp[1]}
                    state.sync(hp[1])
                    self._log(f"想换 {member} 号，实际在场的是 {state.field} 号")
                    return state.field == member
                state.switch_done(member)
                state.max_hp[member] = hp[1]
                state.counts[f"fail{member}"] = 0
                self._refresh(context)
                self._log(f"换到 {member} 号队员")
                return True
        # 冷却中、阵亡或被打断：过一会儿再试；连续失败多次就隔久一点
        state.now = time.monotonic()
        state.switched[member] = state.now
        fails = state.counts[f"fail{member}"] = state.counts.get(f"fail{member}", 0) + 1
        if fails >= 4:
            state.switched[member] = state.now + 15
        self._log(f"{member} 号队员没换上（第 {fails} 次）")
        return False

    @staticmethod
    def _code(context, key):
        """键码取自当前键位资源。"""
        node = KEY + key
        code = (context.get_node_data(node) or {}).get("action", {}).get("param", {}).get("key")
        code = code[0] if isinstance(code, list) else code
        if not code:
            raise ValueError(f"键位资源缺少 {node}")
        return int(code)

    @classmethod
    def _hold(cls, context, key, ms):
        """长按某个动作键。"""
        node, code = KEY + key, cls._code(context, key)
        context.run_action(node, pipeline_override={
            node: {"action": "LongPressKey", "key": code, "duration": int(ms)}
        })

    def _refresh(self, context):
        """长出招表执行途中复查画面；战斗界面不在时返回 False。"""
        image = self._shot(context)
        now = self.state.now = time.monotonic()
        if image is None or not self._hit(context, HUD_NODE, image):
            return False
        self.seen_at = now
        self._trace(image, now)
        self.state.hud.update(self._read(context, image))
        return True

    def _perform(self, context, steps):
        """执行一串步骤。界面消失（大招动画、结算）时把剩余步骤记下，交主循环处理。"""
        state = self.state
        checked = time.monotonic()
        for index, (name, arg) in enumerate(steps):
            if context.tasker.stopping:
                return False
            if index and (time.monotonic() - checked > 1.0 or name in ("ready", "need")):
                if not self._refresh(context):
                    state.pending = steps[index:]
                    return True
                checked = time.monotonic()
                field = state.field
                state.sync(state.hud.get("max_hp"))
                if state.field != field:
                    return True          # 角色被动换下，这一行作废
            if name == "wait":
                if not self._wait(context, arg / 1000):
                    return False
            elif name == "need":
                if not state.ready(arg[0]):
                    return True
            elif name == "ready":
                end = time.monotonic() + arg[1] / 1000
                while not state.ready(arg[0]) and time.monotonic() < end:
                    if not self._wait(context, 0.1):
                        return False
                    if not self._refresh(context):
                        state.pending = steps[index:]
                        return True
            elif name == "attack_for":
                end = time.monotonic() + arg / 1000
                while (left := end - time.monotonic()) > 0:
                    if time.monotonic() - checked > 1.0:
                        if not self._refresh(context):
                            state.pending = [(name, left * 1000), *steps[index + 1:]]
                            return True
                        checked = time.monotonic()
                    context.run_action(KEY + "attack")
                    if not self._wait(context, ATTACK_GAP):
                        return False
            elif name == "hold":
                self._hold(context, "attack", arg)
            elif name.endswith("_hold"):
                self._hold(context, name[:-5], arg)
            elif name in ("switch", "next"):
                member = int(arg) if name == "switch" else self.state.next_member()
                if not member or not self._switch(context, member):
                    return True          # 没换上：后面的步骤是给那名队员的，作废
            else:
                context.run_action(KEY + name)
                if name == "attack" and not self._wait(context, ATTACK_GAP):
                    return False
        return True

    def _run_flow(self, context):
        """看提示出招：每帧读提示 -> 决策 -> 按键。长按由提示决定何时松开。"""
        rotation, state = self.rotation, self.state
        reader = RingCues.Reader(CUES, rotation.team)
        controller = context.tasker.controller
        down = None              # 正在长按的键码
        said = ""
        lost_at = end_check = 0.0
        try:
            while not context.tasker.stopping:
                image = self._shot(context)
                now = state.now = time.monotonic()
                if image is None:
                    return False
                if now - state.started > BATTLE_MAX_S:
                    self._log("战斗超过 10 分钟，停止")
                    return False
                cues = reader.read(image)
                visible = bool(cues.field or cues.prompt or cues.long_press)
                if now - end_check > (1.5 if visible else 0.5):
                    end_check = now
                    if any(self._hit(context, node, image) for node in END_NODES):
                        self._log("战斗已结束或需要处理弹窗")
                        self.seen_at = now if visible else -1000.0
                        return True
                if visible:
                    lost_at, self.seen_at = 0.0, now
                else:
                    lost_at = lost_at or now
                    if now - lost_at > FLOW_LOST_S:
                        self._log("战斗界面消失太久，交回流程")
                        return True
                self._trace(image, now)
                if cues.field is None:
                    rotation.screen_lost(now)
                action = rotation.decide(cues, now)
                if action.startswith("hold"):
                    down = self._code(context, action.partition(":")[2] or "attack")
                    controller.post_key_down(down).wait()
                elif action == "release":
                    controller.post_key_up(down).wait()
                    down = None
                elif action.startswith("switch:"):
                    context.run_action(f"{KEY}support_{cues.slots.index(action[7:]) + 1}")
                elif action != "wait":
                    context.run_action(KEY + action)
                # 连点同一个提示只记一次
                repeat = action == "attack" and said == rotation.reason
                said = said if action == "wait" else rotation.reason
                if action not in ("wait", "attack") or (action == "attack" and cues.prompt and not repeat):
                    self._log(f"{state.t():.1f}s [{rotation.phase}] {cues.field or '动画中'} {action}：{rotation.reason}")
                self._wait(context, 0.03)
            return False
        finally:
            if down is not None:
                controller.post_key_up(down).wait()

    def _run(self, context, argv):
        raw = getattr(argv, "custom_action_param", None)
        params = json.loads(raw or "{}") if isinstance(raw, str) else (raw or {})
        now = time.monotonic()
        if (
            self.state is None
            or self.lineup_run != LINEUP_RUNS[0]      # 又点过「开始战斗」，间隔再短也是新的一场
            or now - self.seen_at > SAME_BATTLE_S
        ):
            self.strategy = self._pick(str(params.get("strategy", AUTO)))
            self._new_battle(now, self.strategy)
            self.lineup_run = LINEUP_RUNS[0]
        strategy = self.strategy
        if strategy.flow:
            return self._run_flow(context)
        state = self.state
        lost_at = end_check = 0.0
        last_name = ""
        while not context.tasker.stopping:
            image = self._shot(context)
            now = state.now = time.monotonic()
            if image is None:
                return False
            if now - state.started > BATTLE_MAX_S:
                self._log("战斗超过 10 分钟，停止")
                return False
            fighting = self._hit(context, HUD_NODE, image)
            if not fighting or now - end_check > 1.5:
                end_check = now
                if any(self._hit(context, node, image) for node in END_NODES):
                    self._log("战斗已结束或需要处理弹窗")
                    self.seen_at = -1000.0 if not fighting else now
                    return True
            if not fighting:
                lost_at = lost_at or now
                if now - lost_at > HUD_LOST_S:
                    return True
                self._wait(context, 0.1)
                continue
            lost_at, self.seen_at = 0.0, now
            self._trace(image, now)
            state.hud = {**{k: v for k, v in state.hud.items() if k in ("max_hp", "hp_percent", "sp")},
                         **self._read(context, image)}
            max_hp = state.hud.get("max_hp")
            field = state.field
            state.sync(max_hp)
            if state.field != field:
                state.pending = []       # 角色被动换下，没做完的步骤作废
            if max_hp:
                state.max_hp[state.field] = max_hp
            if state.pending:
                steps, state.pending = state.pending, []
                if not self._perform(context, steps):
                    return False
                continue
            chosen = strategy.choose(state)
            if not chosen:
                self._wait(context, 0.1)
                continue
            action, member, steps = chosen
            if member and member != state.field and not self._switch(context, member):
                continue
            state.record(action)
            if action != last_name:
                last_name = action
                h = state.hud
                self._log(
                    f"{state.t():.0f}s {state.field}号 {action} | 血{h.get('hp_percent')}% SP{h.get('sp')}"
                    f" 大招{int(bool(h.get('ultimate')))} 武器{h.get('weapon_cd') or int(bool(h.get('weapon')))}"
                    f" 星环{int(bool(h.get('star_ring')))}"
                )
            if not self._perform(context, steps):
                return False
        return False
