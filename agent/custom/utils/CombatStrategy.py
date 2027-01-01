"""条件式出招策略：每轮按顺序找第一个条件成立的动作。

思路参考 BetterGI 的 JSON 战斗策略（按优先级逐条判断条件），实现为独立编写。
本模块不依赖 MaaFramework，便于离线测试。
"""

from __future__ import annotations

import ast
import json
import operator
import re
from pathlib import Path

FLOWS = {                                  # 看提示出招的专用流程
    "星之环循环": ("一客逍游", "时序之律者", "逆命魔龙·降临"),
    "月下循环": ("一客逍游", "逆命魔龙·降临", "月下"),
    "掌中度星循环": ("孖遗千星", "逆命魔龙·降临", "时序之律者"),
}
KEYS = {"attack", "branch", "weapon", "ultimate", "star_ring", "dodge", "jump"}
STEP = re.compile(r"^([a-z_]+)(?:\*(\d+))?(?:\((\d+(?:\.\d+)?)\))?$")
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
_CMP = {
    ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt,
    ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne,
}
FUNCS = {"t", "since", "count", "ready", "cd", "hp", "sp", "onfield", "field_time"}


def parse_steps(text):
    """"weapon, attack*3, hold(800), wait(200)" -> [(动作, 参数), ...]"""
    steps = []
    for part in str(text).split(","):
        match = STEP.match(part.strip())
        if not match:
            raise ValueError(f"无法识别的动作：{part.strip()!r}")
        name, times, arg = match[1], int(match[2] or 1), match[3]
        if name in ("hold", "wait"):
            if arg is None or not 0 < float(arg) <= 10000:
                raise ValueError(f"{name} 需要 1~10000 的毫秒数")
        elif name == "switch":
            if arg not in ("1", "2", "3"):
                raise ValueError("switch 只能是 1、2、3 号队员")
        elif name == "next":
            pass
        elif name not in KEYS:
            raise ValueError(f"未知动作：{name}")
        if not 1 <= times <= 50:
            raise ValueError(f"{name} 重复次数应为 1~50")
        steps += [(name, float(arg) if arg else None)] * times
    return steps


# 文本出招表的指令（时间单位为秒，写法接近 BetterGI）
TEXT_COMMANDS = {
    "weapon": ("e", "skill", "武器技"),
    "ultimate": ("q", "burst", "大招", "必杀"),
    "star_ring": ("z", "ring", "星之环"),
    "attack": ("attack", "普攻"),
    "hold": ("charge", "重击", "分支", "长按普攻"),
    "dodge": ("dash", "闪避"),
    "jump": ("jump", "跳跃"),
    "wait": ("wait", "after", "等待"),
    "ready": ("ready", "等就绪"),
    "need": ("need", "需要"),
}
_ALIAS = {word: name for name, words in TEXT_COMMANDS.items() for word in words}
SKILLS = ("weapon", "ultimate", "star_ring")


def _seconds(value, command, top=30.0):
    try:
        number = float(value)
    except ValueError:
        number = 0
    if not 0 < number <= top:
        raise ValueError(f"{command} 的时间应为 0~{top:g} 秒：{value!r}")
    return number * 1000


