"""Native Maa adapter and reusable action executor. Runtime owns shared state. """
from __future__ import annotations
import threading
import time
import queue

PREFIX="薇塔单测-"
KEY_NODES={"attack":"攻击","weapon":"武器","ultimate":"必杀","ring":"开环",
           "down":"按住攻击","up":"松开攻击","slot1":"三角色-切1","slot2":"三角色-切2"}
KEY_SPECS={"attack":("ClickKey",74),"weapon":("ClickKey",85),"ultimate":("ClickKey",73),
           "ring":("ClickKey",76),"down":("KeyDown",74),"up":("KeyUp",74),
           "slot1":("ClickKey",49),"slot2":("ClickKey",50)}


class Stopped(Exception):
    pass


class Rejected(Exception):
    pass


class WindowChanged(RuntimeError):
    pass


class Native:
    """Serialize each native call, never keep the mutex over action sleeps."""
    def __init__(self,context,stop,game_window):
        self.context=context
        self.controller=context.tasker.controller
        self.stop=stop
        self.game_window=game_window
        self.lock=threading.Lock()
        self.hwnd=self.call(game_window,self.controller)

    def call(self,fn,*args,cleanup=False):
        while cleanup or not self.stop.is_set():
            if self.lock.acquire(timeout=.025):
                try:
                    if self.stop.is_set() and not cleanup:
                        raise Stopped()
                    return fn(*args)
                finally:
                    self.lock.release()
        raise Stopped()

    def run_recognition(self,node,frame):
        return self.call(self.context.run_recognition,node,frame)

    def task_stopping(self):
        # Polling a native stop flag need not wait behind a pending recognition.
        if not self.lock.acquire(blocking=False):
            return False
        try:
            return bool(self.context.tasker.stopping)
        finally:
            self.lock.release()

    def preflight(self,vision,trace=None):
        trace=trace or (lambda msg:None)
        trace(f"预检 hwnd={self.hwnd!r}")
        if self.hwnd is None:
            raise ValueError("未验证崩坏3桌面游戏窗口")
        thresholds={}
        for key,node in vision["qte_nodes"].items():
            trace(f"QTE 节点预检 slot={key} node={node}")
            n=self.call(self.context.get_node_data,node)
            if not isinstance(n,dict):
                raise ValueError("缺少QTE节点或类型不符："+node)
            r=n["recognition"]
            raw=r["param"].get("threshold")
            if not n.get("enabled",True) or r["type"]!="TemplateMatch" or not r["param"].get("template"):
                raise ValueError("缺少可用 QTE 标定："+node)
            thresholds[key]=(raw[0] if isinstance(raw,list) and raw and all(x==raw[0] for x in raw)
                             else raw if type(raw) in (int,float) else None)
            trace(f"QTE 节点通过 slot={key} threshold={raw!r} type={r.get('type')!r}")
        for op,(kind,key) in KEY_SPECS.items():
            node=PREFIX+KEY_NODES[op]
            trace(f"动作节点预检 op={op} node={node}")
            n=self.call(self.context.get_node_data,node)
            if not isinstance(n,dict):
                raise ValueError("缺少动作节点或类型不符："+node)
            a=n["action"]
            trace(f"动作节点实际 op={op} type={a.get('type')!r} key={a.get('param',{}).get('key')!r} pre={n.get('pre_delay')!r} post={n.get('post_delay')!r} repeat={n.get('repeat')!r}")
            if (a["type"]!=kind or a["param"]["key"] not in (key,[key]) or
                not n.get("enabled",True) or n.get("pre_delay",0)!=0 or
                n.get("post_delay",0)!=0 or n.get("repeat",1)!=1):
                raise ValueError("按键节点配置不符："+op)
        return thresholds

    def capture(self):
        if self.call(self.game_window,self.controller)!=self.hwnd:
            raise WindowChanged("游戏窗口已变更")
        job=self.call(self.controller.post_screencap)
        deadline=time.monotonic()+.65
        while not self.stop.is_set() and time.monotonic()<deadline:
            if self.call(lambda:job.done):
                f=self.call(job.get) if self.call(lambda:job.succeeded) else None
                if getattr(f,"ndim",None)==3 and f.shape[:2]==(720,1280) and f.shape[2] in (3,4) and f.dtype.name=="uint8":
                    return f
                return None
            self.stop.wait(.012)
        return None

    def send(self,op,cleanup=False,guard=None):
        def run():
            if guard is not None and not guard():
                raise Rejected("输入前状态已变化")
            if self.game_window(self.controller)!=self.hwnd:
                return False
            result=self.context.run_action(PREFIX+KEY_NODES[op])
            return bool(result and result.success)
        return self.call(run,cleanup=cleanup)


