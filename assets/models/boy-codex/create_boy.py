"""Blender 5.3 | dimensions in drawing pixels above the sole."""
import bpy as B, math, time
from math import sin,cos,pi,sqrt
from mathutils import Vector as V
from pathlib import Path

start=time.time()
out=Path(__file__).resolve().parent
(out/'preview').mkdir(exist_ok=True)
B.ops.wm.read_factory_settings(use_empty=True)
scene=B.context.scene
scene.unit_settings.system='METRIC'
scale=1.45/595
verts,faces,ids,weights=[],[],[],[]
palette=dict(skin='F2AB77',ear='BD694A',hair='191A24',lock='242530',ink='190F17',
             white='FFF5DF',iris='834321',lip='743426',glint='FFFFFF',
             ash='69686B',coal='393940',ivory='E7D4BB',pant='30313A',trim='575760',
             hide='483730',sole='242127',boot='756354',toe='AC947E',steel='B8A794',gold='D59B49')
bones={}
def bone(name,a,b,parent=None):
    bones[name]=(a,b,parent)
def wblend(a,b,t):
    t=min(1,max(0,t))
    return {a:1-t,b:t}
def mesh(rows,c,w=None):
    n=len(rows[0])
    base=len(verts)
    for row in rows:
        for p in row:
            verts.append(V(p)*scale)
            wt=w or joint
            weights.append(wt(*p) if callable(wt) else {wt:1})
    fs=[tuple(reversed(range(base,base+n)))]
    for k in range(len(rows)-1):
        i=base+n*k
        for j in range(n):
            a,b=i+j,i+(j+1)%n
            fs.append((a,b,b+n,a+n))
    fs.append(tuple(range(len(verts)-n,len(verts))))
    faces.extend(fs)
    ids.extend([list(palette).index(c)]*len(fs))
def sp(x,p):
    return math.copysign(abs(x)**p,x)
def loft(c,profile,n=16,p=1,w=None):
    rows=[]
    for z,x,y,a,b in profile:
        rows.append([(x+a*sp(cos(i*2*pi/n),p),y+b*sp(sin(i*2*pi/n),p),z) for i in range(n)])
    mesh(rows,c,w)
def oval(c,x,y,z,a,b,h,n=12,l=7,w=None):
    loft(c,[(z+h*sin(t),x,y,a*cos(t),b*cos(t)) for t in
            [1.49*(2*i/l-1) for i in range(l+1)]],n,w=w)
def tube(c,points,r,n=8,w=None,axis=(0,1,0),flat=1):
    rows=[]
    for i,q in enumerate(points):
        d=(V(points[min(i+1,len(points)-1)])-V(points[max(i-1,0)])).normalized()
        u=V(axis).cross(d).normalized()
        v=d.cross(u)*flat
        rad=r[i] if isinstance(r,list) else r
        rows.append([V(q)+rad*(cos(j*2*pi/n)*u+sin(j*2*pi/n)*v) for j in range(n)])
    mesh(rows,c,w)
def line(c,pts,r=1,n=6):
    tube(c,pts,r,n,axis=(0,0,1) if abs(pts[0][1]-pts[-1][1])>abs(pts[0][2]-pts[-1][2])+5 else (0,1,0))
def box(c,x,y,z,a,b,h):
    loft(c,[(z+dz*h,x,y,a*s,b*s) for dz,s in [(-1,.91),(-.84,1),(.84,1),(1,.91)]],8,.28)
bone('Root',(0,0,0),(0,0,40))
bone('Hips',(0,0,264),(0,0,310),'Root')
bone('Spine',(0,0,310),(0,0,375),'Hips')
bone('Chest',(0,0,375),(0,0,439),'Spine')
bone('Neck',(0,0,439),(0,0,476),'Chest')
bone('Head',(0,0,476),(0,0,560),'Neck')
joint='Head'
loft('skin',[(z,0,y,a,b) for z,y,a,b in [
 (464,-28,5,7),(467,-25,14,15),(474,-18,25,26),(484,-9,32,37),
 (495,-4,37,44),(507,-3,39,45),(519,-2,40,46),(534,1,42,46),
 (551,3,40,42),(565,5,30,31),(574,6,14,17)]],28,.83)
