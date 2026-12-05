"""同步战前增益的七个位置：先取消多余项，再补选，最后逐项复核。"""
import json
import threading

from maa.custom_action import CustomAction

from ..utils.Logger import Logger


BUFF_ROWS = (
    "往世乐土-增益选择-上半-换怪",
    "往世乐土-增益选择-上半-第二条",
    "往世乐土-增益选择-上半-第三条",
    "往世乐土-增益选择-下半-第四条",
    "往世乐土-增益选择-下半-第五条",
    "往世乐土-增益选择-下半-第六条",
    "往世乐土-增益选择-下半-第七条",
)

BUFF_COSTS = (0, 5, 5, 10, 10, 15, 15)
# 战前增益界面右上角固定显示「x/30」，7 条全部勾选的总负荷是 60，超出上限的部分必然选不上。
BUFF_LIMIT = 30
# 桌面端实测行距 61px（与安卓一致）；读不到两行以上时用它兜底推算行位置。
FALLBACK_STEP = 61


def rows_match(rows, costs):
    return ([row[0] for row in rows] == list(costs)
            and all(45 <= following[1] - current[1] <= 90
                    for current, following in zip(rows, rows[1:])))


def grid_step(rows):
    """按已识别行的间距取中位数，得到该列表的行距；行距异常时返回 0。"""
    diffs = sorted(following[1] - current[1] for current, following in zip(rows, rows[1:]))
    if not diffs:
        return 0
    step = diffs[len(diffs) // 2]
    return step if 45 <= step <= 110 else 0


def read_buff_targets(context):
    targets = []
    for row in BUFF_ROWS:
        node = context.get_node_data(row + "-实际选择-已选中") or {}
        recognition = node.get("recognition", {})
        kind = recognition.get("type") if isinstance(recognition, dict) else recognition
        # 原选项的“否”用 DirectHit 跳过该条；只读取配置，不复用其识别。
        targets.append(kind != "DirectHit")
    return targets


class ElysianBuffSync(CustomAction):
    def stopped(self):
        return self.context.tasker.stopping

    def wait(self, seconds):
        self.delay.wait(seconds)
        if self.stopped():
            raise RuntimeError("用户停止战前增益同步")

    def capture(self):
        if self.stopped():
            raise RuntimeError("用户停止战前增益同步")
        frame = self.context.tasker.controller.post_screencap().wait().get()
        if frame is None:
            raise RuntimeError("无法截取战前增益页面")
        return frame

    def hit(self, name, frame, override=None):
        result = self.context.run_recognition(name, frame, override or {})
        if result is None:
            raise RuntimeError(f"战前增益识别未执行：{name}")
        return result if result.hit else None

    def scroll_list(self, x, y1, y2):
        if self.stopped():
            raise RuntimeError("用户停止战前增益同步")
        scratch = "乐土战前-条目检测"
        result = self.context.run_action(scratch, pipeline_override={scratch: {
            "action": {"type": "Swipe", "param": {
                "begin": [x, y1, 1, 1], "end": [x, y2, 1, 1],
                "duration": 300, "end_hold": 500
            }}
        }})
        if not result or not result.success:
            raise RuntimeError("战前增益列表滑动失败")
        self.wait(.6)

    def edge(self, upper):
        if upper:
            self.buff_start()
            return
        marker = "往世乐土-增益选择-已滑动至最下方"
        for attempt in range(13):
            if self.hit(marker, self.capture()):
                return
            if attempt == 12:
                break
            # 关卡文字、首领预览和增益是不同的输入区域，一处无效时换区域。
            # MuMu实际验证需要拖动后停留，原版200ms直接松开的输入会被吞掉。
            x, y = ((60, 350), (750, 300), (1000, 260), (1220, 350))[attempt % 4]
            self.scroll_list(x, y, y - 150)
        raise RuntimeError("无法确认战前增益列表已到" + ("顶部" if upper else "底部"))

    def buff_start(self):
        # 本页最上方是关卡效果和首领预览，不是增益第1条。
        # 从可确认的底部向回找，避免把整页顶端或旧的首领图标当成增益起点。
        self.edge(False)
        for attempt in range(13):
            frame = self.capture()
            rows = self.cost_rows(frame)
            if rows and self.at_top(frame):
                # 「增益效果」栏与列表同步滚动：能看到栏，就说明最上面一行正是第 1 条。
                self.logger.info("已定位战前增益第1～3条，开始核对勾选")
                return
            first = next((row for row in rows if row[0] == 0), None)
            if first:
                y = first[1]
                if 300 <= y <= 360:
                    following = rows[rows.index(first):rows.index(first) + 3]
                    if rows_match(following, BUFF_COSTS[:3]):
                        self.logger.info("已定位战前增益第1～3条，开始核对勾选")
                        return
                # 将第一条对齐至前三条识别区域，短距离慢滑，避免滑过头。
                delta = max(-60, min(60, 330 - y))
                if not delta:
                    raise RuntimeError("已找到增益第一条，但无法同时定位第二、第三条")
            else:
                delta = 60
            if attempt == 12:
                break
            self.scroll_list(95, 450, 450 + delta)
        raise RuntimeError("无法定位战前增益第一条，已停止并保留现场")

    def at_top(self, frame):
        """「增益效果」栏与列表一起滚动：栏可见即说明第 1 条就在它下方（列表已到顶）。"""
        scratch = "乐土战前-效果栏检测"
        return bool(self.hit(scratch, frame, {scratch: {
            "enabled": True, "recognition": {"type": "OCR", "param": {
                "roi": [60, 280, 1010, 300], "expected": ["增益效果"], "threshold": .7}}}}))

    def cost_rows(self, frame):
        # 旧模板中的数字被裁去一半，0 与 5 也能得到高分匹配。
        # 只识别左侧完整负荷数字，再按画面顺序区分两个5、10和15。
        scratch = "乐土战前-条目检测"
        result = self.hit(scratch, frame, {scratch: {
            "enabled": True, "recognition": {"type": "OCR", "param": {
                "roi": [70, 125, 100, 400], "roi_offset": [0, 0, 0, 0],
                "expected": ["^(0|5|10|15)$"], "order_by": "Vertical", "threshold": .8
            }}
        }})
        rows = []
        for item in result.filtered_results if result else []:
            text = item.text.strip()
            if text not in {"0", "5", "10", "15"}:
                continue
            x, y, w, h = item.box
            center = int(y + h / 2)
            # 首尾被列表裁切的数字不能用于定位复核。
            if 140 <= center <= 500 and h >= 20:
                rows.append((int(text), center))
        return sorted(rows, key=lambda row: row[1])

    def row_y(self, index, frame):
        """按"端点锚定 + 行距网格"取行位置：到顶时第一行必是第1条，到底时最后一行必是第7条。

        这样个别行的负荷数字被 OCR 漏读（PC 端偶发）时仍能定位，不必整段重来。
        """
        rows = self.cost_rows(frame)
        if not rows:
            raise RuntimeError(f"无法定位战前增益第 {index + 1} 条：没读到任何负荷数字")
        step = grid_step(rows) or FALLBACK_STEP
        if index < 3:
            base = rows[0][1]
        else:
            if not self.hit("往世乐土-增益选择-已滑动至最下方", frame):
                raise RuntimeError("核对下半增益时列表未到底部")
            base = rows[-1][1] - (len(BUFF_COSTS) - 1) * step
        ys = [base + i * step for i in range(len(BUFF_COSTS))]
        # 已读到的行若与推算位置上的负荷矛盾（列表其实没到顶/到底），宁可报错也不点错行。
        wrong = sum(1 for cost, y in rows
                    for k, expect_y in enumerate(ys)
                    if abs(y - expect_y) <= step // 2 and cost != BUFF_COSTS[k])
        if wrong >= 2:
            raise RuntimeError(f"无法可靠定位战前增益第 {index + 1} 条，负荷顺序为 {rows}")
        return ys[index]

    def row_state(self, index):
        frame = self.capture()
        y = self.row_y(index, frame)
        # 模板本身高31像素，原30像素ROI装不下它，会将已勾选恒判为未选。
        checkbox = [1155, y - 30, 65, 60]
        scratch = "乐土战前-勾选检测"
        override = {scratch: {"enabled": True, "recognition": {
            "type": "TemplateMatch", "param": {
                "roi": checkbox, "template": ["周常/往世乐土/增益选择/已选中.png"]
            }
        }}}
        selected = bool(self.hit(scratch, frame, override))
        return selected, (1186, y)

    def click(self, point, hold=0):
        """点击一个坐标；hold 大于 0 时改用「按下-保持-抬起」。

        桌面端 PostMessageWithCursorPos 的 click 在抬键后约 10ms 就把光标移回原位，
        游戏偶尔会拿恢复后的光标位置做命中判定，于是这次点击被吞掉；
        拉长按下保持时间能让游戏在光标还在目标上时收到抬起事件。
        """
        if self.stopped():
            raise RuntimeError("用户停止战前增益同步")
        controller = self.context.tasker.controller
        if hold <= 0:
            if not controller.post_click(*point).wait().succeeded:
                raise RuntimeError("战前增益点击失败")
            return
        x, y = point
        if not controller.post_touch_down(x, y).wait().succeeded:
            raise RuntimeError("战前增益按下失败")
        try:
            self.delay.wait(hold)
        finally:
            if not controller.post_touch_up().wait().succeeded:
                raise RuntimeError("战前增益抬起失败")

    def confirm(self, index, desired, settle=.5):
        """点击后隔一会儿再判读一次，避免把「已经生效但截图还是旧帧」误判成没点上而重复点击。

        桌面端 PostMessageWithCursorPos 点击偶发丢失，重复点击会把刚勾上的条目又取消掉，
        所以这里多等一帧再确认，减少无意义的第二次点击。
        """
        self.wait(settle)
        if self.row_state(index)[0] == desired:
            return True
        self.wait(.35)
        return self.row_state(index)[0] == desired

    def set_row(self, index, desired):
        """把第 index 条对齐到 desired；点击丢失或负荷超限时放弃该条并返回 False，不中断整个任务。"""
        for attempt in range(4):
            selected, point = self.row_state(index)
            if selected == desired:
                return True
            self.logger.info(f"战前增益第 {index + 1} 条：" + ("补选" if desired else "取消旧选择"))
            # 第一次走普通点击；被吞掉时改成稍长的按下再抬起，命中率更高。
            self.click(point, hold=0 if attempt == 0 else .12)
            if self.confirm(index, desired):
                return True
            if self.hit("往世乐土-增益选择-增益负荷", self.capture()):
                # 游戏已弹出负荷上限提示：这次选择不会被接受，提示浮层还会挡住后面的点击。
                self.logger.info(f"战前增益第 {index + 1} 条超出负荷上限，跳过")
                self.wait(1.2)
                return False
        # 桌面端实测同一坐标可能连点三四次都没反应，保留现场提示后继续，避免整个任务卡死在选词条。
        self.logger.warning(f"战前增益第 {index + 1} 条点击未生效，已放弃该条")
        return False

    def budget(self, targets):
        """按负荷上限裁剪目标：总额超出 30 时保序保留前面的条目，避免对必然选不上的位置反复点击。"""
        total = sum(BUFF_COSTS[index] for index, wanted in enumerate(targets) if wanted)
        if total <= BUFF_LIMIT:
            return list(targets)
        kept, used, dropped = [], 0, []
        for index, wanted in enumerate(targets):
            if wanted and used + BUFF_COSTS[index] > BUFF_LIMIT:
                kept.append(False)
                dropped.append(str(index + 1))
                continue
            if wanted:
                used += BUFF_COSTS[index]
            kept.append(bool(wanted))
        message = (f"战前增益配置总负荷 {total} 超过上限 {BUFF_LIMIT}，"
                   f"第 {'、'.join(dropped)} 条选不上，已自动跳过")
        self.logger.warning(message)
        self.logger.ui(message + "（可在任务设置里关掉部分增益）", "yellow")
        return kept

    def sync(self, targets):
        targets = self.budget(targets)
        skipped = []
        for desired in (False, True):
            for upper, indexes in ((True, range(3)), (False, range(3, 7))):
                self.edge(upper)
                for index in indexes:
                    if targets[index] != desired:
                        continue
                    if self.set_row(index, desired):
                        continue
                    if desired:
                        targets[index] = False
                    skipped.append(index + 1)
        if skipped:
            self.logger.ui(
                "增益负荷达到上限或点击未生效，第 " + "、".join(str(i) for i in skipped) + " 条按当前状态继续",
                "yellow")
        # 全部选择完成后再复核，防止游戏因互斥或刷新取消先前勾选。
        # 这里只补点一次；仍不一致时记录告警并继续，卡死在选词条比少一条增益进战斗更糟。
        wrong = []
        for upper, indexes in ((True, range(3)), (False, range(3, 7))):
            self.edge(upper)
            for index in indexes:
                if self.row_state(index)[0] == targets[index]:
                    continue
                if self.set_row(index, targets[index]):
                    continue
                targets[index] = self.row_state(index)[0]
                wrong.append(str(index + 1))
        if wrong:
            message = f"战前增益第 {'、'.join(wrong)} 条最终状态与配置不一致，已按当前选择继续"
            self.logger.warning(message)
            self.logger.ui(message, "yellow")
        return targets

    def run(self, context, argv):
        self.context = context
        self.delay = threading.Event()
        self.logger = Logger("战前增益", context)
        try:
            raw = argv.custom_action_param
            params = json.loads(raw) if isinstance(raw, str) else raw
            targets = params.get("targets", [])
            if len(targets) != 7 or any(type(value) is not bool for value in targets):
                raise ValueError("战前增益目标必须包含七个是/否设置")
            self.logger.ui("按配置核对战前增益：先取消旧选择，再补选", "cyan")
            applied = self.sync(targets)
            if not context.override_pipeline({"乐土战前-同步增益": {"enabled": False}}):
                raise RuntimeError("战前增益同步完成标记失败")
            self.logger.info(f"战前增益同步完成：{applied}")
            if isinstance(applied, (list, tuple)) and list(applied) == list(targets):
                self.logger.ui("战前增益已逐项核对，与配置一致", "cyan")
            return True
        except Exception as exc:
            self.logger.error(str(exc))
            if not self.stopped():
                self.logger.ui(f"战前增益同步停止：{exc}", "red")
            return False
        finally:
            self.logger.destroy()
