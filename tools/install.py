from pathlib import Path

import shutil
import sys
import tempfile
import json
import jsonc
import platform
from configure import configure_ocr_model

working_dir = Path(__file__).parent.parent
install_path = working_dir / Path("install")
version = len(sys.argv) > 1 and sys.argv[1] or "v0.0.1"


def _raw_os_and_arch() -> tuple[str, str]:
    """CI: argv 为 tag, os, arch；本地未传 os/arch 时用 platform 推断。"""
    if len(sys.argv) >= 4:
        return sys.argv[2].strip(), sys.argv[3].strip()
    sys_map = {"windows": "win", "linux": "linux", "darwin": "osx"}
    raw_os = sys_map.get(platform.system().lower(), platform.system().lower())
    return raw_os, platform.machine().lower()


def normalize_os(raw: str) -> str:
    """规范为 win / linux / osx；CI 的 android 单独保留。"""
    s = raw.lower().strip()
    if s in ("windows", "win32", "win64", "win"):
        return "win"
    if s == "linux":
        return "linux"
    if s in ("darwin", "macos", "osx", "mac"):
        return "osx"
    if s == "android":
        return "android"
    print(f"Unsupported OS: {raw!r}")
    sys.exit(1)


def normalize_arch(raw: str) -> str:
    """规范为 x64 / arm64。"""
    s = raw.lower().strip()
    if s in ("amd64", "x86_64", "x64", "x86-64"):
        return "x64"
    if s in ("arm64", "aarch64", "armv8", "armv8-a"):
        return "arm64"
    print(f"Unsupported architecture: {raw!r}")
    sys.exit(1)


_raw_os, _raw_arch = _raw_os_and_arch()
# 当前系统（win / linux / osx，CI 上可能为 android）
current_system = normalize_os(_raw_os)
# 当前架构（x64 / arm64）
current_architecture = normalize_arch(_raw_arch)


def _framework_root_candidates() -> list[Path]:
    return [
        working_dir / "deps",
        working_dir / "MFWCFA",
        working_dir,
    ]


def _find_framework_root() -> Path:
    for candidate in _framework_root_candidates():
        if (candidate / "bin").exists() and (
            candidate / "share" / "MaaAgentBinary"
        ).exists():
            return candidate

    print('Please prepare MaaFramework files under "deps", "MFWCFA", or project root.')
    print('请先将 MaaFramework 文件放到 "deps"、"MFWCFA" 或项目根目录。')
    sys.exit(1)


def install_deps():
    framework_root = _find_framework_root()

    shutil.copytree(
        framework_root / "bin",
        install_path / "runtimes" / f"{current_system}-{current_architecture}",
        ignore=shutil.ignore_patterns(
            "*MaaDbgControlUnit*",
            "*MaaThriftControlUnit*",
            "*MaaRpc*",
            "*MaaHttp*",
        ),
        dirs_exist_ok=True,
    )
    shutil.copytree(
        framework_root / "share" / "MaaAgentBinary",
        install_path
        / "runtimes"
        / f"{current_system}-{current_architecture}"
        / "MaaAgentBinary",
        dirs_exist_ok=True,
    )


def install_resource():

    configure_ocr_model()

    # 先复制完整的新资源，再替换旧目录，避免上次构建的文件混入哈希。
    target = install_path / "resource"
    if target.resolve() != working_dir.resolve() / "install" / "resource":
        raise RuntimeError(f"拒绝替换指向安装目录外的资源目录：{target}")
    install_path.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=install_path) as tmp:
        staged = Path(tmp) / "resource"
        shutil.copytree(
            working_dir / "assets" / "resource",
            staged,
            # 和 upload-artifact 一样排除 base/model/.gitignore 等点文件。
            ignore=shutil.ignore_patterns(".*"),
        )
        if target.exists():
            shutil.rmtree(target)
        staged.rename(target)

    shutil.copy2(
        working_dir / "assets" / "interface.json",
        install_path,
    )

    # 新增：复制 tasks 文件夹
    shutil.copytree(
        working_dir / "assets" / "tasks",
        install_path / "tasks",
        dirs_exist_ok=True,
    )

    with open(install_path / "interface.json", "r", encoding="utf-8") as f:
        interface = jsonc.load(f)

    interface["version"] = version
    interface["title"] = f"识宝小助手 Oᴗoಣ | 版本号:{version} | 自动乐土激情开发中"
    # 标题行往这里塞

    with open(install_path / "interface.json", "w", encoding="utf-8") as f:
        jsonc.dump(interface, f, ensure_ascii=False, indent=4)


def install_chores():
    for file in ["README.md", "LICENSE", "logo.png", "CFA_setting.json"]:
        shutil.copy2(
            working_dir / file,
            install_path / file,
        )

    # 与 logo 相同，供 MFW 等使用（须在上述 logo.png 复制完成之后）
    shutil.copy2(
        install_path / "logo.png",
        install_path / "dashboard.png",
    )


def install_agent():
    shutil.copytree(
        working_dir / "agent",
        install_path / "agent",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        dirs_exist_ok=True,
    )

    # 角色出招表是关内执行器的运行资源，必须进入打包产物。
    shutil.copytree(
        working_dir / "characters",
        install_path / "characters",
        dirs_exist_ok=True,
    )

    with open(install_path / "interface.json", "r", encoding="utf-8") as f:
        interface = jsonc.load(f)

    # OS 到 child_exec 的映射（与 normalize_os 的 win / linux / osx 一致）
    os_exec_map = {
        "win": r"./python/python.exe",
        "osx": r"./python/bin/python3",
        "linux": r"python3",
    }

    match current_system:
        case "android":
            # Android 不使用嵌入式 Python
            interface.pop("agent", None)
        case os_name if os_name in os_exec_map:
            interface["agent"]["child_exec"] = os_exec_map[os_name]
            interface["agent"]["child_args"] = ["-u", r"./agent/main.py"]
            interface["agent"]["embedded"] = True
        case _:
            raise ValueError(f"Unknown OS: {current_system}")

    with open(install_path / "interface.json", "w", encoding="utf-8") as f:
        json.dump(interface, f, ensure_ascii=False, indent=4)

    shutil.copy2(
        working_dir / "requirements.txt",
        install_path / "requirements.txt",
    )


# ✅ 新增：安装 Open.bat
# def install_open_bat():
#     src = working_dir / "Open.bat"
#     dst = install_path / "Open.bat"
#     if src.exists():
#         print("Copying Open.bat to install directory...")
#         shutil.copy2(src, dst)
#     else:
#         print("Warning: Open.bat not found in project root. Skipping.")


if __name__ == "__main__":
    install_deps()
    install_resource()
    install_chores()
    install_agent()
    # install_open_bat()  # ✅ 新增这一行

    # 在当前构建平台上生成 hash（跨平台字节/换行差异会导致不一致）
    # hash 是 interface.json 的可选字段，不是打包的必需品：算不出来（例如容器里没有 maa
    # 或它的 native 依赖）就警告跳过，不该让整个打包失败
    # Windows CI 默认控制台常为 cp1252，先切 UTF-8，否则下面任何一行中文都会炸
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "ci"))
        from gen_resource_hash import apply_resource_hashes

        comment = apply_resource_hashes(
            install_path / "interface.json", root=install_path, write_hash=True
        )
    except Exception as error:
        print(f"⚠️ 跳过 resource.hash 生成（{type(error).__name__}: {error}）；本产物不带 hash 校验")
    else:
        print(comment)

    print(f"Install to {install_path} successfully.")
