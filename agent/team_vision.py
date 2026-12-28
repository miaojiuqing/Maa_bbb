"""Shared frame recognition, role-defined state detectors and QTE latch."""
from math import isfinite
from pathlib import Path
import numpy as np
from PIL import Image

class LocalTemplate:
    """Exact-sized ROI, per-channel zero-mean normalized RGB correlation.
    Green pixels are ignored in masked templates. No full-frame search.
    """
    def __init__(self,path,roi,masked):
        self.roi=tuple(roi)
        rgb=np.asarray(Image.open(path).convert("RGB"),dtype=np.float32)
        if rgb.shape[:2]!=(roi[3],roi[2]):
            raise ValueError("模板尺寸与ROI不符："+str(path))
        self.mask=~np.all(rgb==[0,255,0],axis=2) if masked else np.ones(rgb.shape[:2],bool)
        t=rgb[self.mask]
        if len(t)<16:
            raise ValueError("模板有效区域过小")
        self.t=t-t.mean(axis=0)
        self.norm=float(np.linalg.norm(self.t))
        if self.norm<1e-6:
            raise ValueError("模板缺少可识别对比度")

    def score(self,frame):
        x,y,w,h=self.roi
        rgb=frame[y:y+h,x:x+w,:3][:,:,::-1].astype(np.float32)
        q=rgb[self.mask]
        q-=q.mean(axis=0)
        den=float(np.linalg.norm(q))*self.norm
        return float(np.sum(q*self.t)/den) if den>1e-6 else None


def best_candidate(rows,threshold,margin):
    valid=sorted(((score,key) for key,score in rows.items() if score is not None),reverse=True)
    if not valid or valid[0][0]<threshold or (len(valid)>1 and valid[0][0]-valid[1][0]<margin):
        return None
    return valid[0][1]


def crop_pixels(frame, box):
    x,y,w,h=box
    if not (0<=x<=1280-w and 0<=y<=720-h and w>0 and h>0):
        raise ValueError("识别区域超出范围")
    return frame[y:y+h,x:x+w,:3].astype("int16")


def color_mask(b,g,r,cfg):
    mask=(r>=cfg.get("r_min",0)) & (g>=cfg.get("g_min",0))
    if "b_min" in cfg: mask &= b>=cfg["b_min"]
    if "b_minus_r_min" in cfg: mask &= b-r>=cfg["b_minus_r_min"]
    if "g_minus_r_min" in cfg: mask &= g-r>=cfg["g_minus_r_min"]
    if "r_minus_b_min" in cfg: mask &= r-b>=cfg["r_minus_b_min"]
    if "g_minus_b_min" in cfg: mask &= g-b>=cfg["g_minus_b_min"]
    if cfg.get("red_ge_green"): mask &= r>=g
    return mask


def warm_fraction(rgb,cfg):
    b,g,r=rgb.transpose(2,0,1)
    return float(color_mask(b,g,r,cfg).mean())


def neutral_white_fraction(rgb,cfg):
    return float(((rgb.min(axis=2)>cfg["channel_min_exclusive"]) &
                  ((rgb.max(axis=2)-rgb.min(axis=2))<cfg["spread_max_exclusive"])).mean())


def color_columns_fraction(rgb,cfg):
    x,y,w,h=cfg["crop"]
    b,g,r=rgb[y:y+h,x:x+w].transpose(2,0,1)
    return float((color_mask(b,g,r,cfg).sum(axis=0)>=cfg["min_pixels_per_column"]).mean())


METRICS={"warm_fraction": warm_fraction,
         "neutral_white_fraction": neutral_white_fraction,
         "color_columns_fraction": color_columns_fraction}


def measure_metric(frame,box,cfg):
    if box is None or ("box_size" in cfg and list(box[2:])!=cfg["box_size"]): return 0.0
    try:
        return METRICS[cfg["method"]](crop_pixels(frame,box),cfg)
    except (ValueError,IndexError):
        return 0.0


def maa_probe(native,frame,node):
    try:
        result=native.run_recognition(node,frame)
        candidates=[] if result is None else list(result.all_results or [])
        scores=[float(m.score) for m in candidates if m is not None and isfinite(float(m.score))]
        item=None if result is None or not result.hit else result.best_result
        hit=item is not None
        box=list(item.box) if hit else None
        if hit and not scores:
            score=float(item.score)
            scores=[score] if isfinite(score) else []
        return {"hit":hit,"score":max(scores,default=None),"box":box}
    except (TypeError,AttributeError,ValueError,RuntimeError,OSError):
        return {"hit":False,"score":None,"box":None}


