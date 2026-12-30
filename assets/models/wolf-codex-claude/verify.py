import bpy,os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
for ext in ['blend','glb','fbx']:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path=os.path.abspath('wolf.'+ext)
    if ext=='blend':bpy.ops.wm.open_mainfile(filepath=path)
    elif ext=='fbx':bpy.ops.import_scene.fbx(filepath=path)
    else:bpy.ops.import_scene.gltf(filepath=path)
    print('CHECK',ext,[(a.name,list(a.frame_range)) for a in bpy.data.actions],[(o.name,len(o.data.bones)) for o in bpy.context.scene.objects if o.type=='ARMATURE'])
    for o in bpy.context.scene.objects:
        if o.type=='MESH' and o.name=='Wolf':print('CHECK',o.name,len(o.data.loop_triangles),list(o.dimensions),sum(not v.groups for v in o.data.vertices))
    if ext=='blend':
        rig=bpy.data.objects['Canine']
        rig.animation_data.action=bpy.data.actions['Walk']
        for f in range(1,26,2):
            bpy.context.scene.frame_set(f)
            print('CHECK',f,[(round(p.tail.y*100),round(p.tail.z*100,1)) for p in rig.pose.bones if p.name.startswith('Paw')])

        wolf=bpy.data.objects['Wolf']
        feet=[([v.index for v in wolf.data.vertices if v.co.z<.001 and any(wolf.vertex_groups[g.group].name==p.name for g in v.groups)],p.name) for p in rig.pose.bones if p.name.startswith('Paw')]
        import math
        contact=[]
        for f in range(1,26):
            bpy.context.scene.frame_set(f)
            verts=wolf.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices
            for ids,name in feet:
                a=math.tau*(f-1)/24+(math.pi if name.endswith('.R') else 0)+(0 if '.F' in name else math.pi*.62)
                if math.sin(a)<.001:contact.append(min(verts[i].co.z for i in ids)*1000)
        print('CONTACT mm',min(contact),max(contact))
