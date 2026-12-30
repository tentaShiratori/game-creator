import bpy as b, math, os
from math import sin,cos,pi
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parent
b.ops.wm.read_factory_settings(use_empty=True)
sc=b.context.scene
sc.unit_settings.system='METRIC'
def pos(x,y,z):return Vector((x,y-675,622-z))*.00213
V=[];F=[];M=[];W=[]
# Sections (lateral centre, depth, image height, half width, sagittal radius)
# axis angle measured from the vertical, towards the hindquarters.
def loft(rows,color,bone,a=0,n=16,lean=0,tilt=0):
    start=len(V)
    for j,row in enumerate(rows):
        x,y,z,r,h=row[:5]
        t=row[5] if len(row)>5 else a
        for i in range(n):
            u=cos(i*2*pi/n);v=sin(i*2*pi/n)
            X=x+r*u;Y=y+h*v*cos(t)+lean*r*u;Z=z-h*v*sin(t)+tilt*r*u
            V.append(pos(X,Y,Z))
            W.append(bone(Y,Z) if callable(bone) else {bone:1})
            k=start+j*n+i;l=start+j*n+(i+1)%n
            if j:
                F.append((k-n,l-n,l,k))
                M.append(color(j,sin((i+.5)*2*pi/n),i) if callable(color) else color)
    for j in (0,len(rows)-1):
        F.append(tuple(range(start+j*n,start+j*n+n)))
        M.append(color if isinstance(color,int) else M[-2])
def ball(x,y,z,r,h,d,c,g='Head',lean=0,tilt=0,n=12):
    loft([(x,y,z-d*cos(q*pi/8),r*sin(q*pi/8),h*sin(q*pi/8)) for q in (.15,1,2,3,4,5,6,7,7.85)],c,g,n=n,lean=lean,tilt=tilt)
def mix(v,keys):
    if v<=keys[0][0]:return {keys[0][1]:1}
    for (p,f),(q,g) in zip(keys,keys[1:]):
        if v<=q:
            w=(v-p)/(q-p)
            return {f:1-w,g:w}
    return {keys[-1][1]:1}
def body(y,z):return mix(y,[(577,'Chest'),(670,'Spine'),(765,'Hip')])
loft([(0,y,(t+d)/2,r,(d-t)/2) for y,t,d,r in [
(480,302,342,13),(497,270,381,47),(534,246,405,72),(570,242,417,79),(605,245,423,78),(642,254,422,71),(679,259,410,61),(710,260,390,54),(740,259,377,55),(770,259,383,63),(806,266,395,66),(839,282,395,54),(858,307,378,36),(867,330,359,13)]],
lambda j,v,i:1 if v>(.18 if j<8 else .41) else 2 if v<-.65 else 0,body,pi/2,24)
def neck(y,z):return mix(z,[(185,'Head'),(247,'Neck'),(336,'Chest')])
loft([(0,469,144,35,36),(0,478,176,57,56),(0,493,209,68,67),(0,518,242,76,79),(0,540,279,81,89),(0,549,318,76,81),(0,552,354,66,67),(0,558,389,46,47),(0,565,413,12,17)],
lambda j,v,i:2 if v<-.58 else 1 if j in (4,5) or v>.6 else 0,neck,n=24)
# pointed locks
def lock(p,q,r,h,c,g):
    loft([(*(u+(v-u)*t for u,v in zip(p,q)),r*w,h*w) for t,w in [(0,.55),(.28,1),(.59,.76),(.84,.34),(1,.018)]],c,g,n=9)
for s in (-1,1):
    for j in range(4):
        lock((36*s,493+j*20,156+j*23),((73+j*3)*s,560+j*27,212+j*21),27,37,0 if j<2 else 1,neck)
        lock((39*s,485+j*14,208+j*24),((63-j*8)*s,459+j*17,289+j*29),29,29,0 if j%2==0 else 1,neck)
        lock((27*s,462+j*11,207+j*27),((43-j*9)*s,446+j*16,275+j*35),19,16,2,neck)
lock((0,457,217),(0,493,375),45,25,2,neck)
lock((0,484,302),(0,520,422),52,23,2,neck)
for s in (-1,1):
    lock((s*23,455,239),(s*6,469,337),27,19,2,neck)
    lock((s*6,459,137),(s*3,478,106+s*4),13,16,0,'Head')
    lock((s*34,882,381),(s*42,916,456),13,27,0,'Tail1')