class ActionExecutor:
    """Execution methods; the runtime supplies synchronized context and HUD timeline."""
    def wait(self,ms):
        if self.stop.wait(ms/1000):
            raise Stopped()

    def input(self,op,cleanup=False,job=None):
        def guard():
            with self.cv:
                now=time.monotonic()
                if self.stop.is_set() or self.menu_active():
                    return False
                return self.still_allowed(job,now) if job is not None else True
        if not self.native.send(op,cleanup,None if cleanup else guard):
            raise RuntimeError("按键投递不成功："+op)

    def release(self):
        if self.held:
            try:
                self.input("up",cleanup=True)
                self.held=False
            except Exception as exc:
                self.log("J松开未确认，请手动按下松开："+str(exc))
                return False
        return True

    def step(self,step,job,first=False,fixed_ring=False):
        if step.op=="wait_visual":
            cfg=self.team.models[job.role].vision["action_detectors"][step.detector]
            started=time.monotonic()
            self.timeline_anchor()
            hit_at=self.wait_for_visual(job.role,started,cfg,step.detector)
            self.resize_current_wait(max(0,round((hit_at-started)*1000))+step.ms)
            self.wait(step.ms)
            return
        if step.op=="wait":
            self.timeline_anchor()
            self.wait(step.ms)
            return
        if step.op=="hold_attack":
            self.held=True
            try:
                self.input("down",job=job if first else None)
                self.timeline_anchor()
                self.wait(step.ms)
            except Rejected:
                self.held=False  # Guard rejected before any physical input.
                raise
            finally:
                if not self.release() and not self.stop.is_set():
                    raise RuntimeError("长按攻击未能释放")
            return
        self.input(step.op,job=job if first else None)
        now=time.monotonic()
        if step.op=="ring":
            sync=self.team.models[job.role].special("ring_entry_sync") if fixed_ring else None
            with self.cv:
                self.ring.open(now)
                if fixed_ring and not (sync and sync.get("enabled")):
                    # Backward compatible with existing profiles without a gate.
                    self.policy.refresh_ring(now)
                    self.ring_refreshed_for=now
            if sync and sync.get("enabled"):
                self.timeline_anchor()
                self.log("L已投递，等待星环专用平A图标")
                try:
                    hit_at=self.wait_ring_entry(job.role,now,sync)
                except Rejected:
                    with self.cv:
                        self.ring.clear(time.monotonic())
                        self.ring.open_failed=True
                    raise
                with self.cv:
                    self.ring.confirmed=True
                    # Keep the original L-based estimated Buff clock, but only
                    # commit the refresh when opening has visual evidence.
                    self.policy.refresh_ring(now)
                    self.ring_refreshed_for=now
                elapsed_ms=max(0,round((hit_at-now)*1000))
                self.resize_ring_open_timeline(elapsed_ms+step.ms)
                self.log(f"星环平A已确认，L后等待={elapsed_ms}ms；再延迟 {step.ms}ms")
                self.wait(step.ms)
                return
            if fixed_ring:
                self.log("L已投递，软件估算星环开启/已有Buff刷新（未视觉确认）")
        if step.op=="ultimate" and (job.kind=="ring_finish" or fixed_ring) and self.team.models[job.role].ring.get("ultimate_ends_ring",True):
            with self.cv:
                self.ring.clear(now,step.ms)
        self.timeline_anchor()
        self.wait(step.ms)

    def wait_ring_entry(self,role,sent_at,cfg):
        return self.wait_for_visual(role,sent_at,cfg)

    def wait_for_visual(self,role,sent_at,cfg,detector=None):
        # All action gates use the existing recognition thread and fresh-frame guard.
        deadline=sent_at+cfg["timeout_ms"]/1000
        with self.cv:
            self.ring_entry_request=(role,sent_at,detector) if detector else (role,sent_at)
            self.cv.notify_all()
            try:
                while not self.stop.is_set():
                    if self.menu_active():
                        raise Rejected("识别等待中进入非战斗界面" if detector else "开环动画等待中进入非战斗界面")
                    now=time.monotonic()
                    obs=self.observation
                    row=obs.get("ring_entry") if obs else None
                    if (row and row.get("role")==role and row.get("detector")==detector and row.get("hit") is True and
                            obs["captured_at"]>=sent_at and
                            (now-obs["captured_at"])*1000<=self.team.policy["fresh_ms"] and
                            obs["generation"]==self.identity.generation and
                            obs.get("front_detected") in (None,role)):
                        self.log(f"{detector or '星环按钮'}匹配 score={row.get('score')} white={row.get('white_fraction')} offset={row.get('offset')}")
                        return now
                    left=deadline-now
                    if left<=0:
                        raise Rejected(f"{detector}识别超时，取消当前动作块并刷新状态" if detector else "星环专用平A识别超时，取消本轮星环连招并刷新状态")
                    self.cv.wait(min(.05,left))
                raise Stopped()
            finally:
                self.ring_entry_request=None
                self.force_identity=True
                self.cv.notify_all()

    def verify_switch(self,target,wait_ms):
        # One key, mandatory settling time, then fresh identity confirmation.
        # A failed confirmation is recoverable: the target remains pending.
        self.wait(wait_ms)
        entry_end=time.monotonic()
        deadline=entry_end+self.team.policy["confirm_timeout_ms"]/1000
        with self.cv:
            if self.policy.switch_started is not None:
                deadline=min(deadline,self.policy.switch_started+self.team.policy["closed_loop"]["switch_total_timeout_ms"]/1000)
            self.force_identity=True
            self.cv.notify_all()
            while not self.stop.is_set():
                if self.menu_active():
                    return False
                obs=self.observation
                now=time.monotonic()
                if (self.usable(obs,now) and obs.get("battle_valid") and obs["captured_at"]>=entry_end and
                    self.identity.trusted(now) and self.identity.observed_at>=entry_end and
                    obs.get("front_detected")==target and self.identity.front==target):
                    return True
                left=deadline-now
                if left<=0:
                    return False
                self.cv.wait(min(.05,left))
        raise Stopped()

    def switch(self,job):
        self.input("slot"+str(job.slot),job=job)
        switched=time.monotonic()
        with self.cv:
            self.policy.attempts+=1
            self.identity.predict(job.target,switched)
            self.qte_hybrid.reset(None)
            self.observation=None
            self.frame=None
            self.force_identity=True
            self.boundary=switched
            self.cv.notify_all()
        target=self.team.models[job.target]
        wait_ms=max(self.team.policy["closed_loop"]["switch_confirm_min_ms"],
                    target.entry_ms() if job.target in self.team.supports else self.team.policy["return_wait_ms"])
        confirmed=self.verify_switch(job.target,wait_ms)
        with self.cv:
            if confirmed and self.policy.target==job.target:
                self.policy.arrive(job.target,time.monotonic(),already_waited=True)
                self.log("切换确认成功："+job.target+"；重新决策")
            else:
                self.force_identity=True
                self.log("切换尚未确认："+job.target+"；保留需切人目标，刷新状态重试")
        return confirmed

    def recovery_config(self,role):
        configs=getattr(self.vision,"adaptive_configs",None)
        return configs.get(role) if configs is not None else getattr(self.vision,"adaptive_cfg",None)

    def begin_weapon_recovery(self,job,plan,action_started=None):
        cfg=self.recovery_config(job.role)
        if (cfg is None or job.kind not in ("role","trigger") or job.action!=cfg["action"] or
                job.form not in cfg.get("forms",[None]) or len(plan)<2 or
                plan[cfg["before_step_index"]].op!="hold_attack" or plan[cfg["wait_step_index"]].op!="wait" or
                cfg["recover_ms"]<=plan[cfg["wait_step_index"]].ms):
            return False
        now=time.monotonic()
        with self.cv:
            if (self.fixed_ring_busy or self.ring.phase(now)!="off" or
                    self.identity.generation!=job.generation or self.identity.front!=job.role):
                return False
            self._weapon_recovery=dict(cfg=cfg,role=job.role,generation=self.identity.generation,
                start=now,release=None,last_seq=-1,gold=False,confirmed=False,resolved=False,invalid=False,metrics=None)
            # Only recent, same-role evidence directly before this final J hold.
            obs=self.observation
            if (obs is not None and (action_started is None or obs["captured_at"]>=action_started)
                    and now-obs["captured_at"]<=min(.3,self.team.policy["fresh_ms"]/1000)):
                self.observe_weapon_recovery(obs,now,initial=True)
        return True

    def observe_weapon_recovery(self,obs,now,initial=False):
        # CV held by vision producer or action setup. Never perform IO here.
        w=self._weapon_recovery
        if w is None or w["invalid"] or w["resolved"]:
            return
        captured=obs.get("captured_at")
        seq=obs.get("seq")
        if type(seq) is not int or captured is None or seq<=w["last_seq"]:
            return
        if obs.get("generation")!=w["generation"] or self.identity.generation!=w["generation"]:
            w["invalid"]=True
            return
        if obs.get("front_detected") not in (None,w["role"]) or self.identity.front!=w["role"]:
            w["invalid"]=True
            return
        if self.ring.phase(now)!="off" or self.fixed_ring_busy:
            w["invalid"]=True
            return
        if (not initial and captured<w["start"]) or now-captured>self.team.policy["fresh_ms"]/1000:
            return
        w["last_seq"]=seq
        if (not self.identity.trusted(now) or not obs.get("battle_valid") or
                obs.get("front_detected")!=w["role"]):
            return
        skill=obs.get("skills",{})
        cfg=w["cfg"]
        if skill.get("form") is not None and skill.get("form") not in cfg.get("forms",[None]):
            w["invalid"]=True
            return
        if skill.get("form") not in cfg.get("forms",[None]):
            return
        probe=skill.get("probes",{}).get(cfg["before_probe"],{})
        gold=skill.get(cfg["before_state"]) is True and probe.get("hit") is True and (probe.get(cfg["before_metric"]) or 0)>=cfg["before_minimum"]
        if w["release"] is None:
            if gold:
                w["gold"]=True
                w["gold_seq"]=seq
            return
        elapsed=(captured-w["release"])*1000
        cfg=w["cfg"]
        if elapsed<cfg["probe_after_release_ms"] or elapsed>cfg["probe_window_ms"]:
            return
        metrics=obs.get("branch_non_gold")
        if isinstance(metrics,dict):
            w["metrics"]=dict(metrics)
        non_gold=isinstance(metrics,dict) and metrics.get("visible") is True
        # Exactly the first valid visible bar sample in the window resolves the
        # check. Capture failures and occluded/ambiguous frames may be skipped.
        if gold or non_gold:
            w["resolved"]=True
            if w["gold"] and not gold and non_gold:
                w["confirmed"]=True
                w["non_gold_seq"]=seq

    def extend_weapon_timeline(self,extra_ms,recovery_ref=None):
        # Keep the original action id/index and accepted key spans. Replace only
        # the last planned grey recovery span so HUD rescales without new schema.
        tl=self.hud_timeline
        if tl is None or tl["index"]!=len(tl["ends"])-1:
            return
        last=tl["spans"][-1]
        if last["kind"]!="wait":
            return
        tl["spans"]=(*tl["spans"][:-1],dict(last,end_ms=last["end_ms"]+extra_ms))
        a,b=tl["ends"][-1]
        tl["ends"]=(*tl["ends"][:-1],(a,b+extra_ms))
        tl["total_ms"]+=extra_ms
        if recovery_ref:
            tl["refs"]=(*tl["refs"][:-1],recovery_ref)
        # Same action and step, but force a new publication even with no fresh frame.
        self._hud_signature=None

    def adaptive_weapon_wait(self,step):
        release=time.monotonic()
        deadline=release+step.ms/1000
        extended=False
        self.timeline_anchor()
        while not self.stop.is_set():
            with self.cv:
                w=self._weapon_recovery
                if w is None:
                    self.cv.wait(max(0,min(.05,deadline-time.monotonic())))
                    if time.monotonic()>=deadline:
                        return
                    continue
                if w["release"] is None:
                    w["release"]=release
                now=time.monotonic()
                if w["confirmed"] and not extended:
                    if (self.identity.generation!=w["generation"] or self.identity.front!=w["role"] or
                            self.ring.phase(now)!="off"):
                        w["invalid"]=True
                if w["confirmed"] and not extended and not w["invalid"]:
                    extra=w["cfg"]["recover_ms"]-step.ms
                    if extra>0:
                        deadline=release+w["cfg"]["recover_ms"]/1000
                        self.extend_weapon_timeline(extra,w["cfg"]["recovery_ref"])
                        extended=True
                left=deadline-now
                if left<=0:
                    outcome=("确认金→可见非金，恢复延长" if extended else "未确认消耗，保持原恢复")
                    metrics=w["metrics"]
                    gold=w.get("gold_seq")
                    consumed=w.get("non_gold_seq")
                    break
                self.cv.wait(min(.05,left))
        if self.stop.is_set():
            raise Stopped()
        # A single diagnostic after the action, never per frame.
        self.log(f"武器后恢复：{outcome} gold_seq={gold} non_gold_seq={consumed} recover_ms={round((deadline-release)*1000)} non_gold={metrics}")

    def execute_fixed_ring(self,job,model):
        names=model.special("ring_fixed_actions")
        form=model.special("ring_fixed_form")
        plans=[(name,model.plan(name,form)) for name in names]
        all_steps=[step for _,seq in plans for step in seq]
        if [s.op for s in all_steps].count("ring")!=1 or all_steps[0].op!="ring":
            raise ValueError("星环固定块必须以唯一开环开始")
        if model.ring.get("require_final_ultimate",False) and (
                [s.op for s in all_steps].count("ultimate")!=1 or all_steps[-1].op!="ultimate"):
            raise ValueError("该角色星环固定块必须以唯一终结技结束")
        before_ult=sum(x.ms for x in all_steps[:-1])
        sync=model.special("ring_entry_sync")
        gated=bool(sync and sync.get("enabled"))
        self.log(f"星环固定动作块预计{'（不含动态识别等待）' if gated else ''} 必杀前={before_ult}ms 含收尾={sum(x.ms for x in all_steps)}ms")
        if before_ult>=self.ring.duration_ms:
            self.log("提示：预计时序超过星环标称时长；仍按指定固定块执行")
        # Busy is already reserved by the scheduler. Protect only the estimated
        # ring clock from asynchronous visual correction, not the sensing thread.
        with self.cv:
            self.fixed_ring_busy=True
        try:
            for i,(name,seq) in enumerate(plans):
                self.log(f"星环固定块 {i+1}/{len(plans)} {name} 预计={sum(x.ms for x in seq)}ms")
                display_seq=seq
                if gated and i==0:
                    # Old calibrated opening duration is a display estimate only.
                    display_seq=(type(seq[0])("ring",model.ring["open_recover_ms"],seq[0].ref),*seq[1:])
                self.timeline_begin(name,display_seq)
                try:
                    for j,step in enumerate(seq):
                        self.timeline_step(j)
                        self.step(step,job,first=(i==0 and j==0),fixed_ring=True)
                finally:
                    self.timeline_end()
        finally:
            with self.cv:
                self.fixed_ring_busy=False
                self.cv.notify_all()
        self.log("星环固定动作块全部完成")

    def execute(self,job):
        if job.target is not None:
            self.switch(job)
            return
        role=job.role
        with self.cv:
            scene_epoch=self.scene_epoch
        model=self.team.models[role]
        if job.kind=="ring_open" and model.special("ring_fixed_actions"):
            self.execute_fixed_ring(job,model)
            return
        plan=model.plan(job.action,job.form)
        action_started=time.monotonic()
        self.timeline_begin(job.action,plan)
        try:
            for i,step in enumerate(plan):
                # Switch jobs already returned above. Each new action begins with
                # its own fresh identity/skill guard; later keys keep menu safety.
                self.timeline_step(i)
                cfg=self.recovery_config(job.role)
                if cfg and i==cfg["before_step_index"]%len(plan):
                    self.begin_weapon_recovery(job,plan,action_started)
                if cfg and i==cfg["wait_step_index"]%len(plan) and self._weapon_recovery is not None:
                    self.adaptive_weapon_wait(step)
                else:
                    self.step(step,job,first=(i==0))
        finally:
            with self.cv:self._weapon_recovery=None
            self.timeline_end()
        completed=time.monotonic()
        with self.cv:
            if scene_epoch!=self.scene_epoch or self.menu_active():
                return
            if job.kind=="support_here":
                self.policy.complete_support(role,completed)
            elif job.kind=="trigger":
                self.policy.mark_prep(role,job.action)

    def executor_loop(self):
        try:
            while not self.stop.is_set():
                try:
                    job=self.jobs.get(timeout=.05)
                except queue.Empty:
                    continue
                try:
                    with self.cv:
                        permitted=not self.stop.is_set() and self.still_allowed(job,time.monotonic())
                    if permitted:
                        self.log("开始 "+job.label)
                        self.execute(job)
                        self.log("动作块结束 "+job.label)
                    else:
                        self.log("丢弃过期/冲突决策 "+job.label)
                except Rejected as exc:
                    self.log("输入前丢弃过期决策 "+job.label+"："+str(exc))
                finally:
                    self.release()
                    with self.cv:
                        self.busy=False
                        self.action=None
                        self.boundary=time.monotonic()
                        self.cv.notify_all()
                    self.jobs.task_done()
        except Stopped:
            pass
        except Exception as exc:
            self.fail("动作线程",exc)
        finally:
            self.release()
            # A stop before picking a queued job must also clear the reservation.
            with self.cv:
                self.busy=False
                self.action=None
                self.cv.notify_all()