def rule_for_form(rule,form):
    return rule.get("by_form",{}).get(form) if "by_form" in rule else rule


class RoleStateScanner:
    """A role declares recognition rules; the methods never use its ID."""
    def __init__(self,profile,path):
        self.cfg=profile["vision"]
        self.rules=self.cfg.get("skill_rules",{})
        self.detectors={}
        for name,rule in self.rules.items():
            for form,sub in (rule["by_form"].items() if "by_form" in rule else [(None,rule)]):
                method=sub["method"]
                if method not in self.methods:
                    raise ValueError("未知识别方法："+method)
                if method=="white_template":
                    self.detectors[(name,form)]=ReadyIcon(path/sub["file"],sub)
                elif method=="template":
                    self.detectors[(name,form)]=LocalTemplate(path/sub["file"],sub["roi"],sub.get("masked",True))
                if method=="maa_node" and "metric" in sub and sub["metric"]["method"] not in METRICS:
                    raise ValueError("未知颜色指标")
        self.form_detection=self.cfg.get("form_detection")

    def _always(self,rule,frame,native,detector):
        return {"hit":True,"always":True}

    def _white_template(self,rule,frame,native,detector):
        return detector.measure(frame)

    def _template(self,rule,frame,native,detector):
        score=detector.score(frame)
        row={"hit":score is not None and score>=rule["threshold"],"score":score}
        if "metric" in rule:
            value=measure_metric(frame,rule["roi"],rule["metric"])
            row[rule.get("metric_key","value")]=round(value,4)
            row["ready"]=row["hit"] and value>=rule["minimum"]
        return row

    def _color_metric(self,rule,frame,native,detector):
        value=measure_metric(frame,rule["roi"],rule["metric"])
        return {"hit":value>=rule["minimum"],"value":value}

    def _color_all(self,rule,frame,native,detector):
        x,y,w,h=rule["roi"]
        rgb=frame[y:y+h,x:x+w,:3]
        return {"hit":bool(rgb.shape[:2]==(h,w) and (rgb>=rule["white_min"]).all()),
                "min_rgb":int(rgb.min()) if rgb.size else None}

    def _maa_node(self,rule,frame,native,detector):
        row=maa_probe(native,frame,rule["node"])
        if "metric" in rule:
            value=measure_metric(frame,row["box"],rule["metric"])
            row[rule.get("metric_key","value")]=round(value,4)
            # Keep template hit separately; state is template AND metric.
            row["ready"]=row["hit"] and value>=rule["minimum"]
        return row

    methods={"always":_always,"template":_template,"white_template":_white_template,"color_all":_color_all,"color_metric":_color_metric,"maa_node":_maa_node}

    def measure(self,native,frame,form=None,needed=None):
        probes={}
        state=dict(form=form,ultimate=None,weapon=None,branch=None,probes=probes)
        fallback=self.cfg.get("undetected_skill_value")
        if fallback is not None:
            state.update({k:fallback for k in ("ultimate","weapon","branch")})
        if self.form_detection:
            # Same strict lead as the legacy two-shape detector; supports N shapes.
            hits=[]
            for rule in self.form_detection["rules"]:
                row=maa_probe(native,frame,rule["node"])
                probes[rule["probe_key"]]=row
                if row["hit"]: hits.append((row["score"] if row["score"] is not None else -1.,rule["form"]))
            hits.sort(reverse=True)
            form=hits[0][1] if hits and (len(hits)==1 or hits[0][0]>hits[1][0]+self.form_detection["margin"]) else None
            state["form"]=form
        for name,rule in self.rules.items():
            sub=rule_for_form(rule,form)
            if sub is None or (needed is not None and name not in needed and sub["method"]!="always"):
                continue
            if "by_form" in rule and form is None: continue
            det=self.detectors.get((name,form if "by_form" in rule else None))
            row=self.methods[sub["method"]](self,sub,frame,native,det)
            state[name]=row.get("value") if sub.get("output")=="value" else row.get("ready",row["hit"])
            probes[sub.get("probe_key",name)]=row
        return state


