// 翼龍のシルエット3案を SVG と一覧 HTML に書き出す。実行: node silhouettes.mjs
import { writeFileSync } from 'node:fs';
const INK='#0b0b0d', FIRE='#b9b9c0', FIRE2='#d3d3d9';
const f=n=>n.toFixed(1), P=pts=>pts.map(p=>f(p[0])+','+f(p[1])).join(' ');
const poly=(pts,c=INK)=>`<polygon points="${P(pts)}" fill="${c}"/>`;
const lerp=(a,b,t)=>a+(b-a)*t;
function curve(pts,n){ // Catmull-Rom。n を小さくして割れた石のような角を残す
  const o=[]; for(let i=0;i<pts.length-1;i++){const a=pts[Math.max(0,i-1)],b=pts[i],c=pts[i+1],d=pts[Math.min(pts.length-1,i+2)];
    for(let k=0;k<n;k++){const t=k/n;o.push([0,1,2].map(j=>.5*(2*b[j]+(c[j]-a[j])*t+(2*a[j]-5*b[j]+4*c[j]-d[j])*t*t+(3*b[j]-a[j]-3*c[j]+d[j])*t*t*t)));}}
  o.push(pts.at(-1)); return o;}
function limb(pts,n=3){ // [x,y,半径]
  const c=curve(pts,n),L=[],R=[]; c.forEach((p,i)=>{const a=c[Math.max(0,i-1)],b=c[Math.min(c.length-1,i+1)];
    const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy)||1,w=Math.max(.5,p[2]);L.push([p[0]+dy/l*w,p[1]-dx/l*w]);R.push([p[0]-dy/l*w,p[1]+dx/l*w]);});
  return poly([...L,...R.reverse()]);}
function spikes(pts,from,to,count,h,lean=.8){ // 背のとげ。左側(進行方向の上)に生やす
  const c=curve(pts,12),o=[]; for(let i=0;i<count;i++){const t=lerp(from,to,i/(count-1)),k=Math.min(c.length-2,Math.floor(t*(c.length-1)));
    const p=c[k],q=c[k+1],dx=q[0]-p[0],dy=q[1]-p[1],l=Math.hypot(dx,dy),ux=dx/l,uy=dy/l,nx=uy,ny=-ux,H=h(i/(count-1)),w=H*.42;
    const b=[p[0]+nx*p[2]*.8,p[1]+ny*p[2]*.8];
    o.push(poly([[b[0]-ux*w,b[1]-uy*w],[b[0]+nx*H-ux*H*lean,b[1]+ny*H-uy*H*lean],[b[0]+ux*w,b[1]+uy*w]]));} return o.join('');}
function foot(x,y,s=1){return poly([[x-16*s,y-20*s],[x+10*s,y-22*s],[x+26*s,y-12*s],[x+44*s,y],[x+22*s,y-3*s],[x+24*s,y],[x+6*s,y-3*s],[x+4*s,y],[x-14*s,y-3*s],[x-24*s,y]]);}
function wing(sh,el,wr,tips,{w=15,fire=FIRE,jag=.16,root}={}){
  const edge=[]; const all=[...tips,root];
  for(let i=0;i<all.length-1;i++){const a=all[i],b=all[i+1];edge.push(a);
    let nx=-(b[1]-a[1]),ny=b[0]-a[0]; if(nx*(wr[0]-a[0])+ny*(wr[1]-a[1])<0){nx=-nx;ny=-ny;} [[.22,jag*1.5],[.36,jag*.5],[.52,jag*1.9],[.66,jag*.7],[.82,jag*1.3]].forEach(([t,d])=>edge.push([lerp(a[0],b[0],t)+nx*d,lerp(a[1],b[1],t)+ny*d]));}
  edge.push(root);
  const t0=tips[0],bow=[lerp(wr[0],t0[0],.5)-(t0[1]-wr[1])*.07,lerp(wr[1],t0[1],.5)+(t0[0]-wr[0])*.07];
  let s=poly([sh,el,wr,bow,...edge],fire);
  s+=limb([[...sh,w*1.7],[...el,w],[...wr,w*.75]],2);
  tips.forEach((t,i)=>{const mx=lerp(wr[0],t[0],.5),my=lerp(wr[1],t[1],.5),dx=t[0]-wr[0],dy=t[1]-wr[1];const b=.07;
    s+=limb([[...wr,w*.6],[mx+dy*b*-1,my+dx*b,w*.36],[...t,.6]],4);});
  const d=[wr[0]-el[0],wr[1]-el[1]],l=Math.hypot(...d); // 手首の爪
  s+=poly([[wr[0]-d[1]/l*10,wr[1]+d[0]/l*10],[wr[0]+d[0]/l*w*3.4+d[1]/l*w*-.9,wr[1]+d[1]/l*w*3.4],[wr[0]+d[1]/l*10,wr[1]-d[0]/l*10]]);
  return s;}
