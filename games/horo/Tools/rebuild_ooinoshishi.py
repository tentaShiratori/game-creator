"""大猪をまとめて作り直す。ooinoshishi.fbx が変わったら、これ1つを動かす。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_ooinoshishi.py -EnablePlugins=NiagaraToolsets,SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_ooinoshishi
import build_ooinoshishi_fx
import build_ooinoshishi_lookdev
import build_ooinoshishi_scene

build_ooinoshishi_fx.clear()
for part in (import_ooinoshishi, build_ooinoshishi_fx, build_ooinoshishi_lookdev, build_ooinoshishi_scene):
    part.main()
u.log("HORO_OOINOSHISHI_ALL_OK")