class BranchNonGold:
    """Positive grey-tail evidence from a masked real 1280x720 game crop.
    A failed gold template alone is NOT evidence of consumption.
    """
    def __init__(self,path,cfg):
        self.cfg=cfg
        self.roi=tuple(cfg["non_gold_roi"])
        x,y,w,h=self.roi
        if not (0<=x<=1280-w and 0<=y<=720-h and w>0 and h>0):
            raise ValueError("非金灵识条ROI错误")
        self.match=LocalTemplate(path,self.roi,True)
        self.reference=np.asarray(Image.open(path).convert("RGB"),dtype=np.int16)[self.match.mask]
        for key,lo,hi in (("non_gold_ncc_min",0,1),("non_gold_mean_rgb_diff_max",0,255),("non_gold_fraction_max",0,1)):
            value=cfg[key]
            if type(value) not in (int,float) or not lo<=value<=hi:
                raise ValueError("非金灵识条阈值错误: "+key)

    def measure(self,frame):
        x,y,w,h=self.roi
        rgb=frame[y:y+h,x:x+w,:3][:,:,::-1].astype(np.int16)
        score=self.match.score(frame)
        diff=float(np.abs(rgb[self.match.mask]-self.reference).mean())
        color=self.cfg["non_gold_color"]
        cx,cy,cw,ch=color["crop"]
        r,g,b=rgb[cy:cy+ch,cx:cx+cw].transpose(2,0,1)
        frac=float(color_mask(b,g,r,color).mean())
        visible=(score is not None and score>=self.cfg["non_gold_ncc_min"]
                 and diff<=self.cfg["non_gold_mean_rgb_diff_max"]
                 and frac<=self.cfg["non_gold_fraction_max"])
        return {"visible":visible,"ncc":score,"rgb_diff":diff,"gold_fraction":frac}


class ReadyIcon:
    def __init__(self,path,cfg):
        self.template=LocalTemplate(path,cfg["roi"],True)
        self.cfg=cfg

    def measure(self,frame):
        x,y,w,h=self.template.roi
        score=self.template.score(frame)
        rgb=frame[y:y+h,x:x+w,:3][self.template.mask]
        white=float((rgb.min(axis=1)>=self.cfg["white_min"]).mean())
        return {"hit":bool(score is not None and score>=self.cfg["threshold"] and
                           white>=self.cfg["white_fraction_min"]),"score":score,"white_fraction":white}


class RingEntryIcon:
    """Special opening J icon, matched independently of ordinary avatar/form."""
    def __init__(self,path,cfg):
        self.cfg=cfg
        self.match=LocalTemplate(path,cfg["roi"],True)
        rgb=np.asarray(Image.open(path).convert("RGB"))
        self.white=(rgb.min(axis=2)>=cfg["white_min"]) & self.match.mask
        radius=cfg["search_radius_px"]
        x,y,w,h=self.match.roi
        if (not self.white.any() or type(radius) is not int or not 0<=radius<=4 or
                not (radius<=x<=1280-w-radius and radius<=y<=720-h-radius) or
                not 0<cfg["threshold"]<=1 or not 0<cfg["white_fraction_min"]<=1 or
                type(cfg["timeout_ms"]) is not int or not 1<=cfg["timeout_ms"]<=120000):
            raise ValueError("星环开启动画识别配置无效")
        # Center first, then small shifts; only run during the opening wait.
        self.offsets=sorted(((dx,dy) for dx in range(-radius,radius+1)
                             for dy in range(-radius,radius+1)),key=lambda p:p[0]*p[0]+p[1]*p[1])

    def measure(self,frame):
        x,y,w,h=self.match.roi
        best={"hit":False,"score":None,"white_fraction":0.0,"offset":None}
        for dx,dy in self.offsets:
            raw=frame[y+dy:y+dy+h,x+dx:x+dx+w,:3][:,:,::-1]
            white=float((raw[self.white].min(axis=1)>=self.cfg["white_min"]).mean())
            # Dark/absent button: do not run 25 NCC passes on each animation frame.
            # Keep one central score for diagnostics.
            if (dx or dy) and white<self.cfg["white_fraction_min"]:
                continue
            rgb=raw.astype(np.float32)
            q=rgb[self.match.mask]
            q-=q.mean(axis=0)
            den=float(np.linalg.norm(q))*self.match.norm
            score=float(np.sum(q*self.match.t)/den) if den>1e-6 else None
            if score is None:
                continue
            row={"hit":bool(score>=self.cfg["threshold"] and white>=self.cfg["white_fraction_min"]),
                 "score":score,"white_fraction":white,"offset":[dx,dy]}
            if row["hit"]:
                return row
            if best["score"] is None or score>best["score"]:
                best=row
        return best


