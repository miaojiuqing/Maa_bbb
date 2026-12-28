"""Pure configuration, identity, timer and team policy. No input or Maa imports."""
from dataclasses import dataclass, field
from pathlib import Path
import json


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


if __name__=="_maa_bbb_team_core":
    from _maa_bbb_role_model import RoleModel, Step
else:
    from agent.team_role_model import RoleModel, Step


@dataclass(frozen=True)
class Team:
    order: tuple
    main: str
    models: dict
    policy: dict
    vision: dict
    @property
    def supports(self):
        return tuple(role for role in self.order if role!=self.main)


def apply_role_variant(home, profile, name):
    if Path(name).name!=name:
        raise ValueError("角色变体文件必须为文件名")
    variant=load_json(home/name)
    if variant.get("schema")!=1 or variant.get("role_id")!=profile["role_id"]:
        raise ValueError("角色变体与基础角色不匹配")
    for item in variant["replace"]:
        path=item["path"]
        if not isinstance(path,list) or len(path)<2 or path[0] not in ("vision","battle_model","hud","timing"):
            raise ValueError("角色变体覆盖路径无效")
        parent=profile
        for key in path[:-1]:
            parent=parent[key]
        if path[-1] not in parent:
            raise ValueError("角色变体覆盖字段不存在")
        parent[path[-1]]=item["value"]
    profile["profile_variant"]=variant.get("label",name)
    return profile


def read_team(home: Path, selection=None):
    catalog=load_json(home/"角色配置索引.json")
    if selection is None:
        selection=catalog["default_selection"]
    main=selection["main_role"]
    supports=selection["supports"]
    if (catalog.get("schema")!=1 or main not in catalog["main_roles"] or
            not isinstance(supports,list) or len(supports)!=2 or len(set(supports))!=2 or
            any(r not in catalog["support_roles"] for r in supports) or main in supports):
        raise ValueError("主C/辅助配队选择无效")
    item=catalog["main_roles"][main]
    main_row={"role_id":main,"profile":item} if isinstance(item,str) else dict(item)
    if main_row["role_id"] in supports:
        raise ValueError("主C不能重复选为辅助")
    cfg={"schema":2,"main_role":main_row["role_id"],"roles":[
        main_row,*({"role_id":r,"profile":catalog["support_roles"][r]} for r in supports)]}
    policy=load_json(home/"通用队伍决策.json")
    vision=load_json(home/"通用视觉识别.json")
    if (cfg.get("schema")!=2 or policy.get("schema")!=2 or vision.get("schema")!=2 or
            len(cfg["roles"])!=3):
        raise ValueError("配置版本或角色数量错误")
    models={}
    for row in cfg["roles"]:
        name=row["profile"]
        if Path(name).name!=name:
            raise ValueError("角色文件必须为文件名")
        profile=load_json(home/name)
        if row.get("variant"):
            profile=apply_role_variant(home,profile,row["variant"])
        role=RoleModel(profile)
        if row["role_id"]!=role.role_id or role.role_id in models:
            raise ValueError("角色 ID 不匹配或重复")
        models[role.role_id]=role
    order=tuple(models)
    if cfg["main_role"] not in models:
        raise ValueError("主C未定义")
    team=Team(order,cfg["main_role"],models,policy,vision)
    integer_fields=("scan_ms","identity_interval_ms","fresh_ms","identity_max_age_ms","confirm_timeout_ms",
                    "refresh_margin_ms","ring_guard_ms","return_wait_ms","ring_confirm_timeout_ms")
    if any(type(policy[k]) is not int or not 1<=policy[k]<=120000 for k in integer_fields):
        raise ValueError("通用时间配置错误")
    for model in models.values():
        if model.role_id in team.supports and (type(model.entry_ms()) is not int or not 0<=model.entry_ms()<=20000):
            raise ValueError("辅助入场等待错误")
        action_refs=[row["action"] for row in model.config.get("priority_rules",[])]
        action_refs.extend(model.special(k) for k in ("ring_open_action","ring_finish_action","normal_fallback_action") if model.special(k) is not None)
        action_refs.extend(model.special("ring_fixed_actions") or [])
        action_refs.extend(model.special("before_ring_open") or [])
        if any(a not in model.actions for a in action_refs):
            raise ValueError("角色动作引用缺失："+model.role_id)
        for action,definition in model.actions.items():
            for form in definition.get("forms",model.forms):
                if form not in model.forms: raise ValueError("动作形态未声明："+action)
                model.plan(action,form)
        if model.vision.get("scan_mode") not in ("continuous","on_switch"):
            raise ValueError("角色识别模式无效："+model.role_id)
    for role_id in team.supports:
        model=models[role_id]
        if not 1<=model.buff_ms<=120000:
            raise ValueError("辅助Buff配置缺失："+role_id)
    loop=policy["closed_loop"]
    for key in ("switch_total_timeout_ms","switch_confirm_min_ms","trigger_max_attempts"):
        if type(loop[key]) is not int or not 1<=loop[key]<=120000:
            raise ValueError("闭环配置错误："+key)
    if loop["trigger_max_attempts"]>20:
        raise ValueError("补触发次数配置超出范围")
    if loop["switch_confirm_min_ms"]>=loop["switch_total_timeout_ms"]:
        raise ValueError("单次确认等待不能超过总超时")
    for model in models.values():
        cfg=model.config
        if not isinstance(cfg["qte_triggers"],list) or not cfg["qte_triggers"]:
            raise ValueError("QTE条件未定义："+model.role_id)
        for rules in cfg["trigger_partitions"].values():
            for rule in rules:
                if rule["action"] not in model.actions or type(rule["priority"]) is not int:
                    raise ValueError("补触发动作配置错误："+model.role_id)
        if model.role_id in team.supports:
            delay=model.buff_rule["entry_estimate_delay_ms"]
            if type(delay) is not int or not 0<=delay<=20000 or cfg["entry_priority_action"] not in model.actions:
                raise ValueError("辅助入场配置错误："+model.role_id)
    ring=models[team.main].ring
    if ring.get("enabled",bool(ring)) and not 0<ring["finish_window_ms"]<ring["duration_ms"]<=120000:
        raise ValueError("星之环配置错误")
    return team


