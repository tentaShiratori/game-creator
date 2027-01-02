"""霧のクラゲをまとめて作り直す。kurage.fbx か anim_kurage_events.json が変わったら、これ1つを動かす。先に翼龍、大猪、猟犬、石亀、子狐のアセットが要る。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_kurage.py -EnablePlugins=NiagaraToolsets,SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_kurage
import build_kurage_fx
import build_kurage_lookdev
import build_kurage_scene

build_kurage_fx.clear()
for part in (import_kurage, build_kurage_fx, build_kurage_lookdev, build_kurage_scene):
    part.main()
u.log("HORO_KURAGE_ALL_OK")
