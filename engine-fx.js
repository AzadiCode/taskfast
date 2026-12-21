// ENGINE FX: shared FX uniforms, bullets/tracers/sparks (`shoot`), GPU particles (`emitter`), engine prefabs (`buildFire`, `buildLamp`) and the per-frame entry `engineFX(dt)` (called by the main loop in editor AND game).
// ---------- Bullets / tracers: visible projectile muzzle→impact (glowing streak + head glow + moving light), muzzle flash, impact sparks ----------
// shoot(x,y,z,dirX,dirZ,distance,{color,spd,onHit,flash}) · onHit runs when the bullet ARRIVES (apply damage there) · clearFX() on game end
const BUL=[],SPK=[],BKIT={};let bulId=2e6;const _up=new THREE.Vector3(0,1,0),_bd=new THREE.Vector3();
const glowTex=(()=>{const c=document.createElement('canvas');c.width=c.height=64;const g=c.getContext('2d'),r=g.createRadialGradient(32,32,0,32,32,32);r.addColorStop(0,'rgba(255,255,255,1)');r.addColorStop(.22,'rgba(255,255,255,.6)');r.addColorStop(1,'rgba(255,255,255,0)');g.fillStyle=r;g.fillRect(0,0,64,64);return new THREE.CanvasTexture(c)})();
function bulKit(col){if(BKIT[col])return BKIT[col];const lin=h=>new THREE.Color(h).convertSRGBToLinear(),mb=(c,o)=>{const m=new THREE.MeshBasicMaterial({color:lin(c),transparent:true,opacity:o,blending:THREE.AdditiveBlending,depthWrite:false,fog:false});m.userData.eye=1;return m};
 const tg=new THREE.CylinderGeometry(.06,0,1,6,1,true);tg.translate(0,-.5,0);   // head at origin, tapered tail behind (-Y)
 return BKIT[col]={tg,outer:mb(col,.5),core:mb(0xfff2c8,1),head:new THREE.SpriteMaterial({map:glowTex,color:lin(col),transparent:true,blending:THREE.AdditiveBlending,depthWrite:false,fog:false})}}
function spark(x,y,z,vx,vy,vz,life,size,col){const s=new THREE.Sprite(bulKit(col).head);s.position.set(x,y,z);s.scale.setScalar(size);S.add(s);SPK.push({s,vx,vy,vz,t:life,life,size})}
function shoot(x,y,z,dx,dz,dist,o){o=o||{};const col=o.color||0xffd27a,k=bulKit(col),g=new THREE.Group(),tail=new THREE.Mesh(k.tg,k.outer),core=new THREE.Mesh(k.tg,k.core),head=new THREE.Sprite(k.head);
 core.scale.x=core.scale.z=.55;head.scale.setScalar(1.05);tail.frustumCulled=core.frustumCulled=false;g.add(tail,core,head);g.quaternion.setFromUnitVectors(_up,_bd.set(dx*Math.max(.05,dist),(o.y1===undefined?y:o.y1)-y,dz*Math.max(.05,dist)).normalize());g.position.set(x,y,z);S.add(g);
 BUL.push({g,tail,core,x0:x,z0:z,y,y1:o.y1===undefined?y:o.y1,dx,dz,dist:Math.max(.05,dist),t:0,spd:o.spd||70,hit:o.onHit,col,key:bulId++});
 if(o.flash!==false)spark(x,y,z,0,0,0,.07,1.5,col)}
function tickFX(dt){
 for(let i=BUL.length-1;i>=0;i--){const b=BUL[i];b.t+=b.spd*dt;const d=Math.min(b.t,b.dist),px=b.x0+b.dx*d,pz=b.z0+b.dz*d;b.g.position.set(px,b.y+(b.y1-b.y)*(d/b.dist),pz);b.tail.scale.y=b.core.scale.y=Math.max(.05,Math.min(2.6,d));
  if(b.t>=b.dist){if(b.hit)b.hit();pulse(px,b.y,pz,{color:b.col,intensity:1,range:6,dur:.14});spark(px,b.y,pz,0,0,0,.09,1.6,b.col);
   for(let j=0;j<8;j++){const a=Math.random()*6.283,v=1.5+Math.random()*3.5;spark(px,b.y,pz,Math.cos(a)*v-b.dx*2,1+Math.random()*3,Math.sin(a)*v-b.dz*2,.25+Math.random()*.25,.3,b.col)}
   S.remove(b.g);BUL.splice(i,1)}}
 for(let i=SPK.length-1;i>=0;i--){const q=SPK[i];q.t-=dt;if(q.t<=0){S.remove(q.s);SPK.splice(i,1);continue}q.vy-=9*dt;q.s.position.x+=q.vx*dt;q.s.position.y=Math.max(.05,q.s.position.y+q.vy*dt);q.s.position.z+=q.vz*dt;q.s.scale.setScalar(q.size*(q.t/q.life))}}