class Identity:
    """Confirm role identities from fresh vision, never assume their order."""
    def __init__(self, team):
        self.team=team
        self.generation=0
        self.front=None
        self.slots=(None,None)
        self.slot_confirmed=(False,False)
        self.valid=False
        self.observed_at=None
        self.predicted_at=None
        self.source="unknown"
        self.expected=None

    def predict(self,target,now):
        self.generation+=1
        self.front=target
        self.slots=(None,None)
        self.slot_confirmed=(False,False)
        self.source="predicted"
        self.valid=False
        self.observed_at=None
        self.expected=target
        self.predicted_at=now

    def observe(self, evidence, now):
        # evidence has already passed the matcher thresholds/margins.
        front=evidence.get("front")
        s=evidence.get("slots",(None,None))
        a,b=s
        known=tuple(x for x in (front,a,b) if x is not None)
        if len(set(known))!=len(known) or any(x not in self.team.models for x in known):
            self.valid=False
            self.source="conflict"
            return
        # Three selected identities/counts are known, NOT their slots.
        # Any two independent visible identities determine the third.
        if len(known)>=2:
            missing=next((r for r in self.team.order if r not in known),None)
            f,x,y=(v if v is not None else missing for v in (front,a,b))
            if f!=self.front or (x,y)!=self.slots:
                self.generation+=1
            self.front,self.slots=f,(x,y)
            self.slot_confirmed=(a is not None,b is not None)
            self.valid=True
            self.expected=None
            self.observed_at=now
            self.source="visual" if len(known)==3 else "corrected"
            return
        # Only refresh a previously confirmed same-front layout, never an
        # unconfirmed post-cut prediction. Conflicting evidence invalidates it.
        compatible=all(v is None or v==old for v,old in zip((front,a,b),(self.front,*self.slots)))
        if self.valid and compatible and front is not None:
            self.observed_at=now
        elif not compatible:
            self.valid=False
            self.source="conflict"
        return

    def trusted(self,now):
        return (self.valid and self.observed_at is not None and
                (now-self.observed_at)*1000<=self.team.policy["identity_max_age_ms"])


