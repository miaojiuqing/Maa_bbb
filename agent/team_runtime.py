"""Three-thread battle runtime. Decision thread is the custom-action caller.
Vision has one shared frame, action thread alone sends keys, Maa calls serialized.
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
from math import isfinite
import json
import queue
import threading
import time
import traceback
import numpy as np
from PIL import Image
if __name__=="_maa_bbb_team_runtime":
    from _maa_bbb_team_core import Identity, Ring, Policy, read_team
else:
    from agent.team_core import Identity, Ring, Policy, read_team

# Explicit modules for Maa's embedded loader.
if __name__=="_maa_bbb_team_runtime":
    from _maa_bbb_team_vision import Vision, QteHybrid, LocalTemplate, ReadyIcon, BranchNonGold, RingEntryIcon, best_candidate
    from _maa_bbb_action_executor import ActionExecutor, Native, Stopped, Rejected, WindowChanged, PREFIX, KEY_NODES, KEY_SPECS
else:
    from agent.team_vision import Vision, QteHybrid, LocalTemplate, ReadyIcon, BranchNonGold, RingEntryIcon, best_candidate
    from agent.team_action_executor import ActionExecutor, Native, Stopped, Rejected, WindowChanged, PREFIX, KEY_NODES, KEY_SPECS


class Runtime(ActionExecutor):
    def __init__(self,root,team,native,vision,key_states,hud=None):
        self.root=root
        self.team=team
        self.native=native
        self.vision=vision
        self.key_states=key_states
        self.hud=hud
        self.stop=native.stop
        self.cv=threading.Condition(threading.RLock())
        self.jobs=queue.Queue(maxsize=1)
        self.identity=Identity(team)
        self.qte_hybrid=QteHybrid(team.vision.get("qte_hybrid"))
        self.ring=Ring(team.models[team.main].ring)
        self.policy=Policy(team)
        self.observation=None
        self.frame=None
        self.scene_state="unknown"
        self.scene_epoch=0
        self.seq=0
        self.busy=False
        self.action=None
        self.decision=None
        self.boundary=0.0
        self.last_identity_scan=0.0
        self.force_identity=True
        self.hotkey_stop=False
        self.hud_stop_requested=None
        self.error=None
        self.sample_requested_at=None
        self.held=False
        self.ring_refreshed_for=None
        self.fixed_ring_busy=False
        self.ring_entry_request=None
        self.hud_timeline=None
        self._weapon_recovery=None
        self.hud_timeline_seq=0
        self._hud_signature=None
        self._hud_last_submit=float("-inf")
        self.last_log_sig=None
        self.output=root/"debug"/"vita-team-open"
        self.log_lock=threading.Lock()

    def log(self,msg):
        line=f"{datetime.now().isoformat(timespec='milliseconds')} {msg}"
        with self.log_lock:
            try:
                self.output.mkdir(parents=True,exist_ok=True)
                file=self.output/"status.log"
                with file.open("w" if file.exists() and file.stat().st_size>1024000 else "a",encoding="utf-8") as f:
                    f.write(line+"\n")
            except OSError:
                print(line,flush=True)

    def fail(self,where,exc):
        self.log(f"{where} 失败：{type(exc).__name__}: {exc}\n{traceback.format_exc()}")
        with self.cv:
            self.error=f"{where}: {exc}"
            self.stop.set()
            self.cv.notify_all()

    def observe_scene(self,obs,now):
        scene=obs.get("scene","battle" if obs.get("battle_valid") else "unknown")
        if scene in ("pause","rank","prepare","team"):
            if scene!=self.scene_state:
                self.scene_epoch+=1
                self.identity.generation+=1
                self.identity.valid=False
                self.identity.observed_at=None
                self.identity.source="unknown"
                self.force_identity=True
                self.qte_hybrid.reset(None)
                if scene!="pause":
                    self.policy.reset_battle()
                    self.ring.clear(now)
                    self.ring_refreshed_for=None
                self.log("识别非战斗界面："+scene+"；停止战斗输入，等待恢复")
            self.scene_state=scene
            self.policy.pause(now)
            return
        if scene=="battle":
            if self.scene_state in ("rank","prepare","team"):
                # Discard any old in-flight block bookkeeping once more.
                self.policy.reset_battle()
                self.ring.clear(now)
                self.ring_refreshed_for=None
            if self.scene_state in ("pause","rank","prepare","team"):
                self.policy.resume(now)
                self.force_identity=True
                self.log("恢复战斗界面，重新识别角色")
            self.scene_state="battle"
        # Unknown view after a known menu remains paused until fresh combat.

    def menu_active(self):
        return self.scene_state in ("pause","rank","prepare","team")

    def vision_loop(self):
        try:
            while not self.stop.is_set():
                begin=time.monotonic()
                with self.cv:
                    generation=self.identity.generation
                    expected=self.identity.front
                    target=self.policy.target
                    ring_request=self.ring_entry_request
                    entry_role=((ring_request[0],ring_request[2]) if len(ring_request)==3 else ring_request[0]) if ring_request and begin>=ring_request[1] else None
                    expected_slots=self.identity.slots
                    latched_slots=()
                    if self.observation is not None:
                        qte=self.current_qte(self.observation,begin).get("qte",{})
                        latched_slots=tuple(i for i in (1,2) if qte.get(str(i),{}).get("hit") is True)
                    check=self.force_identity or (begin-self.last_identity_scan)*1000>=self.team.policy["identity_interval_ms"]
                try:
                    frame=self.native.capture()
                except WindowChanged:
                    raise
                except (TypeError,ValueError,IndexError,AttributeError,RuntimeError,OSError) as exc:
                    self.log("截图失败，下一帧重试："+str(exc))
                    frame=None
                captured=time.monotonic()
                if frame is None:
                    with self.cv:
                        self.qte_hybrid.miss()
                        self.observation=None
                        self.frame=None
                        self.force_identity=True
                        self.cv.notify_all()
                else:
                    try:
                        obs=self.vision.sense(frame,expected,check,target,expected_slots,latched_slots,entry_role)
                    except (TypeError,ValueError,IndexError,AttributeError,RuntimeError,OSError) as exc:
                        # Transient per-frame recognition failure; do not publish stale data.
                        self.log("单帧视觉识别失败，下一帧重试："+str(exc))
                        with self.cv:
                            self.observation=None
                            self.frame=None
                            self.force_identity=True
                            self.qte_hybrid.miss()
                            self.cv.notify_all()
                        self.stop.wait(self.team.policy["scan_ms"]/1000)
                        continue
                    with self.cv:
                        # A switch accepted since capture began invalidates this entire packet.
                        if generation==self.identity.generation:
                            self.observe_scene(obs,captured)
                            if obs["identity"] is not None and begin>=self.boundary:
                                self.identity.observe(obs["identity"],begin)
                                self.last_identity_scan=begin
                                self.force_identity=not self.identity.valid
                            if (not self.fixed_ring_busy and self.identity.front==self.team.main and
                                    obs["front_detected"]==self.team.main):
                                self.ring.expire(begin,obs.get("special_visible",False))
                                self.ring.observe(obs.get("special_visible"),begin,obs.get("ring_ready",False),
                                                  self.team.policy["ring_confirm_timeout_ms"])
                                if (self.ring.confirmed and self.ring.start is not None and
                                        self.ring_refreshed_for!=self.ring.start):
                                    self.policy.refresh_ring(self.ring.start)
                                    self.ring_refreshed_for=self.ring.start
                            self.seq+=1
                            # Only count accepted real captures, bound to the current
                            # confirmed mapping. Identity change cannot inherit old holds.
                            trusted=self.identity.trusted(captured)
                            conflicting=(self.identity.source=="conflict" or
                                         (obs.get("front_detected") is not None and
                                          obs["front_detected"]!=self.identity.front))
                            key=(self.identity.generation,self.identity.front,self.identity.slots) if trusted and not conflicting else None
                            obs["qte"]=self.qte_hybrid.observe(obs["qte"],self.seq,captured,key,
                                                              valid=bool(obs.get("battle_valid")))
                            obs.update(captured_at=begin,seq=self.seq,generation=self.identity.generation,
                                       front=self.identity.front,slots=list(self.identity.slots),identity_source=self.identity.source,
                                       identity_trusted=self.identity.trusted(time.monotonic()))
                            self.observe_weapon_recovery(obs,time.monotonic())
                            self.observation=obs
                            self.frame=frame.copy()
                            self.cv.notify_all()
                self.stop.wait(max(0,self.team.policy["scan_ms"]/1000-(time.monotonic()-begin)))
        except Stopped:
            pass
        except Exception as exc:
            self.fail("视觉线程",exc)

    def usable(self,obs,now):
        return (obs is not None and obs["captured_at"]>=self.boundary and
                obs["generation"]==self.identity.generation and
                (now-obs["captured_at"])*1000<=self.team.policy["fresh_ms"])

    def current_qte(self,obs,now):
        # Re-evaluate expiry at decision/guard/HUD time, not just capture time.
        if obs is None:
            return obs
        result=dict(obs)
        result["qte"]=self.qte_hybrid.view(obs.get("qte",{}),now)
        return result

    def still_allowed(self,job,now):
        obs=self.current_qte(self.observation,now)
        if self.menu_active() or not self.usable(obs,now) or not self.identity.trusted(now) or not obs.get("battle_valid"):
            return False
        if (job.generation!=self.identity.generation or job.role!=self.identity.front or obs["seq"]<job.seq or
                obs.get("front_detected")!=job.role):
            return False
        phase=self.ring.phase(now)
        if job.target is not None:
            if phase!="off" or self.policy.target!=job.target or self.identity.slots[job.slot-1]!=job.target:
                return False
            if job.qte_required and obs.get("qte",{}).get(str(job.slot),{}).get("hit") is not True:
                return False
        if job.kind=="ring_open" and (phase!="off" or self.ring.open_failed or obs.get("ring_ready") is not True):
            return False
        if job.kind=="ring_finish" and (phase!="finish" or (self.team.models[job.role].ring.get("finish_requires_special_ultimate",True) and obs.get("special_ult") is not True)):
            return False
        if job.kind=="trigger":
            target=self.policy.target
            model=self.team.models[job.role]
            if target not in self.identity.slots or phase!="off":
                return False
            slot=self.identity.slots.index(target)+1
            if obs.get("qte",{}).get(str(slot),{}).get("hit") is True:
                return False
            if not model.scan_continuous and obs.get("trigger_scan_target")!=target:
                return False
            if job.action not in model.trigger_candidates(self.team.models[target],obs["skills"]):
                return False
        if job.kind=="role":
            skills=obs["skills"]
            model=self.team.models[job.role]
            if skills.get("form")!=job.form or (model.choose(skills,phase=="protect") or model.special("normal_fallback_action"))!=job.action:
                return False
            if phase=="finish":
                return False
            if phase=="protect":
                left=self.ring.remaining_ms(now)
                if left is not None and left<=self.ring.finish_window_ms+model.duration(job.action,job.form)+self.team.policy["ring_guard_ms"]:
                    return False
        return True

    def timeline_begin(self,name,seq):
        # Display only. Build a bounded immutable nominal plan outside the lock.
        if self.hud is None:
            return
        try:
            spans=[]
            ends=[]
            offset=0
            keys={"attack":"J","weapon":"U","ultimate":"I","ring":"L","hold_attack":"J"}
            if len(seq)>256:
                return
            for i,step in enumerate(seq):
                end=offset+step.ms
                if step.op=="hold_attack":
                    spans.append({"kind":"hold","key":"J","start_ms":offset,"end_ms":end})
                elif step.op in ("wait","wait_visual"):
                    spans.append({"kind":"wait","start_ms":offset,"end_ms":end})
                else:
                    spans.append({"kind":"tap","key":keys[step.op],"start_ms":offset,"end_ms":offset})
                    if step.ms:
                        spans.append({"kind":"wait","start_ms":offset,"end_ms":end})
                ends.append((offset,end))
                offset=end
            with self.cv:
                self.hud_timeline_seq+=1
                self.hud_timeline={"id":self.hud_timeline_seq,"action":name,"spans":tuple(spans),
                                   "total_ms":offset,"ends":tuple(ends),"refs":tuple(step.ref or step.op for step in seq),"index":None,"anchor":None}
        except Exception:
            # Optional HUD data must not alter battle execution.
            self.hud_timeline=None

    def resize_ring_open_timeline(self,actual_ms):
        # Opening is the first step in the self-contained action block.
        # Resize its nominal wait to the real visual wait + post-detect delay
        # and shift the following spans without changing their durations.
        with self.cv:
            value=self.hud_timeline
            if not value or not value["ends"] or value["index"]!=0:
                return
            start,old_end=value["ends"][0]
            if start!=0 or old_end<=0:
                return
            delta=actual_ms-old_end
            value["ends"]=((0,actual_ms),)+tuple((a+delta,b+delta) for a,b in value["ends"][1:])
            spans=[]
            for span in value["spans"]:
                row=dict(span)
                a,b=row["start_ms"],row["end_ms"]
                if a==0 and b==old_end and row["kind"]=="wait":
                    row["end_ms"]=actual_ms
                elif a>=old_end:
                    row["start_ms"],row["end_ms"]=a+delta,b+delta
                spans.append(row)
            value["spans"]=tuple(spans)
            value["total_ms"]+=delta

    def resize_current_wait(self,actual_ms):
        """Resize a generic visual wait while preserving later span durations."""
        with self.cv:
            value=self.hud_timeline
            if not value or value["index"] is None:return
            index=value["index"]
            start,end=value["ends"][index]
            delta=actual_ms-(end-start)
            if not delta:return
            ends=list(value["ends"]);ends[index]=(start,start+actual_ms)
            ends[index+1:]=[(a+delta,b+delta) for a,b in ends[index+1:]]
            spans=[]
            replaced=False
            for span in value["spans"]:
                row=dict(span);a,b=row["start_ms"],row["end_ms"]
                if not replaced and a==start and b==end and row["kind"]=="wait":
                    row["end_ms"]=start+actual_ms;replaced=True
                elif a>=end:
                    row["start_ms"],row["end_ms"]=a+delta,b+delta
                spans.append(row)
            if replaced:
                value["ends"]=tuple(ends);value["spans"]=tuple(spans);value["total_ms"]+=delta

    def timeline_step(self,index):
        if self.hud_timeline is not None:
            with self.cv:
                self.hud_timeline["index"]=index
                self.hud_timeline["anchor"]=None

    def timeline_anchor(self):
        if self.hud_timeline is not None:
            with self.cv:
                self.hud_timeline["anchor"]=time.monotonic()

    def timeline_end(self):
        with self.cv:
            self.hud_timeline=None

    def timeline_snapshot(self,now):
        value=self.hud_timeline
        if not value or value["index"] is None:
            return None
        a,b=value["ends"][value["index"]]
        pending=value["anchor"] is None
        actual=0 if pending else max(0,(now-value["anchor"])*1000)
        return {"id":value["id"],"action":value["action"],"step_ref":value["refs"][value["index"]],"spans":list(value["spans"]),
                "total_ms":value["total_ms"],"elapsed_ms":min(b,a+actual),"step_end_ms":a if pending else b,
                "step_index":value["index"],"overrun_ms":max(0,actual-(b-a)),
                "status":"dispatching" if pending else "executing"}

    def ring_phase(self,now):
        phase=self.ring.phase(now)
        return "protect" if self.fixed_ring_busy and self.ring.start is not None and phase=="off" else phase

    def hud_state(self,obs):
        # Called with state lock. Produce a detached view, do not pass mutable objects.
        now=time.monotonic()
        data=dict(obs.get("skills",{})) if obs else {}
        qte={}
        qte_rows=obs.get("qte",{}) if obs else {}
        qte_rows=self.qte_hybrid.view(qte_rows,now)
        data["qte_mode"]="hybrid"
        for i in (1,2):
            row=dict(qte_rows.get(str(i),{}))
            role=None if self.identity.source=="conflict" else self.identity.slots[i-1]
            row["role"]=self.team.models[role].profile["character"] if role in self.team.models else None
            row["role_id"]=role if role in self.team.models else None
            row["display_name"]=self.team.models[role].profile.get("hud",{}).get("role_name",row["role"]) if role in self.team.models else None
            confirmed=bool(obs and self.identity.trusted(now) and self.identity.slot_confirmed[i-1])
            row["role_source"]=self.identity.source if confirmed else "estimated" if role else "unknown"
            qte[str(i)]=row
        data["qte"]=qte
        data["front_role"]=self.identity.front
        data["main_role"]=self.team.main
        model=self.team.models[self.team.main]
        data["main_label"]=model.profile["character"]+" · "+model.label
        data["role_hud"]=model.hud_metadata(data, bool(obs and obs.get("front_detected")==self.team.main))
        data["identity_source"]=self.identity.source
        data["identity_trusted"]=self.identity.trusted(now)
        data["action_busy"]=self.busy
        data["round_done"]=sorted(self.policy.done)
        data["switch_target"]=self.policy.target
        data["switch_attempts"]=self.policy.attempts
        data["scene"]=self.scene_state
        data["ring_entry_waiting"]=self.ring_entry_request is not None
        data["ring_entry_probe"]=obs.get("ring_entry") if obs else None
        data["buff_estimates"]={k:{"remaining_ms":None if v is None else max(0,int((v-now)*1000)),
                                   "basis":"estimated" if v is not None else "unknown"}
                                for k,v in self.policy.estimates.items()}
        data["ring_scores"]=obs.get("ring_scores") if obs else None
        data["branch_consumed_probe"]=obs.get("branch_non_gold") if obs else None
        data["main_profile_variant"]=model.profile.get("profile_variant","base")
        data["vision_seq"]=obs.get("seq") if obs else None
        data["capture_monotonic"]=obs.get("captured_at") if obs else None
        data["identity_generation"]=self.identity.generation
        data["ring"]=self.ring_phase(now)
        data["ring_remaining_ms"]=self.ring.remaining_ms(now)
        data["ring_confirmed"]=self.ring.confirmed
        if self.fixed_ring_busy and self.ring.start is not None:
            data["ring_basis"]="estimated"
        data["current_action"]=self.action
        data["decision"]=self.decision
        data["timeline"]=self.timeline_snapshot(now)
        return data

    def save_sample(self,frame,state):
        try:
            key=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            self.output.mkdir(parents=True,exist_ok=True)
            Image.fromarray(frame[:,:,:3][:,:,::-1]).save(self.output/(key+".png"))
            slots_dir=self.output/key
            slots_dir.mkdir(exist_ok=False)
            slot_samples={}
            for slot,roi in self.team.vision.get("qte_sample_rois",{}).items():
                x,y,w,h=roi
                if not (0<=x<=1280-w and 0<=y<=720-h and w>0 and h>0):
                    raise ValueError("F9槽位ROI无效")
                filename=f"slot{slot}.png"
                Image.fromarray(frame[y:y+h,x:x+w,:3][:,:,::-1]).save(slots_dir/filename)
                row=state.get("qte",{}).get(slot,{})
                slot_samples[slot]={"image":key+"/"+filename,"roi":roi,"score":row.get("score"),
                                   "raw_hit":row.get("raw_hit",row.get("hit")),
                                   "raw_threshold":row.get("raw_threshold",row.get("threshold")),
                                   "hybrid_hit":row.get("hit"),"hold_remaining_ms":row.get("hold_remaining_ms")}
            payload={"qte_samples":slot_samples,"mode":"hybrid","ring":state["ring"],
                     "ring_remaining_ms":state["ring_remaining_ms"],"next":state["decision"],"screen":[1280,720],
                     "capture_monotonic":state["capture_monotonic"],"frame_seq":state["vision_seq"],"status":state}
            (self.output/(key+".json")).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
            self.log("F9 样本已保存 "+key)
        except Exception as exc:
            self.log("F9 保存失败："+str(exc))

    def publish_hud(self,clear=False):
        if self.hud is None:
            return
        try:
            # No HUD IO in the decision thread. Gate detached snapshots on new
            # accepted vision frames, meaningful action/status events, or a
            # low-rate heartbeat if sensing stalls.
            with self.cv:
                now=time.monotonic()
                obs=self.observation
                # UI freshness is independent of the action boundary: a
                # completed ordinary combo does not invalidate a visual score.
                if obs and (obs["generation"]!=self.identity.generation or
                            (now-obs["captured_at"])*1000>self.team.policy["fresh_ms"]):
                    obs=None
                effective=self.current_qte(obs,now)
                qte=effective.get("qte",{}) if effective else {}
                tl=self.hud_timeline or {}
                phase=self.ring_phase(now)
                sig=(obs.get("seq") if obs else None,obs.get("captured_at") if obs else None,
                     self.action,self.decision,self.busy,self.identity.generation,self.identity.source,
                     phase,tl.get("id"),tl.get("index"),tl.get("anchor") is not None,
                     tuple(qte.get(str(i),{}).get("hit") for i in (1,2)))
                if not clear and sig==self._hud_signature and now-self._hud_last_submit<0.5:
                    return
                self._hud_signature=sig
                self._hud_last_submit=now
                state=self.hud_state(obs)
                left=self.ring.remaining_ms(now)
                ring=type("HudRing",(),{"phase":lambda self,t:phase,"remaining_ms":lambda self,t:left})()
                action=self.action
                decision=self.decision
                estimates=dict(self.policy.estimates)
                metadata={role:(self.team.models[role].buff_rule["id"],
                                self.team.models[role].buff_rule["label"]) for role in self.team.supports}
                packet=dict(active=True,ring=ring,state=state,
                            action=None if clear else action,decision=None if clear else decision,
                            estimates=estimates,buff_metadata=metadata,clear=clear,
                            snapshot_clock=(now,time.time()))
            if clear:
                self.hud.close(**packet)
            else:
                self.hud.update(**packet)
        except Exception:
            # Optional display errors never enter the fight control loop.
            if clear:
                try:
                    self.hud.close()
                except Exception:
                    pass

    def run(self):
        description=f"持续战斗闭环 · QTE混合检测 阈值={self.qte_hybrid.threshold:.2f} 连续帧={self.qte_hybrid.required} 保持={self.qte_hybrid.hold_ms}ms"
        self.log(description)
        old=self.key_states()
        vt=threading.Thread(target=self.vision_loop,name="battle-vision")
        at=threading.Thread(target=self.executor_loop,name="battle-action")
        vt.start()
        at.start()
        try:
            while not self.stop.is_set():
                keys=self.key_states()
                pressed=tuple(x and not y for x,y in zip(keys,old));old=keys
                if pressed[1] or (self.hud_stop_requested is not None and self.hud_stop_requested()):
                    self.hotkey_stop=True
                    self.stop.set()
                    with self.cv:self.cv.notify_all()
                    break
                if self.native.task_stopping():
                    self.stop.set()
                    break
                sample=None
                logs=[]
                with self.cv:
                    now=time.monotonic()
                    if pressed[0]:
                        self.sample_requested_at=now
                    obs=self.current_qte(self.observation,now)
                    # Only test timeout when no local action is executing; arrival
                    # can be confirmed late inside one switch attempt.
                    if not self.busy:
                        if self.policy.target is not None and self.usable(obs,now) and obs.get("battle_valid") and self.identity.trusted(now) and obs.get("front_detected")==self.policy.target and self.identity.front==self.policy.target:
                            self.policy.arrive(self.identity.front,now)
                        self.policy.tick(now,self.menu_active())
                    else:
                        self.policy.tick_buffs(now)
                    if self.menu_active():
                        self.decision="非战斗等待："+self.scene_state
                    elif self.usable(obs,now) and not self.busy:
                        job=self.policy.choose(obs,self.identity,self.ring,now)
                        pending=self.policy.target
                        self.decision=job.label if job else ("需切人→"+self.team.models[pending].label+"·等待识别/动作窗口" if pending else "等待有效状态/动作窗口")
                        if job:
                            # Busy reservation and queue insertion are one atomic transaction.
                            self.busy=True
                            self.action=job.action or job.kind  # HUD uses the JSON ID; switch has no role action.
                            try:
                                self.jobs.put_nowait(job)
                            except queue.Full:
                                self.busy=False
                                self.action=None
                    elif self.busy:
                        self.decision="等待星环专用平A" if self.ring_entry_request is not None else "动作执行中"
                    else:
                        self.decision=("需切人→"+self.team.models[self.policy.target].label+"·等待新鲜识别" if self.policy.target else "等待新鲜识别")
                    if obs and self.sample_requested_at is not None and obs["captured_at"]>=self.sample_requested_at:
                        sample=(self.frame.copy(),self.hud_state(obs)) if self.frame is not None else None
                        self.sample_requested_at=None
                    if obs:
                        sig=(self.identity.front,self.identity.slots,self.identity.source,
                             tuple(obs["qte"][str(i)]["hit"] for i in (1,2)),
                             self.ring_phase(now),self.decision)
                        if sig!=self.last_log_sig:
                            logs.append(f"帧={obs['seq']} 角色={sig[:3]} QTE={sig[3]} 分数={tuple(obs['qte'][str(i)].get('score') for i in (1,2))} 保持毫秒={tuple(obs['qte'][str(i)].get('hold_remaining_ms') for i in (1,2))} 星环={sig[4]} 决策={sig[5]}")
                            self.last_log_sig=sig
                for line in logs:
                    self.log(line)
                if sample:
                    self.save_sample(*sample)
                self.publish_hud()
                self.stop.wait(.02)
        except Stopped:
            pass
        except Exception as exc:
            self.fail("决策线程",exc)
        finally:
            self.stop.set()
            with self.cv:self.cv.notify_all()
            # Context must outlive all native operations. Join workers before returning.
            at.join()
            vt.join()
            self.publish_hud(clear=True)
            self.log("F10退出" if self.hotkey_stop else "联动结束")
        return self.hotkey_stop and self.error is None


def run_battle(context,root,winapi_fn,game_window_fn,*,selection,bootstrap=None,module_loader=None):
    root=Path(root)
    trace=bootstrap or (lambda msg:None)
    trace("run_battle: 读取队伍/视觉/策略/角色配置")
    team=read_team(root/"agent"/"role_profiles",selection)
    trace(f"配置通过 main={team.main!r} roles={team.order!r}")
    stop=threading.Event()
    trace("run_battle: 创建 Native / 验证游戏窗口")
    native=Native(context,stop,game_window_fn)
    try:
        c=native.call(lambda:native.controller.info)
        trace(f"控制器 type={c.get('type')!r} hwnd={c.get('hwnd')!r} verified_hwnd={native.hwnd!r}")
    except Exception as exc:
        trace(f"控制器属性读取诊断失败（不影响预检）：{exc}")
    thresholds=native.preflight(team.vision,trace)
    trace("QTE 与动作节点预检完成；开始加载本地图标模板")
    vision=Vision(root,team,native,thresholds)
    trace("Vision模板加载成功")
    if getattr(vision,"adaptive_error",None):
        trace("自适应武器恢复未启用："+vision.adaptive_error)
    try:
        if module_loader is not None:
            AsyncTeamFeed=module_loader("_maa_bbb_hud_bridge",root/"hud_bridge.py").AsyncTeamFeed
        else:
            from hud_bridge import AsyncTeamFeed
        hud=AsyncTeamFeed()
        trace("HUD数据桥加载成功")
    except Exception as exc:
        trace(f"HUD桥加载失败（战斗不受影响）: {exc}\n{traceback.format_exc()}")
        hud=None
    def key_states():
        return tuple(bool(winapi_fn().GetAsyncKeyState(k)&0x8000) for k in (0x78,0x79))
    trace("run_battle: 初始化 Runtime")
    overlay=None
    try:
        runtime=Runtime(root,team,native,vision,key_states,hud)
        if hud is not None:
            try:
                if module_loader is not None:
                    start_overlay=module_loader("_maa_bbb_hud_launch",root/"hud_task_launch.py").start_overlay
                else:
                    from hud_task_launch import start_overlay
                overlay=start_overlay(root,runtime.log)
                if overlay is not None:
                    runtime.hud_stop_requested=overlay.stop_requested
            except Exception as exc:
                trace(f"HUD启动失败（战斗不受影响）: {exc}\n{traceback.format_exc()}")
                runtime.log("HUD启动失败（不影响战斗）："+str(exc))
        trace("run_battle: 启动战斗 Runtime.run / 三线程")
        return runtime.run()
    finally:
        if overlay is not None:
            overlay.close()
        if hud is not None:
            hud.close()