def parse_command(text):
    """单条文本指令 -> 内部步骤 (动作, 毫秒或技能参数)。"""
    match = re.match(r"^([^()\s]+)(?:\((.*)\))?$", text.strip())
    name = _ALIAS.get(match[1].lower()) if match else None
    if not name:
        raise ValueError(f"无法识别的指令：{text.strip()!r}")
    args = [a.strip() for a in (match[2] or "").split(",") if a.strip()]
    if name in SKILLS:
        if not args:
            return name, None
        if args[0].lower() not in ("hold", "长按") or len(args) > 2:
            raise ValueError(f"{text}：只支持 {match[1]}(hold) 或 {match[1]}(hold,秒数)")
        return f"{name}_hold", _seconds(args[1], text, 5) if len(args) > 1 else 800.0
    if name == "attack":
        return ("attack_for", _seconds(args[0], text)) if args else ("attack", None)
    if name == "hold":
        return name, _seconds(args[0], text, 10) if args else 520.0
    if name == "wait":
        if len(args) != 1:
            raise ValueError("wait 需要秒数，例如 wait(0.5)")
        return name, _seconds(args[0], text)
    if name in ("ready", "need"):
        skill = _ALIAS.get(args[0].lower()) if args else None
        if skill not in SKILLS or len(args) > (2 if name == "ready" else 1):
            raise ValueError(f"{text}：写成 ready(q,3) 或 need(q)")
        limit = _seconds(args[1], text) if len(args) > 1 else 3000.0
        return name, (skill, limit)
    if args:
        raise ValueError(f"{match[1]} 不需要参数")
    return name, None


def split_top(text):
    """按最外层逗号拆分。"""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        depth += (ch == "(") - (ch == ")")
        if depth < 0:
            break
        if ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    if depth:
        raise ValueError(f"括号不配对：{text}")
    return [p for p in parts + [text[start:]] if p.strip()]


class Condition:
    """只允许白名单语法的条件表达式。"""

    def __init__(self, text):
        self.text = str(text or "True")
        try:
            self.tree = ast.parse(self.text, mode="eval").body
        except SyntaxError as exc:
            raise ValueError(f"条件写法有误：{self.text}") from exc
        self._check(self.tree)

    def _check(self, node):
        if isinstance(node, ast.BoolOp):
            children = node.values
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub)):
            children = [node.operand]
        elif isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            children = [node.left, node.right]
        elif isinstance(node, ast.Compare) and all(type(o) in _CMP for o in node.ops):
            children = [node.left, *node.comparators]
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS or node.keywords:
                raise ValueError(f"未知条件函数：{self.text}")
            children = node.args
        elif isinstance(node, ast.Constant) and isinstance(node.value, (bool, int, float, str)):
            return
        else:
            raise ValueError(f"条件里有不支持的写法：{self.text}")
        for child in children:
            self._check(child)

    def __call__(self, env, own_name):
        return bool(self._eval(self.tree, env, own_name))

    def _eval(self, node, env, own):
        if isinstance(node, ast.BoolOp):
            both = isinstance(node.op, ast.And)
            for child in node.values:
                if bool(self._eval(child, env, own)) != both:
                    return not both
            return both
        if isinstance(node, ast.UnaryOp):
            value = self._eval(node.operand, env, own)
            return (not value) if isinstance(node.op, ast.Not) else -value
        if isinstance(node, ast.BinOp):
            return _BIN[type(node.op)](self._eval(node.left, env, own), self._eval(node.right, env, own))
        if isinstance(node, ast.Compare):
            left = self._eval(node.left, env, own)
            for op, right in zip(node.ops, node.comparators):
                right = self._eval(right, env, own)
                if not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.Call):
            args = [self._eval(a, env, own) for a in node.args]
            if node.func.id in ("since", "count") and not args:
                args = [own]
            return getattr(env, node.func.id)(*args)
        return node.value


