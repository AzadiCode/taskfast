// GAME RUNTIME: per-frame game logic `runtime(dt)` (player/orders, shooting, towers, spawning, zombie AI, worker AI, camera follow, HUD) + `gameStart/gameEnd`. NO lighting code.
// Helpers: game-ai.js (roles/spawn/roam) · game-weapons.js · game-strategy.js (orders/building) · game-motion.js (steering/animation)
let core=null,fireR=9;   // core = the campfire object (engine prefab 'fire'); fireR = base radius that grows with workers/walls/towers
const BUILD='R32',WK={gather:1.8,home:2.2,cmd:2.6,flee:2.4,acc:3.2,facc:2,turn:2.5};   // WK = worker speeds (units/s) + acceleration; BUILD shows in the HUD so you can check which version is running
const hitObj=h=>{const rb=h.collider.parent();return rb&&objs.find(q=>q.rb&&q.rb.handle===rb.handle)};
const tgt=new THREE.Mesh(new THREE.RingGeometry(.25,.4,24),new THREE.MeshBasicMaterial({color:0xffee55,side:THREE.DoubleSide}));tgt.rotation.x=-Math.PI/2;tgt.position.y=.03;tgt.visible=false;S.add(tgt);
function runtime(dt){if(over&&PLAY_ONLY&&(overT+=dt)>3){overT=0;$('play').onclick();$('play').onclick();return}T+=dt;
 const dayF=ENV.dayF,night=dayF<.35,wave=1+(T/45|0);
 const structs=objs.filter(q=>q.comps.struct&&!q.dead&&q.rb),surv=objs.filter(q=>teamOf(q)==='survivor'&&!q.dead&&q.rb),zs=objs.filter(q=>teamOf(q)==='enemy'&&!q.dead&&q.rb);
 survList=surv;if(!surv.length)over=true;if(player.dead&&surv[0])player=surv[0];   // camera/HUD follow the first living survivor
 let sc=surv.length*.5;for(const s of structs)sc+=turretOf(s)?3:1;fireR+=(Math.min(40,9+sc*.75)-fireR)*(1-Math.pow(.4,dt));
 {const cl=core.comps.light;core.fxR=cl?fireR*1.4/cl.range:1;core.fxS=.75+fireR/45}   // the engine turns these into fire light radius + flame size
 // (R7: no special player block - the player is just one of the survivors, see the survivors loop below)
 // ---- towers ----
 for(const s of structs){const tu=turretOf(s);if(!tu)continue;s.cd-=dt;if(s.flashT>0)s.flashT-=dt;s.fxBoost=s.flashT>0?1.5:0;if(s.cd>0)continue;let best=null,bd=tu.range;for(const z of zs){const q=Math.hypot(z.x-s.x,z.z-s.z);if(q<bd){bd=q;best=z}}
  if(best){s.cd=rnd(.9,1.1)/Math.max(.1,tu.rate);const dx=(best.x-s.x)/bd,dz=(best.z-s.z)/bd,p0=s.rb.translation(),hit=W.castRay(new RAPIER.Ray({x:p0.x,y:best.rb.translation().y,z:p0.z},{x:dx,y:0,z:dz}),tu.range+.5,true,undefined,undefined,undefined,s.rb,onlyFoe);
   const t2=hit&&hitObj(hit);shoot(s.x+dx*.7,tu.h,s.z+dz*.7,dx,dz,Math.max(.1,(hit?hit.toi:tu.range+.5)-.7),{color:tu.color,spd:65,y1:hit?best.rb.translation().y:tu.h,onHit:()=>{if(t2&&teamOf(t2)==='enemy'&&!t2.dead)bulletHit(t2,dx,dz,tu.dmg)}});s.flashT=.1}}
 // ---- manual chopping (any object with the Resource capability or a tree) ----
 chopCd-=dt;if((chopHeld||keys.e)&&chopCd<=0&&!over&&!player.dead){chopCd=.4;let tr=null,tdd=2.6;for(const o of objs){if(o.dead||!(o.type==='tree'||o.comps.resource))continue;const q=Math.hypot(o.x-player.x,o.z-player.z);if(q<tdd){tdd=q;tr=o}}
  if(tr){tr.hp-=1;tr.shk=.25;player.kick=.3;noise(player.x,player.z,9);tr.mesh.scale.multiplyScalar(.93);if(tr.hp<=0)destroy(tr)}}
 // ---- spawning: night = horde, day = calm ----
 // R10: INVASION. Big caps, fast groups from far away (see ZSPAWN to tune)
 spawnT-=dt;const zcap=Math.min(ZSPAWN.max,night?ZSPAWN.nightBase+wave*ZSPAWN.nightWave:ZSPAWN.dayBase+wave*ZSPAWN.dayWave);
 if(!over&&spawnT<=0&&zs.length<zcap){spawnT=night?Math.max(.5,1.1-wave*.04):Math.max(.9,1.8-wave*.06);const n=Math.min(zcap-zs.length,(night?3:2)+(Math.random()*(night?5:3)|0));for(let i=0;i<n;i++)spawnFar(wave)}
 // ---- zombies: notice, shamble, curve toward target, separate, wind-up attacks ----
 for(const o of zs){const c=o.comps;o.cd-=dt;o.stun=(o.stun||0)-dt;if(o.spdK===undefined){o.spdK=rnd(.85,1.15);o.ph=Math.random()*6.28;o.wT=0;o.notice=0}
  const sense=c.range*(night?1.3:1)*(goalOf(o)==='wander'?.5:1);let best=null,bd=1e9;
  if(!over){for(const w of surv){const d=Math.hypot(w.x-o.x,w.z-o.z);if(d<bd){bd=d;best=w}}}
  let tt=o.tg&&!o.tg.dead&&o.tg.rb&&!over?o.tg:null;
  if(tt){const d0=Math.hypot(tt.x-o.x,tt.z-o.z);if(best&&best!==tt&&bd<d0*.7)tt=best;else if(d0>sense*1.7)tt=null}
  else if(best&&bd<sense){tt=best;o.notice=rnd(.35,.8)}
  o.tg=tt;
  const spd=c.speed*o.spdK*(.8+.4*Math.abs(Math.sin(o.ph)))*(o.stun>0?.25:1)*(night?1.12:1);let dvx=0,dvz=0,blocker=null;
  if(tt)for(const s of structs){const bx=s.x-o.x,bz=s.z-o.z;if(Math.hypot(bx,bz)<1.9&&bx*(tt.x-o.x)+bz*(tt.z-o.z)>0){blocker=s;break}}
  if(tt){const dx=tt.x-o.x,dz=tt.z-o.z,dist=Math.hypot(dx,dz)||1,ux=dx/dist,uz=dz/dist;o.rot=Math.atan2(ux,uz)*180/Math.PI;
   if(o.notice>0){o.notice-=dt;o.state='notice'}
   else if(dist<1.8)o.state='attack';
   else{o.state='chase';const h=(o.vy===undefined?o.rot:o.vy)*Math.PI/180,fx=Math.sin(h),fz=Math.cos(h),bl=dist<4?1:.3;let mx=fx*(1-bl)+ux*bl,mz=fz*(1-bl)+uz*bl;const ml=Math.hypot(mx,mz)||1;mx/=ml;mz/=ml;const al=Math.max(.3,fx*ux+fz*uz);dvx=mx*spd*al;dvz=mz*spd*al}}
  else{o.state='idle';
   if(o.inv){o.inv.t-=dt;const dx=o.inv.x-o.x,dz=o.inv.z-o.z,d=Math.hypot(dx,dz)||1;if(d<2||o.inv.t<=0)o.inv=null;else{o.rot=Math.atan2(dx,dz)*180/Math.PI;dvx=dx/d*spd*(o.inv.f||.7);dvz=dz/d*spd*(o.inv.f||.7)}}
   else{o.wT-=dt;if(o.wT<=0){o.wT=rnd(2,5);if(night&&goalOf(o)!=='wander'&&Math.random()<.65)o.inv={x:core.x+rnd(-5,5),z:core.z+rnd(-5,5),t:20};else{o.wa=Math.random()*6.283;o.wm=Math.random()<.4?0:1}}
    if(o.wm){if(Math.abs(o.x)>56||Math.abs(o.z)>56)o.wa=Math.atan2(-o.x,-o.z);dvx=Math.sin(o.wa)*spd*.35;dvz=Math.cos(o.wa)*spd*.35;o.rot=o.wa*180/Math.PI}}}
  if(o.atkT>0){o.atkT-=dt;dvx*=.15;dvz*=.15;if(o.atkT<=0){const a=o.atkO;o.cd=rnd(1,1.35);if(a&&!a.dead&&!over&&Math.hypot(a.x-o.x,a.z-o.z)<2.3){if(a.comps&&a.comps.struct){a.hp-=c.dmg;a.shk=.25;if(a.hp<=0)destroy(a)}else hurt(a,c.dmg,o.x,o.z)}}}
  else if(o.cd<=0&&!over&&o.state!=='notice'){if(o.state==='attack'&&tt){o.atkT=.38;o.atkO=tt}else if(blocker){o.atkT=.38;o.atkO=blocker;o.rot=Math.atan2(blocker.x-o.x,blocker.z-o.z)*180/Math.PI}}
  let px=0,pz=0;for(const n of zs){if(n===o)continue;const ex=o.x-n.x,ez=o.z-n.z,d2=ex*ex+ez*ez;if(d2<1.3&&d2>1e-4){const d=Math.sqrt(d2),f=(1.14-d)/1.14;px+=ex/d*f;pz+=ez/d*f}}
  steer(o,dvx+px*1.5,dvz+pz*1.5,o.state==='chase'?4.5:6,dt)}
 // ---- survivors: every survivor is the same kind of unit. Ordered (selected / just commanded, +5 s) = under command, otherwise natural AI. They DEFEND in their own style (ranged = shoot, melee = strike) and never run from enemies ----
 for(const w of surv){w.cd-=dt;w.atkCd=(w.atkCd||0)-dt;w.shootCd=(w.shootCd||0)-dt;
  const ZR=Math.max(5,fireR*.8),hx=core.x-w.x,hz=core.z-w.z,dc=Math.hypot(hx,hz)||1,isSel=selU.indexOf(w)>=0,style=(w.comps.brain&&w.comps.brain.style)||(w.type==='worker'?'melee':'ranged');let dvx=0,dvz=0,face=null,ordered=false,ix=0,iz=0;
  if(w===player){ix=(keys.d||keys.arrowright?1:0)-(keys.a||keys.arrowleft?1:0);iz=(keys.s||keys.arrowdown?1:0)-(keys.w||keys.arrowup?1:0)}
  if(ix||iz){const l=Math.hypot(ix,iz);w.cmd=null;w.ctl=5;ordered=true;w.state='key';dvx=ix/l*5;dvz=iz/l*5}
  else if(w.cmd){const cx=w.cmd.x-w.x,cz=w.cmd.z-w.z,cd=Math.hypot(cx,cz);ordered=true;if(cd>.5){w.state='cmd';const a=Math.min(1,.4+cd/2);const cs=roleOf(w)==='worker'?WK.cmd:4.2;dvx=cx/cd*cs*a;dvz=cz/cd*cs*a;if(w.job){w.job.claimedBy=null;w.job=null}}else{w.cmd=null;w.ctl=5}}
  else if(isSel){w.ctl=5;ordered=true;w.state='sel'}                 // selected + no pending order: stands and waits (soldiers still shoot)
  else if(w.ctl>0){w.ctl-=dt;ordered=true;w.state='hold'}              // 5 s after the last order it holds the spot (and fights), then natural AI
  const role=roleOf(w),soldier=role==='soldier',canFight=soldier;let en=null,ed=1e9;const RG=style==='ranged'?10.5:7.5;
  if(canFight)for(const z of zs){const q=Math.hypot(z.x-w.x,z.z-w.z);if(q<ed){ed=q;en=z}}
  if(en&&(ed>RG||(!ordered&&dc>ZR+10)))en=null;   // R16: auto soldiers drop targets that pull them away from the fire   // R14: in auto mode a soldier lets go of a target once it is too far from the base
  // worker: never fights, runs away from zombies as far as possible (leans toward the fire/soldiers)
  let fleeing=false;
  if(!soldier&&(!ordered||w.state==='hold')){let ax=0,az=0,fd=1e9;for(const z of zs){const q=Math.hypot(w.x-z.x,w.z-z.z)||.1;if(q<8){const k=(8-q)/8/q;ax+=(w.x-z.x)*k;az+=(w.z-z.z)*k;if(q<fd)fd=q}}
   if(!w.fleeOn&&fd<6){w.fleeOn=true;w.rxT=rnd(.25,.6);w.fdx=0;w.fdz=0}else if(w.fleeOn&&fd>8)w.fleeOn=false;   // starts at 6, keeps running until 8 away (no jitter); small reaction delay
   if(w.fleeOn){const al=Math.hypot(ax,az)||1;let ux=ax/al,uz=az/al;if(dc>4&&(hx*ux+hz*uz)/dc>-.3){ux+=hx/dc*.5;uz+=hz/dc*.5}
    if(Math.abs(w.x)>54)ux-=Math.sign(w.x)*1.2;if(Math.abs(w.z)>54)uz-=Math.sign(w.z)*1.2;const ul=Math.hypot(ux,uz)||1,sk=Math.min(1,dt*WK.turn);w.fdx+=(ux/ul-w.fdx)*sk;w.fdz+=(uz/ul-w.fdz)*sk;   // heading is smoothed
    w.state='flee';fleeing=true;w.ctl=0;if(w.job){w.job.claimedBy=null;w.job=null}
    if(w.rxT>0){w.rxT-=dt;const zn=zs.find(z=>Math.hypot(w.x-z.x,w.z-z.z)<=fd+.01);if(zn)w.rot=Math.atan2(zn.x-w.x,zn.z-w.z)*180/Math.PI}   // freezes a moment, looks at the zombie
    else{const fl=Math.hypot(w.fdx,w.fdz)||1;dvx=w.fdx/fl*WK.flee;dvz=w.fdz/fl*WK.flee}}}
  if(!ordered&&!fleeing){
   if(soldier){
    if(en){w.state='fight';const ex=(en.x-w.x)/ed,ez=(en.z-w.z)/ed;
     if(dc>ZR+3){dvx=hx/dc*2.8;dvz=hz/dc*2.8}   // too far from the fire: falls back toward it while still shooting
     else if(style==='melee'){if(ed>1.3&&dc<ZR+2){dvx=ex*3.6;dvz=ez*3.6}}
     else if(ed>7.5&&dc<ZR){dvx=ex*2.4;dvz=ez*2.4}}
    else{w.state='guard';face=core;const hs=Math.min(3.6,2+(dc-ZR)*.15),v=dc>ZR+4?{x:hx/dc*hs,z:hz/dc*hs}:roam(w,dt,ZR);if(v){dvx=v.x;dvz=v.z}}}   // calm: stands looking at the fire or strolls slowly inside the base zone
   else if(night&&dc>fireR*.85){w.state='home';dvx=hx/dc*WK.home;dvz=hz/dc*WK.home}
   else{
    if(!w.job||w.job.dead||w.job.claimedBy!==w){w.job=null;let best=null,b2=1e9;const lim=goalOf(w)==='guard'?-1:fireR*(night?.7:2.3);
     for(const t of objs){if(t.dead||!(t.type==='tree'||t.comps.resource))continue;if(t.claimedBy&&t.claimedBy!==w&&!t.claimedBy.dead)continue;const tc=Math.hypot(t.x-core.x,t.z-core.z);if(tc>lim)continue;const q=Math.hypot(t.x-w.x,t.z-w.z)+tc*.35;if(q<b2){b2=q;best=t}}
     if(best){best.claimedBy=w;w.job=best}}
    if(w.job){const jx=w.job.x-w.x,jz=w.job.z-w.z,jd=Math.hypot(jx,jz)||1;w.state='gather';face=w.job;
     if(jd>1.5){const a=Math.min(1,.4+(jd-1.5)/1.5);dvx=jx/jd*WK.gather*a;dvz=jz/jd*WK.gather*a}
     else if(w.cd<=0){w.cd=1;w.kick=.35;w.job.hp-=1;w.job.shk=.25;w.job.mesh.scale.multiplyScalar(.93);if(w.job.hp<=0){destroy(w.job);w.job=null}}}
    else{w.state='idle';face=core;const v=dc>ZR+4?{x:hx/dc*2.2,z:hz/dc*2.2}:roam(w,dt,ZR);if(v){dvx=v.x;dvz=v.z}}}}
  // ---- ammo / reload (AK, Colt) ----
  const wp=WPN[weaponOf(w)]||WPN.std;if(wp.mag){if(w.ammo===undefined)w.ammo=wp.mag;if(w.rld>0){w.rld-=dt;if(w.rld<=0){w.ammo=wp.mag;w.kick=-.1}}else if(!en&&w.ammo<wp.mag*.5&&!w.rldT)w.rldT=1.5;
   if(w.rldT>0){w.rldT-=dt;if(w.rldT<=0){w.rldT=0;if(!(w.rld>0)&&!en){w.rld=wp.reload;w.kick=.3}}}}   // idle top-up reload when under half a mag and no enemy
  // ---- fighting in own style ----
  if(en&&canFight){const dx=(en.x-w.x)/ed,dz=(en.z-w.z)/ed;
   if(style==='ranged'){if(w.shootCd<=0&&!(w.rld>0)&&Math.abs(angD(w.vy===undefined?w.rot:w.vy,Math.atan2(dx,dz)*180/Math.PI))<12){
     if(wp.mag){if(w.burstN===undefined||w.burstN<=0)w.burstN=wp.burst?Math.round(rnd(wp.burst[0],wp.burst[1])):1;w.burstN--;w.ammo--;
      if(w.ammo<=0){w.rld=wp.reload;w.kick=.3;w.shootCd=wp.reload;w.burstN=0}else w.shootCd=w.burstN>0?rnd(wp.cd[0],wp.cd[1]):(wp.pause?rnd(wp.pause[0],wp.pause[1]):rnd(wp.cd[0],wp.cd[1]))}
     else w.shootCd=rnd(.34,.5);
     const a=Math.atan2(dx,dz)+(Math.random()-.5)*((wp.spread||.05)+.06*Math.min(1,Math.hypot(w.vx||0,w.vz||0)/5)),sx=Math.sin(a),sz=Math.cos(a),p0=w.rb.translation(),y=en.rb.translation().y;
     const hit=W.castRay(new RAPIER.Ray({x:p0.x+sx*.45,y,z:p0.z+sz*.45},{x:sx,y:0,z:sz}),25,true,undefined,undefined,undefined,w.rb,onlyFoe),dm=wp.dmg||1;
     const t2=hit&&hitObj(hit);shoot(p0.x+sx*.55,1.05,p0.z+sz*.55,sx,sz,Math.max(.1,(hit?hit.toi:25)-.1),{color:wp.color||0xffd27a,spd:wp.spd||75,y1:hit?y:1.05,onHit:()=>{if(t2&&teamOf(t2)==='enemy'&&!t2.dead)bulletHit(t2,sx,sz,dm)}});
     w.kick=-.16;pulse(p0.x+sx*.7,1.1,p0.z+sz*.7,{color:0xfff0c0,intensity:(wp.fl||.8),range:9,dur:.07});noise(w.x,w.z,17)}}
   else if(ed<1.7&&w.atkCd<=0){w.atkCd=rnd(.8,1.05);w.kick=.4;bulletHit(en,dx,dz);noise(w.x,w.z,9)}}
  steer(w,dvx,dvz,(w.state==='guard'||w.state==='idle')?3:w===player?9:fleeing?WK.facc:!soldier?WK.acc:8,dt);const sv=Math.hypot(w.vx||0,w.vz||0);
  if(en&&canFight)w.rot=Math.atan2(en.x-w.x,en.z-w.z)*180/Math.PI;else if(fleeing&&w.rxT>0){}else if(sv>.5)w.rot=Math.atan2(w.vx,w.vz)*180/Math.PI;else if(face)w.rot=Math.atan2(face.x-w.x,face.z-w.z)*180/Math.PI}

 popT-=dt;if(popT<=0){popT=30;if(wood>=5&&surv.length<8){wood-=5;spawnWorker(Math.random()*6.28)}}
 flowTick(dt);   // R28: visual behaviour flows assigned to objects (game-flow.js) — data-driven, runs only on objects that carry comps.flow
 // ---- apply smoothed velocities (+ decaying knockback), then physics ----
 for(const o of objs){if(o.dead||!o.rb)continue;if(o!==player&&!isUnit(o))continue;const k=Math.exp(-7*dt);o.kbx=(o.kbx||0)*k;o.kbz=(o.kbz||0)*k;o.rb.setLinvel({x:(o.vx||0)+o.kbx,y:o.rb.linvel().y,z:(o.vz||0)+o.kbz},true)}
 acc=Math.min(acc+dt,.1);while(acc>=1/60){W.step();acc-=1/60}
 for(const o of objs){if(o.dead){fallAnim(o,dt);continue}const unit=o===player||isUnit(o);
  if(!o.rb||(!unit&&o.comps.body!=='dynamic')){if(o.shk>0){o.shk-=dt;o.mesh.rotation.z=o.shk>0?Math.sin(T*55)*.06*o.shk/.25:0}continue}
  const t=o.rb.translation();o.x=t.x;o.z=t.z;
  if(unit)animUnit(o,t,dt);else{o.mesh.position.set(t.x,t.y-o.oy,t.z);const q=o.rb.rotation();o.mesh.quaternion.set(q.x,q.y,q.z,q.w)}}
 // ---- R10: camera does NOT auto-follow any unit; it only follows when the player walks with the keyboard ----
 if(performance.now()-lastPan>2200&&(keys.w||keys.a||keys.s||keys.d||keys.arrowup||keys.arrowdown||keys.arrowleft||keys.arrowright)){const kf=1-Math.pow(.08,dt);cam.t.x+=(player.x+(player.vx||0)*.35-cam.t.x)*kf;cam.t.z+=(player.z+(player.vz||0)*.35-cam.t.z)*kf;clampCam()}
 updSel();drawDebug();msg(BUILD+' · '+(over?'ALL SURVIVORS DEAD · kills '+kills+(PLAY_ONLY?' · restarting…':' · press Stop'):'Survivors '+surv.length+' · 🪵'+wood+' · Kills '+kills+' · Wave '+wave+(night?' 🌙':' ☀')+' · 🔥'+fireR.toFixed(0)+(bmode?(bmode==='wall'?' · drag on ground: draw barbed wire':' · tap ground: build '+bmode):'')+((()=>{const u=selU[0],q=u&&WPN[weaponOf(u)];return q&&q.mag?' · 🔫 '+(u.rld>0?'reloading…':(u.ammo===undefined?q.mag:u.ammo)+'/'+q.mag):''})())+(selU.length?' · '+selU.length+' selected → tap anywhere to send · tap unit again / double-tap empty = unselect':'')+(T<10?' · tap a survivor = select, then tap ground/tree = order (stays selected) · double-tap a survivor = select all of its kind · double-tap empty = unselect · drag=pan · pinch=zoom · twist=rotate':'')));
 tgtT-=dt;tgt.visible=tgtT>0}

