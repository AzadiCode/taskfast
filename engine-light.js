// ENGINE LIGHT: light COMPONENT (comps.light on ANY object, presets `LP`), fixed light pool + shadows, flicker, `pulse()` flashes, editor range gizmo.
// Works identically in editor and game. The game never owns lighting.
// ---------- Light presets (a light = plain data in o.comps.light; runtime-only lights go in o.fxLight) ----------
// intensity: brightness multiplier · range: reach (m) · flicker 0..1 · shadow 0/1 · day: strength in daylight (0..1) · vision: reveals darkness · h: height above object origin
const LP={fire:{color:0xff8f3a,intensity:1,range:16,flicker:1,shadow:1,day:.3,vision:1,h:.9},
 lamp:{color:0xffd9a0,intensity:1,range:12,flicker:.06,shadow:0,day:0,vision:1,h:2.3},
 torch:{color:0xffe2b0,intensity:.7,range:10,flicker:.35,shadow:0,day:.15,vision:1,h:2.4},
 cool:{color:0x9cc8ff,intensity:1,range:14,flicker:0,shadow:0,day:0,vision:0,h:2}};
const newLight=k=>Object.assign({kind:k},LP[k]);
// ---------- Light pool: real PointLights are limited (shader cost), so the engine keeps a fixed pool and hands the best lights to it ----------
const NPL=5,NSH=2,PL=[];
for(let i=0;i<NPL;i++){const l=new THREE.PointLight(0xff9a3c,0,20,2);if(i<NSH){l.castShadow=true;l.shadow.mapSize.set(512,512);l.shadow.bias=-.003;l.shadow.normalBias=.03;l.shadow.camera.near=.25;l.shadow.autoUpdate=false}
 l.userData.key=null;S.add(l);PL.push(l)}
const PULSES=[];let pulseId=1e6;
function pulse(x,y,z,o){PULSES.push({key:pulseId++,x,y,z,color:o.color||0xfff0c0,I:o.intensity||1,range:o.range||9,t:o.dur||.1,dur:o.dur||.1})}   // short flash (muzzle flash, explosion…)

const hot=C(0xffdc8c),red=C(0xff7333);
function flick(L,id,t){const f=L.flicker||0;if(!f)return 1;const p=id*1.7;
 return 1+f*(.12*Math.sin(t*17+p)+.07*Math.sin(t*31+1.3+p*2)+.05*Math.sin(t*7.7+p*3)+.16*Math.max(0,Math.sin(t*2.3+p))*Math.pow(Math.max(0,Math.sin(t*5.9+p*.5)),2)-.03)}
let _D=[],_prev=new Set();
function gatherLights(F){const D=[];
 for(const o of objs){const L=o.comps.light||o.fxLight;if(!L||o.dead||!o.mesh.visible)continue;
  const lv=(L.day+(1-L.day)*ENV.nightF)*(L.intensity)*(o.fxI===undefined?1:o.fxI)*(1+(o.fxBoost||0));
  const fl=flick(L,o.id,FXT);o.fxFl=fl;const p=o.id*1.7,f=L.flicker||0,s=o.s||1,rg=L.range*(o.fxR||1);
  const mp=o.mesh.position;
  D.push({key:o.id,o,L,lv,fl,rg,ri:L.range,x:mp.x+f*.09*Math.sin(FXT*9.3+p),y:mp.y+Math.max(L.h,L.shadow?2.5:0)*s+f*.12*Math.sin(FXT*13+p),z:mp.z+f*.09*Math.sin(FXT*7.1+p*2),col:L.color,vis:L.vision,vs:turretOf(o)?.95:1})}
 for(let i=PULSES.length-1;i>=0;i--){const q=PULSES[i];q.t-=FXdt;if(q.t<=0){PULSES.splice(i,1);continue}
  D.push({key:q.key,o:null,L:{shadow:0},lv:q.I*Math.min(1,q.t/(q.dur*.5)),fl:1,rg:q.range,x:q.x,y:q.y,z:q.z,col:q.color,vis:0,vs:0})}
 for(const b of BUL)D.push({key:b.key,o:null,L:{shadow:0},lv:.8,fl:1,rg:6,x:b.g.position.x,y:b.g.position.y,z:b.g.position.z,col:b.col,vis:0,vs:0})   // flying bullet = moving light
 for(const d of D){const dx=d.x-F.x,dz=d.z-F.z;d.score=d.lv*d.rg*d.rg/(60+dx*dx+dz*dz)*(_prev.has(d.key)?1.3:1)}
 return D}