class Ring:
    """Monotonic software clock; special ultimate icon is independent evidence."""
    def __init__(self, cfg):
        self.enabled=cfg.get("enabled",bool(cfg))
        self.duration_ms=cfg.get("duration_ms",0)
        self.finish_window_ms=cfg.get("finish_window_ms",0)
        self.start=None
        self.confirmed=False
        self.unknown=False
        self.ignore_until=0
        self.open_failed=False
        self.uncertain_until=None

    def open(self,now):
        if not self.enabled:return
        self.start=now
        self.confirmed=False
        self.unknown=False
        self.open_failed=False
        self.uncertain_until=None

    def observe(self, special, now, ready=False, confirm_timeout_ms=3000):
        if not self.enabled or now<self.ignore_until:
            return
        if not ready:
            self.open_failed=False
        if special is True:
            if self.start is None:
                if self.uncertain_until is not None:
                    self.start=self.uncertain_until-self.duration_ms/1000
                    self.uncertain_until=None
                    self.unknown=False
                else:
                    self.unknown=True
            self.confirmed=True
            return
        if self.start is not None and not self.confirmed and (now-self.start)*1000>=confirm_timeout_ms:
            original=self.start
            self.clear(now)
            if ready:
                self.open_failed=True  # L still full: key did not visibly open; no spam.
            else:
                self.unknown=True       # Ambiguous; don't display 31.2 seconds as fact.
                self.uncertain_until=original+self.duration_ms/1000
            return
        if self.start is None and self.uncertain_until is not None:
            if now>=self.uncertain_until:
                self.clear(now)
            return
        if self.start is None:
            self.unknown=False
            self.confirmed=False

    def remaining_ms(self,now):
        return None if self.start is None else max(0,self.duration_ms-int((now-self.start)*1000))

    def phase(self,now):
        if not self.enabled:return "off"
        left=self.remaining_ms(now)
        if self.unknown:
            return "protect"
        if left is None or left<=0:
            return "off"
        return "finish" if left<=self.finish_window_ms else "protect"

    def clear(self,now,recovery_ms=0):
        self.start=None
        self.confirmed=False
        self.unknown=False
        self.ignore_until=now+recovery_ms/1000
        self.uncertain_until=None

    def expire(self,now,special=False):
        if self.start is not None and self.remaining_ms(now)<=0:
            self.clear(now)
            self.unknown=bool(special)


@dataclass(frozen=True)
class Job:
    kind: str
    role: str
    action: str | None
    form: str | None
    generation: int
    seq: int
    target: str | None=None
    slot: int | None=None
    qte_required: bool=False
    reason: str=""

    @property
    def label(self):
        return self.reason or self.kind


class SwitchTimeout(RuntimeError):
    pass


