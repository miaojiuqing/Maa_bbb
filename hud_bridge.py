"""只读 HUD 的数据边界。只接收本帧内存数据，不导入 Maa、读取日志或操作游戏。"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
CURRENT = ROOT / "debug" / "battle-status" / "current.json"
MAX_BYTES = 65536
MAX_AGE = 3.0
VERSION = 1


def _dict(value):
    return value if isinstance(value, dict) else {}


def _bool(value):
    return value if type(value) is bool else None


def _number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _positive(value):
    value = _number(value)
    return value if value is not None and value >= 0 else None


def _seconds(ms):
    value = _positive(ms)
    return value / 1000 if value is not None else None


def _text(value, limit=80):
    if isinstance(value, str):
        return " ".join(value.split())[:limit] or None
    return None


def _one(value, allowed):
    return value if value in allowed else None


def _slot(value):
    node = _dict(value)
    result=dict(score=_number(node.get("score")), threshold=_number(node.get("threshold")),
                hit=_bool(node.get("hit")))
    if "hold_remaining_ms" in node:
        result.update(hold_remaining_ms=_positive(node.get("hold_remaining_ms")),
                      raw_hit=_bool(node.get("raw_hit")),raw_threshold=_number(node.get("raw_threshold")),
                      consecutive=_positive(node.get("consecutive")),required_frames=_positive(node.get("required_frames")))
    if "role" in node or "role_source" in node:
        result.update(role=_text(node.get("role"),24),
                      role_id=_text(node.get("role_id"),64),
                      role_source=_one(node.get("role_source"),("visual","corrected","predicted","estimated","unknown","conflict")))
    if isinstance(node.get("display_name"),str):
        result["display_name"]="\n".join(_text(x,24) or "" for x in node["display_name"].splitlines()[:2])[:48]
    return result


def _skill(value, key):
    obj = _dict(value)
    progress = _positive(obj.get("progress"))
    return {key: _bool(obj.get(key)),
            "progress": progress if progress is not None and progress <= 1 else None,
            "cooldown": _positive(obj.get("cooldown")),
            "estimated": _bool(obj.get("estimated"))}


def _buffs(values, timestamp):
    """到期点由生产端决定。没有到期点可显示名称与未知，但绝不按规则自行起表。"""
    result = []
    for item in values if isinstance(values, (list, tuple)) else ():
        b = _dict(item)
        name = _text(b.get("name"), 32)
        if not name:
            continue
        key = _text(b.get("id"))
        expiry = _positive(b.get("expires_at"))
        if expiry is not None and expiry <= timestamp:
            continue
        result.append(dict(id=key, name=name, expires_at=expiry,
                           remaining=round(expiry - timestamp, 4) if expiry is not None else None,
                           estimated=_bool(b.get("estimated")) if expiry is not None else None))
    return result


def snapshot(*, updated_at=None, form=None, mode=None, qte=None, skills=None, ring=None,
             buffs=None, action=None, action_status=None, decision=None, source="live"):
    """完整的独立快照，时间单位为秒。updated_at 是观测时间的 Unix 时间戳。"""
    stamp = time.time() if updated_at is None else _positive(updated_at)
    if stamp is None or source not in ("live", "example"):
        raise ValueError("invalid snapshot metadata")
    slots = qte if isinstance(qte, (tuple, list)) else ()
    skills, ring = _dict(skills), _dict(ring)
    active = _bool(ring.get("active"))
    return dict(
        schema_version=VERSION, source=source, updated_at=stamp,
        form=_text(form,24), mode=_one(mode, ("观察", "自动", "混合")),
        qte=[_slot(slots[i] if i < len(slots) else None) for i in range(2)],
        skills={k: _skill(skills.get(k), "full" if k == "branch" else "ready")
                for k in ("ult", "weapon", "branch")},
        ring=dict(active=active, remaining=_positive(ring.get("remaining")) if active else None,
                  finishable=_bool(ring.get("finishable")) if active else None,
                  estimated=_bool(ring.get("estimated")) if active else None),
        buffs=_buffs(buffs, stamp),
        action=_text(action), action_status=_one(action_status, ("executing", "dispatched")),
        decision=_text(decision),
    )


def _timeline(value):
    if not isinstance(value,dict):
        return None
    try:
        total=value["total_ms"]
        elapsed=value["elapsed_ms"]; stop=value["step_end_ms"]
        if type(total) is not int or not 0<=total<=30_720_000:
            return None
        if not all(_number(x) is not None for x in (elapsed,stop)) or not 0<=elapsed<=stop<=total:
            return None
        spans=value["spans"]
        if not isinstance(spans,list) or len(spans)>512:
            return None
        out=[]
        last=0
        for span in spans:
            kind=span["kind"];a=span["start_ms"];b=span["end_ms"]
            key=span.get("key")
            if kind not in ("tap","wait","hold") or type(a) is not int or type(b) is not int or not last<=a<=b<=total:
                return None
            if kind=="tap" and a!=b or kind!="wait" and key not in ("J","U","I","L"):
                return None
            row={"kind":kind,"start_ms":a,"end_ms":b}
            if kind!="wait":row["key"]=key
            out.append(row);last=b
        if type(value["id"]) is not int or type(value["step_index"]) is not int or not value.get("action"):
            return None
        result={"id":value["id"],"action":_text(value["action"],64),"spans":out,"total_ms":total,
                "elapsed_ms":elapsed,"step_end_ms":stop,"step_index":value["step_index"],
                "overrun_ms":_positive(value.get("overrun_ms")) or 0,"status":"dispatching" if value.get("status")=="dispatching" else "executing"}
        if value.get("step_ref"):
            result["step_ref"]=_text(value.get("step_ref"),120)
        return result
    except (TypeError,KeyError,ValueError,AttributeError):
        return None


def normalize(data, source):
    """验证来源、协议和采集时间。仅保留 HUD 字段，不转发其它文件内容。"""
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != VERSION or data.get("source") != source
            or _positive(data.get("updated_at")) is None):
        raise ValueError("bad source, version or observation time")
    for key, kind in (("qte", list), ("skills", dict), ("ring", dict), ("buffs", list)):
        if data.get(key) is not None and not isinstance(data[key], kind):
            raise ValueError("invalid " + key)
    keys = ("updated_at", "form", "mode", "qte", "skills", "ring", "buffs",
            "action", "action_status", "decision")
    clean=snapshot(source=source, **{k: data.get(k) for k in keys})
    if "timeline" in data:
        clean["timeline"]=_timeline(data["timeline"])
    for k in ("front_role","main_role","main_label","ultimate_asset","default_ultimate_asset","ultimate_label","branch_ready_label","branch_not_ready_label"):
        if k in data:clean[k]=_text(data.get(k),64)
    if "vision_seq" in data:
        seq=data.get("vision_seq")
        clean.update(vision_seq=seq if type(seq) is int and seq>=0 else None,
                     capture_monotonic=_positive(data.get("capture_monotonic")),
                     vision_fresh=_bool(data.get("vision_fresh")))
    return clean


def _threshold(raw):
    # 同一阈值可重复用于多个模板。没有胜出模板索引时不猜不同阈值中的一个。
    if isinstance(raw, (tuple, list)):
        if not raw or any(_number(x) is None or x != raw[0] for x in raw):
            return None
        raw = raw[0]
    return _number(raw)


def from_qte(slots, *, mode=None, updated_at=None, action=None, action_status=None, decision=None):
    """CucumberQteSnapshot.probe_slots 返回值。不要传入 F9 文件或 log。"""
    rows = []
    for slot in (slots or ())[:2]:
        ready = _dict(_dict(slot).get("ready"))
        failure = bool(ready.get("error"))
        rows.append(dict(score=None if failure else _number(ready.get("best_score")),
                         threshold=_threshold(ready.get("thresholds")),
                         hit=None if failure else _bool(ready.get("hit"))))
    modes = {"auto_battle": "自动", "switch_only": "自动", "monitor_scores": "观察",
             "observe": "观察", "sample_once": "观察", "观察": "观察", "自动": "自动"}
    return snapshot(updated_at=updated_at, mode=modes.get(mode), qte=rows,
                    action=action, action_status=action_status, decision=decision)


def _maa_buffs(values):
    for item in values or ():
        b = _dict(item)
        yield dict(id=b.get("id"), name=b.get("name") or b.get("label"),
                   expires_at=_seconds(b.get("expires_at_ms")), estimated=b.get("estimated"))


def from_role_state(state, *, active=None, phase=None, ring_remaining_ms=None,
                    ring_estimated=True, buffs=None, updated_at=None, action=None,
                    action_status=None, decision=None):
    state=_dict(state)
    display=_dict(state.get("role_hud"))
    ring=dict(active={"off":False,"protect":True,"finish":True}.get(phase),
              finishable={"protect":False,"finish":True}.get(phase),
              remaining=_seconds(ring_remaining_ms),estimated=ring_estimated)
    data=snapshot(updated_at=updated_at,form=display.get("form_label"),
                  mode=("自动" if active else "观察") if _bool(active) is not None else None,
                  skills=display.get("skill_display"),ring=ring,buffs=list(_maa_buffs(buffs)),
                  action=action,action_status=action_status,decision=decision)
    for k in ("ultimate_asset","default_ultimate_asset","ultimate_label","branch_ready_label","branch_not_ready_label"):
        data[k]=_text(display.get(k),64)
    return data


def _check_location():
    if CURRENT.resolve() != CURRENT:
        raise ValueError("refusing redirected snapshot path")


def publish_snapshot(data, *, allow_replace=None):
    """原子发布到唯一目标；不刷新采集时间。失败返回 False，不向战斗循环抛出 I/O 异常。"""
    temp = None
    try:
        clean = normalize(data, "live")
        encoded = json.dumps(clean, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")
        if len(encoded) > MAX_BYTES:
            return False
        _check_location()
        CURRENT.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=CURRENT.parent, prefix=".hud-",
                                         suffix=".tmp", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(encoded)
        if allow_replace is not None and not allow_replace():
            return False
        os.replace(temp, CURRENT)
        temp = None
        return True
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, RuntimeError):
        return False
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

class BattleFeed:
    """Read-only session sink for Vita and OpenLoopTeam.
    Control-loop state is never mutated. Keep observations and progress separate.
    """
    interval_s = 0.2
    max_sense_age_s = 0.85
    def __init__(self):
        self.observed = None
        self.sensed_at = None
        self.action = None
        self.decision = None
        self.last_write = float("-inf")

    def update(self, *, active, ring, state=None, action=None, decision=None,
               force=False, clear=False, estimates=None, buff_metadata=None,
               snapshot_clock=None, allow_replace=None):
        mono,stamp = snapshot_clock if snapshot_clock is not None else (time.monotonic(),time.time())
        if clear:
            self.observed = None
            self.sensed_at = None
            self.action, self.decision = action, decision
        elif isinstance(state,dict):
            self.sensed_at = mono
            self.observed = state
            self.action, self.decision = action, decision
        if not force and mono-self.last_write < self.interval_s:
            return False
        self.last_write = mono
        fresh = self.sensed_at is not None and mono-self.sensed_at <= self.max_sense_age_s
        values = self.observed if fresh else {}
        phase = ring.phase(mono)
        ended = clear and action is None
        buffs = []
        if not ended:
            for role, expiry in (estimates or {}).items():
                ids=buff_metadata or {}
                if role in ids:
                    name, label = ids[role]
                    buffs.append({"id":name,"label":label,"expires_at_ms":None if expiry is None else (stamp+max(0,expiry-mono))*1000,
                                  "estimated":True})
        data = from_role_state(
            values, active=None if ended else active,
            phase=None if ended else phase,
            ring_remaining_ms=None if ended else ring.remaining_ms(mono),
            ring_estimated=True, buffs=buffs, updated_at=stamp,
            action=self.action, action_status="executing" if self.action else None,
            decision=self.decision if fresh or ended else None,
        )
        if not ended and active and values.get("qte_mode")=="hybrid":
            data["mode"]="混合"
        slots = values.get("qte") or {}
        data["qte"] = [_slot(slots.get(str(i))) for i in (1,2)]
        data["timeline"]=_timeline(values.get("timeline")) if not ended and active else None
        for k in ("front_role","main_role","main_label"):
            data[k]=values.get(k) if not ended else None
        if snapshot_clock is not None:
            # Only the asynchronous team feed supplies these fields. The snapshot
            # timestamp is submission time, never the disk-write completion time.
            seq=values.get("vision_seq")
            capture=values.get("capture_monotonic")
            vision_fresh=not ended and type(seq) is int and _positive(capture) is not None and (
                time.monotonic()-capture <= self.max_sense_age_s)
            data.update(vision_seq=None if ended else seq,
                        capture_monotonic=None if ended else capture,vision_fresh=vision_fresh)
            if not vision_fresh and not ended:
                # Keep the decision/clock/timeline but don't revive old visual scores.
                data["form"]=None
                data["skills"]={k:_skill(None,"full" if k=="branch" else "ready") for k in ("ult","weapon","branch")}
                data["qte"]=[_slot({k:v for k,v in row.items() if k in ("role","role_id","role_source","threshold","display_name")}) for row in data["qte"]]
            def still_current():
                if allow_replace is not None and not allow_replace():
                    return False
                # A slow disk may cross the freshness window after encoding.
                # Drop the packet rather than expose a stale frame as fresh.
                current=time.monotonic()
                return (ended or current-mono<=1.2) and (
                    not vision_fresh or current-capture<=self.max_sense_age_s)
            return publish_snapshot(data,allow_replace=still_current)
        return publish_snapshot(data)

class AsyncTeamFeed:
    """Non-blocking latest-value mailbox; one disk writer exclusively owns BattleFeed.
    Only the three-role Runtime uses this. Legacy BattleFeed callers are unchanged.
    """
    _owner = None
    join_timeout_s = 0.3

    def __init__(self):
        self._token=object()
        self._cv=threading.Condition()
        self._pending=None
        self._closing=False
        self._feed=BattleFeed()
        type(self)._owner=self._token
        self._worker=threading.Thread(target=self._run,name="battle-hud-writer",daemon=True)
        self._worker.start()

    def _owns(self):
        return type(self)._owner is self._token

    def update(self, **kwargs):
        # Caller hands us an already detached snapshot. No serialization or disk
        # operations, and no lock held by the worker during IO.
        with self._cv:
            if self._closing:
                return False
            self._pending=kwargs
            self._cv.notify()
            return True

    def _run(self):
        while True:
            with self._cv:
                self._cv.wait_for(lambda:self._pending is not None or self._closing)
                packet=self._pending
                self._pending=None
                if packet is None:
                    return
            try:
                if self._owns():
                    self._feed.update(**packet,force=True,allow_replace=self._owns)
            except Exception:
                # The optional sink must not propagate errors into combat.
                pass

    def close(self, **kwargs):
        with self._cv:
            if self._closing:
                return
            # Clear replaces any outstanding snapshot. Never queue behind it.
            self._pending=kwargs if kwargs else None
            self._closing=True
            self._cv.notify()
        self._worker.join(self.join_timeout_s)
        # An uninterruptible disk write may still be returning. Fence it off
        # before its final atomic replace; don't hold locks across disk IO.
        if self._owns():
            type(self)._owner=None
