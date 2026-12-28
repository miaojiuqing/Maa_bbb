from maa.agent.agent_server import AgentServer
from agent.custom.action.Count import Count
from agent.custom.action.OverridePipe import OverridePipe
from agent.custom.action.IDFRole import RecognitionRole

from agent.custom.action.Notice import Notice
from agent.custom.action.StartGameByPackage import StartGameByPackage

# 圣痕洗词缀 V2（智能版：下拉框选属性/武器类别 + 目标总攻击力）
from agent.custom.action.AffixRerollV2 import AffixRerollV2, AffixRerollV2ParamHolder

from agent.custom.action.Role.FieryWishingStar import FieryWishingStar
from agent.custom.action.Role.SpinaAstera import SpinaAstera
from agent.custom.action.Role.HerrscherOfTruth import HerrscherOfTruth
from agent.custom.action.Role.LoveElf import LoveElf
from agent.custom.action.Role.FengHuangOfVicissitude import FengHuangOfVicissitude
from agent.custom.action.Role.GeneralFight import GeneralFight  # 真理之律者
from agent.custom.action.Role.Mobius import Mobius  # 梅比乌斯
from agent.custom.action.Role.CharacterCombat import CharacterCombat
from agent.custom.action.ElysianRun import AssistantElysianRun, ElysianPause
from agent.custom.action.ElysianBuffSync import ElysianBuffSync
from agent.custom.action.SuperstringCombat import SuperstringCombat
from agent.custom.action.ElysianIntegration import (
    ElysianConfigure,
    ElysianInStage,
    ElysianStage,
)


from agent.custom.recongition.CheckResolution import CheckResolution


@AgentServer.custom_action("StartGameByPackage")
class StartGameByPackage_Cls(StartGameByPackage):
    pass


@AgentServer.custom_action("ElysianConfigure")
class ElysianConfigure_Cls(ElysianConfigure):
    pass


@AgentServer.custom_action("ElysianBuffSync")
class ElysianBuffSync_Cls(ElysianBuffSync):
    pass


@AgentServer.custom_recognition("ElysianInStage")
class ElysianInStage_Cls(ElysianInStage):
    pass


@AgentServer.custom_action("ElysianStage")
class ElysianStage_Cls(ElysianStage):
    pass


@AgentServer.custom_action("ElysianRun")
class ElysianRun_Cls(AssistantElysianRun):
    pass


@AgentServer.custom_action("ElysianPause")
class ElysianPause_Cls(ElysianPause):
    pass


@AgentServer.custom_action("CharacterCombat")
class CharacterCombat_Cls(CharacterCombat):
    pass


@AgentServer.custom_action("SuperstringCombat")
class SuperstringCombat_Cls(SuperstringCombat):
    pass


@AgentServer.custom_action("Notice")
class Notice_Cls(Notice):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("GeneralFight")
# 真理之律者
class GeneralFight_Cls(GeneralFight):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("Mobius")
# 梅比乌斯
class Mobius_Cls(Mobius):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("IDFRole")
# IDF 角色识别
class IDFRole_Cls(RecognitionRole):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("Count")
class Count_Cls(Count):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("OverridePipe")
class OverridePipe_Cls(OverridePipe):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_recognition("CheckResolution")
class CheckResolution_Cls(CheckResolution):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("FieryWishingStar")
class FieryWishingStar_Cls(FieryWishingStar):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("SpinaAstera")
class SpinaAstera_Cls(SpinaAstera):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("HerrscherOfTruth")
class HerrscherOfTruth_Cls(HerrscherOfTruth):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("LoveElf")
class LoveElf_Cls(LoveElf):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("FengHuangOfVicissitude")
class FengHuangOfVicissitude_Cls(FengHuangOfVicissitude):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("AffixRerollV2")
# 圣痕洗词缀 V2（智能版）
class AffixRerollV2_Cls(AffixRerollV2):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


@AgentServer.custom_action("AffixRerollV2ParamHolder")
# 界面参数的载体节点（空动作）
class AffixRerollV2ParamHolder_Cls(AffixRerollV2ParamHolder):
    def __init__(self):
        super().__init__()
        print(f"{self.__class__.__name__} 初始化")


# ===== 小黄瓜自动战斗注册：单一入口 =====
# Register in the stock module that the embedded scanner actually loads.
# Payload and its dependencies are loaded only when Maa invokes the action.
from maa.custom_action import CustomAction
from pathlib import Path as _BattlePath
from datetime import datetime as _BattleDateTime
from importlib.util import spec_from_file_location as _battle_spec, module_from_spec as _battle_module
import sys as _battle_sys
import traceback as _battle_traceback


def _battle_project_root():
    source=_BattlePath(__file__).resolve().parent.parent
    exe=_BattlePath(_battle_sys.executable).resolve().parent
    cwd=_BattlePath.cwd().resolve()
    for p in dict.fromkeys((source,*source.parents,exe,cwd,*cwd.parents)):
        if (p/"mab.exe").is_file() and (p/"agent").is_dir():
            return p
    for p in dict.fromkeys((source,exe,cwd,*cwd.parents)):
        if (p/"agent"/"role_profiles").is_dir() and (p/"resource").is_dir():
            return p
    return source


def _battle_registration_log(msg):
    line=f"{_BattleDateTime.now().isoformat(timespec='milliseconds')} [自动战斗] {msg}"
    try:
        p=_battle_project_root()/"debug"/"vita-team-open"/"registration.log"
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("a" if not p.exists() or p.stat().st_size<512000 else "w",encoding="utf-8") as f:
            f.write(line+"\n")
    except Exception:
        try:
            print(line,flush=True)
        except Exception:
            pass


def _load_bbb_private(name,rel):
    path=(_battle_project_root()/rel).resolve()
    previous=_battle_sys.modules.get(name)
    if previous is not None:
        if _BattlePath(getattr(previous,"__file__","")).resolve()!=path:
            raise ImportError("私有模块路径冲突："+name)
        return previous
    _battle_registration_log(f"加载独立实现: {path} exists={path.is_file()}")
    spec=_battle_spec(name,str(path))
    if spec is None or spec.loader is None:
        raise ImportError("实现模块加载器创建失败："+str(path))
    module=_battle_module(spec)
    _battle_sys.modules[name]=module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if _battle_sys.modules.get(name) is module:
            _battle_sys.modules.pop(name,None)
        raise
    _battle_registration_log("独立实现加载成功："+name)
    return module


def _load_battle_impl():
    return _load_bbb_private("_maa_bbb_cucumber_battle","agent/custom/action/CucumberAutoBattle.py")



_battle_registration_log(f"CustomFile 已加载，准备注册 CucumberAutoBattle；root={_battle_project_root()!s}")


@AgentServer.custom_action("CucumberAutoBattle")
class CucumberAutoBattle_Cls(CustomAction):
    def run(self, context, argv):
        _battle_registration_log("CucumberAutoBattle 回调被 Maa 调用")
        try:
            result=_load_battle_impl().CucumberAutoBattle().run(context,argv)
            _battle_registration_log(f"CucumberAutoBattle 回调结束 result={result!r}")
            return result
        except Exception as exc:
            _battle_registration_log(f"CucumberAutoBattle 回调异常 {type(exc).__name__}: {exc}\n"+_battle_traceback.format_exc())
            print("CucumberAutoBattle 启动失败：",type(exc).__name__,str(exc),flush=True)
            return False
