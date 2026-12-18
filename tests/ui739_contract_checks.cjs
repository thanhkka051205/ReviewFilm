/* UI logic/contract checks in a small DOM stub. This is NOT a browser/layout test.
   No dependencies, network, inference, or user projects are used. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {File} = require("node:buffer");

class ClassList {
  constructor(){this.tokens=new Set();}
  toggle(key,force){const value=force??!this.tokens.has(key);value?this.tokens.add(key):this.tokens.delete(key);return value;}
  contains(key){return this.tokens.has(key);}
  add(...keys){keys.forEach(key=>this.tokens.add(key));}
  remove(...keys){keys.forEach(key=>this.tokens.delete(key));}
}
class Element {
  constructor(id=""){this.id=id;this.innerHTML="";this.textContent="";this.value="";this.disabled=false;this.hidden=false;this.isConnected=true;this.dataset={};this.classList=new ClassList();this.style={};this.children=[];this.currentTime=0;this.duration=100;this.handlers={};}
  addEventListener(type,fn){(this.handlers[type]??=[]).push(fn);}
  querySelector(){return new Element();}
  querySelectorAll(){return this.id==="screenWorkspace"?editable:[];}
  setAttribute(name,value){this[name]=value;}
  removeAttribute(name){delete this[name];}
  replaceChildren(...children){this.children=children;}
  append(...children){this.children.push(...children);}
  remove(){this.isConnected=false;}
  close(){this.open=false;}
  showModal(){this.open=true;}
  closest(){return null;}
  focus(){}
  pause(){}
  play(){return Promise.resolve();}
  scrollIntoView(){}
}
const nodes=new Map(),events={},editable=[new Element("editable-title"),new Element("editable-source")],requests=[];
const node=id=>{if(!nodes.has(id))nodes.set(id,new Element(id));return nodes.get(id);};
const document={getElementById:node,createElement:()=>new Element(),body:new Element("body"),querySelectorAll:()=>[],querySelector:()=>null,
  addEventListener(type,fn){(events[type]??=[]).push(fn);}};
const storage={getItem(){return null;},setItem(){}};
let respond=async()=>({});
const context=vm.createContext({document,console,FormData,File,URL,Blob,structuredClone,
  window:{addEventListener(){},scrollTo(){}},localStorage:storage,sessionStorage:storage,
  setTimeout(){return 1;},clearTimeout(){},crypto:require("node:crypto").webcrypto,
  fetch:async(url,options={})=>{const body=typeof options.body==="string"?JSON.parse(options.body):options.body;requests.push({url,options,body});const data=await respond(url,body,options);return {ok:!data?.__status||data.__status<400,status:data?.__status||200,headers:{get(){return "application/json";}},json:async()=>data};},
});
let source=fs.readFileSync(path.join(__dirname,"../web/app739.js"),"utf8");
assert(source.endsWith("})();\n"));
source=source.replace("  boot();\n})();", "  globalThis.test739={S,clock,parseTime,modeCard,projectCard,sourcePanel,setupPanel,editorPanel,exportPanel,renderContent,renderHome,sourceLanguage,saveAll,cleanSettings,renderSubtitleVideo,translateSubtitles,importSubtitles,runSettings};\n})();");
vm.runInContext(source,context,{filename:"web/app739.js"});
const T=context.test739,S=T.S,pid="12345678123456781234567812345678";
function reset(mode="vietsub"){
  requests.length=0;S.current={id:pid,name:"Tập thử",original:"source.mp4",source:`/media/${pid}/source.mp4`,media_kind:"video",seconds:100,settings:{},workflow:mode};
  S.projects=[S.current];S.mode=mode;S.screen="workspace";S.tab="setup";S.saving=false;S.jobs.clear();S.jobRequests.clear();S.jobTimer=null;S.timeDrafts.clear();S.secret={};S.seriesIds=[];
  S.settings={title:"Tập thử",source_language:"auto",target_language:"vi",translation_engine:"m2m100",glossary:"",voice_provider:"piper_tts",voice_model:"Piper CPU",voice:"vietnamese",subtitle_mode:"speech",subtitle_quality:"accurate",subtitle_region:"bottom",language:"vi",writer:"gemini",model:"auto"};
  S.subtitles={revision:3,source_language:"ja",target_language:"vi",cues:[{id:"a",start:0,end:1,source:"元の文",text:"Lời Việt",reviewed:true,issues:[]}],qa:{count:1,errors:0,warnings:0},files:[]};
  S.dirty={settings:false,script:false,subtitles:false};S.script="";S.lines=[];S.exportTrack="target";S.exportFormat="srt";S.exportStrict=true;S.init={voices:{piper_tts:{models:{"Piper CPU":["vietnamese"]}}}};S.catalog={capabilities:{translation:{ready:true}}};
  for(const e of editable)e.disabled=false;
  respond=async(url,body)=>{
    if(url.endsWith("/workflow"))return {project:{...S.current,settings:body.settings}};
    if(url.endsWith("/subtitles")&&body)return {...S.subtitles,...body,revision:S.subtitles.revision+1};
    if(url.endsWith("/subtitles"))return S.subtitles;
    if(url===`/api/project/${pid}`)return S.current;
    if(url.endsWith("/render")||url.endsWith("/translate"))return {id:"abcdefabcdefabcdefabcdefabcdefab",job_url:"/api/workbench/jobs/abcdefabcdefabcdefabcdefabcdefab"};
    return {};
  };
}
let passed=0;
async function test(name,fn){reset();await fn();passed++;console.log("PASS",name);}
(async()=>{
  await test("timestamp parsing preserves milliseconds and rejects malformed values",()=>{
    for(const seconds of [0,.001,1.239,59.999,60.04,3601.234])assert.equal(T.parseTime(T.clock(seconds,true)),seconds);
    for(const value of ["word","00:70:00,000","00:00:61,000","1:2:3:4","Infinity","-1"])assert(Number.isNaN(T.parseTime(value)),value);
  });
  await test("project names and subtitle data are escaped before markup",()=>{
    const html=T.projectCard({...S.current,name:'<img src=x onerror="alert(1)">'});assert(!html.includes('<img src=x'));assert(html.includes("&lt;img"));
    S.subtitles.cues[0].text="<script>alert(1)</script>";S.tab="editor";T.renderContent();assert(!node("cueList").innerHTML.includes("<script>"));
  });
  await test("five distinct workflows render without a runtime error",()=>{
    for(const id of ["review","narration","vietsub","series","transcribe"]){S.mode=id;S.current.workflow=id;for(const fn of [T.sourcePanel,T.setupPanel,T.editorPanel,T.exportPanel])assert(fn().length>100,id);assert(T.modeCard(id).includes(`mode-${id}`));}
  });
  await test("Vietsub has CPU translation settings, no writing API credentials",()=>{
    const html=T.setupPanel();assert(html.includes('data-setting="translation_engine"'));assert(html.includes("M2M100"));assert(!html.includes('id="writerKey"'));assert(!html.includes('value="top"'));
  });
  await test("transcription setup exposes ASR without unusable OCR choices",()=>{
    S.mode="transcribe";const html=T.setupPanel();assert(!html.includes('value="screen"'));assert(!html.includes('value="both"'));assert(html.includes('value="speech"'));
  });
  await test("transcription editor/export does not require an unrequested translation",()=>{
    S.mode="transcribe";S.tab="editor";S.exportTrack="source";S.subtitles.cues[0].text="";S.subtitles.cues[0].issues=[{code:"empty_target",level:"error",message:"Missing translation"}];S.subtitles.qa.errors=1;
    T.renderContent();assert(!node("cueList").innerHTML.includes('data-cue-field="text"'));assert(!node("workspaceContent").innerHTML.includes("1 lỗi cần sửa"));
    const exported=T.exportPanel();assert(!exported.includes('<option value="target"'));assert(exported.includes("Nguồn đầy đủ · cần rà nội dung"));
  });
  await test("detected source language survives Auto setting when saving",async()=>{
    S.dirty.subtitles=true;await T.saveAll({quiet:true});const call=requests.find(r=>r.url.endsWith("/subtitles")&&r.body);assert.equal(call.body.source_language,"ja");assert.equal(call.body.revision,3);assert.equal(S.subtitles.revision,4);
  });
  await test("language/glossary setup changes synchronize subtitle document",async()=>{
    S.settings.glossary="Frieren = Frieren";S.dirty.settings=true;await T.saveAll({quiet:true});const call=requests.find(r=>r.url.endsWith("/subtitles")&&r.body);assert.equal(call.body.glossary,"Frieren = Frieren");assert.equal(call.body.source_language,"ja");
  });
  await test("subtitle conflict retains dirty state after project settings saved",async()=>{
    S.dirty.settings=true;respond=async(url,body)=>url.endsWith("/subtitles")?{__status:409,detail:"Revision conflict"}:{project:{...S.current,settings:body.settings}};
    await assert.rejects(()=>T.saveAll({quiet:true}),/Revision conflict/);assert.equal(S.dirty.subtitles,true);assert.equal(S.saving,false);
  });
  await test("in-flight save freezes editor and prevents an early second export",async()=>{
    S.dirty.subtitles=true;let release;respond=async()=>new Promise(resolve=>{release=resolve;});
    const first=T.saveAll({quiet:true});await Promise.resolve();assert.equal(S.saving,true);assert(editable.every(n=>n.disabled));
    await assert.rejects(()=>T.renderSubtitleVideo("soft"),/Đang lưu/);assert(!requests.some(r=>r.url.endsWith("/render")));
    release({...S.subtitles,revision:4});await first;assert(editable.every(n=>!n.disabled));assert.equal(S.saving,false);
  });
  await test("invalid time drafts block saving even after changing tabs",async()=>{
    S.timeDrafts.set("a:start","not-a-time");S.tab="export";await assert.rejects(()=>T.saveAll({quiet:true}),/mốc thời gian/);assert.equal(requests.length,0);
  });
  await test("soft video export sends selected bilingual track and draft state",async()=>{
    S.exportTrack="bilingual";S.exportStrict=false;await T.renderSubtitleVideo("soft");const r=requests.find(r=>r.url.endsWith("/render"));assert.equal(r.body.track,"bilingual");assert.equal(r.body.mode,"soft");assert.equal(r.body.strict,false);
  });
  await test("burn video export sends original source track",async()=>{
    S.exportTrack="source";await T.renderSubtitleVideo("burn");const r=requests.find(r=>r.url.endsWith("/render"));assert.equal(r.body.track,"source");assert.equal(r.body.strict,true);
  });
  await test("translation uses selected CPU engine and resolved source language",async()=>{
    await T.translateSubtitles();const r=requests.find(r=>r.url.endsWith("/translate"));assert.equal(r.body.engine,"m2m100");assert.equal(r.body.source_language,"ja");
  });
  await test("translation does not run while source language is unresolved",async()=>{
    S.subtitles.source_language="auto";await assert.rejects(()=>T.translateSubtitles(),/ngôn ngữ lời gốc/);assert(!requests.some(r=>r.url.endsWith("/translate")));
  });
  await test("persisted settings exclude ephemeral API/voice credentials",()=>{
    Object.assign(S.settings,{writer_key:"not-a-key",voice_key:"not-a-key",ref:"sample.wav",consent:true,reference_text:"private",free_project_confirmed:true});
    const clean=T.cleanSettings();for(const key of ["writer_key","voice_key","ref","consent","reference_text","free_project_confirmed"])assert(!(key in clean),key);
  });
  await test("manual review SRT explicitly adopts imported source provenance",async()=>{
    S.mode="review";S.subtitleImportTrack="source";await T.importSubtitles(new File(["fixture"],"source.srt"));
    const adopt=requests.find(r=>r.url.endsWith("/adopt"));assert.equal(adopt.body.track,"imported");assert.equal(adopt.body.source_language,"ja");
  });
  await test("Vietsub import includes optimistic document revision",async()=>{
    S.subtitleImportTrack="target";await T.importSubtitles(new File(["fixture"],"target.srt"));const call=requests.find(r=>r.url.includes("/subtitles/import?"));assert(call.url.includes("revision=3"));assert(call.url.includes("source_language=ja"));
  });
  await test("editing a reviewed cue clears its review flag",()=>{
    const input=new Element();input.dataset={cueField:"text",cueId:"a"};input.value="Bản Việt đã sửa";events.input[0]({target:input});assert.equal(S.subtitles.cues[0].reviewed,false);assert.equal(S.dirty.subtitles,true);
  });
  console.log(`UI logic checks: ${passed} passed. Browser layout/audio playback NOT tested.`);
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