oval('skin',0,-48,495,6,6,4)
loft('skin',[(493,0,-47,5,5),(497,0,-48,5,5),(509,0,-46,3,2)],12)
line('lip',[(-14,-43.8,486.8),(-10,-46,485),(0,-46.7,484.6),(10,-46,485),(14,-43.8,486.8)],[.25,.63,.7,.63,.25])
for s in [-1,1]:
    oval('skin',s*40,0,501,9,7,13)
    oval('ear',s*42,-5,502,5,3,8)
    oval('skin',s*40,-7,499,3,2,4)
    oval('ear',s*3,-52.6,493,1.3,.7,.65,8,4)
    # Eyes follow the curvature of the cheeks
    def eye(x,y,z):
        return (s*x,y+.31*(x-17),z)
    for c,y,a,h in [('white',-45,11,7.1),('iris',-47.2,6.4,6.9),('ink',-48,3.8,5.4)]:
        rows=[]
        for j in range(9):
            t=(j-4)*.38
            rows.append([eye(17+a*cos(t)*cos(i*pi/8),y+2*cos(t)*sin(i*pi/8),511+h*sin(t)) for i in range(16)])
        mesh(rows,c)
    oval('glint',s*17-2,-50.3-.62*s,514,1.6,1,1.6,8,5)
    line('ink',[eye(x,-47.4,z) for x,z in [(6,511),(10,516),(16,518),(22,518),(28,515),(31,516)]],[.4,1.2,1.6,1.6,1,.1])
    line('ink',[eye(x,-46,z) for x,z in [(7,522),(12,524),(21,527),(26,527),(32,523)]],[1,2.5,2.8,2,.15])
# Hair cap and curved, tapered locks
loft('hair',[(z,0,y,a,b) for z,y,a,b in [(477,26,13,15),(490,24,30,24),(503,22,41,32),(521,16,49,42),(536,5,54,56),(552,4,55,55),(568,4,46,48),(579,4,32,36),(583,5,13,17)]],24)
def tuft(a,b,c,r,axis=(0,1,0)):
    pts=[V(a)*(1-t)**2+V(b)*2*t*(1-t)+V(c)*t*t for t in [0,.22,.45,.68,.86,1]]
    tube('lock',pts,[r*f for f in [.48,.93,1,.65,.29,.02]],8,axis=axis,flat=.57)
for a,b,c,r in [
 ((24,-28,567),(3,-64,553),(-10,-53,521),15),
 ((21,-27,567),(24,-60,545),(3,-54,527),12),
 ((8,-31,570),(-27,-59,556),(-34,-40,516),14),
 ((23,-29,567),(42,-44,544),(36,-26,506),13),
 ((20,-23,567),(44,-43,547),(61,-13,534),10),
 ((-1,-23,569),(-39,-42,557),(-61,-13,549),12),
 ((22,1,571),(0,2,578),(-18,-19,595),10),
 ((16,-4,569),(27,-7,581),(11,-12,591),7)]:
    tuft(a,b,c,r)
for s in [-1,1]:
    for y in [-20,7,29]:
        tuft((s*27,y,568),(s*52,y-8,547),(s*(40 if y<0 else 50),y,503 if y<0 else 516),14,(1,0,0))
    for z in [529,544,559]:
        tuft((s*32,4,z+12),(s*55,12,z-8),(s*(65-(z-529)*.42),32,z+2),10)
    for x in [9,25,39]:
        tuft((s*x*.65,32,562),(s*x,71,525),(s*x*.84,31,464+x*.55),16)
    tuft((s*10,17,567),(s*21,54,562),(s*32,66,514),16,(1,0,0))
joint='Neck'
loft('skin',[(425,0,0,25,24),(449,0,0,17,17),(483,0,1,16,16)])
def torso(x,y,z):
    return wblend('Hips','Spine',(z-306)/44) if z<360 else wblend('Spine','Chest',(z-360)/46)
joint=torso
loft('ash',[(z,0,0,a,b) for z,a,b in [(272,58,43),(302,54,41),(321,58,42),(333,53,39),(365,53,38),(403,60,41),(434,66,36),(443,52,30),(451,23,22)]],24,.84)
loft('ivory',[(271,0,0,59,44),(279,0,0,58,44)],24,.84)
# Open standing collar
for s in [-1,1]:
    pts=[(s*32*cos(i*.126),30*sin(i*.126),454+5*sin(i*.126)) for i in range(-6,14)]
    tube('coal',pts,4,10,axis=(0,0,1),flat=3)
    tube('ivory',[(x,y,z+11) for x,y,z in pts],2,6,axis=(0,0,1))
loft('skin',[(427,0,-32,2,5),(442,0,-23,14,14),(452,0,-10,17,18),(463,0,0,16,17)])

