"""子狐をまとめて作り直す。kogitsune.fbx が変わったら、これ1つを動かす。先に翼龍、大猪、石亀（ユウの人形）のアセットが要る。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=rebuild_kogitsune.py -EnablePlugins=NiagaraToolsets,SequencerScripting
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_kogitsune
import build_kogitsune_fx
import build_kogitsune_lookdev
import build_kogitsune_scene

for part in (import_kogitsune, build_kogitsune_fx, build_kogitsune_lookdev, build_kogitsune_scene):
    part.main()
u.log("HORO_KOGITSUNE_ALL_OK")
