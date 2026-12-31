// 翼龍の色と炎を描き込んだ設定画を書き出す。形は silhouettes.mjs の D() に合わせてある。
import { writeFileSync } from 'node:fs';
let seed=11; const rnd=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;}, J=a=>(rnd()-.5)*2*a;
const f=n=>n.toFixed(1), P=pts=>pts.map(p=>f(p[0])+','+f(p[1])).join(' '), lerp=(a,b,t)=>a+(b-a)*t;
const clip=[]; // 体の輪郭。ひびを体の内側だけに描くために集める
const poly=(pts,c,x='')=>`<polygon points="${P(pts)}" fill="${c}" ${x}/>`;
const hsl=(h,s,l)=>`hsl(${f(h)} ${f(s)}% ${f(l)}%)`;
const facet=(pts,c)=>poly(pts,c,`stroke="${c}" stroke-width=".7" stroke-linejoin="round"`);
// 光の強さから黒曜石の色を決める。明るい面ほど虹色が出る
function stone(i,x,y,dim=1){i=Math.max(0,Math.min(1,i))*dim; const hue=(236+Math.sin(x*.017+y*.023)*74+J(22)+360)%360;
  const sharp=i>.62&&rnd()>.55; return hsl(hue,8+i*i*(sharp?52:22),4+Math.pow(i,2.6)*21+(sharp?17:0));}
function curve(pts,n){const o=[];for(let i=0;i<pts.length-1;i++){const a=pts[Math.max(0,i-1)],b=pts[i],c=pts[i+1],d=pts[Math.min(pts.length-1,i+2)];
  for(let k=0;k<n;k++){const t=k/n;o.push([0,1,2].map(j=>.5*(2*b[j]+(c[j]-a[j])*t+(2*a[j]-5*b[j]+4*c[j]-d[j])*t*t+(3*b[j]-a[j]-3*c[j]+d[j])*t*t*t)));}}o.push(pts.at(-1));return o;}
const LIGHT=[.42,-.72,.55];
function limb(pts,n=2,{dim=1,body=true,bands=4}={}){
  const c=curve(pts,n),G=c.map((p,i)=>{const a=c[Math.max(0,i-1)],b=c[Math.min(c.length-1,i+1)],dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy)||1,w=Math.max(.5,p[2]),N=[dy/l,-dx/l];
    return Array.from({length:bands+1},(_,k)=>{let v=1-2*k/bands; const inner=k>0&&k<bands; if(inner)v+=J(.16); const s=inner?w*.14:0;
      return {x:p[0]+N[0]*w*v+J(s),y:p[1]+N[1]*w*v+J(s),n:[N[0]*v,N[1]*v,Math.sqrt(Math.max(0,1-v*v))]};});});
  const out=[...G.map(g=>g[0]),...G.map(g=>g[bands]).reverse()].map(q=>[q.x,q.y]); if(body)clip.push(out);
  let s=poly(out,'#08070c');
  const tri=(...q)=>{const m=[0,1,2].map(j=>(q[0].n[j]+q[1].n[j]+q[2].n[j])/3),i=m[0]*LIGHT[0]+m[1]*LIGHT[1]+m[2]*LIGHT[2]+J(.17);const x=(q[0].x+q[1].x+q[2].x)/3,y=(q[0].y+q[1].y+q[2].y)/3;return facet(q.map(a=>[a.x,a.y]),stone(i,x,y,dim));};
  for(let i=0;i<G.length-1;i++)for(let k=0;k<bands;k++){const a=G[i][k],b=G[i+1][k],c2=G[i+1][k+1],d=G[i][k+1];s+=rnd()>.5?tri(a,b,c2)+tri(a,c2,d):tri(a,b,d)+tri(b,c2,d);}
  return s;}