// ---------- Game start/end hooks (called by Play/Stop). Resets unit state; the engine supplies fire, torch and day/night. ----------
function gameStart(){objs.forEach(o=>{o.vx=o.vz=o.kbx=o.kbz=0;o.vy=undefined;o.fall=0;o.hitT=0;o.kick=0;o.atkT=0;o.tg=null;o.inv=null;o.shk=0;o.dp=0;o.notice=0;o.spdK=undefined;o.cmd=null;o.hold=0;o.ctl=0;o.atkCd=0;o.shootCd=0;o.ammo=undefined;o.rld=0;o.rldT=0;o.burstN=0;o.flowSt=null;o.flowMove=null});
 player.surv=true;objs.forEach(o=>{if(o.type[0]==='a'&&teamOf(o)==='survivor')o.hp=10});   // the player is just one of the survivors
 fireR=9;core=objs.find(o=>o.type==='fire'&&!o.dead);if(!core){core=make('fire',player.x,player.z+2.8,0,1);spawned.push(core)}
 for(let i=0;i<ZSPAWN.first;i++)spawnFar(1);   // R10: a crowd is already on its way at start   // base = a campfire (user-placed one wins)
}   // R4: the player carries NO light (only the campfire/towers light the night)
function gameEnd(){objs.forEach(o=>o.mats&&flash(o,0));objs.forEach(o=>{o.fxR=o.fxS=o.fxBoost=undefined});if(player)delete player.fxLight;clearFX();objs.forEach(o=>{delete o.surv});selU.length=0;selRings.forEach(m=>m.visible=false);core=null}
