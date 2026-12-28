"""Role configuration interpreter: no team policy, I/O or recognition."""
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Step:
    op: str
    ms: int
    # Display metadata only; never part of action equivalence or timing.
    ref: str | None = field(default=None,compare=False)
    detector: str | None = None


class RoleModel:
    """A small registry-driven action DSL, not character names in the scheduler."""
    def __init__(self, profile):
        self.profile=profile
        self.role_id=profile["role_id"]
        self.config=profile["battle_model"]
        self.label=self.config.get("display_name",profile["character"])
        self.actions=self.config["actions"]
        self.vision=profile.get("vision",{})
        self.scan_continuous=self.vision.get("scan_mode")=="continuous"
        self.forms=tuple(self.vision.get("forms",[])) or (None,)
        rules=profile.get("buff_rules",[])
        key=profile.get("primary_buff_id")
        self.buff_rule=next((r for r in rules if r.get("id")==key),{}) if key else (rules[0] if rules else {})
        self.buff_ms=self.buff_rule.get("duration_ms",0)
        self.ring=profile.get("ring",{})

    def plan(self, action, form=None):
        steps=[]
        for step_index,item in enumerate(self.actions[action]["steps"]):
            if "repeat_intervals_ref" in item:
                ref=item["repeat_intervals_ref"]
                gaps=self.profile["timing"][ref]
                if form not in gaps:
                    raise ValueError("需要已确认形态才能生成普攻动作")
                steps.extend(Step(item["op"],int(ms),f"{ref}.{form}[{i}]") for i,ms in enumerate(gaps[form]))
                if "last_wait_ref" in item:
                    ref=item["last_wait_ref"]
                    steps.append(Step(item["op"],self.profile["timing"][ref],ref))
            else:
                if "wait_ref" in item:
                    ref=item["wait_ref"]
                    ms=self.profile["timing"][ref]
                elif "profile_ref" in item:
                    value=self.profile
                    ref=""
                    for key in item["profile_ref"]:
                        value=value[key]
                        ref+=f"[{key}]" if isinstance(key,int) else ("." if ref else "")+str(key)
                    ms=value
                else:
                    ms=item.get("ms",0)
                    ref=f"{action}.steps[{step_index}].ms"
                steps.append(Step(item["op"],ms,ref,item.get("detector")))
        if not steps or any(s.op not in ("attack","weapon","ultimate","hold_attack","wait","ring","wait_visual") or
                            type(s.ms) is not int or not 0<=s.ms<=120000 for s in steps):
            raise ValueError("动作配置无效："+action)
        if any(s.op=="wait_visual" and s.detector not in self.vision.get("action_detectors",{}) for s in steps):
            raise ValueError("等待识别动作缺少检测器："+action)
        return tuple(steps)

    @staticmethod
    def matches(conditions,skills):
        """Existing scalar equality plus optional numeric thresholds/membership."""
        for name,expected in conditions.items():
            actual=skills.get(name)
            if not isinstance(expected,dict):
                if actual!=expected:return False
                continue
            for mode,limit in expected.items():
                if mode=="eq": ok=actual==limit
                elif mode=="in": ok=actual in limit
                elif mode in ("gt","gte","lt","lte") and type(actual) in (int,float) and type(limit) in (int,float):
                    ok={"gt":actual>limit,"gte":actual>=limit,"lt":actual<limit,"lte":actual<=limit}[mode]
                else:ok=False
                if not ok:return False
        return True

    def trigger_candidates(self, target_model, skills):
        """A move may appear in multiple partitions; deduplicate by action ID."""
        matched={}
        for category in target_model.config.get("qte_triggers",[]):
            for rule in self.config.get("trigger_partitions",{}).get(category,[]):
                if self.matches(rule.get("when",{}),skills):
                    action=rule["action"]
                    matched[action]=min(matched.get(action, rule["priority"]),rule["priority"])
        return sorted(matched, key=lambda a:(matched[a],a))

    def choose(self, skills, protect=False):
        for rule in self.config.get("priority_rules",[]):
            if (not protect or not self.actions[rule["action"]].get("ultimate")) and self.matches(rule.get("when",{}),skills):
                return rule["action"]
        return None

    def special(self, key):
        return self.config.get(key)

    def entry_ms(self):
        return self.profile["support"]["steps"][0]["delay_after_entry_ms"] if "support" in self.profile else self.config.get("entry_wait_ms",0)

    def hud_metadata(self,skills,visible):
        """Display readiness uses the same rule's probe, not a role/form name."""
        cfg=self.profile.get("hud",{})
        form=skills.get("form") if visible else None
        rules=self.vision.get("skill_rules",{})
        probes=skills.get("probes")
        def measured(key):
            if not visible: return None
            rule=rules.get(key)
            if not rule: return None
            sub=rule.get("by_form",{}).get(form) if "by_form" in rule else rule
            if not sub: return None
            if isinstance(probes,dict):
                row=probes.get(sub.get("probe_key",key),{})
                if not isinstance(row.get("hit"),bool): return None
                if sub["method"]=="maa_node" and row["hit"] is False and row.get("score") is None:
                    return None
            return skills.get(key) if type(skills.get(key)) is bool else None
        return {"form_label":cfg.get("forms",{}).get(form,form),
                "ultimate_asset":cfg.get("ultimate_assets",{}).get(form),
                "default_ultimate_asset":cfg.get("default_ultimate_asset","ultimate"),
                "ultimate_label":cfg.get("ultimate_labels",{}).get(form,"必杀技"),
                "branch_ready_label":cfg.get("branch_ready_label","就绪"),
                "branch_not_ready_label":cfg.get("branch_not_ready_label","未就绪"),
                "skill_display":{"ult":{"ready":measured("ultimate")},
                                 "weapon":{"ready":measured("weapon")},
                                 "branch":{"full":measured("branch")}}}

    def duration(self, action, form=None):
        return sum(s.ms for s in self.plan(action,form))


