"""在上传桌面包前，按 upload-artifact 默认保留的文件复核 CFA 资源哈希。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from gen_resource_hash import compute_resource_hash


def check_resource_hashes(install: Path) -> None:
    interface = json.loads((install / "interface.json").read_text(encoding="utf-8"))
    resources = interface["resource"]
    if not resources:
        raise ValueError("interface.json contains no resources")

    # 单独模拟上传过滤，避免在含有 .gitignore 等文件的原目录里自校验通过。
    with tempfile.TemporaryDirectory(dir=install.parent) as tmp:
        root = Path(tmp)
        shutil.copytree(
            install / "resource", root / "resource", ignore=shutil.ignore_patterns(".*")
        )
        for entry in resources:
            expected = entry.get("hash")
            actual = compute_resource_hash(entry["path"], root)
            if actual != expected:
                raise ValueError(
                    f"{entry['name']}: expected resource.hash={expected}, "
                    f"after upload filtering={actual}"
                )
    print(f"Verified {len(resources)} resource hashes")


if __name__ == "__main__":
    check_resource_hashes(Path(sys.argv[1]).resolve())