let FXdt=.016;
// R32: fog-clear (vision) radius = rg*.95 (was *1.42) so the mist edge starts much closer to the base.
// R29: a light's BRIGHTNESS and REACH come only from its own settings (L.range / L.intensity = what you see in the editor). Game state (walls/towers/workers -> fxR) only widens the fog-clear (vision) radius `rg`, never the light itself.
function updateLights(F){const D=_D=gatherLights(F);
 for(const d of D)if(d.o){const g=d.o.mesh.userData.glow;if(g)for(const m of(Array.isArray(g)?g:[g])){const t=m&&m.material;if(t&&t.emissive){t.emissive.setHex(d.col);t.emissiveIntensity=Math.min(3,d.lv)}}}   // R31: glow = single mesh OR array; material may lack emissive
 const live=D.filter(d=>d.lv>.02).sort((a,b)=>b.score-a.score);
 const shN=ENV.shadows>=2?2:ENV.shadows>=1?1:0,sh=live.filter(d=>d.L.shadow).slice(0,shN),rest=live.filter(d=>!sh.includes(d)&&!d.L.shadow).slice(0,NPL-NSH);
 const assign=(slots,list)=>{const used=new Set(),want=new Set(list.map(d=>d.key)),res=new Array(slots.length).fill(null);
  slots.forEach((l,i)=>{const d=list.find(q=>q.key===l.userData.key&&!used.has(q.key));if(d&&want.has(d.key)){res[i]=d;used.add(d.key)}});
  slots.forEach((l,i)=>{if(!res[i]){const d=list.find(q=>!used.has(q.key));if(d){res[i]=d;used.add(d.key)}}});return res};
 const ra=assign(PL.slice(0,NSH),sh),rb=assign(PL.slice(NSH),rest);
 const all=[...ra,...rb];
 PL.forEach((l,i)=>{const d=all[i];
  if(!d){l.intensity=0;l.userData.key=null;if(i<NSH)l.shadow.autoUpdate=false;return}
  l.userData.key=d.key;l.position.set(d.x,d.y,d.z);l.color.setHex(d.col);
  const t=THREE.MathUtils.clamp((d.fl-1)*2,-1,1)*.5*(d.L.flicker||0);if(d.L.flicker>.2){if(t>0)l.color.lerp(hot,t);else l.color.lerp(red,-t)}
  l.intensity=d.lv*d.fl*(d.ri||d.rg)*(d.ri||d.rg)*.04;l.distance=d.ri||d.rg;l.decay=2;if(i<NSH)l.shadow.autoUpdate=true});
 _prev=new Set(all.filter(Boolean).map(d=>d.key));
 // vision sources (black-fog reveal): nearest 8 lights flagged `vision`
 const A=VIS.src.value,vs=D.filter(d=>d.vis&&d.lv>.05).sort((a,b)=>((a.x-F.x)**2+(a.z-F.z)**2)-((b.x-F.x)**2+(b.z-F.z)**2));let k=0;
 if(playing)for(const u of survList){if(k>=4)break;A[k++].set(u.x,u.z,u.vr||10,1)}   // survivors clear the mist around themselves (no light)
 for(const d of vs){if(k>=8)break;A[k++].set(d.x,d.z,d.rg*.95*(1+.1*(d.fl-1)),d.vs)}
 for(;k<8;k++)A[k].set(0,0,1,0)}
// ---------- Editor gizmo: light range ring on the selected object ----------
const lring=new THREE.Mesh(new THREE.RingGeometry(.985,1,72),new THREE.MeshBasicMaterial({color:0xffee55,transparent:true,opacity:.55,side:THREE.DoubleSide,depthWrite:false}));lring.rotation.x=-Math.PI/2;lring.position.y=.07;lring.visible=false;S.add(lring);
function lightGizmo(){const L=!playing&&sel&&sel.comps.light;lring.visible=!!L;if(L){lring.position.x=sel.x;lring.position.z=sel.z;lring.scale.setScalar(L.range*(sel.fxR||1))}}