for s in [-1,1]:
    tube('coal',[(s*22,-37,411),(s*22,-34,431),(s*29,-23,446)],[7,9,5],10,flat=.6)
    line('ivory',[(s*x,y,z) for x,y,z in [(30,-40,274),(27,-41,311),(23,-38,353),(21,-39,412),(24,-27,442),(35,-15,456)]],4)
    line('coal',[(s*25,-25,453),(s*9,-38,421),(0,-42,401)],5)
    for f in [-1,1]:
        line('ivory',[(s*x,f*y,z) for x,y,z in [(21 if f<0 else 0,40 if f<0 else 42,411 if f<0 else 406),(28,39,412),(47,30,415),(59,14,416)]],2.4)
    line('ivory',[(s*44,-28,339),(s*51,-22,323)],2.5)
line('coal',[(0,-43,401),(0,-43,373)],1.6)
box('steel',0,-45,388,2,1,6)
joint='Hips'
loft('hide',[(295,0,0,59,46),(314,0,0,59,46)],24,.82)
box('steel',0,-47,304,13,3,10)
box('hide',0,-50,304,10,1,7)
box('steel',-7,-52,304,5,1,1)
loft('pant',[(250,0,0,48,33),(265,0,0,56,39),(286,0,0,53,38)],20)

for s,suffix in [(1,'.L'),(-1,'.R')]:
    thigh,shin,foot,upper,lower,hand,clav=[k+suffix for k in ('Thigh','Shin','Foot','UpperArm','Forearm','Hand','Clavicle')]
    hip=(26*s,0,264)
    knee=(41*s,-4,164)
    ankle=(52*s,0,66)
    bone(thigh,hip,knee,'Hips')
    bone(shin,knee,ankle,thigh)
    bone(foot,ankle,(65*s,-65,23),shin)
    shoulder=(55*s,0,419)
    elbow=(99*s,0,372)
    wrist=(151*s,-5,315)
    bone(clav,(7*s,0,427),shoulder,'Chest')
    bone(upper,shoulder,elbow,clav)
    bone(lower,elbow,wrist,upper)
    bone(hand,wrist,(183*s,-8,277),lower)
    for x,y in [(32,-41),(52,-22),(32,41)]:
        box('coal',s*x,y,305,4,5,12)
    joint=lambda x,y,z:wblend(thigh,'Hips',(z-242)/34)
    def leg(c,rows,p=.96):
        loft(c,[(z,s*x,y,a,b) for z,x,y,a,b in rows],16,p)
    leg('pant',[(182,39,0,29,33),(204,36,0,29,34),(238,31,0,28,36),(258,28,0,29,38),(277,26,0,27,34)])
    leg('trim',[(176,40,0,29,34),(179,40,0,30,35),(190,38,0,30,35)])
    box('coal',56*s,-21,222,9,9,23)
    box('trim',56*s,-23,239,10,10,6)
    joint=lambda x,y,z:wblend(shin,thigh,(z-150)/28)
    leg('skin',[(83,52,0,13,14),(104,51,1,15,16),(129,48,3,17,19),(148,44,0,17,17),(158,42,-3,16,17),(165,41,-4,16,18),(172,40,-3,17,18),(193,38,0,21,22)])
    joint=shin
    leg('coal',[(70,52,0,15,16),(101,51,0,16,17),(106,51,0,16,17)])
    joint=foot
    leg('sole',[(0,60,-20,26,53),(3,60,-20,27,54),(13,60,-20,27,54)],.66)
    leg('toe',[(13,60,-20,27,54),(17,60,-20,27,54)],.66)
    leg('boot',[(16,60,-20,26,53),(28,60,-19,26,52),(36,58,-13,24,44),(48,54,-3,21,30),(62,52,0,20,24),(85,52,1,21,24)],.74)
    leg('toe',[(16,65,-53,23,21),(26,65,-52,22,21),(33,64,-51,19,18),(37,64,-49,11,11)])
    leg('coal',[(71,52,0,23,27),(87,52,0,23,27),(90,52,0,20,23)])
    leg('coal',[(31,55,-47,13,8),(42,53,-36,16,10),(59,52,-24,16,7),(91,52,-23,14,6)],.72)
    for d in [-1,1]:
        line('hide',[(52*s+d*17,-18,82),(52*s+d*17,-18,59),(56*s+d*18,-34,37),(60*s+d*22,-39,28)],2.6)
    for z,y in [(39,-43),(50,-33),(61,-29),(72,-29)]:
        for d in [-1,1]:
            x=54*s
            line('sole',[(x+d*13,y+3,z),(x,y,z+5),(x-d*13,y+4,z+10)],1.45)
            oval('steel',x+d*13,y+3,z,2,2,2,6,4)
    joint=lambda x,y,z:wblend(lower,upper,(z-360)/25)
    tube('skin',[(s*x,y,z) for x,y,z in [(81,0,392),(94,0,378),(99,0,372),(104,-1,366),(117,-2,353),(137,-4,330),(151,-5,315)]],[16,14,14,14,15,12,10],14)
    joint=lambda x,y,z:wblend(upper,clav,(abs(x)-43)/26)
    tube('ash',[(s*x,0,z) for x,z in [(41,422),(53,420),(65,411),(79,394),(91,381)]],[20,26,26,23,21],16)
    tube('ivory',[(s*x,0,z) for x,z in [(83,390),(85,388),(95,378),(96,377)]],[23,25,25,23],16)
    joint=hand
    tube('hide',[(146*s,-5,321),(155*s,-6,310),(167*s,-7,293),(170*s,-8,287)],[15,16,16,15],12,flat=.64)
    tube('sole',[(144*s,-5,323),(155*s,-6,311)],[14,15],12)
    for i in range(4):
        x=163+i*6
        z=288-i*2.4
        end=(s*(x+9),-11,z-17+abs(i-2)*2)
        tube('hide',[(s*(x-6),-8,z+14),(s*x,-9,z)],[4.6,4],8)
        tube('skin',[(s*x,-9,z+2),end,(end[0]+s,-12,end[2]-2)],[3.6,3,1.7],8)
    tube('hide',[(159*s,-9,302),(157*s,-17,288)],[7,5])
    tube('skin',[(157*s,-17,289),(160*s,-20,277),(161*s,-20,275)],[4.6,4,2])
