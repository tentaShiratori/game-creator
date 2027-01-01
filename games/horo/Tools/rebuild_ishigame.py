"""石亀をまとめて作り直す。ishigame.fbx か anim_ishigame_events.json が変わったら、これ1つを動かす。先に翼龍と大猪のアセットが要る。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_ishigame.py -EnablePlugins=NiagaraToolsets,SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_ishigame
import build_ishigame_lookdev
import build_ishigame_scene

for part in (import_ishigame, build_ishigame_lookdev, build_ishigame_scene):
    part.main()
u.log("HORO_ISHIGAME_ALL_OK")
