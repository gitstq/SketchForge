#!/usr/bin/env python3
"""一键构建与自检脚本 — 零依赖.

用法:
    python3 build.py          # 跑测试 + 生成源码归档到 dist/
    python3 build.py --check  # 仅自检, 不打包
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
VERSION = "1.0.0"
NAME = "sketchforge"


def check() -> bool:
    print("[1/2] 运行单元测试 ...")
    r = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=ROOT,
    )
    if r.returncode != 0:
        print("✗ 测试未通过, 终止打包")
        return False
    print("✓ 全部测试通过")
    print("[2/2] 校验零依赖导入 ...")
    r = subprocess.run(
        [sys.executable, "-c",
         "import sketchforge; from sketchforge import *; print(sketchforge.__version__)"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if r.returncode != 0:
        print("✗ 导入失败:", r.stderr)
        return False
    print(f"✓ 导入成功, 版本 {r.stdout.strip()}")
    return True


def package() -> None:
    print("[打包] 生成源码分发包 ...")
    os.makedirs(DIST, exist_ok=True)
    files = [
        "README.md", "LICENSE", "CHANGELOG.md", "CONTRIBUTING.md",
        "pyproject.toml", "build.py",
    ]
    pkg_dir = "sketchforge"
    include = files + [
        os.path.join(pkg_dir, f)
        for f in sorted(os.listdir(os.path.join(ROOT, pkg_dir)))
        if f.endswith(".py")
    ]
    base = f"{NAME}-{VERSION}"
    # zip
    zpath = os.path.join(DIST, f"{base}.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in include:
            z.write(os.path.join(ROOT, rel), os.path.join(base, rel))
    print(f"✓ {os.path.relpath(zpath, ROOT)}")
    # tar.gz
    tpath = os.path.join(DIST, f"{base}.tar.gz")
    with tarfile.open(tpath, "w:gz") as t:
        for rel in include:
            t.add(os.path.join(ROOT, rel), os.path.join(base, rel))
    print(f"✓ {os.path.relpath(tpath, ROOT)}")
    # 校验和
    import hashlib

    for p in (zpath, tpath):
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        print(f"  sha256({os.path.basename(p)}) = {h}")


if __name__ == "__main__":
    if not check():
        sys.exit(1)
    if "--check" not in sys.argv:
        package()
    print("✓ 构建完成")