# Skull and jaw
loft([(0,y,z,r,h) for y,z,r,h in [(406,200,17,13),(415,189,27,25),(433,180,45,42),(442,177,60,52),(464,176,66,59),(483,179,65,59),(504,183,55,50),(522,188,34,33),(531,190,8,10)]],lambda j,v,i:2 if v<-.39 else 0,'Head',pi/2,24)
loft([(0,y,z,r,h) for y,z,r,h in [(375,220,11,9),(381,221,18,15),(392,221,23,21),(405,218,27,27),(420,212,32,30),(438,208,40,31),(460,205,43,24)]],lambda j,v,i:0 if v>.66 else 2,'Head',pi/2,20)
ball(0,375,217,16,11,12,3)
for s in (-1,1):
    ball(s*8,366,217,3.6,1.6,2.5,4)
    loft([(s*x,y,z,r,h) for x,y,z,r,h in [(0,375,229,1.4,1.2),(6,376,230,1.6,1.3),(12,380,233,2,1.3),(20,390,236,2,1.25),(26,407,235,2,1.3),(32,422,229,2,1.6),(39,440,223,1,1)]],4,'Head',pi/2,8)
    for j in range(3):
        lock((s*45,454+j*7,142+j*17),(s*(80+j*3),491+j*13,174+j*20),21,33,0,'Head')
        lock((s*34,441+j*4,181+j*11),(s*(77-j*7),506-j*8,211+j*12),24,32,2,'Head')
    for inner in (False,True):
        loft([(s*x,y,z,r,h) for x,y,z,r,h in ([(59,478,87,1,1),(57,475,100,6,5),(52,472,120,12,8),(46,472,141,15,9),(44,478,151,10,6)] if inner else [(60,481,70,2,2),(59,482,78,7,6),(55,486,97,14,11),(50,490,120,21,17),(44,492,142,26,22),(40,491,162,21,19)])],2 if inner else 1,'Head',lean=-.25*s)
    # angled eye masks
    for x,y,z,r,h,d,c in [(24,413,164,11,6,7,2),(28,414,177,16,6,8.8,4),(28,412,178,13,6,6.5,5),(27,409,178,8,5,7,6),(27,406,177,4,3,5.6,4),(25,403,175,1.7,1,1.8,5)]:
        ball((x-3)*s,y+7,z,r,h,d,c,lean=.56*s,tilt=-.32*s,n=16)

# Dark nape, widening from the crown into the neck ruff
loft([(0,486,110,3,4),(0,498,124,13,14),(0,517,148,19,20),
      (0,531,169,25,23),(0,551,190,33,23),(0,572,211,42,24),
      (0,589,230,51,22),(0,606,249,33,15),(0,618,262,2,2)],3,neck)
for s in (-1,1):
    for j in range(4):
        lock((s*(8+j*7),502+21*j,123+24*j),
             (s*(24+j*14),544+24*j,160+29*j),12+j*2,15,3,neck)

B={}
def bone(name,p,q,parent=None):B[name]=(pos(*p),pos(*q),parent)
bone('Root',(0,675,622),(0,675,552))
bone('Hip',(0,790,338),(0,714,332),'Root')
bone('Spine',(0,714,332),(0,610,330),'Hip')
bone('Chest',(0,610,330),(0,543,293),'Spine')
bone('Neck',(0,543,293),(0,479,196),'Chest')
bone('Head',(0,479,196),(0,375,218),'Neck')
for s in (-1,1):
    for back in (False,True):
        suffix=('Hind' if back else 'Fore')+('.L' if s>0 else '.R')
        x=s*(47 if back else 50)
        y=873 if back else 565
        joints=([(797,323),(774,410),(875,503),(873,590),(839,612)] if back else [(543,316),(573,409),(566,540),(565,590),(520,612)])
        names=[k+suffix for k in ('Upper','Lower','Ankle','Paw')]
        parent='Hip' if back else 'Chest'
        for k,p,q in zip(names,joints,joints[1:]):
            bone(k,(x,*p),(x,*q),parent)
            parent=k
        def weights(y,z):
            keys=[(268,'Hip' if back else 'Chest'),(342,names[0])]
            for i,(_,d) in enumerate(joints[1:4]):
                keys.extend([(d-19,names[i]),(d+19,names[i+1])])
            return mix(z,keys)
        rows=[(796,276,6,9),(797,291,25,40),(799,324,31,54),(800,355,31,56),(794,383,29,58),(795,409,27,50),(809,432,25,47),(826,454,22,39),(852,481,18,29),(870,499,16,23),(875,512,15,17),(875,540,14,14),(874,566,15,14),(870,584,17,16)] if back else [(553,254,10,17),(552,282,23,39),(549,319,31,52),(551,354,32,52),(560,387,28,47),(568,410,24,39),(569,433,22,32),(568,468,19,25),(566,505,17,21),(566,530,16,18),(566,548,17,18),(564,568,17,16),(561,584,19,18)]
        rows.extend([(y-10,594,23,25),(y-14,606,25,29),(y-15,616,24,27),(y-15,621,20,23)])
        loft([(x*(.83 if z<340 else 1),u,z,r,h) for u,z,r,h in rows],lambda j,v,i:2 if rows[j][1]> (509 if back else 495)+24*v else 0,weights)
        for i in (-1,0,1):
            u=y-34+4*abs(i)
            ball(x+15*i,u,609,10,16,13,2,names[-1],n=10)
            ball(x+15*i,u-14,616,3.2,5,5,3,names[-1],n=8)