function head(x,y,rot,s,hornLen,style){
  const g=[];
  g.push(poly([[-34,-20],[0,-31],[34,-25],[58,-12],[104,-3],[122,8],[116,17],[84,15],[52,17],[40,20],[78,27],[100,32],[88,40],[52,41],[14,36],[-10,30],[-34,26]]));
  g.push(poly([[4,30],[-34,58],[-22,22]])); g.push(poly([[-14,24],[-62,40],[-30,8]]));
  const H=hornLen;
  if(style==='sweep'){g.push(limb([[4,-20,15],[-H*.45,-46,12],[-H*1.15,-52,1]],4)); g.push(poly([[36,-22],[22,-52],[2,-80],[-4,-70],[-14,-82],[-20,-68],[-30,-68],[-10,-48],[6,-22]]));}
  if(style==='blade'){g.push(poly([[14,-26],[-H*.5,-40],[-H*1.15,-30],[-H*.5,-18],[-10,-8]])); g.push(poly([[38,-22],[22,-62],[10,-74],[4,-62],[-8,-66],[-10,-52],[-18,-52],[6,-24]]));}
  if(style==='tall'){g.push(limb([[4,-22,15],[-28,-64,12],[-22,-H*1.05,1]],4)); g.push(poly([[52,-14],[50,-58],[44,-74],[36,-62],[28,-70],[22,-54],[14,-56],[20,-22]]));}
  return `<g transform="translate(${x} ${y}) rotate(${rot}) scale(${s})">${g.join('')}</g>`;}
// 大きさ比べのユウ(7歳・約120cm)
const yuu=(x,y,s=1)=>`<g transform="translate(${x} ${y}) scale(${s})" fill="#6f6f78"><circle cx="0" cy="-103" r="16"/><path d="M-13-87 L13-87 L17-45 L12-44 L12 0 L3 0 L0-36 L-3 0 L-12 0 L-12-44 L-17-45Z"/><path d="M14-80 L32-60 L29-55 L12-68Z"/><path d="M31-20 L28-20 L31-132 L34-132Z"/><path d="M33-132 q22-14 24 6 q-6 18-24 6Z"/></g>`;

function A(){ // 王道: 翼を高く広げ、四足で構える
  const sp=[[40,430,2],[130,540,11],[260,560,22],[375,480,46],[480,440,50],[590,425,68],[668,345,42],[700,250,29],[752,190,27]];
  let s='';
  s+=wing([590,390],[622,225],[668,62],[[440,-8],[330,50],[300,170]],{w:10,fire:FIRE2,root:[520,390]});
  s+=limb([[640,440,30],[690,520,19],[672,600,12],[700,668,11]])+foot(704,680,.9);
  s+=limb([[400,490,36],[350,570,24],[300,612,13],[322,668,11]])+foot(326,680,.9);
  s+=wing([560,390],[480,235],[540,60],[[215,20],[120,150],[150,300],[270,410]],{w:15,root:[430,440]});
  s+=limb(sp,4)+spikes(sp,.12,.9,14,t=>16+26*Math.sin(Math.PI*t));
  s+=limb([[590,440,46],[575,535,26],[592,600,15],[600,668,13]])+foot(604,680,1.1);
  s+=limb([[405,490,54],[455,565,32],[400,618,16],[420,668,13]])+foot(424,680,1.1);
  s+=poly([[575,520],[535,548],[582,556]])+poly([[404,606],[362,602],[396,632]]);
  s+=poly([[40,430],[4,400],[36,404],[52,372],[62,414],[96,428],[66,452]]);
  s+=head(760,190,14,1.0,125,'sweep'); return s+yuu(885,680);}
