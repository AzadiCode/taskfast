// GAME AI HELPERS: roles (`roleOf`), far zombie spawning (`ZSPAWN`, `spawnFar`), friendly-fire filter, idle `roam`.
// R8: ROLES. worker = gathers wood, never fights, runs away from zombies as far as it can (toward the fire/soldiers). soldier = guards the base and is the ONLY one that fights.
const roleOf=o=>{const st=o.comps.brain&&o.comps.brain.style;return st==='worker'?'worker':(st==='ranged'||st==='melee')?'soldier':(o.type==='worker'?'worker':'soldier')};
// R8: zombies appear by themselves from far away (map edge area) and march toward the base
const ZSPAWN={max:100,dayBase:22,dayWave:4,nightBase:45,nightWave:6,first:24};   // R10 tunables: caps (day/night, + per wave), absolute max, zombies at Play start
function spawnFar(wave){const b=core||player;let x=0,z=0;for(let i=0;i<8;i++){const a=Math.random()*6.283,r=40+Math.random()*16;x=THREE.MathUtils.clamp(b.x+Math.cos(a)*r,-58,58);z=THREE.MathUtils.clamp(b.z+Math.sin(a)*r,-58,58);if(Math.hypot(x-b.x,z-b.z)>30)break}
 const o=make('zombie',x,z,Math.random()*360|0,1);o.comps.hp=2+(wave>>1);o.comps.speed=1.4+Math.min(wave*.1,1.2);spawned.push(o);addBody(o);
 if(Math.random()<.8)o.inv={x:b.x+rnd(-9,9),z:b.z+rnd(-9,9),t:90,f:1.1};return o}
const onlyFoe=c=>{const rb=c.parent(),o=rb&&objs.find(q=>q.rb&&q.rb.handle===rb.handle);return !!(o&&!o.dead&&teamOf(o)==='enemy')};   // R32: a shot is stopped ONLY by an enemy (it flies through friends, walls, towers, trees, rocks)
const noFriend=c=>{const rb=c.parent(),o=rb&&objs.find(q=>q.rb&&q.rb.handle===rb.handle);return !(o&&teamOf(o)==='survivor')};   // R9: bullets fly through our own units
// R13: calm roaming for ANY unit that has nothing to do: mostly stands looking at the fire, sometimes strolls very slowly to a random spot inside the base zone (zone grows with the base: ZR=max(5,fireR*.8))
function roam(w,dt,zr){w.rmT=(w.rmT||0)-dt;if(w.rmX===undefined){w.rmX=null;w.rmT=rnd(1,6)}
 if(w.rmT<=0){if(w.rmX!==null||Math.random()<.4){w.rmX=null;w.rmT=rnd(6,14)}else{const a=Math.random()*6.283,d=rnd(2.5,Math.max(3,zr));w.rmX=core.x+Math.cos(a)*d;w.rmZ=core.z+Math.sin(a)*d;w.rmT=rnd(8,14)}}
 if(w.rmX!==null){const ox=w.rmX-w.x,oz=w.rmZ-w.z,od=Math.hypot(ox,oz);if(od<.6){w.rmX=null;w.rmT=rnd(6,14)}else{const a=Math.min(1,od/2.5);return{x:ox/od*1.15*a,z:oz/od*1.15*a}}}
 return null}
