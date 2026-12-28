"""Independent Qt Quick HUD companion; read-only snapshots, no game input."""
from __future__ import annotations
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parent
SETTINGS=ROOT/"hud_overlay_settings.json"
CURRENT=ROOT/"debug/battle-status/current.json"
MAX_AGE=1.2

def settings(path=SETTINGS):
    try:
        if path.stat().st_size>4096: return {}
        raw=json.loads(path.read_text(encoding="utf-8-sig"))
        return raw if isinstance(raw,dict) else {}
    except (OSError,ValueError): return {}

def write_settings(data,path=SETTINGS):
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".hud-",delete=False) as f:
            tmp=Path(f.name)
            f.write(json.dumps(data,indent=2,ensure_ascii=False).encode())
        os.replace(tmp,path)
    except OSError as exc: print("HUD设置保存失败:",exc,flush=True)
    finally:
        if tmp is not None: tmp.unlink(missing_ok=True)

def read_snapshot(path=CURRENT,now=None):
    now=time.time() if now is None else now
    try:
        if path.stat().st_size>65536:return {}
        raw=json.loads(path.read_text(encoding="utf-8"))
        if (raw.get("schema_version")!=1 or raw.get("source")!="live" or
                not -0.5 <= now-float(raw["updated_at"]) <= MAX_AGE):return {}
        from hud_bridge import normalize
        return normalize(raw,"live")
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ImportError): return {}

def asset_file(directory,manifest,key):
    if not isinstance(key,str):return None
    file=manifest.get(key)
    if not isinstance(file,str) or Path(file).name!=file or not file.endswith(".png"):return None
    return file if (directory/file).is_file() else None


def ultimate_asset(state,manifest,directory,previous=None):
    """Resolve by role config, then role asset manifest; never guess readiness."""
    front=state.get("front_role")==state.get("main_role")
    by_form=manifest.get("ultimate_by_form",{})
    mapped=by_form.get(state.get("form")) if isinstance(by_form,dict) and front else None
    candidates=(state.get("ultimate_asset") if front else None,mapped,previous,
                state.get("default_ultimate_asset"),manifest.get("default_ultimate"),
                "ultimate","ultimate1","ultimate2")
    return next((key for key in candidates if asset_file(directory,manifest,key)),None)