function B(){ // 疾風: 飛ぶための細身。翼は鎌の形
  const sp=[[30,610,1],[170,560,8],[320,490,17],[450,420,34],[560,370,46],[650,325,30],[730,290,22],[790,268,21]];
  let s='';
  s+=wing([570,370],[640,235],[560,105],[[150,30],[235,170],[330,270]],{w:12,fire:FIRE2,jag:.1,root:[470,400]});
  s+=limb([[455,430,28],[390,480,17],[320,500,9],[262,540,6]],3)+poly([[270,532],[226,566],[252,560],[240,582],[276,548]]);
  s+=limb([[590,390,26],[620,450,15],[560,490,9],[520,500,6]],3)+poly([[530,492],[482,506],[508,508],[494,524],[532,508]]);
  s+=wing([555,385],[660,500],[590,640],[[130,745],[225,640],[310,545]],{w:15,jag:.1,root:[455,440]});
  s+=limb(sp,4)+spikes(sp,.2,.93,11,t=>10+16*Math.sin(Math.PI*t),1.6);
  s+=poly([[30,610],[-6,560],[44,588],[96,578],[62,606],[78,650],[36,626]]);
  s+=head(798,266,4,.92,150,'blade'); return s+yuu(900,700);}
function C(){ // 黒曜石の塊: 重い前半身と、突き出す破片の翼
  const sp=[[760,672,2],[640,690,10],[470,676,17],[330,640,26],[300,540,50],[390,455,66],[520,400,92],[606,300,58],[622,200,38],[668,140,32]];
  let s='';
  s+=wing([530,330],[520,170],[560,30],[[330,-10],[250,60],[230,180]],{w:13,fire:FIRE2,root:[430,360]});
  s+=limb([[575,430,40],[640,520,28],[628,600,19],[652,664,17]])+foot(658,680,1.2);
  s+=wing([480,350],[370,220],[400,50],[[190,10],[70,140],[50,310],[110,470]],{w:21,root:[300,480]});
  s+=limb(sp,4);
  // 肩と背から突き出す石の破片
  s+=[[[440,360],[395,235],[500,325]],[[380,400],[318,300],[440,370]],[[320,470],[246,392],[372,420]],[[560,270],[500,196],[600,232]],[[520,320],[452,268],[566,280]],[[590,210],[540,140],[626,178]],[[270,540],[212,486],[304,492]]].map(p=>poly(p)).join('');
  s+=limb([[505,440,70],[478,540,40],[500,606,25],[506,664,21]])+foot(512,680,1.5);
  s+=limb([[330,545,66],[392,590,42],[330,630,24],[345,664,20]])+foot(350,680,1.4);
  s+=poly([[486,540],[424,566],[482,592]])+poly([[560,455],[612,476],[566,500]]);
  s+=poly([[760,672],[800,640],[790,664],[826,668],[796,680],[756,684]]);
  s+=head(680,142,12,1.18,120,'tall'); return s+yuu(900,680);}
// 石の破片。根元(x,y)から角度 deg の向きに長さ h、折れ口つき
const shard=(x,y,deg,h,b)=>{const a=deg*Math.PI/180,u=[Math.cos(a),-Math.sin(a)],n=[-u[1],u[0]];const q=(k,t)=>[x+u[0]*h*k+n[0]*b*t,y+u[1]*h*k+n[1]*b*t];
  return poly([q(-.25,-.5),q(.55,-.42),q(1,-.08),q(.86,.12),q(.62,.3),q(.5,.52),q(-.25,.5)]);};
