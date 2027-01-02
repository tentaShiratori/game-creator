"""難破船のヤドカリをまとめて作り直す。wreck_hermit.fbx か anim_wreck_hermit_events.json が変わったら、これ1つを動かす。先に翼龍、大猪、猟犬、石亀、子狐、霧のクラゲのアセットが要る。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_hermit.py -EnablePlugins=NiagaraToolsets,SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_hermit
import build_hermit_fx
import build_hermit_lookdev
import build_hermit_scene

build_hermit_fx.clear()
for part in (import_hermit, build_hermit_fx, build_hermit_lookdev, build_hermit_scene):
    part.main()
u.log("HORO_HERMIT_ALL_OK")