class Strategy:
    flow = None        # 填了专用流程的表不逐行出招

    def __init__(self, data):
        self.name = str(data.get("name", "未命名"))
        self.actions = []
        self.team = [str(n) for n in data.get("team") or []]
        names = set()
        for index, item in enumerate(data.get("actions") or [], 1):
            name = str(item.get("name") or f"动作{index}")
            if name in names:
                raise ValueError(f"动作重名：{name}")
            names.add(name)
            member = item.get("member")
            if member is not None and not (member in (1, 2, 3) or isinstance(member, str) and member):
                raise ValueError(f"{name}：member 应为 1、2、3 或角色名")
            self.actions.append(
                (name, member, parse_steps(item["do"]), Condition(item.get("when")))
            )
        if not self.actions:
            raise ValueError("策略里没有动作")
        for name, _, _, condition in self.actions:
            for node in ast.walk(condition.tree):
                if isinstance(node, ast.Call) and node.func.id in ("since", "count") and node.args:
                    target = getattr(node.args[0], "value", None)
                    if target not in names:
                        raise ValueError(f"{name}：条件引用了不存在的动作 {target!r}")
        for _, member, _, _ in self.actions:
            if isinstance(member, str) and member not in self.team:
                self.team.append(member)
        self._check_team()
        self.check_run()

    def _check_team(self):
        if len(self.team) > 3 or len(set(self.team)) != len(self.team):
            raise ValueError(f"一张表最多写三名不同角色：{'、'.join(self.team)}")

    def bind(self, lineup):
        """把角色名换成站位。lineup 为 1~3 号位的名字；认不全时按表里的顺序当作站位。"""
        if self.flow:
            return self
        full = len(lineup) == 3 and all(lineup)
        order = lineup if full else self.team
        place = {name: i for i, name in enumerate(order, 1)}
        actions = []
        for name, member, steps, condition in self.actions:
            if isinstance(member, str):
                if member not in place:
                    continue            # 角色不在队里，忽略这一条
                member = place[member]
            actions.append((name, member, steps, condition))
        if not actions:
            raise ValueError(f"{self.name}：当前队伍里没有表中的角色")
        self.actions = actions
        return self

    def check_run(self):
        """开战瞬间把所有条件试算一遍，提前暴露参数个数、类型错误。"""
        env = BattleState(0.0)
        for name, _, _, condition in self.actions:
            try:
                condition(env, name)
                for node in ast.walk(condition.tree):
                    if isinstance(node, ast.Call):
                        condition._eval(node, env, name)
            except Exception as exc:
                raise ValueError(f"{name}：条件无法计算（{condition.text}）：{exc}") from exc

    @staticmethod
    def load(path):
        path = Path(path)
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix.lower() == ".txt":
            return SequenceStrategy(path.stem, text)
        return Strategy({"name": path.stem, **json.loads(text)})

    def choose(self, state):
        for name, member, steps, condition in self.actions:
            if member and member != state.field and not state.can_switch(member):
                continue
            if condition(state, name):
                return name, member, steps
        return None


class SequenceStrategy(Strategy):
    """文本出招表：从上到下逐行执行，打完一遍从头循环。"""

    def __init__(self, name, text):
        self.name, self.team, self.actions, self.index = name, [], [], 0
        for number, line in enumerate(text.splitlines(), 1):
            line = line.split("//")[0].translate(str.maketrans("（），；：", "(),;:")).strip()
            if not line or line.startswith("#"):
                continue
            try:
                if re.match(r"^队伍\s*:", line):
                    self.team = [n.strip() for n in line.split(":", 1)[1].split(",") if n.strip()]
                    continue
                if re.match(r"^流程\s*:", line):
                    self.flow = line.split(":", 1)[1].strip()
                    if self.flow not in FLOWS:
                        raise ValueError(f"没有这个流程：{self.flow}")
                    continue
                for part in filter(None, (p.strip() for p in line.split(";"))):
                    self._add(part)
            except ValueError as exc:
                raise ValueError(f"{name} 第 {number} 行：{exc}") from exc
        if self.flow:
            if self.actions:
                raise ValueError(f"{name}：写了「流程」就不要再写出招行")
            self.team = self.team or list(FLOWS[self.flow])
            if set(self.team) != set(FLOWS[self.flow]):
                raise ValueError(f"{name}：{self.flow}只支持 {'、'.join(FLOWS[self.flow])}")
        elif not self.actions:
            raise ValueError(f"{name}：没有出招内容")
        self._check_team()

    def _add(self, part):
        head = re.match(r"^([^\s(),]+)\s+(.+)$", part)
        member = None
        if head and head[1].lower() not in _ALIAS:
            member, part = head[1], head[2]
            if member not in self.team:
                self.team.append(member)
        steps = [parse_command(p) for p in split_top(part)]
        self.actions.append((f"第{len(self.actions) + 1}行", member, steps, None))

    def choose(self, state):
        for _ in self.actions:
            name, member, steps, _ = self.actions[self.index % len(self.actions)]
            self.index = (self.index + 1) % len(self.actions)
            if not member or member == state.field or state.can_switch(member):
                return name, member, steps
        return None