function shard(x,y,deg,h,b,dim=1){const a=deg*Math.PI/180,u=[Math.cos(a),-Math.sin(a)],n=[-u[1],u[0]],q=(k,t)=>[x+u[0]*h*k+n[0]*b*t,y+u[1]*h*k+n[1]*b*t];
  const L=[q(-.25,-.5),q(.55,-.42),q(1,-.08)],R=[q(.86,.12),q(.62,.3),q(.5,.52),q(-.25,.5)],r0=q(-.25,.04),r1=q(.48,-.02),r2=q(.8,-.02);
  return facet([...L,...R],'#0a090f')+facet([L[0],L[1],r1,r0],stone(.5+J(.1),x,y,dim))+facet([L[1],L[2],r2,r1],stone(.72+J(.1),x,y-40,dim))+facet([r0,r1,R[2],R[3]],stone(.88+J(.08),x+30,y,dim))+facet([r1,r2,R[1],R[2]],stone(.6+J(.1),x,y,dim))+facet([r2,L[2],R[0],R[1]],stone(1,x,y,dim))
   +`<ellipse cx="${f(x+u[0]*h*.08)}" cy="${f(y+u[1]*h*.08)}" rx="${f(b*.42)}" ry="${f(b*.16)}" transform="rotate(${f(90-deg)} ${f(x+u[0]*h*.08)} ${f(y+u[1]*h*.08)})" fill="#ff8a34" opacity=".5" filter="url(#g6)"/>`;}
function foot(x,y,s,dim=1){const c=[[[-16,-20],[10,-22],[26,-12],[4,-3],[-14,-3]],[[10,-22],[26,-12],[44,0],[22,-3]],[[-4,-10],[14,-9],[24,0],[6,-3]],[[-16,-20],[-4,-10],[-14,-3],[-24,0]]];
  return c.map((p,i)=>facet(p.map(q=>[x+q[0]*s,y+q[1]*s]),stone([.45,.8,.65,.4][i],x,y,dim))).join('');}
function wing(id,sh,el,wr,tips,root,w,dim){
  const all=[...tips,root],edge=[],tongue=[];
  for(let i=0;i<all.length-1;i++){const a=all[i],b=all[i+1];edge.push(a);let nx=-(b[1]-a[1]),ny=b[0]-a[0];if(nx*(wr[0]-a[0])+ny*(wr[1]-a[1])<0){nx=-nx;ny=-ny;}
    const len=Math.hypot(nx,ny),N=Math.max(3,Math.round(len/38));for(let k=0;k<N;k++){const t0=k/N,t1=(k+1)/N,tm=lerp(t0,t1,.35),sag=t=>Math.sin(Math.PI*t)*.16;
      const at=(t,o)=>[lerp(a[0],b[0],t)+nx*(sag(t)+o),lerp(a[1],b[1],t)+ny*(sag(t)+o)],h=(20+rnd()*34)/len,p0=at(t0,0),p1=at(t1,0),tip=at(tm+.02,-h);tip[1]-=10;
      edge.push(p0); tongue.push(`M${f(p0[0])} ${f(p0[1])}Q${P([at(t0-.02,-h*.45)]).replace(',',' ')} ${f(tip[0])} ${f(tip[1])}Q${P([at(t1-.02,-h*.35)]).replace(',',' ')} ${f(p1[0])} ${f(p1[1])}L${P([at(t1,.12)]).replace(',',' ')}L${P([at(t0,.12)]).replace(',',' ')}Z`);}}
  edge.push(root); const t0=tips[0],bow=[lerp(wr[0],t0[0],.5)-(t0[1]-wr[1])*.07,lerp(wr[1],t0[1],.5)+(t0[0]-wr[0])*.07];
  const R=Math.max(...tips.map(t=>Math.hypot(t[0]-wr[0],t[1]-wr[1])))*1.08;
  let s=`<radialGradient id="${id}" gradientUnits="userSpaceOnUse" cx="${wr[0]}" cy="${wr[1]}" r="${f(R)}"><stop offset="0" stop-color="#fff3c4"/><stop offset=".22" stop-color="#ffcf6b"/><stop offset=".5" stop-color="#ff9238"/><stop offset=".78" stop-color="#ee5a2c"/><stop offset="1" stop-color="#c03a3f" stop-opacity=".55"/></radialGradient>`;
  const mem=P([sh,el,wr,bow,...edge]); s+=(dim<1?`<polygon points="${mem}" fill="#a8381f" filter="url(#flame)"/>`:'')+`<g opacity="${dim}"><polygon points="${mem}" fill="#ff7a2e" opacity=".55" filter="url(#g22)"/><g filter="url(#flame)"><polygon points="${mem}" fill="url(#${id})"/><path d="${tongue.join('')}" fill="url(#${id})"/>`;
  for(let i=0;i<all.length-1;i++)for(let k=0;k<5;k++){const t=(k+.5)/5+J(.06),e=[lerp(all[i][0],all[i+1][0],t),lerp(all[i][1],all[i+1][1],t)],q0=.18+rnd()*.25,q1=.6+rnd()*.28,a=[lerp(wr[0],e[0],q0),lerp(wr[1],e[1],q0)],b=[lerp(wr[0],e[0],q1),lerp(wr[1],e[1],q1)],n=[-(b[1]-a[1])*.045,(b[0]-a[0])*.045],m=[lerp(a[0],b[0],.45),lerp(a[1],b[1],.45)];
    s+=`<path d="M${f(a[0])} ${f(a[1])}Q${f(m[0]+n[0]*2)} ${f(m[1]+n[1]*2)} ${f(b[0])} ${f(b[1])}Q${f(m[0]-n[0])} ${f(m[1]-n[1])} ${f(a[0])} ${f(a[1])}Z" fill="${k%2?'#fff0b0':'#d9442a'}" opacity="${k%2?.5:.32}"/>`;}
  s+=`</g></g>`;
  const o={dim:dim<1?.7:1,body:false};
  s+=limb([[...sh,w*1.7],[...el,w],[...wr,w*.75]],3,{...o,bands:3});
  tips.forEach(t=>{const dx=t[0]-wr[0],dy=t[1]-wr[1];s+=limb([[...wr,w*.6],[lerp(wr[0],t[0],.5)-dy*.07,lerp(wr[1],t[1],.5)+dx*.07,w*.36],[...t,.6]],4,{...o,bands:2});});
  const d=[wr[0]-el[0],wr[1]-el[1]],l=Math.hypot(...d);
  return s+facet([[wr[0]-d[1]/l*10,wr[1]+d[0]/l*10],[wr[0]+d[0]/l*w*3.4-d[1]/l*w*.9,wr[1]+d[1]/l*w*3.4],[wr[0]+d[1]/l*10,wr[1]-d[0]/l*10]],stone(.75,wr[0],wr[1]));}