class ActionDetector:
    """Optional visual gate loaded from a role. No extra screenshot or input."""
    def __init__(self,path,cfg):
        self.cfg=cfg
        method=cfg["method"]
        timeout=cfg["timeout_ms"]
        if type(timeout) is not int or not 1<=timeout<=120000:
            raise ValueError("等待识别超时配置错误")
        factories={"shifted_white_template":lambda:RingEntryIcon(path/cfg["template"],cfg),
                   "white_template":lambda:ReadyIcon(path/cfg["file"],cfg),
                   "template":lambda:LocalTemplate(path/cfg["file"],cfg["roi"],cfg.get("masked",True))}
        if method not in (*factories,"color_all","color_metric","maa_node"):
            raise ValueError("等待识别方法无效："+method)
        self.detector=factories[method]() if method in factories else None

    def measure(self,frame,native=None):
        if self.cfg["method"]=="template":
            return RoleStateScanner.methods["template"](None,self.cfg,frame,native,self.detector)
        if self.detector is not None:return self.detector.measure(frame)
        fn=RoleStateScanner.methods[self.cfg["method"]]
        row=fn(None,self.cfg,frame,native,None)
        return dict(row,hit=row.get("ready",row["hit"]))


class Vision:
    def __init__(self,root,team,native,thresholds):
        self.cfg=team.vision
        self.team=team
        self.native=native
        self.thresholds=thresholds
        # Optional injected scanner is a test seam only; production uses role rules.
        path=root/"resource"/"resource_win32"/"image"/"cucumber-battle"
        c=self.cfg
        self.avatars=[{role:LocalTemplate(path/model.profile["vision"]["identity"]["avatar_template"],roi,False)
                       for role,model in team.models.items()} for roi in c["avatar_rois"]]
        self.front={}
        for role,model in team.models.items():
            for templ in model.profile["vision"]["identity"]["front_templates"]:
                key=f"{role}:{templ.get('form') or '-'}"
                self.front[key]=LocalTemplate(path/templ["file"],templ.get("roi",c["front_roi"]),True)
        main=team.models[team.main]
        ready=main.vision.get("ring_ready",{"template":c["ring_ready_template"],"roi":c["ring_ready_roi"],"threshold":c["ring_ready_threshold"]})
        self.ring_ready=LocalTemplate(path/ready["template"],ready["roi"],True) if main.ring.get("enabled",bool(main.ring)) else None
        self.ring_ready_threshold=ready["threshold"]
        self.special_cfg=main.vision.get("ring_special_ultimate")
        self.ring_special=(LocalTemplate(path/self.special_cfg["template"],self.special_cfg["roi"],True)
                           if self.special_cfg else None)
        loop=c["closed_loop"]
        self.menu_templates={name:LocalTemplate(path/item["file"],item["roi"],False)
                             for name,item in loop["menu_templates"].items()}
        self.scanners={role:RoleStateScanner(model.profile,path) for role,model in team.models.items()}
        self.ring_entry_icons={}
        self.action_detectors={}
        for role,model in team.models.items():
            for name,cfg in model.vision.get("action_detectors",{}).items():
                self.action_detectors[(role,name)]=ActionDetector(path,cfg)
            cfg=model.special("ring_entry_sync")
            if cfg and cfg.get("enabled"):
                name=cfg.get("template",cfg.get("file"))
                if name and Path(name).name!=name:
                    raise ValueError("星环开启动画模板名错误")
                self.ring_entry_icons[role]=ActionDetector(path,cfg)
        self.adaptive_configs={}
        self.adaptive_detectors={}
        self.adaptive_error=None
        for role,model in team.models.items():
            config=model.special("weapon_branch_recovery")
            if not isinstance(config,dict) or config.get("enabled") is not True: continue
            try:
                recover=model.profile["timing"][config["recovery_ref"]]
                delay,window=config["probe_after_release_ms"],config["probe_window_ms"]
                name=config["non_gold_template"]
                if (type(recover) is not int or not 0<=recover<=120000 or
                        type(delay) is not int or type(window) is not int or not 0<=delay<window<=5000 or
                        Path(name).name!=name):
                    raise ValueError("自适应恢复配置无效")
                # Validate the two adjacent steps; invalid optional calibration falls back.
                action=config["action"]
                for form in config.get("forms",[None]):
                    plan=model.plan(action,form)
                    a,b=config["before_step_index"],config["wait_step_index"]
                    if not (-len(plan)<=a<len(plan) and -len(plan)<=b<len(plan) and
                            a%len(plan)+1==b%len(plan) and plan[a].op=="hold_attack" and plan[b].op=="wait"):
                        raise ValueError("动态后摇步骤配置无效")
                self.adaptive_detectors[role]=BranchNonGold(path/name,config)
                self.adaptive_configs[role]=dict(config,recover_ms=recover)
            except (OSError,TypeError,ValueError,KeyError,AttributeError) as exc:
                # Missing/invalid calibration must not change ordinary timing.
                self.adaptive_error=str(exc)
        # Backward-compatible diagnostic/test fields; runtime selects by role.
        self.adaptive_cfg=self.adaptive_configs.get(team.main)
        self.branch_non_gold=self.adaptive_detectors.get(team.main)

    def front_probe(self,frame):
        scores={key:t.score(frame) for key,t in self.front.items()}
        c=self.cfg
        key=best_candidate(scores,c["front_threshold"],c["front_margin"])
        if key is None:
            return None,None,scores
        role,form=key.split(":",1)
        return role,(None if form=="-" else form),scores

    def identity(self,frame,front):
        results=[{role:t.score(frame) for role,t in bank.items()} for bank in self.avatars]
        c=self.cfg
        slots=tuple(best_candidate(r,c["avatar_threshold"],c["avatar_margin"]) for r in results)
        return {"front":front,"slots":slots,"scores":results}

    def qte(self,frame):
        out={}
        for key,node in self.cfg["qte_nodes"].items():
            hit=score=None
            try:
                r=self.native.run_recognition(node,frame)
                if r is not None:
                    hit=r.hit if type(r.hit) is bool else None
                    seq=[float(m.score) for m in (r.all_results or []) if m is not None and isfinite(float(m.score))]
                    score=max(seq,default=None)
            except (AttributeError,TypeError,ValueError,RuntimeError,OSError):
                pass
            out[key]={"hit":hit,"score":score,"threshold":self.thresholds[key]}
        return out

    def scene(self,frame):
        loop=self.cfg["closed_loop"]
        scores={}
        for rule in loop["menu_rules"]:
            hits=0
            for name in rule["templates"]:
                if name not in scores:
                    scores[name]=self.menu_templates[name].score(frame)
                score=scores[name]
                hits+=int(score is not None and score>=loop["menu_templates"][name]["threshold"])
            if hits>=rule["min_hits"]:
                return rule["scene"]
        return None

    def support_skills(self,frame,role,target=None,form=None):
        needed=None
        if target in self.team.models:
            model=self.team.models[role]
            needed={key for category in self.team.models[target].config["qte_triggers"]
                    for candidate in model.config["trigger_partitions"].get(category,[])
                    for key in candidate.get("when",{})}
        return self.scanners[role].measure(self.native,frame,form=form,needed=needed)

    def sense(self,frame,expected_front,check_identity,switch_target=None,expected_slots=(),latched_slots=(),ring_entry_role=None):
        # QTE nodes are reused unchanged. Front J is cheap fixed-ROI local matching.
        qte=self.qte(frame)
        scene=self.scene(frame)
        if scene is not None:
            return {"scene":scene,"qte":qte,"skills":{},"identity":None,"front_detected":None,
                    "branch_non_gold":None,"battle_valid":False,"front_scores":{},
                    "ring_ready":False,"special_visible":False,"special_ult":False,"ring_scores":{}}
        ring_entry=None
        if isinstance(ring_entry_role,tuple):
            role,name=ring_entry_role
            detector=self.action_detectors.get((role,name))
            if detector: ring_entry=dict(detector.measure(frame,self.native),role=role,detector=name)
        elif ring_entry_role in self.ring_entry_icons:
            ring_entry=dict(self.ring_entry_icons[ring_entry_role].measure(frame,self.native),role=ring_entry_role)
        front,form,front_scores=self.front_probe(frame)
        identity=self.identity(frame,front) if check_identity or (front and front!=expected_front) else None
        skill={"form":form,"ultimate":None,"weapon":None,"branch":None,"probes":{}}
        model=self.team.models.get(front)
        conflict=False
        if model and model.scan_continuous:
            skill=self.scanners[front].measure(self.native,frame,form=form)
            if skill.get("form") is None:
                skill["form"]=form
            elif form is not None and skill["form"]!=form:
                conflict=True
                skill.update(form=None,ultimate=None,weapon=None,branch=None)
        trigger_scan_target=None
        if model and not model.scan_continuous and switch_target in self.team.models and switch_target!=front:
            # Use same-frame QTE and trusted/previous layout only to avoid needless
            # scanning. The decision revalidates identity and target on every packet.
            slots=expected_slots if front==expected_front else (None,None)
            if switch_target in slots:
                index=slots.index(switch_target)
                if qte.get(str(index+1),{}).get("hit") is not True and not (front==expected_front and index+1 in latched_slots):
                    skill=self.support_skills(frame,front,switch_target,form)
                    trigger_scan_target=switch_target
        ready_score=self.ring_ready.score(frame) if self.ring_ready else None
        special_score=self.ring_special.score(frame) if self.ring_special else None
        c=self.cfg
        ring_ready=ready_score is not None and ready_score>=self.ring_ready_threshold
        cfg=self.special_cfg
        warm=measure_metric(frame,cfg["roi"],cfg["metric"]) if cfg and cfg.get("metric") else (1.0 if cfg else 0.0)
        special_visible=bool(cfg and special_score is not None and special_score>=cfg["threshold"])
        special_ready=special_visible and warm>=cfg.get("ready_fraction_min",0)
        branch_non_gold=None
        adaptive=self.adaptive_configs.get(front)
        if adaptive is not None and form in adaptive.get("forms",[None]) and not conflict:
            # Reuse this exact shared frame; no new screenshot or Maa call.
            try:
                branch_non_gold=self.adaptive_detectors[front].measure(frame)
            except (TypeError,ValueError,IndexError,RuntimeError):
                pass  # Invalid visual evidence never changes ordinary combat timing.
        return {"scene":"battle" if front is not None and not conflict else "unknown",
                "trigger_scan_target":trigger_scan_target,"ring_entry":ring_entry,
                "qte":qte,"skills":skill,"identity":identity,"front_detected":front,
                "branch_non_gold":branch_non_gold,
                "battle_valid":front is not None and not conflict,"front_scores":front_scores,
                "ring_ready":ring_ready,"special_visible":special_visible,"special_ult":special_ready,
                "ring_scores":{"ready":ready_score,"special":special_score,"warm":warm}}