# Create one skinned mesh
data=B.data.meshes.new('Scout')
data.from_pydata(verts,[],faces)
data.update()
obj=B.data.objects.new('Scout',data)
scene.collection.objects.link(obj)
for name,h in palette.items():
    m=B.data.materials.new(name)
    rgb=[((v/255+.055)/1.055)**2.4 for v in bytes.fromhex(h)]
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=m.diffuse_color
    bs.inputs['Roughness'].default_value=.82
    bs.inputs['Specular IOR Level'].default_value=.16
    data.materials.append(m)
for p,i in zip(data.polygons,ids):
    p.material_index=i
    p.use_smooth=len(p.vertices)==4
print('STATS',len(verts),len(data.loop_triangles),obj.dimensions[:],flush=True)
arm=B.data.armatures.new('Biped')
rig=B.data.objects.new('Boy',arm)
scene.collection.objects.link(rig)
B.context.view_layer.objects.active=rig
rig.select_set(True)
B.ops.object.mode_set(mode='EDIT')
for name,(a,b,parent) in bones.items():
    e=arm.edit_bones.new(name)
    e.head,e.tail=V(a)*scale,V(b)*scale
    if parent:
        e.parent=arm.edit_bones[parent]
B.ops.object.mode_set(mode='OBJECT')
arm.display_type='STICK'
obj.parent=rig
obj.modifiers.new('Skin','ARMATURE').object=rig
groups={k:obj.vertex_groups.new(name=k) for k in bones}
for i,wt in enumerate(weights):
    for k,v in wt.items():
        if v>0:
            groups[k].add([i],v,'REPLACE')

from mathutils import Euler
scene.render.fps=24
rig.animation_data_create()
for label,length in [('Idle',72),('Walk',24)]:
    act=B.data.actions.new(label)
    act.use_fake_user=True
    rig.animation_data.action=act
    for f in range(length+1):
        t=2*pi*f/length
        walk=label=='Walk'
        swing=sin(t) if walk else 0
        rot={'Chest':(.022*cos(t),0,.09*swing),'Head':(-.02*cos(t),0,-.06*swing)}
        for s,k in [(1,'.L'),(-1,'.R')]:
            bend=max(0,s*cos(t))*.69+.07 if walk else 0
            rot['Thigh'+k]=(-s*swing*.39-bend*.44,0,0)
            rot['Shin'+k]=(bend,0,0)
            rot['Foot'+k]=(s*swing*.29-bend*.3,0,0)
            rot['UpperArm'+k]=(s*swing*.39,s*(.55+.025*sin(t)),0)
            rot['Forearm'+k]=(-.18-.09*swing*s,0,0)
        for pb in rig.pose.bones:
            basis=pb.bone.matrix_local.to_quaternion()
            pb.rotation_quaternion=basis.inverted() @ Euler(rot.get(pb.name,(0,0,0))).to_quaternion() @ basis
            pb.keyframe_insert('rotation_quaternion',frame=f+1)
        hips=rig.pose.bones['Root']
        hips.location.y=0
        B.context.view_layer.update()
        # Translate the root by the lowest transformed sole point.
        if walk:
            soles=[]
            for k in ['Foot.L','Foot.R']:
                foot_pose=rig.pose.bones[k].matrix @ arm.bones[k].matrix_local.inverted()
                soles.extend((foot_pose @ v).z for v,wt in zip(verts,weights) if v.z==0 and k in wt)
            hips.location.y=-min(soles)
        hips.keyframe_insert('location',frame=f+1)