function crack(x,y,deg,len,w=2.6,depth=0){const pts=[[x,y]];let a=deg,s='';const n=Math.max(3,Math.round(len/17));
  for(let i=0;i<n;i++){a+=J(38);const r=a*Math.PI/180;x+=Math.cos(r)*len/n;y-=Math.sin(r)*len/n;pts.push([x,y]);a=lerp(a,deg,.5);if(depth<2&&i>0&&i<n-1&&rnd()>.52)s+=crack(x,y,deg+(rnd()>.5?1:-1)*(38+rnd()*35),len*(.28+rnd()*.2),w*.62,depth+1);}
  const L=[],R=[];pts.forEach((p,i)=>{const q=pts[Math.min(i+1,pts.length-1)],o=pts[Math.max(0,i-1)],dx=q[0]-o[0],dy=q[1]-o[1],l=Math.hypot(dx,dy)||1,h=w*(depth?1-i/n:Math.sin(Math.PI*(i+.6)/(n+1)))+.25;L.push([p[0]+dy/l*h,p[1]-dx/l*h]);R.push([p[0]-dy/l*h,p[1]+dx/l*h]);});
  return s+`<polygon points="${P([...L,...R.reverse()])}"/>`;}
function head(){const F=(p,i)=>facet(p,stone(i,p[0][0]*2+760,190));let g='';
  g+=limb([[4,-20,15],[-56,-46,12],[-144,-52,1]],4,{body:false,bands:3});
  g+=F([[-34,58],[4,30],[-22,22]],.35)+F([[-14,24],[-62,40],[-30,8]],.5);
  // 口の中の火
  g+=poly([[36,20],[52,16],[86,14],[108,17],[80,28],[52,30]],'#ff7a2a')+poly([[38,21],[56,19],[82,18],[70,25]],'#ffe08a');
  g+=F([[14,36],[40,20],[78,27],[100,32],[88,40],[52,41]],.3)+F([[40,20],[78,27],[100,32],[56,31]],.62);
  g+=F([[-34,-20],[-10,-6],[24,8],[40,20],[14,36],[-10,30],[-34,26]],.42)+F([[-10,-6],[20,-10],[24,8]],.58)+F([[-34,26],[-12,8],[14,36],[-10,30]],.22)+F([[-34,-20],[-10,-6],[-12,8],[-34,26]],.5);
  g+=F([[20,-10],[46,-6],[76,2],[122,8],[116,17],[84,15],[52,17],[40,20],[24,8]],.5)+F([[46,-6],[76,2],[84,15],[52,17]],.36)+F([[76,2],[122,8],[116,17],[84,15]],.66);
  g+=F([[-34,-20],[0,-31],[34,-25],[20,-10],[-10,-6]],.8)+F([[34,-25],[58,-12],[104,-3],[122,8],[76,2],[46,-6]],.92)+F([[58,-12],[104,-3],[76,2]],1);
  g+=poly([[60,17],[64,25],[68,16.5]],'#e9e4ef')+poly([[84,15],[88,24],[93,16]],'#e9e4ef')+poly([[74,26],[78,19],[81,27.5]],'#cfc8da')+poly([[104,-1],[110,2],[105,3]],'#ff9a4a');
  // 欠けた角。折れ口から火が漏れる
  g+=F([[36,-22],[27,-48],[8,-70],[-4,-60],[-10,-64],[-20,-46],[-6,-38],[6,-22]],.4)+F([[36,-22],[27,-48],[8,-70],[4,-50],[20,-22]],.85);
  g+=`<ellipse cx="-6" cy="-60" rx="22" ry="12" transform="rotate(-40 -6 -60)" fill="#ff8a30" filter="url(#g6)"/>`+poly([[8,-70],[-4,-60],[-10,-64],[-20,-46],[-9,-47],[-2,-54],[3,-55]],'#ffb04e')+poly([[3,-64],[-4,-58],[-9,-59],[-14,-50],[-4,-55]],'#fff0bd');
  // 目
  g+=poly([[10,-14],[40,-12],[50,-2],[30,3],[16,-2]],'#050408')+`<ellipse cx="31" cy="-5" rx="17" ry="10" fill="#ff8a30" opacity=".75" filter="url(#g6)"/>`+poly([[17,-9],[36,-9],[46,-2.5],[31,.5],[21,-3]],'#ffb23e')+poly([[24,-8.5],[35,-8.5],[40,-3],[30,-.5]],'#ffe88f')+poly([[31,-9],[34,-4.5],[31.5,0],[29.5,-4.5]],'#1a0a08')+F([[6,-20],[38,-18],[52,-5],[36,-10],[16,-10]],.95);
  return `<g transform="translate(760 190) rotate(14) scale(1.05)">${g}</g>`;}
