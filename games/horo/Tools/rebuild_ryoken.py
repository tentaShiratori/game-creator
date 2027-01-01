"""灰の猟犬をまとめて作り直す。ryoken.fbx か anim_ryoken_events.json が変わったら、これ1つを動かす。先に翼龍、若龍、大猪のアセットが要る。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_ryoken.py -EnablePlugins=NiagaraToolsets,SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_ryoken
import build_ryoken_fx
import build_ryoken_scene

build_ryoken_fx.clear()
for part in (import_ryoken, build_ryoken_fx, build_ryoken_scene):
    part.main()
u.log("HORO_RYOKEN_ALL_OK")
