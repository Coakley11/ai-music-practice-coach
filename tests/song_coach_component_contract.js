import vm from 'node:vm';
import fs from 'node:fs';
import assert from 'node:assert/strict';
export default function componentContracts(root) {
 const html=fs.readFileSync(root+'/static/song_coach_transport/index.html','utf8');
 const script=html.split('<script>')[1].split('</script>')[0];
 let listen, messages=[], mounts=0, appended=0, updates=[];
 const parent={postMessage:m=>messages.push(m)};
 const win={parent,addEventListener:(name,fn)=>{listen=fn;}};
 const style={cloneNode:()=>({})};
 const ui={cloneNode:()=>({})};
 const doc={head:{appendChild(){}},body:{appendChild(){appended++;}},querySelector:()=>({getBoundingClientRect:()=>({height:100})})};
 class Parser { parseFromString(){return {querySelector:selector=>selector==='style'?style:selector==='.scl'?ui:
  {textContent:'window.__testMount(); window.__songCoachLoop={update:window.__testUpdate};'}};} }
 win.__testMount=()=>mounts++;win.__testUpdate=(...args)=>updates.push(args);
 vm.runInNewContext(script,{window:win,document:doc,DOMParser:Parser,requestAnimationFrame:fn=>fn(),Math,Date});
 const render=(revision,audio='',error='',extra={})=>listen({source:parent,data:{type:'streamlit:render',args:{document:'trusted template',config:{revision,...extra},audio,error}}});
 render('initial');assert.equal(mounts,1);assert.equal(appended,1);
 for(let i=0;i<20;i++) render('initial');
 assert.equal(mounts,1);assert.equal(updates.length,1); // unrelated reruns retain the same audio context
 const variants=['bpm','groove','instrument','key','repeat','difficulty','passage','new-idea','continued'];
 for(const value of variants){render(value);render(value,'prepared-audio');}
 assert.equal(mounts,1);assert.equal(appended,1);
 win.__coachComponent.request('continued');
 assert.equal(messages.at(-1).type,'streamlit:setComponentValue');
 assert.equal(messages.at(-1).value.revision,'continued');
 render('continued','', 'Rendering refused');assert.equal(updates.at(-1)[2],'Rendering refused');
 render('continued','', '', {events:[[0,8,'E7']],meta:'Written key'});
 assert.equal(updates.at(-1)[0].meta,'Written key');
 assert.equal(mounts,1);
 assert.equal(messages[0].type,'streamlit:componentReady');
 return {unrelatedReruns:20,iframeMounts:mounts,settingsVariants:variants,errorForwarded:true,writtenProjectionUpdatesWithoutRemount:true};
}