function dragon(){let s='';const far={dim:.62,body:false};
  s+=wing('wf',[575,390],[572,215],[618,44],[[400,-10],[300,40],[280,160]],[520,390],10,.72);
  s+=limb([[640,440,30],[690,520,19],[672,600,12],[700,668,11]],2,far)+foot(704,680,.9,.65)+limb([[400,490,36],[350,570,24],[300,612,13],[322,668,11]],2,far)+foot(326,680,.9,.65);
  s+=wing('wn',[560,390],[480,235],[540,60],[[215,20],[120,150],[150,300],[270,410]],[430,440],15,1);
  s+=[[505,398,112,128,46],[458,410,128,96,38],[420,428,122,132,44],[374,446,140,92,36],[336,470,134,104,36],[296,502,146,66,28],[252,536,138,72,26],[208,548,128,44,20],[170,546,120,50,18],[655,268,158,46,24],[676,232,150,58,24],[702,196,146,42,20]].map(a=>shard(...a)).join('');
  s+=facet([[74,488],[40,446],[22,400],[14,350],[26,292],[44,340],[52,352],[72,388],[78,430],[92,470]],'#0a090f')+facet([[26,292],[44,340],[52,352],[72,388],[78,430],[92,470],[74,488],[50,400]],stone(.85,60,400))+facet([[26,292],[50,400],[74,488],[40,446],[22,400],[14,350]],stone(.4,20,400))+facet([[44,440],[2,424],[30,456],[66,476]],stone(.6,20,440));
  s+=limb([[40,430,2],[130,540,11],[260,560,22],[375,480,44],[480,440,50],[590,425,70],[668,345,42],[700,250,29],[752,190,27]],3,{bands:6}).replace('','' );
  s+=facet([[74,488],[92,470],[78,430],[50,440],[40,446]],stone(.6,70,460));
  s+=limb([[405,490,54],[455,565,32],[400,618,16],[420,668,13]],2,{bands:5})+foot(424,680,1.1);
  s+=limb([[590,440,46],[575,535,26],[592,600,15],[600,668,13]],2,{bands:5})+foot(604,680,1.1);
  s+=shard(572,530,160,52,24)+shard(400,610,168,48,20)+facet([[655,395],[704,408],[660,428]],stone(.7,680,400))+facet([[640,440],[682,462],[630,472]],stone(.5,660,460));
  const cr=[[632,470,112,190,4.2],[600,470,152,150,3.4],[560,400,196,150,3],[690,300,76,110,2.6],[470,455,188,130,2.8],[420,470,262,130,3.2],[585,470,268,140,2.6],[345,520,196,120,2.4],[240,560,172,110,2],[448,560,240,80,2]].map(a=>crack(a[0],a[1],a[2],a[3],a[4]*.62)).join('');
  s+=`<clipPath id="body">${clip.map(p=>`<polygon points="${P(p)}"/>`).join('')}</clipPath><g clip-path="url(#body)"><ellipse cx="636" cy="432" rx="62" ry="54" fill="url(#core)"/><g fill="#ff6a1e" filter="url(#g9)" opacity=".95">${cr}</g><g fill="#ffc766" stroke="#ff7d22" stroke-width="1.5" paint-order="stroke">${cr}</g></g>`;
  return s+head();}
