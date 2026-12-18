import vm from 'node:vm';
import fs from 'node:fs';
import assert from 'node:assert/strict';
export default async function runTransportContracts(root) {
  const source = fs.readFileSync(root + '/song_coach_player.py', 'utf8');
  const script = source.split('<script>')[1].split('</script>')[0]
    .replace('__CFG__', JSON.stringify({sig:'test',range:'range',scope:'development',loop:8,bar:2,bars:4,first:9,
      events:[[0,8,'Dm7']],repeats:2,autoplay:false,followId:'music-test',
      countIn:{bars:2,bar_sec:2,pulses:4,pulse_sec:.5}})).replace('__B64__','dGVzdA==').replaceAll('__RESUME_MS__','4000');
  let contexts = [], nodes = [], raf, handlers = {}, elements = {}, failDecode = false;
  let channel, broadcasts=[], clickStarts=0;
  class Channel {constructor(){channel=this;}postMessage(message){broadcasts.push(message);}close(){}}
  let storage = {getItem:()=>null,setItem(){},removeItem(){}};
  function element(id) { return elements[id] ||= {value:80,textContent:'',disabled:false,
    classList:{toggle(){}},addEventListener(event,fn){handlers[id+':'+event]=fn;}}; }
  class Context {
    constructor(){this.currentTime=0;this.state='suspended';contexts.push(this);}
    resume(){this.state='running';return Promise.resolve();}
    close(){this.state='closed';}
    createGain(){return {connect(){},disconnect(){},gain:{value:1,setValueAtTime(){},exponentialRampToValueAtTime(){},setTargetAtTime(){}}};}
    createOscillator(){return {frequency:{value:0},connect(){},disconnect(){},start(){clickStarts++;},stop(){}};}
    decodeAudioData(bytes,ok,bad){queueMicrotask(()=>failDecode ? bad(new Error('decode')) : ok({duration:8}));}
    createBufferSource(){let n={connect(){},disconnect(){},stop(){this.cancelled=true;},start(when,from,duration){this.when=when;this.from=from;this.duration=duration;nodes.push(this);}};return n;}
  }
  const win={AudioContext:Context,sessionStorage:storage,localStorage:storage,addEventListener(){}};
  vm.runInNewContext(script,{window:win,document:{getElementById:element},BroadcastChannel:Channel,
    atob:s=>Buffer.from(s,'base64').toString('binary'),Uint8Array,Promise,Math,Date,JSON,Number,isFinite,
    requestAnimationFrame:fn=>(raf=fn,1),cancelAnimationFrame(){raf=null;}});
  const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve();};
  const api=win.__songCoachLoop;
  assert.equal(api.state,'stopped'); assert.ok(handlers['restart:click']);
  assert.equal(broadcasts.at(-1).bar,9);
  failDecode=true; handlers['play:click'](); await flush(); assert.equal(api.state,'error');
  failDecode=false; handlers['play:click']();await flush();assert.equal(api.state,'countin');handlers['stop:click']();
  for(let i=0;i<20;i++) {
    handlers['play:click'](); assert.equal(contexts.at(-1).state,'running'); assert.equal(elements.play.textContent,'Preparing audio...'); await flush();
    assert.equal(api.state,'countin'); let ctx=contexts.at(-1), first=nodes.at(-1);
    assert.ok(Math.abs(first.when-ctx.currentTime-4.03)<.000001); assert.equal(first.from,0); assert.equal(first.duration,16);
    ctx.currentTime += 1; handlers['pause:click'](); assert.equal(api.state,'paused');
    assert.match(elements.pos.textContent,/Count-in: bar 1/);
    assert.equal(broadcasts.at(-1).audible,false,'pausing count-in never highlights sounding accompaniment');
    assert.equal(api.position.bar,9);
    handlers['play:click'](); await flush(); assert.equal(api.state,'countin');
    assert.ok(nodes.at(-1).when-ctx.currentTime < 3.1); // resume remaining count-in, no new two bars
    ctx.currentTime += 4; if(raf)raf(); assert.equal(api.state,'playing');
    assert.equal(broadcasts.at(-1).audible,true);
    handlers['pause:click'](); let position=api.elapsed;
    handlers['play:click'](); await flush(); assert.equal(api.state,'playing');
    assert.ok(api.elapsed>=position, 'resume never briefly moves score position backwards');
    assert.ok(Math.abs(nodes.at(-1).from-position)<.000001);
    handlers['restart:click']();await flush();assert.equal(api.state,'countin');
    assert.equal(nodes.at(-1).from,0);
    handlers['stop:click']();assert.equal(api.state,'stopped');assert.equal(api.elapsed,0);
  }
  // An asynchronous decode completion may never revive stopped playback.
  handlers['play:click']();handlers['stop:click']();await flush();assert.equal(api.state,'stopped');
  handlers['play:click']();await flush();let n=nodes.at(-1);let ctx=contexts.at(-1);
  ctx.currentTime=n.when+n.duration; n.onended(); assert.equal(api.state,'complete');
  channel.onmessage({data:{type:'score-ready',id:'score-view',followId:'music-test'}});
  assert.equal(broadcasts.at(-1).bar,12);
  assert.equal(broadcasts.at(-1).state,'complete');
  handlers['play:click']();await flush();assert.equal(api.state,'countin');
  handlers['stop:click']();ctx.close();handlers['play:click']();await flush();
  assert.equal(contexts.length,2);assert.equal(api.state,'countin');
  handlers['stop:click']();
  // Twice repeats the complete audio source with one initial two-bar count-in.
  api.update({sig:'twice-count-in',range:'combined',scope:'development',loop:8,bar:2,bars:4,first:9,
    events:[[0,8,'Dm7']],repeats:2,followId:'twice-music',revision:'twice-count-in',
    countIn:{bars:2,bar_sec:2,pulses:4,pulse_sec:.5}},'dGVzdA==');
  let clicksBefore=clickStarts;
  handlers['play:click']();await flush();assert.equal(api.state,'countin');
  assert.equal(clickStarts-clicksBefore,8,'two four-beat bars only');
  let twiceSource=nodes.at(-1), twiceContext=contexts.at(-1), twiceSources=nodes.length, twiceClicks=clickStarts;
  assert.equal(twiceSource.duration,16);
  twiceContext.currentTime=twiceSource.when+8;if(raf)raf();
  assert.equal(api.state,'playing');assert.equal(api.position.bar,9);
  assert.equal(nodes.length,twiceSources,'second pass uses the same continuous source');
  assert.equal(clickStarts,twiceClicks,'no metronome count-in between repeats');
  handlers['stop:click']();
  // Actual audio-clock boundaries for a selected passage starting at song bar
  // nine. Score following must not consume a repeat or create another source.
  api.update({sig:'full',range:'full',scope:'development',loop:38.4,bar:2.4,bars:16,first:9,
    events:[[0,38.4,'Dm7']],repeats:2,followId:'full-music',revision:'full',countIn:null},'dGVzdA==');
  handlers['play:click']();await flush();
  let continuous=nodes.at(-1), fullCtx=contexts.at(-1), sourceCount=nodes.length;
  fullCtx.currentTime=continuous.when+19.2-.00001;if(raf)raf();
  assert.equal(broadcasts.at(-1).bar,16);
  fullCtx.currentTime=continuous.when+19.2;if(raf)raf();
  assert.equal(broadcasts.at(-1).bar,17);
  fullCtx.currentTime=continuous.when+38.4;if(raf)raf();
  assert.equal(broadcasts.at(-1).bar,9);
  assert.equal(nodes.length,sourceCount,'score boundaries never restart the audio source');
  assert.equal(continuous.duration,76.8,'two complete repeats remain scheduled');
  handlers['stop:click']();
  const deferredConfig={sig:'new',range:'range',scope:'development',loop:8,bar:2,bars:4,first:9,
    events:[[0,8,'Dm7']],repeats:2,autoplay:false,deferred:true,revision:'deferred',
    countIn:{bars:2,bar_sec:2,pulses:4,pulse_sec:.5}};
  let requested='';win.__coachComponent={request:revision=>{requested=revision;}};
  api.update(deferredConfig,'');handlers['play:click']();await flush();
  assert.equal(api.state,'loading');assert.equal(requested,'deferred');
  contexts.at(-1).state='suspended';
  api.update(deferredConfig,'dGVzdA==');await flush();assert.equal(api.state,'countin');
  handlers['stop:click']();api.update({...deferredConfig,revision:'cancelled'},'');
  handlers['play:click']();await flush();handlers['stop:click']();
  api.update({...deferredConfig,revision:'cancelled'},'dGVzdA==');await flush();assert.equal(api.state,'stopped');
  // A tempo change is a deliberate replacement of this same musical passage.
  // It cancels the old source, prepares the latest audio and restarts with a
  // fresh count-in; unrelated lesson changes must never inherit autoplay.
  const tempoBase={...deferredConfig,tempoIdentity:'unchanged-music',bpm:100,updateSeq:1,revision:'tempo-100'};
  api.update(tempoBase,'dGVzdA==');handlers['play:click']();await flush();
  assert.equal(api.state,'countin');let oldTempoNode=nodes.at(-1);
  api.update({...tempoBase,bpm:105,updateSeq:2,revision:'tempo-105'},'');await flush();
  assert.ok(oldTempoNode.cancelled);assert.equal(api.state,'loading');assert.equal(requested,'tempo-105');
  api.update({...tempoBase,bpm:110,updateSeq:3,revision:'tempo-110'},'');await flush();
  assert.equal(requested,'tempo-110');
  api.update({...tempoBase,bpm:105,updateSeq:2,revision:'tempo-105'},'b2xk');await flush();
  assert.equal(api.state,'loading','superseded render cannot install old audio');
  const beforeLatest=nodes.length;
  const latest={...tempoBase,bpm:110,loop:80/11,bar:20/11,updateSeq:3,revision:'tempo-110'};
  api.update(latest,'bmV3');await flush();assert.equal(api.state,'countin');
  assert.equal(nodes.length,beforeLatest+1,'one replacement source after latest preparation');
  assert.equal(nodes.at(-1).duration,160/11,'scheduled duration follows new tempo and repeats');
  handlers['pause:click']();api.update({...latest,bpm:115,updateSeq:4,revision:'tempo-115'},'');await flush();
  assert.equal(api.state,'paused','tempo change does not start paused playback');
  handlers['stop:click']();api.update({...latest,bpm:120,updateSeq:5,revision:'tempo-120'},'');await flush();
  assert.equal(api.state,'stopped','tempo change does not start stopped playback');
  return {tempoReplacement:true,latestTempoWins:true,pausedTempoStaysPaused:true,deferredSingleClickStart:true,deferredStopCancels:true,cycles:20,states:['countin','playing','paused','stopped','complete'],restart:true,
    finiteDuration:16,lateDecodeCancelled:true,closedContextRecovered:true,decodeFailureRetry:true,scoreBoundaries:true,continuousRepeatSchedule:true};
};