class QteHybrid:
    """Per-slot, generation-scoped two-frame evidence and monotonic latch.
    Runtime owns this state under its existing condition lock.
    """
    def __init__(self,cfg=None):
        cfg=cfg or {}
        self.threshold=cfg.get("threshold",.70)
        self.required=cfg.get("consecutive_frames",2)
        self.hold_ms=cfg.get("hold_ms",3000)
        if (type(self.threshold) not in (int,float) or not 0<self.threshold<=1 or
                type(self.required) is not int or self.required<1 or
                type(self.hold_ms) is not int or self.hold_ms<=0):
            raise ValueError("QTE混合检测参数无效")
        self.reset(None)

    def reset(self,key):
        self.key=key
        self.count={"1":0,"2":0}
        self.until={"1":0.0,"2":0.0}
        self.last_seq=None

    def miss(self):
        # A capture failure breaks consecutive evidence, not an established hold.
        for key in self.count:
            self.count[key]=0

    def observe(self,rows,seq,at,key,valid=True):
        if key!=self.key:
            self.reset(key)
        if key is None:
            self.reset(None)
            return self.view(rows,at)
        if self.last_seq is not None and seq<=self.last_seq:
            return self.view(rows,at)
        self.last_seq=seq
        for slot in self.count:
            row=rows.get(slot,{})
            score=row.get("score")
            matched=(valid and type(row.get("hit")) is bool and
                     type(score) in (int,float) and isfinite(score) and score>=self.threshold)
            self.count[slot]=min(self.required,self.count[slot]+1) if matched else 0
            if matched and self.count[slot]>=self.required:
                self.until[slot]=at+self.hold_ms/1000
        return self.view(rows,at)

    def view(self,rows,now):
        out={}
        for slot in self.count:
            row=dict(rows.get(slot,{}))
            raw=row.get("raw_hit",row.get("hit"))
            row.update(raw_hit=raw,raw_threshold=row.get("raw_threshold",row.get("threshold")),
                       threshold=self.threshold,consecutive=self.count[slot],
                       required_frames=self.required,hold_until=self.until[slot],
                       hold_remaining_ms=max(0,int((self.until[slot]-now)*1000)),
                       hit=now<self.until[slot])
            out[slot]=row
        return out


