"""Windows cucumber auto-battle entry and explicit embedded module loading."""
from pathlib import Path
import sys
import traceback
from datetime import datetime


def _resolve_project_root():
    source=Path(__file__).resolve()
    derived=source.parents[3]
    exe=Path(sys.executable).resolve().parent
    cwd=Path.cwd().resolve()
    candidates=(derived,*derived.parents,exe,cwd,*cwd.parents)
    for p in dict.fromkeys(candidates):
        if (p/"mab.exe").is_file() and (p/"agent").is_dir():
            return p
    # Support development directory and a renamed GUI executable.
    for p in dict.fromkeys(candidates):
        if (p/"agent"/"role_profiles").is_dir() and (p/"resource").is_dir():
            return p
    return derived


ROOT = _resolve_project_root()


def _bootstrap(message):
    """Persist startup failures even before the battle Runtime/log exists."""
    stamp=datetime.now().isoformat(timespec="milliseconds")
    line=f"{stamp} [自动战斗] {message}"
    try:
        p=ROOT/"debug"/"vita-team-open"/"bootstrap.log"
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("a" if not p.exists() or p.stat().st_size<1024*1024 else "w",encoding="utf-8") as f:
            f.write(line+"\n")
    except Exception:
        try:
            print(line,flush=True)
        except Exception:
            pass


_bootstrap(f"加载入口 __file__={__file__!s} ROOT={ROOT!s} cwd={Path.cwd()!s} platform={sys.platform} executable={sys.executable!s}")
_bootstrap("sys.path="+repr([str(p) for p in sys.path[:12]]))
try:
    import ctypes
    from ctypes import wintypes
    from functools import lru_cache
    from importlib.util import module_from_spec, spec_from_file_location
    import json
    import re
    from maa.custom_action import CustomAction
    _bootstrap("入口依赖：ctypes/Maa 导入成功")
except Exception:
    _bootstrap("入口依赖导入失败:\n"+traceback.format_exc())
    raise


def _load_private(name,path):
    """Explicit source-file import; independent of embedded scanner's temporary sys.path."""
    path=Path(path).resolve()
    previous=sys.modules.get(name)
    if previous is not None:
        previous_path=Path(getattr(previous,"__file__","")).resolve()
        if previous_path==path:
            return previous
        # Private module from a different installed copy must not be reused.
        raise ImportError(f"私有模块路径冲突: {name}: {previous_path} != {path}")
    _bootstrap(f"载入 {name}: {path} exists={path.is_file()}")
    spec=spec_from_file_location(name,str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法创建模块加载器: {path}")
    module=module_from_spec(spec)
    sys.modules[name]=module  # Required by dataclass/type introspection.
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if sys.modules.get(name) is module:
            sys.modules.pop(name,None)
        raise
    _bootstrap(f"载入成功 {name}")
    return module


def _load_battle_runtime():
    _load_private("_maa_bbb_role_model",ROOT/"agent"/"team_role_model.py")
    _load_private("_maa_bbb_team_vision",ROOT/"agent"/"team_vision.py")
    _load_private("_maa_bbb_action_executor",ROOT/"agent"/"team_action_executor.py")
    _load_private("_maa_bbb_team_core",ROOT/"agent"/"team_core.py")
    return _load_private("_maa_bbb_team_runtime",ROOT/"agent"/"team_runtime.py")


# Historical calibrated node prefix is retained for existing role JSON compatibility.
PREFIX = "薇塔单测-"
TITLE = re.compile(r"崩坏3|Honkai Impact 3|崩壊3rd", re.I)


@lru_cache(maxsize=1)
def winapi():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetAsyncKeyState.argtypes = (ctypes.c_int,)
    u.GetAsyncKeyState.restype = ctypes.c_short
    u.IsWindow.argtypes = (wintypes.HWND,)
    u.IsWindow.restype = wintypes.BOOL
    for f in (u.GetClassNameW, u.GetWindowTextW):
        f.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        f.restype = ctypes.c_int
    return u


def game_window(controller):
    try:
        info = controller.info
        if not controller.connected or info.get("type", "").casefold() != "win32":
            return None
        raw = info.get("hwnd")
        hwnd = int(raw, 0) if isinstance(raw, str) else raw
        u = winapi()
        title, clazz = ctypes.create_unicode_buffer(512), ctypes.create_unicode_buffer(128)
        if (type(hwnd) is int and hwnd > 0 and u.IsWindow(hwnd)
                and u.GetClassNameW(hwnd, clazz, len(clazz)) and clazz.value == "UnityWndClass"
                and u.GetWindowTextW(hwnd, title, len(title)) and TITLE.search(title.value)):
            return hwnd
    except (AttributeError, TypeError, OSError, ValueError, RuntimeError):
        pass
    return None



def read_selection(context):
    """Read independent task option overrides. Never invent a roster."""
    def option_value(node):
        data=context.get_node_data(PREFIX+node)
        if not isinstance(data,dict):
            raise ValueError("缺少配队选项节点："+node)
        value=data["action"]["param"]["custom_action_param"]
        return json.loads(value) if isinstance(value,str) else value
    main=option_value("配队-主C")
    catalog=json.loads((ROOT/"agent"/"role_profiles"/"角色配置索引.json").read_text(encoding="utf-8-sig"))
    supports=[]
    for role in catalog["support_roles"]:
        value=option_value("配队-辅助-"+role)["selected"]
        if type(value) is not bool:
            raise ValueError("辅助勾选状态无效："+role)
        if value:
            supports.append(role)
    if len(supports)!=2:
        raise ValueError(f"辅助必须勾选两名，当前选中 {len(supports)} 名")
    return {"main_role":main["main_role"],"supports":supports}


class CucumberAutoBattle(CustomAction):
    def run(self, context, argv):
        _bootstrap("CucumberAutoBattle.run 进入")
        if sys.platform!="win32":
            _bootstrap("当前平台不是 win32，任务不发送按键")
            return False
        try:
            selection=read_selection(context)
            _bootstrap(f"配队选项={selection!r}；位置自动识别")
            runtime=_load_battle_runtime()
            result=runtime.run_battle(context,ROOT,winapi,game_window,
                                      bootstrap=_bootstrap,module_loader=_load_private,selection=selection)
            _bootstrap(f"run_battle 返回 {result!r}")
            return result
        except Exception as exc:
            _bootstrap(f"入口异常 {type(exc).__name__}: {exc}\n"+traceback.format_exc())
            print("自动战斗停止：",type(exc).__name__,str(exc),flush=True)
            return False