rig.animation_data.action=None
for pb in rig.pose.bones:
    pb.matrix_basis.identity()
    pb.location=(0,0,0)
    pb.rotation_quaternion=(1,0,0,0)
scene.frame_end=73
scene.frame_set(1)
obj.select_set(True)
B.context.view_layer.update()
print('SIZE',obj.dimensions[:],flush=True)
B.ops.export_scene.fbx(filepath=str(out/'boy.fbx'),use_selection=True,add_leaf_bones=False,bake_anim_use_nla_strips=False,bake_anim_use_all_bones=True,bake_anim_simplify_factor=0)
B.ops.export_scene.gltf(filepath=str(out/'boy.glb'),use_selection=True,export_animation_mode='ACTIONS')
scene.render.engine='CYCLES'
scene.cycles.samples=16
scene.cycles.use_denoising=True
scene.cycles.max_bounces=2
scene.view_settings.view_transform='Standard'
scene.world=B.data.worlds.new('Studio')
scene.world.use_nodes=True
bg=scene.world.node_tree.nodes.get('Background')
bg.inputs[0].default_value=(1,1,1,1)
tree=scene.world.node_tree
mix=tree.nodes.new('ShaderNodeMath')
mix.operation='MULTIPLY_ADD'
mix.inputs[1].default_value=.48
mix.inputs[2].default_value=.53
tree.links.new(tree.nodes.new('ShaderNodeLightPath').outputs['Is Camera Ray'],mix.inputs[0])
tree.links.new(mix.outputs[0],bg.inputs[1])
for pos,power in [((-2,-3,4),165),((2,2,3),170)]:
    B.ops.object.light_add(type='AREA',location=pos)
    light=B.context.object
    light.data.energy=power
    light.data.size=3
    light.rotation_euler=(V((0,0,.8))-light.location).to_track_quat('-Z','Y').to_euler()
B.ops.object.camera_add()
cam=scene.camera=B.context.object
cam.data.type='ORTHO'
cam.data.ortho_scale=720*scale
scene.render.resolution_x=480
scene.render.resolution_y=720
scene.render.resolution_percentage=100
B.context.preferences.filepaths.save_version=0
for name,angle in [('front',0),('side',pi/2),('back',pi),('three_quarter',.69)]:
    cam.location=(4*sin(angle),-4*cos(angle),280*scale)
    cam.rotation_euler=(pi/2,0,angle)
    scene.render.filepath='//preview/'+name+'.png'
    if name=='front':
        B.ops.object.select_all(action='DESELECT')
        B.context.view_layer.objects.active=rig
        rig.select_set(True)
        B.ops.wm.save_as_mainfile(filepath=str(out/'boy.blend'))
    B.ops.render.render(write_still=True)
print('TIME',time.time()-start)

# Optional comparison at the original image scale, without resampling.
import os
import numpy as np
ref=Path(os.environ.get('BOY_REFERENCE',r'C:\Users\tenta\wolf-reference\boy_turnaround.jpg'))
def pixels(path):
    img=B.data.images.load(str(path))
    a=np.empty(len(img.pixels),dtype=np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1],img.size[0],4)
if ref.exists():
    sheet=np.ones((1440,1280,4),np.float32)
    sheet[720:]=pixels(ref)
    for name,x,half in [('front',254,223),('side',644,147),('back',1037,220)]:
        sheet[:720,x-half:x+half]=pixels(out/'preview'/(name+'.png'))[:,240-half:240+half]
    img=B.data.images.new('Comparison',1280,1440,float_buffer=False)
    img.pixels.foreach_set(sheet.ravel())
    img.filepath_raw=str(out/'preview/comparison.png')
    img.file_format='PNG'
    img.save()
