"""Re-import each delivery and sample its animation in world space."""
import bpy as B
from pathlib import Path
import numpy as np
base=Path(__file__).resolve().parent
for fmt in ('blend','glb','fbx'):
    path=str(base/('boy.'+fmt))
    B.ops.wm.read_factory_settings(use_empty=True)
    if fmt=='blend':
        B.ops.wm.open_mainfile(filepath=path)
    elif fmt=='glb':
        B.ops.import_scene.gltf(filepath=path)
    else:
        B.ops.import_scene.fbx(filepath=path)
    rig,=[o for o in B.context.scene.objects if o.type=='ARMATURE']
    obj,=[o for o in B.context.scene.objects if o.type=='MESH' and o.name.startswith('Scout')]
    print(fmt,len(rig.data.bones),len(obj.data.loop_triangles))
    assert len(rig.data.bones)==20
    assert len(B.data.actions)==2
    rig.animation_data_create()
    rig.animation_data.use_nla=False
    for act in B.data.actions:
        rig.animation_data.action=act
        rig.animation_data.action_slot=act.slots[0]
        zs=[]
        for frame in range(int(act.frame_range[0]),int(act.frame_range[1])+1):
            B.context.scene.frame_set(frame)
            ev=obj.evaluated_get(B.context.evaluated_depsgraph_get())
            v=np.empty(len(ev.data.vertices)*3,dtype=np.float32)
            ev.data.vertices.foreach_get('co',v)
            m=np.asarray(ev.matrix_world)
            z=v.reshape(-1,3)@m[2,:3]+m[2,3]
            zs.append(z.min())
            if len(zs)==1:
                first=v.copy()
            if len(zs)==6:
                assert np.max(abs(first-v))>1e-5
        assert np.max(np.abs(zs))<0.0001 and np.max(abs(first-v))<0.0001
        print(act.name,len(zs),np.round(zs[::3],4),'loop error',np.max(abs(first-v)))