class Policy:
    """Single persistent target, independent of the current rear slot.
    All methods called under the runtime state lock.
    """
    def __init__(self, team):
        self.team=team
        self.done=set()
        self.started=None
        self.estimates={role:None for role in team.supports}
        self.pending_buffs={}
        self.target=None
        self.switch_started=None
        self.paused_at=None
        self.prep_tried=set()
        self.attempts=0
        self.entry_role=None
        self.entry_ready_at=0

    def refresh_due(self,now):
        self.tick_buffs(now)
        return any(role not in self.pending_buffs and (v is None or (v-now)*1000<=self.team.policy["refresh_margin_ms"])
                   for role,v in self.estimates.items())

    def tick_buffs(self,now):
        for role,when in list(self.pending_buffs.items()):
            if now>=when:
                self.estimates[role]=when+self.team.models[role].buff_ms/1000
                del self.pending_buffs[role]

    def start_round(self,now):
        if self.started is None:
            self.started=now
            self.done.clear()

    def reset_round(self):
        self.started=None
        self.done.clear()
        self.clear_target()
        self.entry_role=None

    def reset_battle(self):
        self.reset_round()
        self.estimates={role:None for role in self.team.supports}
        self.pending_buffs.clear()

    def clear_target(self):
        self.target=None
        self.switch_started=None
        self.paused_at=None
        self.prep_tried.clear()
        self.attempts=0

    def request_switch(self,target,now):
        if self.target is None:
            self.target=target
            self.switch_started=now
            self.prep_tried.clear()
            self.attempts=0

    def pause(self,now):
        if self.target is not None and self.paused_at is None:
            self.paused_at=now

    def resume(self,now):
        if self.paused_at is not None:
            self.switch_started+=now-self.paused_at
            self.paused_at=None

    def tick(self,now,paused=False):
        self.tick_buffs(now)
        if paused:
            self.pause(now)
            return
        self.resume(now)
        if self.target is not None and (now-self.switch_started)*1000>=self.team.policy["closed_loop"]["switch_total_timeout_ms"]:
            raise SwitchTimeout(f"切换目标 {self.target} 总超时，已尝试切换 {self.attempts} 次")

    def mark_prep(self,role,action):
        self.prep_tried.add((role,action))

    def arrive(self,role,now,already_waited=False):
        self.clear_target()
        if role in self.team.supports:
            self.start_round(now)
            # Do not pretend to distinguish QTE/ordinary or confirm a hit.
            delay=self.team.models[role].buff_rule["entry_estimate_delay_ms"]
            self.pending_buffs[role]=now+delay/1000
            self.entry_role=role
            self.entry_ready_at=now+(0 if already_waited else self.team.models[role].entry_ms()/1000)
        else:
            self.entry_role=None

    def complete_support(self,role,now):
        self.start_round(now)
        self.done.add(role)
        self.entry_role=None

    def refresh_ring(self,now):
        self.tick_buffs(now)
        for role,expiry in self.estimates.items():
            if expiry is not None and expiry>now and "ring_open" in self.team.models[role].buff_rule.get("refresh_only_on",[]):
                self.estimates[role]=now+self.team.models[role].buff_ms/1000

    def choose(self, obs, ident, ring, now, busy=False):
        p=self.team.policy
        if busy or not obs or not ident.trusted(now) or not obs.get("battle_valid",False):
            return None
        if (obs["generation"]!=ident.generation or (now-obs["captured_at"])*1000>p["fresh_ms"] or
                obs.get("front_detected")!=ident.front):
            return None
        front=ident.front
        model=self.team.models[front]
        skills=obs.get("skills",{})
        form=skills.get("form")
        def job(kind,action=None,target=None,slot=None,qte=False,reason=""):
            return Job(kind,front,action,form,ident.generation,obs["seq"],target,slot,qte,reason)
        phase=ring.phase(now)
        if phase!="off" and front!=self.team.main:
            # No fixed block is running when choose is called. Unexpected actual role
            # supersedes the old estimated ring state.
            ring.clear(now)
            phase="off"
        if phase!="off":
            if phase=="finish" and model.special("ring_finish_action") and (obs.get("special_ult") is True or not model.ring.get("finish_requires_special_ultimate",True)):
                return job("ring_finish",model.special("ring_finish_action"),reason="星环收尾终结技")
            action=model.choose(skills,protect=True)
            if not action:
                action=model.special("normal_fallback_action")
            if not action:
                return None
            left=ring.remaining_ms(now)
            if left is not None and phase!="finish" and left<=ring.finish_window_ms+model.duration(action,form)+p["ring_guard_ms"]:
                return None
            # In an estimated finish window without the special icon, wait for expiry;
            # unknown ring can still perform safe non-ultimate combat actions.
            if phase=="finish":
                return None
            return job("role",action,reason=f"{model.label}·{action}（星环）")
        if self.target==front:
            self.arrive(front,now)
        if self.target is None:
            if front in self.team.supports and front not in self.done:
                if self.entry_role!=front:
                    self.arrive(front,now)
                if now<self.entry_ready_at:
                    return None
                return job("support_here",model.special("entry_priority_action"),reason=f"{model.label}·上场优先动作")
            pending=[role for role in self.team.supports if role not in self.done]
            if front==self.team.main and self.started is not None and not pending:
                self.reset_round()
                pending=list(self.team.supports)
            want=self.started is not None or self.refresh_due(now)
            if want and pending:
                # Prefer available QTE, then longer configured Buff duration.
                def rank(role):
                    slot=ident.slots.index(role)+1 if role in ident.slots else None
                    hit=slot is not None and obs.get("qte",{}).get(str(slot),{}).get("hit") is True
                    return (hit,self.team.models[role].buff_ms)
                target=max(pending,key=rank)
                self.start_round(now)
                self.request_switch(target,now)
            elif front in self.team.supports:
                self.request_switch(self.team.main,now)
        if self.target is not None:
            if self.target not in ident.slots:
                return None
            target=self.target
            slot=ident.slots.index(target)+1
            qte=obs.get("qte",{}).get(str(slot),{}).get("hit") is True
            if qte:
                return job("switch",target=target,slot=slot,qte=True,reason=f"需切人·QTE槽{slot}→{self.team.models[target].label}")
            # Auxiliary probes are on demand: do not fall through to a normal cut
            # until a newly requested target has had one matching scan.
            if not model.scan_continuous and obs.get("trigger_scan_target")!=target:
                return None
            if len(self.prep_tried)<p["closed_loop"]["trigger_max_attempts"]:
                for action in model.trigger_candidates(self.team.models[target],skills):
                    if (front,action) not in self.prep_tried:
                        return job("trigger",action,reason=f"需切人·{model.label}·{action} 补触发")
            return job("switch",target=target,slot=slot,reason=f"需切人·普通槽{slot}→{self.team.models[target].label}")
        action=model.choose(skills)
        if ring.enabled and model.special("ring_open_action") and obs.get("ring_ready") is True and not ring.open_failed and action not in model.config.get("before_ring_open",[]):
            return job("ring_open",model.special("ring_open_action"),reason="星之环固定动作块" if model.special("ring_fixed_actions") else "星之环开启")
        action=action or model.special("normal_fallback_action")
        return job("role",action,reason=f"{model.label}·{action}") if action else None