tail=[(823,311),(882,359),(903,430),(945,470),(1004,479)]
for j in range(4):bone('Tail'+str(j),(0,*tail[j]),(0,*tail[j+1]),'Tail'+str(j-1) if j else 'Hip')
def tw(y,z):return mix(y+z,[(1120,'Hip'),(1180,'Tail0'),(1290,'Tail1'),(1370,'Tail2'),(1440,'Tail3')])
loft([(0,y,z,r,h,t) for y,z,r,h,t in [(824,311,23,23,.85),(856,327,32,34,.72),(880,357,36,36,.46),(893,389,39,39,.3),(902,417,43,42,.4),(918,447,44,40,.7),(938,465,40,35,1.1),(959,476,30,26,1.39),(982,480,17,14,1.57),(1005,479,1,1,1.57)]],lambda j,v,i:1 if j<5 else 0 if j<7 else 2,tw)
for s in (-1,1):
    for j in range(3):
        lock((s*24,873+19*j,351+40*j),(s*(43-j*3),886+32*j,431+31*j),15,24,1 if j==0 else 0,tw)
mesh=b.data.meshes.new('Wolf')
mesh.from_pydata(V,[],F)
ob=b.data.objects.new('Wolf',mesh)
sc.collection.objects.link(ob)
for name,h in zip(['Ash','Slate','Ivory','Nose','Ink','White','Amber'],['797980','41434c','e5d2bc','28262a','100e12','e1d5bd','f59817']):
    m=b.data.materials.new(name)
    m.diffuse_color=tuple((i/255)**2.2 for i in bytes.fromhex(h))+(1,)
    m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=m.diffuse_color
    bs.inputs['Roughness'].default_value=.78
    mesh.materials.append(m)
for p,c in zip(mesh.polygons,M):p.material_index=c;p.use_smooth=True
import bmesh
bm=bmesh.new();bm.from_mesh(mesh)
bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
bm.to_mesh(mesh);bm.free()
data=b.data.armatures.new('Canine')
rig=b.data.objects.new('Rig',data);sc.collection.objects.link(rig)
ctx=b.context.view_layer
ctx.objects.active=rig;rig.select_set(True)
b.ops.object.mode_set(mode='EDIT')
for k,(p,q,parent) in B.items():
    e=data.edit_bones.new(k);e.head=p;e.tail=q
    if parent:e.parent=data.edit_bones[parent]
    ob.vertex_groups.new(name=k)
b.ops.object.mode_set(mode='OBJECT')
for i,w in enumerate(W):
    for k,v in w.items():ob.vertex_groups[k].add([i],v,'REPLACE')
ob.parent=rig
ob.modifiers.new('Skin','ARMATURE').object=rig
data.display_type='STICK'
sc.render.fps=30
rig.animation_data_create()
for act,length in [('Walk',30),('Idle',90)]:
    action=b.data.actions.new(act);action.use_fake_user=True
    rig.animation_data.action=action
    for f in range(31):
        t=2*pi*f/30
        for k,p in rig.pose.bones.items():
            p.rotation_mode='XYZ'
            r=0;w=0
            if k.startswith('Tail'):w=.085*sin(t-int(k[-1])*.55)
            if k=='Head':r=.031*sin(t+.4)
            if k=='Neck':r=.024*sin(t)
            if k=='Chest' and act=='Idle':r=.012*sin(t)
            if act=='Walk' and k.endswith(('.L','.R')):
                # Solve in the sagittal plane. Keep the paw level.
                hind='Hind' in k
                suffix=('Hind' if hind else 'Fore')+k[-2:]
                phase=(t/(2*pi)+.5*(k.endswith('.R'))+.39*hind)%1
                u=max(0,(phase-.58)/.42)
                lift=sin(pi*u)**2
                stride=39
                dy=stride*(2*phase/.58-1 if not u else cos(pi*u))
                A,L,C=[(B[key+suffix][1]-B[key+suffix][0])/.00213 for key in ('Upper','Lower','Ankle')]
                angle=lambda v:math.atan2(v.y,-v.z)
                ankle=angle(C)+(-.46 if hind else .64)*lift
                target=A+L+C+Vector((0,dy,37*lift+(.016-.005*cos(2*t))/.00213))
                target-=Vector((0,sin(ankle),-cos(ankle)))*C.length
                bend=math.acos(max(-1,min(1,(target.length**2-A.length**2-L.length**2)/(2*A.length*L.length))))*(1 if hind else -1)
                upper=angle(target)-math.atan2(L.length*sin(bend),A.length+L.length*cos(bend))
                offsets=[0,upper-angle(A),upper+bend-angle(L),ankle-angle(C),0]
                idx=['Upper','Lower','Ankle','Paw'].index(k[:-len(suffix)])
                r=(offsets[idx+1]-offsets[idx])*p.bone.matrix_local[0][0]
            frame=1+f*length//30
            p.rotation_euler=(r,0,w)
            p.keyframe_insert('rotation_euler',frame=frame)
            if k=='Root':
                p.location.y=(-.016+.005*cos(2*t)) if act=='Walk' else 0
                p.keyframe_insert('location',frame=frame)