def main(argv=None):
    p=argparse.ArgumentParser(description="Maa_bbb HUD v2 · Qt Quick")
    p.add_argument("--exit-on-stdin-close",action="store_true")
    p.add_argument("--stop-file",type=Path,help=argparse.SUPPRESS)
    args=p.parse_args(argv)
    try:
        from PySide6.QtCore import QObject,Signal,Slot,Property,QTimer,QUrl,Qt,QPoint,QPointF
        from PySide6.QtGui import QColor,QCursor,QIcon,QImage,QPainter
        from PySide6.QtWidgets import QApplication,QSystemTrayIcon,QMenu
        from PySide6.QtQuick import QQuickView,QQuickImageProvider
    except (ImportError,OSError) as exc:
        print("HUD v2 需要 PySide6 Qt Quick（无需 QWebEngine）：",exc,flush=True);return 2
    if sys.platform!="win32":
        print("实机HUD只支持Windows",flush=True);return 2
    app=QApplication([sys.argv[0]]);app.setQuitOnLastWindowClosed(False)
    view=QQuickView()
    view.setColor(QColor("transparent"));view.setResizeMode(QQuickView.ResizeMode.SizeViewToRootObject)
    unlock_view=QQuickView()
    unlock_view.setColor(QColor("transparent"));unlock_view.setResizeMode(QQuickView.ResizeMode.SizeViewToRootObject)
    stop=threading.Event()
    if args.exit_on_stdin_close:
        def eof():
            try:sys.stdin.buffer.read()
            finally:stop.set()
        threading.Thread(target=eof,daemon=True).start()

    class IconProvider(QQuickImageProvider):
        def __init__(self):
            super().__init__(QQuickImageProvider.ImageType.Image)
            self.cache={}
        def requestImage(self,identifier,size,requestedSize):
            if identifier in self.cache:
                img=self.cache[identifier]
            else:
                img=QImage()
                try:
                    role,file,ink=identifier.split("/")
                    if not role.replace("_","").isalnum() or Path(file).name!=file or not file.endswith(".png"):
                        return img
                    src=QImage(str(ROOT/"hud_v2"/"assets"/role/file)).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
                    if src.isNull():return img
                    img=src.copy();p=QPainter(img)
                    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                    p.fillRect(img.rect(),QColor("#"+ink));p.end()
                    if len(self.cache)<64:self.cache[identifier]=img
                except (ValueError,RuntimeError):return img
            size.setWidth(img.width());size.setHeight(img.height())
            return img

    class Controller(QObject):
        stateChanged=Signal()
        lockedChanged=Signal()
        pausedChanged=Signal()
        opacityChanged=Signal()
        scaleChanged=Signal()
        hiddenChanged=Signal()
        progressChanged=Signal()
        def __init__(self):
            super().__init__()
            self._state={}; self._locked=False;self._paused=False;self._progress=0.
            self._last_stamp=None;self._raw_state={};self._received=time.monotonic()
            self._sample=settings();value=self._sample.get("opacity_percent",90)
            self._opacity=value if type(value) is int and 10<=value<=100 else 90
            scale=self._sample.get("scale_percent",100)
            self._scale=max(60,min(100,scale)) if type(scale) is int else 100
            self._hidden=False
            self._drag=None;self._initialized=False;self._icon_cache={};self._last_form={};self._asset_manifests={}
            self._save=QTimer(self);self._save.setSingleShot(True);self._save.timeout.connect(self.persist)
            self._user32=None
            if sys.platform=="win32":
                try:
                    self._user32=ctypes.WinDLL("user32",use_last_error=True)
                    self._user32.GetAsyncKeyState.argtypes=[ctypes.c_int];self._user32.GetAsyncKeyState.restype=ctypes.c_short
                except (OSError,AttributeError) as exc:print("F6全局检测不可用，可使用托盘：",exc,flush=True)
            self._old_key=self.f6()
            self._old_hide_key=self.hotkey(0x74)
            self._poll=QTimer(self);self._poll.timeout.connect(self.tick);self._poll.start(30)
            self._file=QTimer(self);self._file.timeout.connect(self.update_state);self._file.start(100)
        @Property('QVariantMap',notify=stateChanged)
        def data(self): return self._state
        @Property(bool,notify=lockedChanged)
        def locked(self):return self._locked
        @Property(bool,notify=pausedChanged)
        def paused(self):return self._paused
        @Property(int,notify=opacityChanged)
        def opacityPercent(self):return self._opacity
        @Property(int,notify=scaleChanged)
        def scalePercent(self):return self._scale
        @Property(bool,notify=hiddenChanged)
        def hidden(self):return self._hidden
        @Property(float,notify=progressChanged)
        def elapsed(self):return self._progress
        def hotkey(self,key):return bool(self._user32 and self._user32.GetAsyncKeyState(key)&0x8000)
        def f6(self):return self.hotkey(0x75)
        def tick(self):
            if stop.is_set():app.quit();return
            key=self.f6()
            if key and not self._old_key:self.toggleLock()
            self._old_key=key
            key=self.hotkey(0x74)
            if key and not self._old_hide_key:self.toggleHidden()
            self._old_hide_key=key
            if self._paused or self._hidden:return  # Hotkeys and shutdown still run.
            tl=self._state.get("timeline") or {}
            elapsed=float(tl.get("elapsed_ms",0))
            if tl:
                elapsed=min(float(tl.get("step_end_ms",elapsed)),elapsed+max(0,time.monotonic()-self._received)*1000)
            if elapsed!=self._progress:
                self._progress=elapsed;self.progressChanged.emit()
        def update_state(self,force=False):
            if self._paused:return
            state=read_snapshot()
            stamp=state.get("updated_at")
            if not force and stamp==self._last_stamp and state==self._raw_state:return
            self._last_stamp=stamp;self._raw_state=state
            state=dict(state)
            role=state.get("main_role")
            directory,manifest=self.asset_manifest(role)
            if directory is not None:
                key=ultimate_asset(state,manifest,directory,self._last_form.get(role))
                if key:
                    self._last_form[role]=key
                    state["icon_ultimate"]=key
                    if state.get("front_role")==role:
                        forms=manifest.get("form_labels",{})
                        if isinstance(forms,dict) and state.get("form"):
                            state["form"]=forms.get(state["form"],state["form"])
                        labels=manifest.get("ultimate_labels",{})
                        if state.get("form") and state.get("ultimate_label") in (None,"必杀技") and isinstance(labels,dict):
                            state["ultimate_label"]=labels.get(key,"必杀技")
            if state.get("front_role")!=state.get("main_role"):
                state["form"]=None;state["skills"]={};state["ultimate_label"]="必杀技"
            self._state=state
            self._received=time.monotonic();self._progress=float((state.get("timeline") or {}).get("elapsed_ms",0))
            self.stateChanged.emit();self.progressChanged.emit()
        def base_flags(self):
            return Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus
        def flags(self):
            f=self.base_flags()
            if self._locked:f|=Qt.WindowType.WindowTransparentForInput
            return f
        def sync_lock_button(self):
            if not self._locked or self._hidden or not view.isVisible():
                unlock_view.hide()
                return
            root=view.rootObject()
            if root is None:return
            item=root.findChild(QObject,"lockHudButton")
            if item is None:return
            pos=item.mapToScene(QPointF(0,0))
            unlock_view.setPosition(view.position()+QPoint(round(pos.x()),round(pos.y())))
            unlock_view.setOpacity(self._opacity/100)
            if not unlock_view.isVisible():unlock_view.show()
            unlock_view.raise_()
        @Slot()
        def togglePause(self):
            if self._locked:return
            self._paused=not self._paused
            if self._paused:
                self._file.stop()
            else:
                # Don't replay the frozen file history; refresh from the newest
                # current.json at once using the same stale-data validation.
                self.update_state(force=True)
                self._file.start(100)
            self.pausedChanged.emit()

        @Slot()
        def closeHud(self):
            if args.stop_file is not None:
                # Task-scoped request, not a synthetic F10 sent to another app.
                try:
                    args.stop_file.write_text("stop\n",encoding="utf-8")
                except OSError as exc:
                    print("HUD停止请求失败，请按F10：",exc,flush=True)
                    return
                self.persist()
                self._hidden=True
                self.hiddenChanged.emit()
                self._file.stop()
                view.hide();unlock_view.hide()
                # Parent owns shutdown; EOF closes this process after task exits.
            else:
                app.quit()

        @Slot()
        def toggleHidden(self):
            self._hidden=not self._hidden
            if self._hidden:
                self.persist();self._file.stop();unlock_view.hide();view.hide()
            else:
                view.show();view.setOpacity(self._opacity/100)
                if not self._paused:
                    self.update_state(force=True)
                    self._file.start(100)
                self.ensure_visible();self.sync_lock_button()
            self.hiddenChanged.emit()

        @Slot()
        def toggleLock(self):
            self._locked=not self._locked
            self._drag=None
            pos=view.position()
            unlock_view.hide()
            view.setFlags(self.flags());view.setPosition(pos)
            if not self._hidden:view.show()
            view.setOpacity(self._opacity/100)
            self.lockedChanged.emit()
            QTimer.singleShot(0,self.ensure_visible)
            QTimer.singleShot(0,self.sync_lock_button)
        @Slot(int)
        def setOpacity(self,value):
            if not self._locked and 10<=value<=100:
                self._opacity=value;view.setOpacity(value/100);self.opacityChanged.emit();self._save.start(250)
        @Slot(int)
        def setScalePercent(self,value):
            if not self._locked and 60<=value<=100 and value!=self._scale:
                self._scale=value
                self.scaleChanged.emit()
                QTimer.singleShot(0,self.ensure_visible)
                self._save.start(250)
        @Slot()
        def beginDrag(self):
            if not self._locked:self._drag=(QCursor.pos(),view.position())
        @Slot()
        def drag(self):
            if not self._locked and self._drag:
                cur,origin=self._drag;view.setPosition(origin+QCursor.pos()-cur)
        @Slot()
        def endDrag(self):
            self._drag=None;self.ensure_visible();self.persist()
        def ensure_visible(self):
            # A provisional frame may expand while the mouse is grabbed.
            # Do not clamp or move the window until the slider is released.
            root=view.rootObject()
            if root is not None and root.property("scalePreviewing"):
                return
            x,y=view.x(),view.y();w,h=view.width(),view.height()
            screens=app.screens()
            if not screens:return
            # Logical Qt coordinates, preserve multi-monitor positions when valid.
            for screen in screens:
                g=screen.availableGeometry()
                if x>=g.x() and y>=g.y() and x+w<=g.x()+g.width() and y+h<=g.y()+g.height():return
            screen=app.screenAt(QPoint(x+w//2,y+h//2)) or app.primaryScreen()
            g=screen.availableGeometry()
            view.setPosition(QPoint(max(g.x(),min(x,g.x()+g.width()-w)),max(g.y(),min(y,g.y()+g.height()-h))))
        def restore(self):
            pos=self._sample.get("position")
            if isinstance(pos,list) and len(pos)==2 and all(type(v) is int for v in pos):view.setPosition(QPoint(*pos))
            else:
                screen=app.screenAt(QCursor.pos()) or app.primaryScreen();g=screen.availableGeometry()
                view.setPosition(QPoint(g.x()+16,g.y()+16))
            self.ensure_visible();self._initialized=True
        def persist(self):
            if self._initialized:
                write_settings({**self._sample,"opacity_percent":self._opacity,"scale_percent":self._scale,"position":[view.x(),view.y()]})
        def asset_manifest(self,role):
            if not isinstance(role,str) or not role.replace("_","").isalnum():return None,{}
            d=ROOT/"hud_v2"/"assets"/role
            if role not in self._asset_manifests:
                try:
                    manifest=json.loads((d/"manifest.json").read_text(encoding="utf-8-sig"))
                    if not isinstance(manifest,dict):return d,{}
                    self._asset_manifests[role]=manifest
                except (OSError,ValueError):return d,{}
            return d,self._asset_manifests[role]

        @Slot(str,str,result=str)
        def icon(self,name,ink):
            # Profile-based asset lookup; manifest and PNGs are local, fixed names.
            role=self._state.get("main_role")
            if not isinstance(role,str) or not role.replace("_","").isalnum():return ""
            d,m=self.asset_manifest(role)
            cache=(role,name,ink)
            if cache in self._icon_cache:return self._icon_cache[cache]
            try:
                file=asset_file(d,m,name)
                if file is None:return ""
                url=f"image://hudicon/{role}/{file}/{QColor(ink).name()[1:]}"
                self._icon_cache[cache]=url
                return url
            except (OSError,ValueError,AttributeError):return ""

    ctl=Controller()
    view.engine().addImageProvider("hudicon",IconProvider())
    view.rootContext().setContextProperty("hud",ctl)
    view.setFlags(ctl.flags())
    view.setSource(QUrl.fromLocalFile(str(ROOT/"hud_v2"/"Hud.qml")))
    unlock_view.rootContext().setContextProperty("hud",ctl)
    unlock_view.setFlags(ctl.base_flags())
    unlock_view.setSource(QUrl.fromLocalFile(str(ROOT/"hud_v2"/"Unlock.qml")))
    if view.status()==QQuickView.Status.Error or unlock_view.status()==QQuickView.Status.Error:
        print("HUD QML加载失败:",[str(e) for e in view.errors()],flush=True);return 3
    ctl.update_state();view.setOpacity(ctl.opacityPercent/100);ctl.restore()
    app.screenRemoved.connect(lambda _:QTimer.singleShot(0,ctl.ensure_visible))
    view.heightChanged.connect(lambda _:QTimer.singleShot(0,ctl.ensure_visible))
    for signal in (view.xChanged,view.yChanged,view.widthChanged,view.heightChanged):
        signal.connect(lambda *_:QTimer.singleShot(0,ctl.sync_lock_button))
    tray=None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray=QSystemTrayIcon(QIcon(str(ROOT/"hud_v2/assets/app_icon.png")),app)
        menu=QMenu();menu.addAction("F6 解锁/锁定",ctl.toggleLock);menu.addAction("F5 隐藏/恢复",ctl.toggleHidden);menu.addAction("停止任务",ctl.closeHud)
        tray.setContextMenu(menu);tray.setToolTip("Maa_bbb HUD v2 · F6 解锁/锁定 · F5 隐藏/恢复");tray.show()
    app.aboutToQuit.connect(ctl.persist)
    app.aboutToQuit.connect(view.close)
    app.aboutToQuit.connect(unlock_view.close)
    view.show()
    print("HUD v2 Qt Quick启动；默认编辑，F6锁定/解锁",flush=True)
    result=app.exec()
    ctl._poll.stop();ctl._file.stop();unlock_view.setSource(QUrl());unlock_view.close();view.setSource(QUrl());view.close()
    return result
if __name__=="__main__":sys.exit(main())
