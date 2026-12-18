import vm from 'node:vm';
import fs from 'node:fs';
import assert from 'node:assert/strict';
export default async function scoreContracts(root){
 const script=fs.readFileSync(root+'/static/song_coach_score/index.html','utf8').split('<script>')[1].split('</script>')[0];
 let receive,bus,renders=0;const messages=[],title={textContent:''};
 const parent={postMessage:m=>messages.push(m)};
 const symbols=Array.from({length:2},()=>({active:false,style:{removeProperty(){delete this.fill}},classList:{}}));
 symbols.forEach(s=>{s.classList.add=()=>s.active=true;s.classList.remove=()=>s.active=false;});
 const element={cloneNode(){return this},remove(){}};
 const doc={head:{querySelectorAll:()=>[],appendChild:s=>{if(s.onload)s.onload()}},body:{getBoundingClientRect:()=>({height:500}),querySelectorAll:()=>[],appendChild(){}},querySelectorAll:selector=>selector===".song-coach-active-chord"?symbols.filter(s=>s.active):selector===".abcjs-chord.abcjs-mm0"?symbols:[],querySelector:()=>title,createElement:()=>({})};
 class Parser{parseFromString(){return {querySelector:()=>element,body:{querySelectorAll:()=>[]},querySelectorAll:()=>[{src:'abc.js'},{textContent:'window.drawn=window.__songCoachScoreABC; window.renders++;'}]}}}
 class Channel{constructor(){bus=this}postMessage(m){messages.push(m)}}
 const context={document:doc,parent,DOMParser:Parser,BroadcastChannel:Channel,requestAnimationFrame:f=>f(),innerWidth:1000,addEventListener:(name,f)=>{if(name==='message')receive=f}};
 context.window=context;context.renders=renders;vm.createContext(context);vm.runInContext(script,context);
 const follow={id:'music-a',start:1,changes:[{bar:9,fraction:0},{bar:9,fraction:.5}],initialStart:1,pages:[{start:1,end:8,title:'1-8',abc:'first'},{start:9,end:16,title:'9-16',abc:'second'}]};
 const render=()=>receive({source:parent,data:{type:'streamlit:render',args:{document:'document',follow}}});
 await render();assert.equal(context.drawn,'first');
 const position=(bar,id='music-a',state='playing',fraction=0)=>bus.onmessage({data:{type:'position',followId:id,bar,state,fraction}});
 position(9);assert(symbols[0].active);
 position(9,'music-a','playing',.6);assert(symbols[1].active);assert(!symbols[0].active);
 position(9,'music-a','paused',.6);assert(symbols[1].active);
 bus.onmessage({data:{type:'play',id:'current-player',followId:'music-a'}});
 bus.onmessage({data:{type:'position',id:'old-player',followId:'music-a',bar:1,state:'stopped'}});
 assert.equal(context.drawn,'second');assert(symbols[1].active);
 bus.onmessage({data:{type:'position',id:'current-player',followId:'music-a',bar:9,state:'paused',fraction:0,audible:false}});
 assert(!symbols.some(s=>s.active),'paused count-in has no sounding chord');
 position(9,'music-a','playing',.6);
 assert.equal(context.drawn,'second');assert.equal(title.textContent,'9-16');
 const before=context.renders;position(10);assert.equal(context.renders,before);
 await render();assert.equal(context.drawn,'second');
 position(1,'other');assert.equal(context.drawn,'second');
 position(1,'music-a','stopped');assert.equal(context.drawn,'first');assert(!symbols.some(s=>s.active));
 position(16,'music-a','complete');assert.equal(context.drawn,'second');
 assert(!messages.some(m=>m.type==='streamlit:setComponentValue'));
 return {scoreFollowing:true,repeatRestart:true,unrelatedReruns:true,noPlaybackReruns:true};
}