function D(rider=false){ // 決定案: A の体 + C の破片。首の付け根はユウが座るので空けておく
  const sp=[[40,430,2],[130,540,11],[260,560,22],[375,480,44],[480,440,50],[590,425,70],[668,345,42],[700,250,29],[752,190,27]];
  let s='';
  s+=wing([575,390],[572,215],[618,44],[[400,-10],[300,40],[280,160]],{w:10,fire:FIRE2,root:[520,390]});
  s+=limb([[640,440,30],[690,520,19],[672,600,12],[700,668,11]],2)+foot(704,680,.9);
  s+=limb([[400,490,36],[350,570,24],[300,612,13],[322,668,11]],2)+foot(326,680,.9);
  s+=wing([560,390],[480,235],[540,60],[[215,20],[120,150],[150,300],[270,410]],{w:15,root:[430,440]});
  s+=[[505,398,112,128,46],[458,410,128,96,38],[420,428,122,132,44],[374,446,140,92,36],[336,470,134,104,36],[296,502,146,66,28],[252,536,138,72,26],[208,548,128,44,20],[170,546,120,50,18]].map(a=>shard(...a)).join('');
  s+=[[655,268,158,46,24],[676,232,150,58,24],[702,196,146,42,20]].map(a=>shard(...a)).join('');
  s+=limb(sp,3);
  s+=limb([[590,440,46],[575,535,26],[592,600,15],[600,668,13]],2)+foot(604,680,1.1);
  s+=limb([[405,490,54],[455,565,32],[400,618,16],[420,668,13]],2)+foot(424,680,1.1);
  s+=shard(572,530,160,52,24)+shard(400,610,168,48,20)+shard(690,515,20,0.1,0.1);
  s+=poly([[655,395],[704,408],[660,428]])+poly([[640,440],[682,462],[630,472]]);
  s+=poly([[74,488],[40,446],[22,400],[14,350],[26,292],[44,340],[52,352],[72,388],[78,430],[92,470]])+poly([[44,440],[2,424],[30,456],[66,476]]);
  s+=head(760,190,14,1.05,125,'sweep');
  if(rider) s+=`<g fill="#6f6f78"><circle cx="622" cy="262" r="16"/><path d="M609 278 L634 278 L642 322 L664 348 L652 356 L628 336 L606 330Z"/><path d="M630 286 L662 300 L660 307 L628 298Z"/></g>`;
  return s+(rider?'':yuu(885,680));}
const defs=[['A','王道の翼',A],['B','疾風の鎌',B],['C','破片の巨体',C]];
const svgOf=(inner,a='')=>`<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -20 1000 790" ${a}><rect x="-20" y="-20" width="1000" height="790" fill="#f4f4f2"/>${inner}</svg>`;
writeFileSync(new URL('./silhouette-final.svg',import.meta.url),svgOf(D()));
writeFileSync(new URL('./silhouette-final.html',import.meta.url),`<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><title>翼龍のシルエット</title><style>body{margin:0;padding:24px;background:#fff;color:#16161a;font:700 16px "Yu Gothic UI",sans-serif;display:grid;grid-template-columns:900px 420px;gap:20px}svg{width:100%;display:block}p{margin:6px 0 16px}</style><div>${svgOf(D())}<p>翼龍</p></div><div>${svgOf(D(true))}<p>ユウが乗ったところ</p><div style="width:130px">${svgOf(D())}</div><p>小さく映ったとき</p></div></html>`);
const body=(fn)=>`<rect x="-20" y="-20" width="1000" height="790" fill="#f4f4f2"/>${fn()}`;
for(const [k,,fn] of defs) writeFileSync(new URL(`./silhouette-${k.toLowerCase()}.svg`,import.meta.url),`<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -20 1000 790">${body(fn)}</svg>`);
writeFileSync(new URL('./silhouettes.html',import.meta.url),`<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>翼龍のシルエット3案</title><style>body{margin:0;padding:24px;background:#fff;color:#16161a;font-family:"Yu Gothic UI",sans-serif}h1{font-size:22px;margin:0 0 16px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(400px,1fr));gap:20px}figure{margin:0}svg{width:100%;display:block}figcaption{font-size:18px;font-weight:700;padding:8px 0}</style><h1>翼龍のシルエット3案</h1><main>${defs.map(([k,n,fn])=>`<figure><svg viewBox="-20 -20 1000 790" role="img" aria-label="${k}案 ${n}">${body(fn)}</svg><figcaption>${k}案　${n}</figcaption></figure>`).join('')}</main><p>黒は体と翼の骨組み、薄い灰色は炎が広がる範囲、右の人影はユウです。</p></html>`);
