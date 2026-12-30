import bpy,bmesh,os,time
from math import *
from mathutils import Vector
start=time.time()
out=os.path.dirname(os.path.abspath(__file__))
os.chdir(out)
os.makedirs('preview',exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.unit_settings.system='METRIC'
sc.render.fps=24
sc.frame_end=48
S=.8/370
def world(p):
    x,y,z=p
    return Vector((x,y-680,622-z))*S
V,F,M,W=[],[],[],[]
def mix(a,b,t):
    t=max(0,min(1,t))
    return {a:1-t,b:t}
def loft(rows,c,n=16,vertical=False):
    # center, half width, half depth, optional lateral shear
    smooth=n>=16 and len(rows)>=6
    if smooth:
        dense=[]
        for i in range(len(rows)-1):
            a,b,d,e=[Vector(rows[max(0,min(len(rows)-1,i+j))]) for j in (-1,0,1,2)]
            dense.extend([b,(9*(b+d)-a-e)/16])
        rows=dense+[rows[-1]]
    base=len(V)
    kind=(n,len(rows),vertical)
    saddle=kind==(28,27,False)
    face=kind==(28,21,False)
    limb=vertical and n==16 and len(rows) in (25,27)
    brush=kind==(20,21,False)
    for i,(x,y,z,r,h,*extra) in enumerate(rows):
        for j in range(n):
            u=sin(tau*j/n)
            v=-cos(tau*j/n)
            p=(x+r*u,y+(v*h if vertical else 0)+(extra[0]*u if extra else 0),z+(0 if vertical else v*h))
            k=min(j,n-j)
            if kind==(24,21,True):
                p=(p[0],p[1]+max(v,0)*max(0,1-abs(z-183)/95)*18,p[2])
            if saddle or face:
                edge=6 if saddle else 7
                if saddle:
                    line=333-.30*max(0,min(150,y-635))+((3+i%5) if i%2 else -3-i%4)
                else:
                    line=197+max(0,416-y)*.42-13*exp(-((y-449)/14)**2)+max(0,y-465)*.58+(2 if i%2 else -1)
                line=max(z-h*.65,min(z+h*.65,line))
                angle=acos((z-line)/h)
                angle=angle*k/edge if k<=edge else angle+(pi-angle)*(k-edge)/(14-edge)
                if saddle and k>=8:
                    angle=pi*8/14+(k-8)*pi/14
                    if k==10:angle+=(.04+.012*(i%5))*(-1)**i
                p=(copysign(r*sin(angle),u),y+(9*sin(i*2.3) if saddle and k in (6,10) else (6*(-1)**k if saddle and 605<y<670 and k<6 else 0)),z-h*cos(angle))
            if limb:
                center=14 if front else 18
                side=u*s
                goal=(507-79*(k/8)**1.4-43*max(0,-side) if front else 515-30*k/8)+(-1)**j*7
                f=max(0,1-abs(i-center)/(6 if i>center else 10))
                if not front:f*=max(0,min(1,(i-14)/4))
                p=(p[0],p[1],z+f*(goal-(494 if front else 504)))
                if not front and k==7 and i>=5 and i<18:
                    p=(x+u*r*(.12 if i==5 else .55 if i==6 else 1+(.11+.04*(i%4))*(-1)**i),p[1],p[2])
            if brush and i in (9,10,11,12,13):
                shift=(.73*(-1)**j-.55*v)*max(0,1-abs(i-11)/3)
                neighbor=rows[i+(1 if shift>0 else -1)]
                _,ny,nz,nr,nh=neighbor
                p=Vector(p).lerp(Vector((nr*u,ny,nz+nh*v)),abs(shift))
            if brush and i in (6,8,10,12) and k<=2:
                p=(p[0],p[1]+(2-k)*3,p[2]-(2-k)*1.5)
            V.append(world(p))
            W.append(weight(*p) if callable(weight) else {weight:1})
            if i:
                k=base+i*n+j
                l=base+i*n+(j+1)%n
                F.append((k-n,l-n,l,k))
                m=min(j,n-j-1)
                if saddle:M.append(1 if m<6 and y>=650-7*m else 2 if (m>=10 and y<790) or (y<570 and m>=8) else 0)
                elif face:M.append(2 if m>=7 else 1 if y>510 and m<1 and y<533 else 0)
                elif kind==(24,21,True):
                    band=4<=i<=14 and 10-(i-4)*.62<=m<13-(i-4)*.68
                    M.append(1 if m>=10 and i<10 else 2 if m<4 else 0)
                elif limb:M.append(2 if i>(14 if front else 18) or (not front and m==7 and i>=11) else 0)
                elif brush:M.append(2 if i>12-3.5*v+.5*(-1)**m else 0 if i>8.5-2.3*v+.35*(-1)**m else 1)
                else:M.append(c((i+1)//2 if smooth else i,min(j,n-j-1)) if callable(c) else c)
    for i in (0,len(rows)-1):
        ids=[base+i*n+j for j in range(n)]
        # fan caps
        for j in range(1,n-1):
            F.append((ids[0],ids[j],ids[j+1]))
            M.append(c(max(i//2 if smooth else i,1),n//4) if callable(c) else c)
def oval(x,y,z,r,d,h,c,n=12,shear=0):
    loft([(x,y,z+h*sin(t),r*cos(t),d*cos(t),shear*cos(t)) for t in (-1.46,-1,-.52,0,.52,1,1.46)],c,n,True)
def profile(rows,c,n=24):
    loft([(0,y,(a+b)/2,r,(b-a)/2) for y,a,b,r in rows],c,n)
def tuft(a,b,r,h,c):
    loft([(*(Vector(a).lerp(Vector(b),t)+Vector((0,-5*sin(pi*t),0))),r*f,h*f) for t,f in [(0,.13),(.26,1),(.57,.66),(.83,.29),(1,.025)]],c,8,True)
weight=lambda x,y,z:mix('Chest','Spine',(y-590)/130)
profile([(483,301,351,21),(506,266,385,51),(541,250,410,70),(572,248,417,78),(610,252,423,76),(646,259,420,71),(685,260,408,64),(722,260,385,58),(755,259,373,60),(792,262,376,68),(826,271,389,63),(850,288,380,46),(864,312,360,24),(867,330,345,9)],lambda i,j:1 if j<[0,4,4,5,5,5,5,5,4,4,4,4,4,4][i] else 2 if j>=9 else 0,28)
weight=lambda x,y,z:mix('Neck','Chest',(z-235)/100)
# Continuous neck surface with two chevrons following the front rings
sections=[(132,483,26,28),(155,484,54,55),(185,500,63,79),(216,516,71,81),(245,531,78,83),(273,539,79,88),(307,547,76,87),(341,552,67,79),(373,555,54,62),(404,559,32,37),(418,560,3,5)]
def neck(z):
    for a,b in zip(sections,sections[1:]):
        if z<=b[0]:
            return Vector(a[1:]).lerp(Vector(b[1:]),(z-a[0])/(b[0]-a[0]))
    return Vector(sections[-1][1:])
def mantle(y,z,x):
    w=max(12,(z-100)*.36)
    return y>521 and x<w and z<268+10*cos(x*.23) or 209<z<348 and 559-.44*(z-210)<y<640-.85*(z-210)
base=len(V)
N=80
for i in range(25):
    for j in range(N):
        a=tau*j/N
        k=min(j,N-j)
        d=-cos(a)
        edge=min(1,k/11)
        tooth=(k%2)*(17+6*cos(k*3))*sin(edge*pi)
        top=339-97*edge+tooth
        bottom=378-80*edge+tooth*.72
        z=132+(top-132)*i/12 if i<=12 else top+(bottom-top)*(i-12)/6 if i<=18 else bottom+(418-bottom)*(i-18)/6
        y,r,h=neck(z)
        x=r*sin(a)
        y+=h*d
        if 12<=k<=30 and 200<z<340:
            z+=3*(-1)**k*sin((z-200)*pi/140)
        if k<5 and 235<z<395 and i%2:
            y-=2*(1-k/5)
        V.append(world((x,y,z)));W.append(weight(x,y,z))
        if i:
            idx=len(V)-1
            l=idx+1 if j<N-1 else idx-N+1
            F.append((idx-N,l-N,l,idx))
            m=min(j,N-j-1)
            M.append(2 if m<10 and (5<i<=12 or i>18) else 1 if mantle(y,z,abs(x)) else 0)
for i in [0,24]:
    F.append(tuple(range(base+i*N,base+(i+1)*N)));M.append(2 if i else 0)
for s in [-1,1]:
    for j in range(4):
        tuft((s*15,522+23*j,137+j*24),(s*(21+4*j),561+25*j,165+j*27+4*(j%2)),9,11,0 if j<2 else 1)
# overlapping tapered side fringe
for s in [-1,1]:
    for j in range(8):
        a=1.19+j*.148
        z=341-10*j+5*cos(4*j)
        y,r,h=neck(z)
        x=r*sin(a)
        y-=h*cos(a)
        tuft((s*(x-15),y-15,z-49),(s*(x+4),y+4,z),10,14,1 if 1<=j<=7 else 0)
weight='Head'
head_start=len(F)
profile([(376,209,228,12),(387,202,238,19),(401,196,244,22),(420,184,239,24),(427,156,236,34),(441,137,239,47),(460,120,243,58),(482,112,240,63),(504,123,232,58),(523,141,222,41),(535,169,208,21)],lambda i,j:2 if j>=[0,5,5,5,8,8,8,8,8,9,9][i] else 0,28)
cheeks=[]
from mathutils.bvhtree import BVHTree
skin=BVHTree.FromPolygons(V,F[head_start:])
def surface(x,z):
    hit=skin.ray_cast(world((x,300,z)),Vector((0,1,0)))[0]
    return hit.y/S+680
def patch(s,rows,c,offset):
    base=len(V)
    for i,(x,z,h) in enumerate(rows):
        for q in range(7):
            height=z+h*(q/3-1)
            V.append(world((s*x,surface(s*x,height)-offset,height)))
            W.append({'Head':1})
            if i and q:
                k=len(V)-1
                F.append((k-8,k-7,k,k-1) if s==-1 else (k-1,k,k-7,k-8))
                M.append(c)
profile([(364,212,217,6),(368,207,222,13),(376,204,227,16),(383,206,226,14),(386,210,221,10)],4,16)
for s in [-1,1]:
    oval(s*8,366,214,3,2,2,5,8,s*1)
    # Sample the lip from the side so it cannot jump between jaw surfaces.
    for j in range(121):
        y=382+j*.45
        z=233+3.1*sin(pi*j/120)-9*(j/120)**3
        for dz in (-.72,.72):
            hit=skin.ray_cast(world((90*s,y,z+dz)),Vector((-s,0,0)))[0]
            if hit is None:hit=world((0,y,z+dz))
            V.append(hit+Vector((s*.65*S,0,0)))
            W.append({'Head':1})
        if j:
            k=len(V)-1
            F.append((k-3,k-2,k,k-1));M.append(5)
    patch(s,[(x,233+.10*x,.78) for x in range(13)],5,1)
    patch(s,[(.01,229,4.7),(.55,229,4.7)],5,.6)
    # One swept cheek with a serrated outer rim
    rim=[(149,44),(161,62),(172,77),(176,66),(187,86),(192,72),
         (203,87),(205,73),(214,81),(216,65),(224,70),(226,54),(233,56),(236,34)]
    base=len(V)
    cheeks.append(base)
    for i,(z,x) in enumerate(rim):
        for j in range(32):
            t=(1+sin(tau*j/32))/2
            X=24+(x-24)*t
            Y=435+.85*(X-30)+.009*(X-30)**2+3*cos(tau*j/32)+max(0,z-204)*.52
            Z=z+max(0,46-X)*.018*(194-z)+(max(0,X-45)*.45-7 if i==5 else 0)
            if i==4:Z-=6
            V.append(world((s*X,Y,Z)));W.append({'Head':1})
            if i:
                k=len(V)-1
                l=k+1 if j<31 else k-31
                F.append((k-32,l-32,l,k))
                M.append(2 if i>=6 else 0)
    for i in [0,len(rim)-1]:
        F.append(tuple(range(base+i*32,base+i*32+32)));M.append(2 if i else 0)
    # ears
    for inner in (False,):
        rows=[(33,492,171,17,17),(41,490,139,32,27),(47,485,116,25,20),(55,478,93,14,10),(58,477,76,6,5),(59,477,69,1,1)]
        ear_base=len(V)
        loft([(s*x,y,z,r,h,s*r*.45) for x,y,z,r,h in rows],lambda i,j:2 if i in (2,3,4) and j<3 else 1,20,True)
        for i in range(ear_base,len(V)):
            k=min((i-ear_base)%20,20-(i-ear_base)%20)
            if k<3:V[i].y+=S*(12-3*k)*min(1,(i-ear_base)//20/2,(10-(i-ear_base)//20)/5)
    for j in range(3):
        tuft((s*(40+j*6),482,129+j*5),(s*(55+j*7),506+j*6,153+j*6),6,7,1)
    for j in range(3):
        tuft((s*(37+j*6),473+j*2,148),(s*(42+j*6),463+j*3,119-j*4),4,2,2)
    for r,h,c,d in [(13,7.1,5,.75),(10.5,4.8,6,1.1),(6,6,8,1.3),(5.1,5.1,7,1.5),(2.5,2.5,5,1.9),(.85,.85,6,2.2)]:
        rows=[]
        for j in range(25):
            t=sin((j-12)*.1305)
            x=28+t*r
            z=176.5
            half=h*sqrt(1-t*t)
            if r>6:
                z-=2.5*t+(.5 if c==5 else 0)
                half*=1-.32*abs(t)
            if c in (7,8):
                clip=max(0,half-4.1-1.4*t)
                z+=clip/2
                half-=clip/2
            if r<1:x-=1.7;z-=2
            rows.append((x,z,half))
        patch(s,rows,c,d)
    patch(s,[(15,167,1),(17,165,4),(20,163,6),(24,161,5),(28,160,3),(33,160,.2)],2,.65)
for j in range(-2,3):
    tuft((j*7,469,131),(j*9+4,490,97+abs(j)*6+j%2*4),7,3,0)
bones={}
def bone(name,a,b,parent=None):
    bones[name]=(world(a),world(b),parent)
bone('Root',(0,680,622),(0,620,622))
bone('Spine',(0,798,321),(0,605,305),'Root')
bone('Chest',(0,605,305),(0,535,265),'Spine')
bone('Neck',(0,535,265),(0,485,183),'Chest')
bone('Head',(0,485,183),(0,374,218),'Neck')
legs=[]
limbs=[]
for s in [-1,1]:
    for front in [True,False]:
        x=s*(54 if front else 53)
        suffix=('.F' if front else '.H')+('.L' if s>0 else '.R')
        names=[k+suffix for k in (['Shoulder','Forearm','Carpus','Paw'] if front else ['Thigh','Shin','Hock','Paw'])]
        joints=[(546,312),(574,413),(564,523),(558,590),(533,609)] if front else [(799,316),(815,415),(875,504),(865,590),(844,609)]
        parent='Chest' if front else 'Spine'
        for k,name in enumerate(names):
            bone(name,(x,*joints[k]),(x,*joints[k+1]),parent)
            parent=name
        legs.append((front,s,names))
        def weight(a,y,z):
            if z<340:return mix(("Chest" if front else "Spine"),names[0],(z-283)/57)
            for k,w in enumerate([37,23,15]):
                d=z-joints[k+1][1]
                if d<=w:return mix(names[k],names[k+1],.5+d/(2*w))
            return {names[-1]:1}
        rows=[(556,279,3,6),(552,303,24,40),(550,337,32,47),(557,377,30,43),(570,405,26,36),(573,428,23,29),(570,461,20,24),(566,494,18,22),(564,518,18,21),(563,538,17,21),(560,564,17,20),(554,585,20,22),(550,604,21,21)] if front else [(797,278,3,7),(800,303,25,45),(808,339,31,50),(814,376,32,46),(815,403,29,40),(817,424,26,36),(828,450,24,29),(849,480,21,24),(861,493,19,24),(865,504,18,23),(866,521,16,17),(864,552,15,15),(859,578,16,17),(854,601,20,22)]
        limbs.append(len(V))
        loft([(x*(.48+.43*min(1,(z-278)/63)+.09*max(0,min(1,(z-430)/120))),y+((5 if front else 10)*max(0,min(1,(z-(555 if front else 450))/45))),z,r,h) for y,z,r,h in rows],lambda i,j:2 if i>=(8 if front else 10)+(1 if 2<=j<=5 else 0) else 0,16,True)
        limbs.append(len(V))
        weight=names[-1]
        y=556 if front else 870
        loft([(x,y+d,z,r,h) for d,z,r,h in [(3,576,14,14),(0,587,18,18),(-3,596,23,21),(0,611,24,19),(0,620,22,18),(0,622,19,17)]],2,16,True)
        for j in [-1.5,-.5,.5,1.5]:
            a=x+j*11
            b=y-(25 if front else 21)+abs(j)*5
            oval(a,b,609,6.9,17,13,2,10)
            oval(a,b-15,615,3,5,5,4,8)
tail=[(824,306),(876,356),(907,433),(953,473),(1005,478)]
for k in range(4):
    bone('Tail'+str(k),(0,*tail[k]),(0,*tail[k+1]),'Tail'+str(k-1) if k else 'Spine')
def weight(x,y,z):
    t=(y-835)*.026
    k=max(0,min(2,int(t)))
    return mix('Tail'+str(k),'Tail'+str(k+1),t-k)
profile([(815,286,344,22),(843,286,360,30),(866,297,398,36),(882,317,437,40),(898,345,466,43),(914,379,486,42),(935,414,495,30),(953,438,490,20),(975,452,486,11),(993,470,487,11),(1006,478,480,1)],lambda i,j:1 if i<5 or (i==5 and j<7) else 0 if i<8 else 2,20)
for j in range(6):
    tuft((0,882+15*j,395+15*j),(0,886+16*j,451+10*j),16,13,0 if j<2 else 2)
for j in range(-2,3):
    tuft((j*9,924,459),(j*10,941+3*abs(j),505-6*abs(j)),12,12,2)
mesh=bpy.data.meshes.new('Wolf')
mesh.from_pydata(V,[],F)
obj=bpy.data.objects.new('Wolf',mesh)
sc.collection.objects.link(obj)
for name,col in zip('Slate Mantle Ivory Ash Nose Ink White Amber IrisEdge'.split(),'6c6c6f 3b3f45 d4c5b2 898588 252329 100e13 fff8e8 c98220 683712'.split()):
    mat=bpy.data.materials.new(name)
    rgb=tuple((b/255)**2.2 for b in bytes.fromhex(col))+(1,)
    mat.diffuse_color=rgb
    bs=mat.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=rgb
    bs.inputs['Roughness'].default_value=.72
    mesh.materials.append(mat)
for p,m in zip(mesh.polygons,M):
    p.material_index=m
    p.use_smooth=True
bm=bmesh.new()
bm.from_mesh(mesh)
bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
for f in list(bm.faces):
    if f.calc_area()<1e-9:bm.faces.remove(f)
bm.to_mesh(mesh)
bm.free()
mesh.update()
body=BVHTree.FromPolygons(V,F[:26*28])
normals=[v.normal.copy() for v in mesh.vertices]
for lo,hi in zip(limbs[::2],limbs[1::2]):
    for i in range(lo,hi):
        t=min(1,max(0,(V[i].z/S-258)/45))
        if t:
            n=body.find_nearest(V[i])[1]
            if n.x*V[i].x<0:n.negate()
            normals[i]=normals[i].lerp(n,t).normalized()
for base in cheeks:
    for i in range(base,base+14*32):
        x,y,z=V[i]/S
        n=Vector((x*.8,-42+max(0,abs(x)-43)*.7,z-435)).normalized()
        normals[i]=n if normals[i].y<0 else -n
mesh.normals_split_custom_set_from_vertices(normals)
print('TRIS',len(mesh.loop_triangles),'min area',min(p.area for p in mesh.polygons))
arm=bpy.data.armatures.new('Canine')
rig=bpy.data.objects.new('Canine',arm)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for name,(a,b,parent) in bones.items():
    eb=arm.edit_bones.new(name)
    eb.head,eb.tail=a,b
    if parent:eb.parent=arm.edit_bones[parent]
bpy.ops.object.mode_set(mode='OBJECT')
obj.parent=rig
obj.modifiers.new('Skin','ARMATURE').object=rig
for name in bones:
    g=obj.vertex_groups.new(name=name)
    for i,w in enumerate(W):
        if w.get(name):g.add([i],w[name],'REPLACE')
arm.display_type='STICK'
rig.animation_data_create()
for action,length in [('Walk',24),('Idle',48)]:
    act=bpy.data.actions.new(action)
    act.use_fake_user=True
    rig.animation_data.action=act
    walk=action=='Walk'
    for frame in range(1,length+2):
        t=tau*(frame-1)/length
        def rotate(name,x=0,z=0):
            p=rig.pose.bones[name]
            p.rotation_mode='XYZ'
            p.rotation_euler=(radians(x),0,radians(z))
            p.keyframe_insert(data_path='rotation_euler',frame=frame)
        rotate('Neck',1.7*sin(t*(2 if walk else 1)))
        rotate('Head',-1.3*sin(t*(2 if walk else 1)),1.4*sin(t))
        rotate('Chest',0 if walk else .65*sin(t))
        drop=.014 if walk else 0
        spine=rig.pose.bones['Spine']
        spine.location=spine.bone.matrix_local.to_3x3().inverted()@Vector((0,0,-drop))
        spine.keyframe_insert(data_path='location',frame=frame)
        for k in range(4):rotate('Tail'+str(k),2*sin(t-k*.6),(6 if walk else 3)*sin(t-k*.7))
        for front,s,names in legs:
            a=(t+(pi if s<0 else 0)+(0 if front else pi*.62))%tau
            stride=cos(a) if a<pi else 2*a/pi-3
            # Planar two-link IK. Forearm and carpus move together.
            A,B,_=bones[names[0]]
            C=bones[names[2 if front else 1]][1]
            D=C-A+Vector((0,.078*stride,drop+.042*max(0,sin(a))**2))
            hock=0
            if not front:
                hock=.24*max(0,stride)
                link=bones[names[2]][1]-C
                rotated=link.copy()
                rotated.y=link.y*cos(hock)-link.z*sin(hock)
                rotated.z=link.y*sin(hock)+link.z*cos(hock)
                D+=link-rotated
            L,R=(B-A).length,(C-B).length
            angle=lambda v:atan2(v.y,-v.z)
            bend=acos(max(-1,min(1,(D.length_squared-L*L-R*R)/(2*L*R))))*(-1 if front else 1)
            theta=angle(D)-atan2(R*sin(bend),L+R*cos(bend))
            first=theta-angle(B-A)
            second=theta+bend-angle(C-B)
            for name,val in zip(names,[first,second-first,0,-second] if front else [first,second-first,hock-second,-hock]):
                rotate(name,degrees(val) if walk else 0)
    track=rig.animation_data.nla_tracks.new()
    track.name=action
    track.strips.new(action,1,act)
    track.mute=True
    rig.animation_data.action=None
rig.animation_data.action=bpy.data.actions['Idle']
sc.frame_set(1)
obj.select_set(True)
sc.render.engine='BLENDER_WORKBENCH'
sc.view_settings.view_transform='Standard'
sh=sc.display.shading
sh.light='STUDIO'
sh.studio_light='paint.sl'
sh.color_type='MATERIAL'
sh.show_specular_highlight=False
sh.show_cavity=True
sh.cavity_type='WORLD'
sh.curvature_ridge_factor=.35
sc.world=bpy.data.worlds.new('Paper')
sc.world.color=(1,1,1)
sh.background_type='WORLD'
sc.render.resolution_percentage=100
sc.render.resolution_x=960
sc.render.resolution_y=800
cam=bpy.data.objects.new('Camera',bpy.data.cameras.new('Ortho'))
sc.collection.objects.link(cam)
sc.camera=cam
cam.data.type='ORTHO'
for name,d in [('front',(0,-1,0)),('back',(0,1,0)),('side',(1,0,0)),('three_quarter',(1,-1.25,.28))]:
    cam.data.ortho_scale=800*S
    cam.location=world((0,682,345))+Vector(d)*4
    cam.rotation_euler=(-Vector(d)).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=os.path.join(out,'preview',name+'.png')
    bpy.ops.render.render(write_still=True)
    if name=='side':
        rig.animation_data.action=bpy.data.actions['Walk']
        sc.frame_set(7)
        sc.render.filepath=os.path.join(out,'preview','walk07.png')
        bpy.ops.render.render(write_still=True)
        rig.animation_data.action=bpy.data.actions['Idle']
        sc.frame_set(1)
# Match the reference sheet's pixel scale, ground row and horizontal centers.
import numpy as np
sheet=np.ones((720,1280,4),dtype=np.float32)
for name,center,width in [('front',197,125),('side',682,330),('back',1106,98)]:
    img=bpy.data.images.load(os.path.join(out,'preview',name+'.png'))
    img.scale(800,667)
    data=np.asarray(img.pixels[:],dtype=np.float32).reshape(667,800,4)
    sheet[42:709,center-width:center+width]=data[:,400-width:400+width]
    bpy.data.images.remove(img)
img=bpy.data.images.new('Turnaround',width=1280,height=720)
img.pixels.foreach_set(sheet.ravel())
img.filepath_raw=os.path.join(out,'preview','turnaround.png')
img.file_format='PNG'
img.save()
ref=os.getenv('WOLF_REFERENCE',r'C:\Users\tenta\wolf-reference\wolf_turnaround.jpg')
if os.path.isfile(ref):
    source=bpy.data.images.load(ref)
    comparison=bpy.data.images.new('Comparison',width=1280,height=1440)
    comparison.pixels.foreach_set(np.concatenate((sheet.ravel(),np.array(source.pixels[:],dtype=np.float32))))
    comparison.filepath_raw=os.path.join(out,'preview','comparison.png')
    comparison.file_format='PNG'
    comparison.save()
    bpy.data.images.remove(source)
    bpy.data.images.remove(comparison)
bpy.data.images.remove(img)
if '--draft' not in __import__('sys').argv:
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,'wolf.blend'))
    rig.animation_data.action=None
    for tr in rig.animation_data.nla_tracks:tr.mute=False
    bpy.ops.export_scene.fbx(filepath=os.path.join(out,'wolf.fbx'),use_selection=True,add_leaf_bones=False,bake_anim_use_all_actions=False,bake_anim_simplify_factor=0)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out,'wolf.glb'),use_selection=True,export_animation_mode='NLA_TRACKS')
print('SECONDS',time.time()-start)