function clearFX(){for(const b of BUL)S.remove(b.g);for(const q of SPK)S.remove(q.s);BUL.length=0;SPK.length=0}
// ---------- Particles: GPU-animated point sprites (no per-frame CPU cost), additive flames / embers / smoke ----------
const EHEAD='uniform float uTime,uPx,uK,uLv,uDay;attribute vec4 aS;varying vec4 vC;\n';
const EFRAG='varying vec4 vC;void main(){float d=length(gl_PointCoord-0.5)*2.0;float a=1.0-smoothstep(0.0,1.0,d);a*=a;gl_FragColor=vec4(vC.rgb,vC.a*a);}';
const EVS={
 flame:EHEAD+'void main(){float sc=length(modelMatrix[0].xyz);float life=0.8+aS.x*0.7;float t=fract(uTime/life+aS.y);float ang=aS.z*6.2832;float rad=aS.w*0.24*(1.0-t*0.55);\n'+
  'vec3 p=vec3(cos(ang)*rad,0.1,sin(ang)*rad);p.y+=t*(1.0+aS.x*0.5)*uK*0.95;float w=t*0.13;p.x+=sin(uTime*2.7+aS.y*40.0+t*6.0)*w+sin(uTime*1.3+aS.z*20.0)*0.04*t;p.z+=cos(uTime*2.3+aS.x*40.0+t*5.0)*w;p.xz*=uK;\n'+
  'vec4 mv=modelViewMatrix*vec4(p,1.0);gl_Position=projectionMatrix*mv;float sz=(0.3+aS.x*0.2)*uK*(0.35+sin(min(t*1.6,1.0)*1.5708)*0.9)*(1.0-t*0.5);gl_PointSize=max(1.5,sz*sc*uPx/-mv.z);\n'+
  'vec3 c=mix(vec3(1.0,0.9,0.5),vec3(1.0,0.45,0.08),smoothstep(0.0,0.35,t));c=mix(c,vec3(0.7,0.1,0.02),smoothstep(0.35,1.0,t));vC=vec4(c,smoothstep(0.0,0.1,t)*pow(1.0-t,1.3)*0.55*uLv);}',
 ember:EHEAD+'void main(){float sc=length(modelMatrix[0].xyz);float life=1.4+aS.x*2.0;float t=fract(uTime/life+aS.y);vec3 p=vec3((aS.z-0.5)*0.35,0.25,(aS.w-0.5)*0.35);\n'+
  'p.y+=t*(1.2+aS.x*1.6)*uK;p.x+=sin(uTime*1.7+aS.y*30.0)*0.25*t+(aS.z-0.5)*0.8*t;p.z+=cos(uTime*1.4+aS.x*30.0)*0.25*t+(aS.w-0.5)*0.8*t;\n'+
  'vec4 mv=modelViewMatrix*vec4(p,1.0);gl_Position=projectionMatrix*mv;gl_PointSize=max(2.0,0.05*sc*uPx/-mv.z)*(1.0-t*0.6);vC=vec4(1.0,0.55+0.3*(1.0-t),0.18,(1.0-t)*(0.6+0.4*sin(uTime*20.0+aS.y*80.0))*uLv);}',
 smoke:EHEAD+'void main(){float sc=length(modelMatrix[0].xyz);float life=2.6+aS.x*1.6;float t=fract(uTime/life+aS.y);vec3 p=vec3((aS.z-0.5)*0.3,0.7,(aS.w-0.5)*0.3);\n'+
  'p.y+=t*2.6*uK;p.x+=sin(uTime*0.8+aS.y*20.0)*0.4*t+0.5*t*t;p.z+=cos(uTime*0.7+aS.x*20.0)*0.35*t;vec4 mv=modelViewMatrix*vec4(p,1.0);gl_Position=projectionMatrix*mv;\n'+
  'gl_PointSize=max(1.5,(0.45+t*1.3)*uK*sc*uPx/-mv.z);vec3 c=mix(vec3(0.1,0.09,0.09),vec3(0.55,0.55,0.57),uDay)+vec3(0.4,0.14,0.04)*(1.0-t)*(1.0-uDay);vC=vec4(c,sin(t*3.1416)*0.11*mix(0.6,1.0,uDay));}',
 halo:EHEAD+'void main(){float sc=length(modelMatrix[0].xyz);vec4 mv=modelViewMatrix*vec4(0.0,0.45*uK,0.0,1.0);gl_Position=projectionMatrix*mv;gl_PointSize=max(2.0,2.6*uK*sc*uPx/-mv.z);vC=vec4(1.0,0.5,0.15,0.2*uLv);}'};