sc.frame_end=91
rig.animation_data.action=None
for p in rig.pose.bones:p.matrix_basis.identity()
ctx.update()
ob.select_set(True)
def out(name):return str(D/name)
print('TRIS',sum(len(p.vertices)-2 for p in mesh.polygons))
if '--draft' not in os.sys.argv:
    rig.animation_data.action=action
    sc.frame_set(1)
    b.ops.export_scene.fbx(filepath=out('wolf.fbx'),use_selection=True,add_leaf_bones=False,bake_anim_use_nla_strips=False)
    b.ops.export_scene.gltf(filepath=out('wolf.glb'),use_selection=True,export_animation_mode='ACTIONS')
    rig.animation_data.action=None
    for p in rig.pose.bones:p.matrix_basis.identity()
sc.render.engine='CYCLES';sc.cycles.samples=16;sc.cycles.use_denoising=True
sc.world=b.data.worlds.new('Sky');sc.world.use_nodes=True
sc.world.node_tree.nodes.get('Background').inputs[0].default_value=(.84,.84,.84,1)
sc.view_settings.view_transform='Standard'
sc.render.film_transparent=True
sc.render.resolution_percentage=100
b.ops.object.light_add(type='AREA',location=(2,-3,4))
light=b.context.object;light.data.energy=135;light.data.shape='DISK';light.data.size=4
light.rotation_euler=(Vector((0,0,.6))-light.location).to_track_quat('-Z','Y').to_euler()
b.ops.object.camera_add()
cam=sc.camera=b.context.object;cam.data.type='ORTHO'
import numpy as np
def save(name,pixels):
    h,w,_=pixels.shape
    im=b.data.images.new(name,w,h,alpha=True)
    im.pixels.foreach_set(pixels.astype('f').ravel())
    im.filepath_raw=out(name+'.png');im.file_format='PNG';im.save()
sheet=np.ones((720,1280,4),'f')
for name,direction,width,center,left in [('front',(0,-1,0),320,198,0),('side',(1,0,0),700,350,325),('back',(0,1,0),255,81,1025),('three_quarter',(.72,-1,.19),800,400,0)]:
    sc.render.resolution_x=width;sc.render.resolution_y=720
    cam.data.ortho_scale=max(width,720)*.00213
    cam.rotation_euler=(-Vector(direction)).to_track_quat('-Z','Y').to_euler()
    cam.location=pos(0,675,360)+Vector(direction)*4+(cam.rotation_euler.to_matrix()@Vector(((width/2-center)*.00213,0,0)))
    sc.render.filepath=out(name+'.png')
    b.ops.render.render(write_still=True)
    im=b.data.images.load(sc.render.filepath)
    ar=np.array(im.pixels[:],dtype='f').reshape(720,width,4)
    ar[:,:,:3]=1+(ar[:,:,:3]-1)*ar[:,:,3:]
    ar[:,:,3]=1
    b.data.images.remove(im)
    save(name,ar)
    if name!='three_quarter':sheet[:,left:left+width]=ar
save('turnaround',sheet)
ref=Path.home()/'wolf-reference'/'wolf_turnaround.jpg'
if ref.exists():
    src=b.data.images.load(str(ref))
    if tuple(src.size)==(1280,720):
        save('comparison',np.vstack((sheet,np.array(src.pixels[:]).reshape(sheet.shape))))
    b.data.images.remove(src)
rig.animation_data.action=action;sc.frame_set(1)
b.ops.object.select_all(action='DESELECT')
ctx.objects.active=ob
b.context.preferences.filepaths.save_version=0
b.context.preferences.filepaths.file_preview_type='NONE'
b.ops.wm.save_as_mainfile(filepath=out('wolf.blend'))