def load_all(root):
    """读取目录下全部出招表；下划线开头的是模板。坏文件跳过并返回原因。"""
    tables, errors = [], []
    for path in sorted(Path(root).glob("*")):
        if path.suffix.lower() not in (".txt", ".json") or path.name.startswith("_"):
            continue
        try:
            tables.append((path, Strategy.load(path)))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"{path.name}：{exc}")
    return tables, errors


def match_table(tables, lineup):
    """命中人数最多者优先；人数相同选写的角色更少（更专用）的，再相同取先出现的。"""
    best = None
    for path, table in tables:
        hits = sum(name in table.team for name in lineup if name)
        if table.flow and hits < 3:
            continue                    # 专用流程缺一个人都不成立
        if hits and (best is None or (hits, -len(table.team)) > best[0]):
            best = ((hits, -len(table.team)), path, table)
    return (best[1], best[2], best[0][0]) if best else None


class BattleState:
    """一场战斗的记忆；策略条件里能调用的函数都在这里。"""

    SWITCH_CD = 4.5

    def __init__(self, now):
        self.now = self.started = self.field_since = now
        self.field = 1
        self.slots = [2, 3]          # 画面右侧 1、2 键对应的队员
        self.last, self.counts = {}, {}
        self.switched = {}
        self.max_hp = {}             # 队员 -> 血量上限，用来确认谁在场上
        self.hud = {}
        self.pending = []            # 大招动画打断时还没做完的步骤

    # --- 条件函数 ---
    def t(self):
        return self.now - self.started

    def since(self, name):
        return self.now - self.last[name] if name in self.last else 9999.0

    def count(self, name):
        return self.counts.get(name, 0)

    def ready(self, skill):
        if skill not in ("weapon", "ultimate", "star_ring"):
            raise ValueError(f"ready 不支持 {skill}")
        return bool(self.hud.get(skill))

    def cd(self):
        """武器技剩余冷却秒数，可用时为 0。"""
        return self.hud.get("weapon_cd") or 0

    def hp(self):
        return self.hud.get("hp_percent", 100)

    def sp(self):
        return self.hud.get("sp", 0)

    def onfield(self, member):
        return self.field == member

    def field_time(self):
        return self.now - self.field_since

    # --- 记录 ---
    def record(self, name):
        self.last[name] = self.now
        self.counts[name] = self.counts.get(name, 0) + 1

    def can_switch(self, member):
        return (
            member in self.slots
            and self.now - self.switched.get(member, -1000) >= self.SWITCH_CD
        )

    def next_member(self):
        order = [(self.field + i - 1) % 3 + 1 for i in (1, 2)]
        return next((m for m in order if self.can_switch(m)), None)

    def switch_done(self, member):
        """换人后离场的人顶到上场者原来的头像位置。"""
        index = self.slots.index(member)
        self.slots[index], self.field = self.field, member
        self.switched[self.slots[index]] = self.now
        self.field_since = self.now

    def sync(self, max_hp):
        """血量上限变成了别的已知队员：说明游戏自动换了人（阵亡等）。"""
        if not max_hp or max_hp == self.max_hp.get(self.field):
            return
        known = [m for m, value in self.max_hp.items() if value == max_hp and m != self.field]
        if len(known) == 1 and known[0] in self.slots:
            self.switch_done(known[0])