function emitter(kind,n,add){const g=new THREE.BufferGeometry(),a=new Float32Array(n*4);for(let i=0;i<n;i++){a[i*4]=Math.random();a[i*4+1]=(i+Math.random()*.9)/n;a[i*4+2]=Math.random();a[i*4+3]=Math.random()}
 g.setAttribute('position',new THREE.BufferAttribute(new Float32Array(n*3),3));g.setAttribute('aS',new THREE.BufferAttribute(a,4));
 const m=new THREE.ShaderMaterial({uniforms:{uTime:FXU.time,uPx:FXU.px,uDay:FXU.day,uK:{value:1},uLv:{value:1}},vertexShader:EVS[kind],fragmentShader:EFRAG,transparent:true,depthWrite:false,blending:add?THREE.AdditiveBlending:THREE.NormalBlending});
 const p=new THREE.Points(g,m);p.frustumCulled=false;p.renderOrder=5;return p}
// ---------- Prefab visuals owned by the engine: campfire (logs, stones, flames, embers, smoke, halo) and lamp post ----------
function buildFire(){const g=new THREE.Group(),mt=c=>{const m=new THREE.MeshStandardMaterial({roughness:.95});m.color.setHex(c);return m};
 for(let i=0;i<4;i++){const lg=new THREE.Mesh(new THREE.CylinderGeometry(.07,.085,.85,7),mt(i%2?0x3a2618:0x2c1c10));lg.rotation.z=Math.PI/2-.25;lg.rotation.y=i*1.571+.4;lg.position.set(Math.cos(i*1.571+.4)*-.18,.13,Math.sin(i*1.571+.4)*.18);lg.castShadow=true;g.add(lg)}
 for(let i=0;i<9;i++){const a=i/9*6.283,r=new THREE.Mesh(new THREE.DodecahedronGeometry(.1+.03*(i%3),0),mt(0x6e7176));r.position.set(Math.cos(a)*.52,.06,Math.sin(a)*.52);r.scale.y=.7;r.rotation.set(i,i*2,0);r.castShadow=true;g.add(r)}
 const bed=new THREE.Mesh(new THREE.CircleGeometry(.4,16),new THREE.MeshBasicMaterial({color:0xff4a14}));bed.userData.eye=1;bed.material.userData.eye=1;bed.rotation.x=-Math.PI/2;bed.position.y=.03;g.add(bed);
 const fx=[emitter('halo',1,true),emitter('smoke',10,false),emitter('flame',38,true),emitter('ember',16,true)];fx.forEach(e=>g.add(e));g.userData.fxm=fx.map(e=>e.material);return g}
function buildLamp(){const g=new THREE.Group(),m=new THREE.MeshStandardMaterial({color:0x2b2f33,roughness:.6,metalness:.5});
 const p=new THREE.Mesh(new THREE.CylinderGeometry(.05,.07,2.2,8),m);p.position.y=1.1;const b=new THREE.Mesh(new THREE.SphereGeometry(.17,14,10),new THREE.MeshStandardMaterial({color:0x222222,emissive:0xffd9a0,emissiveIntensity:1}));b.position.y=2.3;
 const base=new THREE.Mesh(new THREE.CylinderGeometry(.18,.22,.12,10),m);base.position.y=.06;g.add(p,b,base);g.userData.glow=b;g.traverse(o=>o.isMesh&&(o.castShadow=true));return g}
// ---------- Per-frame engine update (called by the main loop in editor AND game) ----------
let _wasPlaying=false;
function engineFX(dt){FXdt=dt;FXT+=dt;FXU.time.value=FXT;
 if(playing&&!_wasPlaying)ENV.clock=ENV.hour;_wasPlaying=playing;
 if(playing){ENV.dark=ENV.playDark;if(ENV.playAuto)ENV.clock=(ENV.clock+dt*24/ENV.cycle)%24}else{ENV.dark=false;ENV.clock=ENV.hour}
 const F=playing&&player?{x:player.x,z:player.z}:{x:cam.t.x,z:cam.t.z};
 tickFX(dt);updateEnv(F);updateLights(F);
 sky.position.copy(AC.position);FXU.px.value=R.domElement.height/(2*Math.tan(AC.fov*.5*Math.PI/180));
 for(const o of objs){const fm=o.mesh.userData.fxm;if(fm)for(const m of fm){m.uniforms.uK.value=o.fxS||1;m.uniforms.uLv.value=o.fxFl||1}}
 lightGizmo()}
