from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from setuptools import setup
from setuptools.command.develop import develop
from setuptools.command.install import install


ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"


def _frontend_install() -> None:
    if os.getenv("GALAXY_SKIP_FRONTEND_INSTALL", "0") == "1":
        return
    if not FRONTEND_DIR.exists():
        return
    if not shutil.which("npm"):
        print("[galaxy-core] npm not found; skipping frontend install")
        return
    if not (FRONTEND_DIR / "package.json").exists():
        return
    print("[galaxy-core] running npm install in frontend/")
    subprocess.check_call(["npm", "install"], cwd=str(FRONTEND_DIR))


class InstallWithFrontend(install):
    def run(self):
        super().run()
        _frontend_install()


class DevelopWithFrontend(develop):
    def run(self):
        super().run()
        _frontend_install()


setup(cmdclass={"install": InstallWithFrontend, "develop": DevelopWithFrontend})

