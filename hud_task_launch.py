"""Launch one unprivileged companion and close only the process we own."""
from pathlib import Path
import os
import subprocess
import uuid


# Isolated interpreter startup; use its ctypes/Qt, not binaries in the game folder.
BOOTSTRAP=("import ctypes,runpy,sys; from pathlib import Path; "
           "p=Path(sys.argv[1]); sys.argv=[str(p), '--exit-on-stdin-close', '--stop-file', sys.argv[2]]; "
           "sys.path.append(str(p.parent)); runpy.run_path(str(p),run_name='__main__')")


class OverlayChild:
    def __init__(self, process, log, stop_file):
        self.process=process
        self.log=log
        self.stop_file=stop_file

    def stop_requested(self):
        try:
            return self.stop_file.is_file() and self.stop_file.read_text(encoding="utf-8").strip()=="stop"
        except (OSError,UnicodeError):
            return False

    def close(self):
        p=self.process
        try:
            if p.stdin:
                p.stdin.close()  # EOF closes the Qt companion.
            if p.poll() is None:
                try:
                    p.wait(timeout=2.5)
                except subprocess.TimeoutExpired:
                    p.terminate()
                    p.wait(timeout=1)
            self.log("HUD 随联动任务结束")
        except (OSError, subprocess.SubprocessError) as exc:
            self.log("HUD 退出确认失败："+str(exc))
        finally:
            try:self.stop_file.unlink(missing_ok=True)
            except OSError:pass


def start_overlay(root,log,home=None):
    root=Path(root).resolve()
    home=Path.home() if home is None else Path(home).resolve()
    exe=home/"maa-hud-venv"/"Scripts"/"python.exe"
    script=root/"hud_v2.py"
    if not exe.is_file():
        log(r"HUD 未启动：找不到专用环境 %USERPROFILE%\maa-hud-venv\Scripts\python.exe，战斗不受影响")
        return None
    if not script.is_file():
        log("HUD 未启动：缺少 hud_v2.py，战斗不受影响")
        return None
    # Maa and Qt use different bundles. Avoid inheriting paths to another Qt runtime.
    blocked={"QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH","QML2_IMPORT_PATH","QML_IMPORT_PATH",
             "PYTHONHOME","PYTHONPATH","QT_QPA_PLATFORM","QTWEBENGINEPROCESS_PATH",
             "QTWEBENGINE_DISABLE_SANDBOX","QTWEBENGINE_CHROMIUM_FLAGS"}
    env={k:v for k,v in os.environ.items() if k.upper() not in blocked}
    out=root/"debug"/"hud-overlay"/"launcher.log"
    stop_file=out.parent/("stop-"+uuid.uuid4().hex+".request")
    try:
        out.parent.mkdir(parents=True,exist_ok=True)
        with out.open("ab") as stream:
            p=subprocess.Popen([str(exe),"-I","-u","-X","utf8","-c",BOOTSTRAP,str(script),str(stop_file)],
                               cwd=home,env=env,stdin=subprocess.PIPE,stdout=stream,
                               stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except OSError as exc:
        log("HUD 子进程未能启动，战斗不受影响："+str(exc))
        return None
    log("HUD 启动请求已发送；诊断见 debug/hud-overlay/launcher.log")
    return OverlayChild(p,log,stop_file)
