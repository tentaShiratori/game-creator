"""若龍をまとめて作り直す。wakaryu.fbx か anim_wakaryu_events.json が変わったら、これ1つを動かす。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_wakaryu.py -EnablePlugins=SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_wakaryu
import build_wakaryu_fx
import build_wakaryu_scene

for part in (import_wakaryu, build_wakaryu_fx, build_wakaryu_scene):
    part.main()
u.log("HORO_WAKARYU_ALL_OK")