const embers=()=>Array.from({length:46},()=>{const x=60+rnd()*560,y=-10+rnd()*430,r=.8+rnd()*2.4;return `<circle cx="${f(x)}" cy="${f(y)}" r="${f(r)}" fill="#ffc36a" opacity="${f(.35+rnd()*.6)}"/>`;}).join('');
const yuu=`<g transform="translate(885 680)" fill="#e8dcd2"><circle cx="0" cy="-103" r="16"/><path d="M-13-87 L13-87 L17-45 L12-44 L12 0 L3 0 L0-36 L-3 0 L-12 0 L-12-44 L-17-45Z"/><path d="M14-80 L32-60 L29-55 L12-68Z"/><path d="M31-20 L28-20 L31-132 L34-132Z"/><path d="M33-132 q22-14 24 6 q-6 18-24 6Z"/></g>`;
const D=dragon();
const defs=`<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2f4d"/><stop offset=".6" stop-color="#5d5673"/><stop offset=".885" stop-color="#a8828a"/><stop offset=".886" stop-color="#3a3444"/><stop offset="1" stop-color="#262230"/></linearGradient>
<radialGradient id="core"><stop offset="0" stop-color="#ffb14a" stop-opacity=".75"/><stop offset=".5" stop-color="#ff6a1e" stop-opacity=".35"/><stop offset="1" stop-color="#ff6a1e" stop-opacity="0"/></radialGradient>
${[6,9,22].map(n=>`<filter id="g${n}" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="${n===6?5:n===9?6:20}"/></filter>`).join('')}
<filter id="flame" x="-15%" y="-15%" width="130%" height="130%"><feTurbulence type="fractalNoise" baseFrequency=".014 .022" numOctaves="3" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="26" xChannelSelector="R" yChannelSelector="G"/><feGaussianBlur stdDeviation=".7"/></filter></defs>`;
const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -50 1000 790">${defs}<rect x="-20" y="-50" width="1000" height="790" fill="url(#sky)"/><ellipse cx="480" cy="684" rx="300" ry="12" fill="#120f18" opacity=".6"/>${D}${embers()}${yuu}</svg>`;
writeFileSync(new URL('./color.svg',import.meta.url),svg);
writeFileSync(new URL('./color.html',import.meta.url),`<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><title>翼龍</title><style>body{margin:0;background:#1d1a26}svg{width:100vw;display:block}</style>${svg}</html>`);
