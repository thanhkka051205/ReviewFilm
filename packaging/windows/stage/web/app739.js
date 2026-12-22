"use strict";

/* Independent, local UI. No external fonts, analytics, model calls or CDN assets. */
(() => {
  const $ = (id) => document.getElementById(id);
  const all = (query, node = document) => Array.from(node.querySelectorAll(query));
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const icons = {
    home:"m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1V10Z",
    folder:"M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Zm0 2h18",
    queue:"M9 6h12M9 12h12M9 18h8M3 6h1M3 12h1M3 18h1",
    settings:"M4 7h7m4 0h5M4 17h3m4 0h9M11 4v6m-4 4v6M11 7h4M7 17h4",
    sliders:"M4 6h3m4 0h9M4 12h9m4 0h3M4 18h5m4 0h7M7 3v6m6 0v6m-4 0v6",
    plus:"M12 5v14M5 12h14", close:"m6 6 12 12M18 6 6 18", check:"m5 12 4 4L19 6",
    chevron:"m9 5 7 7-7 7", arrow:"M5 12h14m-5-5 5 5-5 5", back:"M19 12H5m5-5-5 5 5 5",
    up:"m6 14 6-6 6 6", down:"m6 10 6 6 6-6", external:"M14 3h7v7m0-7L10 14M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5",
    film:"M4 4h16v16H4zM4 9h16M8 4l3 5m3-5 3 5m-7 3 5 3-5 3v-6Z",
    mic:"M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0V5ZM5 11a7 7 0 0 0 14 0M12 18v4M8 22h8",
    subtitles:"M3 5h18v14H3zM6 10h4m3 0h5M6 14h7m3 0h2",
    layers:"m12 3 10 5-10 5L2 8l10-5Zm-9 9 9 5 9-5M3 16l9 5 9-5",
    waveform:"M3 10v4m4-7v10m5-14v18m5-15v12m4-8v4",
    chip:"M7 7h10v10H7zM10 10h4v4h-4zM8 3v4m4-4v4m4-4v4M8 17v4m4-4v4m4-4v4M3 8h4m-4 4h4m-4 4h4m10-8h4m-4 4h4m-4 4h4",
    refresh:"M20 7a8 8 0 0 0-14-2L3 8m0-5v5h5M4 17a8 8 0 0 0 14 2l3-3m0 5v-5h-5",
    upload:"M12 16V3m-5 5 5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5",
    download:"M12 3v13m-5-5 5 5 5-5M4 16v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
    play:"m8 5 11 7-11 7V5Z", pause:"M8 5v14M16 5v14", stop:"M6 6h12v12H6z",
    save:"M5 3h12l4 4v14H3V3h2Zm2 0v6h10V3M7 21v-8h10v8",
    search:"M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Zm5.5-2 5 5",
    clock:"M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20ZM12 6v6l4 2",
    calendar:"M5 5h14a2 2 0 0 1 2 2v13H3V7a2 2 0 0 1 2-2Zm2-3v6m10-6v6M3 11h18",
    info:"M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm0-11v6m0-10h.01",
    shield:"M12 3 4 6v5c0 5 3 8 8 11 5-3 8-6 8-11V6l-8-3Zm-4 9 3 3 5-6",
    warning:"m12 3 10 18H2L12 3Zm0 6v5m0 3h.01",
    file:"M14 2H5v20h14V7l-5-5Zm0 0v5h5M8 12h8M8 16h6",
    trash:"M4 7h16M9 3h6l1 4H8l1-4ZM6 7l1 14h10l1-14M10 11v6m4-6v6",
    edit:"m15 4 5 5M4 20l5-1L21 7l-5-5L4 14v6Z",
    text:"M4 4h16M12 4v16M8 20h8", speaker:"M11 4 5 9H2v6h3l6 5V4Zm4 4a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14",
    link:"m10 14 4-4m-6 6-2 2a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0m4 0 2-2a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0",
    translate:"M3 5h12M9 3v2M5 5c0 5 3 8 8 10M13 5c0 5-4 9-10 11M14 21l4-10 4 10m-7-3h6",
    spark:"M12 3c1 5 3 7 8 9-5 1-7 4-8 9-1-5-3-8-8-9 5-2 7-4 8-9Z",
    eye:"M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
    wifi:"M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M8 16a6 6 0 0 1 8 0m-4 4h.01",
    expand:"M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6",
  };
  const icon = (name, extra = "") => `<svg class="icon ${extra}" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name] || icons.file}"></path></svg>`;
  const fillIcons = (root = document) => all("[data-icon]", root).forEach((node) => { node.innerHTML = icon(node.dataset.icon); });
  const MODES = {
    review:{id:"review",title:"Review phim (Thuyết minh & Cắt cảnh)",short:"Review phim",icon:"film",description:"AI lấy SRT chuẩn, xem cảnh, viết kịch bản review, đọc giọng thuyết minh và ghép MP4.",guide:"Video phim → Lấy SRT chuẩn → Kịch bản + Giọng + MP4",source:"Video phim gốc"},
    narration:{id:"narration",title:"Thuyết minh phim (Giọng đọc & SRT)",short:"Thuyết minh",icon:"mic",description:"Lấy SRT chuẩn theo phim hoặc nhập lời dẫn, tạo giọng đọc khớp mốc và xuất video.",guide:"Video → Lấy SRT chuẩn / Lời dẫn → Video thuyết minh + SRT",source:"Video cần thuyết minh"},
    vietsub:{id:"vietsub",title:"Vietsub phim (Phụ đề tiếng Việt)",short:"Vietsub",icon:"subtitles",description:"Lấy SRT chuẩn (thoại / chữ trên hình), dịch sang tiếng Việt, đối chiếu từng câu và xuất video.",guide:"Video → Lấy SRT chuẩn → Dịch Việt + Sub/MP4",source:"Video cần làm phụ đề"},
    series:{id:"series",title:"Phim bộ (Nhiều tập / Theo mùa)",short:"Phim bộ",icon:"layers",description:"Gom nhiều tập, lấy SRT chuẩn từng tập, đồng bộ thiết lập và xuất review từng tập hoặc cả mùa.",guide:"Nhiều tập → Lấy SRT chuẩn → Review nối tiếp / từng tập",source:"Các tập phim"},
    transcribe:{id:"transcribe",title:"Giọng → SRT (Chép phụ đề chuẩn)",short:"Giọng → SRT",icon:"waveform",description:"Tách giọng nói từ video hoặc file âm thanh (MP3/WAV) thành tệp phụ đề SRT chuẩn.",guide:"Video / Audio → Tệp phụ đề SRT chuẩn",source:"Video hoặc âm thanh"},
  };
  const LANGS = [["auto","Tự nhận diện"],["vi","Tiếng Việt"],["ja","Tiếng Nhật"],["zh","Tiếng Trung"],["en","Tiếng Anh"],["ko","Tiếng Hàn"],["th","Tiếng Thái"],["fr","Tiếng Pháp"],["de","Tiếng Đức"],["es","Tiếng Tây Ban Nha"]];
  const STYLES = [["storyteller","Kể chuyện tự nhiên"],["concise","Súc tích, đi thẳng nội dung"],["witty","Hài hước, dí dỏm"],["deep_analysis","Phân tích chuyên sâu"],["anime","Anime Nhật Bản"],["kiem_hiep","Kiếm hiệp / Cổ trang"],["hh3d","Hoạt hình 3D Trung Quốc"]];
  const PERSPECTIVES = [["story","Toàn cảnh · ngôi thứ ba"],["character","Theo góc nhìn nhân vật"],["mystery","Lần theo manh mối"],["action","Bám sát nhịp hành động"]];
  const COLORS = [["off","Giữ màu gốc"],["cinematic_warm","Điện ảnh ấm"],["cinematic_cool","Điện ảnh lạnh"],["moody_dark","Trầm tối kịch tính"],["bright_clean","Trong sáng rõ nét"],["vintage_film","Hoài cổ Vintage"],["high_contrast","Tương phản cao"]];
  const AUDIO_ENHANCE = [["clean_speech","Giọng rõ (khuyên dùng)"],["voice_clarity","Tăng độ chi tiết"],["podcast","Ấm kiểu Podcast"],["noise_reduce","Giảm tạp âm nền"],["normalize_only","Chỉ cân bằng âm lượng"]];
  const PRESETS = {
    hh3d:{label:"HH3D Trung Quốc (Đấu pháp / Tu tiên)",style:"hh3d",genre:"donghua_3d",writer:"gemini",model:"auto",billing_mode:"free",voice_provider:"vieneu_tts",voice_model:"VieNeu-TTS v3 Turbo",voice:"Thiện Minh",edit_profile:"lucia_story_v1",grounded:true,ai_audit:true},
    native:{label:"Gemini + VieNeu (khuyên dùng)",writer:"gemini",model:"auto",billing_mode:"free",voice_provider:"vieneu_tts",voice_model:"VieNeu-TTS v3 Turbo",voice:"Thiện Minh"},
    speed:{label:"Nhanh · Gemini + Piper CPU",writer:"gemini",model:"auto",billing_mode:"free",voice_provider:"piper_tts",voice_model:"Piper CPU",voice:"vi_VN-vais1000-medium"},
    offline:{label:"Tự nhập lời + VieNeu CPU",writer:"manual",voice_provider:"vieneu_tts",voice_model:"VieNeu-TTS v3 Turbo",voice:"Thiện Minh"},
    ollama:{label:"Ollama trên PC + Piper",writer:"ollama",model:"qwen2.5vl:3b",voice_provider:"piper_tts",voice_model:"Piper CPU",voice:"vi_VN-vais1000-medium"},
    pro:{label:"OpenAI + VieNeu Offline",writer:"openai",model:"auto",billing_mode:"paid",voice_provider:"vieneu_tts",voice_model:"VieNeu-TTS v3 Turbo",voice:"Thiện Minh"},
  };
  const BASE_SETTINGS = {
    clean740:true,music740:true,head740:0,metadata:true,plan740:"auto",gpu740:false,fast740:false,
    yt_title740:"",yt_hook740:"",yt_frame740:"",yt_tags740:"",yt_description740:"",
    offline_pipeline:true,edit_profile:"lucia_story_v1",review_policy:"automatic",review_policy_version:29,
    writer:"gemini",model:"auto",model_policy:"latest",billing_mode:"free",vision:true,local_vision_policy:"auto",local_vision_model:"qwen2.5vl:3b",
    voice_provider:"vieneu_tts",voice_model:"VieNeu-TTS v3 Turbo",voice:"Thiện Minh",speed:1.08,pause:120,audio:"clean_speech",
    language:"vi",source_language:"auto",target_language:"vi",dialogue_lang:"auto",subtitle_mode:"auto",subtitle_quality:"accurate",
    subtitle_ocr:"auto",subtitle_screen_lang:"vi",subtitle_region:"bottom",subtitle_audio_track:0,
    whisper:"large-v3-turbo",translation_engine:"m2m100",translation_model:"qwen2.5vl:3b",glossary:"",genre:"anime_recap",style:"storyteller",perspective:"story",focus:"",story_url:"",characters:"",durMode:"auto",duration:0,
    ratio:"16:9",resize:1080,fps:30,crop:"off",top:0,bottom:15,cropfit:"fit",color:"off",sharp:0.3,zoom:false,intro:false,outro:false,burn:true,strict:true,grounded:true,ai_audit:false,export_srt:[],narration_mix:0,music:"",music_volume:8,
    ai_rpm:25,tts_rpm:12,retries:2,worker_count:2,series_mode:"independent",series_order:"queue",series_title:"",season:"SS1",skip:"auto",ranges:"",maxclip:14,gap:0,
  };
  const S = {
    init:{},catalog:{},projects:[],screen:"home",mode:"review",tab:"source",editorSubtab:"script",current:null,settings:{},script:"",lines:[],subtitles:null,
    dirty:{settings:false,script:false,subtitles:false},filter:"all",search:"",cueSearch:"",cueFilter:"all",cuePage:0,cuePageSize:20,
    createMode:"review",uploading:false,saving:false,connected:false,jobs:new Map(),jobTimer:null,subError:"",seriesIds:[],
    exportFormat:"srt",exportTrack:"target",exportStrict:true,subtitleImportTrack:"source",voiceImportKind:"ref",activeCue:null,
    settingsDraft:{},secret:{},writerSecrets:{},pendingFocus:null,previewOutput:false,timeDrafts:new Map(),saveDisabledNodes:new Map(),jobRequests:new Map(),addSeriesContext:null,
    studioSettings:{...BASE_SETTINGS},discoveredModels:{},depsData:null,installJob:null,installTimer:null,logsText:"",segmentVoiceSid:null,
  };
  const screenIds = {home:"screenHome",projects:"screenProjects",workspace:"screenWorkspace",voice:"screenVoice",ai:"screenAi",queue:"screenQueue",settings:"screenSettings"};
  const screenNames = {home:"Tổng quan",projects:"Dự án",workspace:"Dự án",voice:"Giọng đọc",ai:"Kết nối AI",queue:"Tiến trình & Log",settings:"Cài đặt & Công cụ"};
  const mode = (key = S.mode) => MODES[key] || MODES.review;
  const pMode = (project) => project?.workflow || project?.settings?.workflow || (project?.settings?.series_mode && project.settings.series_mode !== "independent" ? "series" : "review");
  const isSubtitleMode = () => ["vietsub","transcribe"].includes(S.mode);
  const hasDirty = () => Object.values(S.dirty).some(Boolean);
  const safeUrl = (value) => typeof value === "string" && value.startsWith("/") && !value.startsWith("//") ? value : "";
  const downloadUrl = (url) => {const u=safeUrl(url);return u ? u+(u.includes("?")?"&":"?")+"download=true" : "";};
  function clock(seconds, milliseconds = false) {
    const ms = Math.max(0,Math.round((Number(seconds)||0)*1000));
    const h = Math.floor(ms/3600000),m=Math.floor(ms/60000)%60,s=Math.floor(ms/1000)%60;
    return `${h ? String(h).padStart(2,"0")+":" : milliseconds ? "00:" : ""}${String(m).padStart(2,"0")}:${String(s).padStart(2,"0")}${milliseconds ? ","+String(ms%1000).padStart(3,"0") : ""}`;
  }
  function parseTime(value) {
    const raw=String(value).trim().replace(",",".");
    if (/^\d+(\.\d{1,3})?$/.test(raw)) return Number(raw);
    const parts=raw.split(":");
    if (parts.length<2 || parts.length>3 || parts.some((x,i)=>!(i===parts.length-1?/^\d{1,2}(\.\d{1,3})?$/:/^\d+$/).test(x))) return NaN;
    const nums=parts.map(Number); if (nums[nums.length-1]>=60 || (parts.length===3 && nums[1]>=60)) return NaN;
    return nums.reduce((acc,n)=>acc*60+n,0);
  }
  function duration(seconds) {const s=Math.round(Number(seconds)||0);return s>=3600 ? `${Math.floor(s/3600)} giờ ${Math.floor((s%3600)/60)} phút` : s>=60 ? `${Math.floor(s/60)} phút ${s%60 ? s%60+" giây" : ""}`.trim() : `${s} giây`;}
  function relativeDate(seconds) {if(!seconds)return "";const d=new Date(seconds*1000),today=new Date();if(d.toDateString()===today.toDateString())return "Hôm nay";return d.toLocaleDateString("vi-VN",{day:"2-digit",month:"2-digit"});}
  function messageOf(error) {return error?.message || String(error || "Không thể hoàn tất thao tác.");}
  async function api(path, method="GET", body=undefined) {
    const headers={"X-Studio":"4"}; const options={method,credentials:"same-origin",headers};
    if(body!==undefined){if(body instanceof FormData)options.body=body;else{headers["Content-Type"]="application/json";options.body=JSON.stringify(body);}}
    let response;try{response=await fetch(path,options);}catch(_){throw new Error("Mất kết nối với Studio trên PC. Kiểm tra cửa sổ run_ui rồi thử lại.");}
    const type=response.headers.get("content-type")||"";let data;
    if(type.includes("application/json"))data=await response.json();else data={detail:(await response.text()).slice(0,1600)};
    if(!response.ok){const detail=Array.isArray(data.detail)?data.detail.map(x=>x.msg||JSON.stringify(x)).join("; "):data.detail||data.error||`Yêu cầu lỗi (${response.status}).`;const error=new Error(detail);error.status=response.status;error.data=data;throw error;}
    return data;
  }
  function toast(text, kind="success", timeout=5200) {
    const el=document.createElement("div");el.className=`toast ${kind}`;el.innerHTML=`${icon(kind==="error"?"warning":"check")}<span>${esc(text)}</span><button aria-label="Đóng thông báo">${icon("close")}</button>`;
    el.querySelector("button").addEventListener("click",()=>el.remove());$("toastHost").append(el);setTimeout(()=>el.remove(),timeout);
  }
  function focusCutByError(msg) {
    const m=String(msg||"").match(/(?:Câu|Đoạn|câu|đoạn|#)\s*(\d+)/);
    if(!m||!S.current?.cuts?.length)return;
    const sid=Number(m[1]);
    if(S.screen!=="workspace")S.screen="workspace";
    S.tab="editor";if(!isSubtitleMode()&&S.mode!=="narration")S.editorSubtab="timeline";
    render();
    requestAnimationFrame(()=>{
      const card=document.querySelector(`[data-cut-sid="${sid}"]`)||document.querySelectorAll(".cut-card")[sid-1];
      if(!card)return;
      card.scrollIntoView({block:"center",behavior:"smooth"});
      card.classList.add("cut-error-focus");
      const ta=card.querySelector("[data-cut-text]");if(ta)ta.focus({preventScroll:true});
      setTimeout(()=>card.classList.remove("cut-error-focus"),4200);
    });
  }
  function fail(error) {const msg=messageOf(error);toast(msg,"error",8500);focusCutByError(msg);}
  function ask({title,message,buttons}) {
    return new Promise(resolve=>{
      const dlg=$("confirmDialog");$("confirmTitle").textContent=title;$("confirmMessage").textContent=message;
      $("confirmButtons").replaceChildren();
      for(const b of buttons){const btn=document.createElement("button");btn.type="button";btn.className=`button ${b.style||"secondary"}`;btn.textContent=b.label;btn.onclick=()=>{dlg.close();resolve(b.value);};$("confirmButtons").append(btn);}
      dlg.oncancel=(event)=>{event.preventDefault();dlg.close();resolve(null);};dlg.showModal();
    });
  }
  async function mayLeave() {
    if(S.uploading||S.saving){toast("Chờ thao tác hiện tại hoàn tất.","error");return false;}
    if(!S.current||!hasDirty())return true;
    const answer=await ask({title:"Dự án còn thay đổi chưa lưu",message:"Lưu lại trước khi chuyển sang phần khác?",buttons:[{label:"Ở lại",value:null},{label:"Bỏ thay đổi",value:"discard",style:"ghost"},{label:"Lưu & tiếp tục",value:"save",style:"primary"}]});
    if(answer==="discard"){S.dirty={settings:false,script:false,subtitles:false};return true;}
    if(answer==="save"){try{await saveAll();return !hasDirty();}catch(error){fail(error);return false;}}
    return false;
  }
  function loading(label="Đang tải…") {return `<div class="loading-panel"><span class="spinner"></span>${esc(label)}</div>`;}
  function empty(title, description, action="new", label="Tạo dự án", image="folder") {return `<div class="empty-state"><div class="empty-icon">${icon(image)}</div><h3>${esc(title)}</h3><p>${esc(description)}</p>${action ? `<button class="button secondary" data-action="${esc(action)}">${icon("plus")}${esc(label)}</button>` : ""}</div>`;}
  function setConnected(ok) {
    S.connected=ok;$("connectionBadge").classList.toggle("connected",ok);$("connectionBadge").innerHTML=`<span class="status-dot"></span>${ok ? "PC đã kết nối" : "Chưa kết nối"}`;
  }
  function updateNav() {
    for(const el of all("[data-screen]")){const active=el.dataset.screen===S.screen||(S.screen==="workspace"&&el.dataset.screen==="projects");el.classList.toggle("active",active);if(el.tagName==="BUTTON"){if(active)el.setAttribute("aria-current","page");else el.removeAttribute("aria-current");}}
    $("breadcrumb").innerHTML=`<span>Không gian làm việc</span>${icon("chevron")}<strong>${esc(S.screen==="workspace" ? S.current?.name || "Dự án" : screenNames[S.screen])}</strong>`;
    $("saveDock").hidden=S.screen!=="workspace"||!S.current;$("projectCount").textContent=S.projects.length;
    const active=Array.from(S.jobs.values()).filter(j=>!j.done).length;$("jobCount").textContent=active;$("jobCount").hidden=!active;$("mobileJobDot").hidden=!active;
    document.title=S.screen==="workspace"&&S.current ? `${S.current.name} · Review Studio` : "Review Studio";
  }
  async function navigate(screen, bypass=false) {
    if(screen===S.screen)return;if(!bypass&&!(await mayLeave()))return;
    S.screen=screen;persistNav();for(const [name,id] of Object.entries(screenIds))$(id).hidden=name!==screen;
    if(screen==="home")renderHome();
    if(screen==="projects")renderProjects();
    if(screen==="voice")renderVoiceScreen();
    if(screen==="ai")renderAiScreen();
    if(screen==="queue")renderQueue();
    if(screen==="settings")renderSettings();
    updateNav();window.scrollTo({top:0,behavior:"instant"});
  }
  function modeCard(key) {
    const d=MODES[key];return `<button class="workflow-card mode-${key} ${key==="vietsub"?"vietsub":""}" data-action="new-mode" data-mode="${key}"><span class="mode-icon">${icon(d.icon)}</span><span class="card-arrow">${icon("arrow")}</span><h3>${d.title}</h3><p>${d.description}</p><span class="mode-guide">${esc(d.guide)}</span>${key==="vietsub"?'<span class="card-kicker">ĐỐI CHIẾU TỪNG CÂU</span>':""}<span class="workflow-decoration"></span></button>`;
  }
  function projectCard(p) {
    const key=pMode(p),d=mode(key),stage=p.stage||"Đã nhập",hasResult=!!p.files?.length;
    return `<article class="project-card mode-${d.id}"><button class="project-open" data-action="open-project" data-pid="${esc(p.id)}" aria-label="Mở ${esc(p.name)}"><div class="project-cover">${icon(d.icon)}<span class="cover-duration">${clock(p.seconds)}</span></div><div class="project-info"><h3 title="${esc(p.name)}">${esc(p.name)}</h3><div class="project-meta"><span>${d.short}</span><span class="dot">●</span><span>${esc(p.size|| (p.media_kind==="audio" ? "Âm thanh" : "Video"))}</span><span class="dot">●</span><span>${relativeDate(p.updated)}</span></div></div></button><div class="project-bottom"><span class="pill ${hasResult?"green":"muted"}" title="${esc(stage)}">${esc(stage)}</span><button class="icon-button danger" data-action="delete-project" data-pid="${esc(p.id)}" aria-label="Xóa dự án ${esc(p.name)}" title="Xóa dự án">${icon("trash")}</button></div></article>`;
  }
  function renderHome() {
    const day=new Date().toLocaleDateString("vi-VN",{weekday:"short",day:"numeric",month:"long"});
    $("screenHome").innerHTML=`<div class="screen-head welcome-head"><div><div class="eyebrow">CHỌN CHẾ ĐỘ LÀM VIỆC</div><h1 id="homeTitle">Hôm nay, bạn muốn tạo gì?</h1><p>Bấm vào một quy trình bên dưới để tải video/âm thanh lên và bắt đầu ngay.</p></div><div class="date">${icon("calendar")}${esc(day)}</div></div><div class="workflow-grid">${Object.keys(MODES).map(modeCard).join("")}</div><div class="quick-strip"><button class="quick-card" data-screen="voice"><span class="mode-icon mode-narration">${icon("mic")}</span><div><strong>Phòng Giọng đọc</strong><small>Nghe thử VieNeu, Piper, nhân bản giọng mẫu & lưu mặc định.</small></div></button><button class="quick-card" data-screen="ai"><span class="mode-icon mode-review">${icon("spark")}</span><div><strong>Kết nối AI & Model</strong><small>Cài API Key Gemini/OpenAI, nạp model & kiểm tra Ollama cục bộ.</small></div></button><button class="quick-card" data-screen="settings"><span class="mode-icon mode-vietsub">${icon("settings")}</span><div><strong>Cài đặt & Công cụ PC</strong><small>Kiểm tra FFmpeg, Whisper, OCR, M2M100 và cài phần còn thiếu.</small></div></button></div><div class="section-title"><h2>Dự án gần đây <span class="count">${S.projects.length ? S.projects.length : ""}</span></h2><button class="text-button" data-screen="projects">Xem tất cả ${icon("arrow")}</button></div>${S.projects.length?`<div class="project-grid">${S.projects.slice(0,3).map(projectCard).join("")}</div>`:empty("Chưa có dự án nào","Chọn một quy trình ở trên để tải video hoặc âm thanh lên.")}<div class="home-note">${icon("shield")}<span><strong>Xử lý nội bộ trên PC.</strong> Tất cả chức năng từ cắt cảnh, Timeline, CapCut, YouTube đến Vietsub đều có sẵn trong Studio.</span><span class="divider"></span><span>Android là màn hình điều khiển từ xa.</span></div>`;
  }
  function renderProjects() {
    $("screenProjects").innerHTML=`<div class="screen-head"><div><div class="eyebrow">THƯ VIỆN CÁ NHÂN</div><h1 id="projectsTitle">Dự án của bạn</h1><p>${S.projects.length} dự án trên PC này</p></div><button class="button primary" data-action="new">${icon("plus")}Tạo mới</button></div><div class="filter-bar"><div class="search-field">${icon("search")}<input id="projectSearch" aria-label="Tìm dự án" placeholder="Tìm tên dự án…" value="${esc(S.search)}"></div><div class="filter-chips" role="group" aria-label="Loại dự án">${[["all","Tất cả"],...Object.values(MODES).map(x=>[x.id,x.short])].map(([v,l])=>`<button class="filter-chip ${S.filter===v?"active":""}" data-action="project-filter" data-value="${v}" aria-pressed="${S.filter===v}">${l}</button>`).join("")}</div></div><div id="projectResults"></div>`;
    renderProjectResults();
  }
  function renderProjectResults() {
    const rows=S.projects.filter(p=>(S.filter==="all"||pMode(p)===S.filter)&&String(p.name||"").toLocaleLowerCase("vi").includes(S.search.toLocaleLowerCase("vi")));
    $("projectResults").innerHTML=rows.length?`<div class="project-grid">${rows.map(projectCard).join("")}</div>`:empty(S.projects.length?"Chưa thấy dự án phù hợp":"Chưa có dự án",S.projects.length?"Đổi bộ lọc hoặc tên tìm kiếm.":"Chọn quy trình, nhập nguồn và bắt đầu dựng.",S.projects.length?"":"new");
  }
  function openCreate(selected="review") {
    if(S.uploading)return;S.addSeriesContext=null;S.createMode=selected in MODES?selected:"review";renderCreate();$("createDialog").showModal();
  }
  function renderCreate() {
    $("createModes").innerHTML=Object.values(MODES).map(d=>`<button class="create-choice mode-${d.id} ${S.createMode===d.id?"selected":""}" data-action="select-create-mode" data-mode="${d.id}" aria-pressed="${S.createMode===d.id}"><span class="mode-icon">${icon(d.icon)}</span><span class="choice-text"><strong>${d.title}</strong><small>${d.description}</small></span><span class="choice-check">${S.createMode===d.id?icon("check"):""}</span></button>`).join("");
    $("uploadHint").textContent=S.createMode==="series"?"Có thể chọn nhiều tập cùng lúc (tối đa 20 tập).":S.createMode==="transcribe"?"Video, WAV, MP3, M4A hoặc FLAC.":"MP4, MKV, MOV, WebM hoặc AVI.";
  }
  function uploadFile(url,file,onProgress) {
    return new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest();xhr.open("POST",url);xhr.setRequestHeader("X-Studio","4");xhr.responseType="json";
      xhr.upload.onprogress=(event)=>{if(event.lengthComputable)onProgress?.(Math.round(event.loaded/event.total*100));};
      xhr.onload=()=>{const result=xhr.response;if(xhr.status>=200&&xhr.status<300)resolve(result);else reject(new Error(result?.detail||`Không nhập được tệp (${xhr.status}).`));};
      xhr.onerror=()=>reject(new Error("Mất kết nối khi nhập nguồn. Kiểm tra Studio trên PC."));
      const form=new FormData();form.append("file",file);xhr.send(form);
    });
  }
  async function uploadMedia(files) {
    if(!files.length||S.uploading)return;if(!await mayLeave())return;
    const selected=S.createMode,seriesContext=selected==="series"?S.addSeriesContext:null;S.uploading=true;$("chooseMedia").disabled=true;all(".create-choice, #createDialog .modal-close-form button").forEach(el=>el.disabled=true);if($("uploadProgress"))$("uploadProgress").hidden=false;if($("dropzoneProgress"))$("dropzoneProgress").hidden=false;
    const imported=[];
    try{
      if(!$("createDialog")?.open)toast("Đang tải tệp nguồn lên PC…");
      const list=selected==="series"?Array.from(files).slice(0,20-(seriesContext?.ids.length||0)):[files[0]];if(!list.length)throw new Error("Nhóm đã đủ 20 tập.");
      for(let i=0;i<list.length;i++){
        const msg=`${i+1}/${list.length} · ${list[i].name}`;if($("uploadProgress"))$("uploadProgress").querySelector("span").textContent=msg;if($("dropzoneProgress"))$("dropzoneProgress").querySelector("span").textContent=msg;
        const p=await uploadFile(`/api/workbench/media?workflow=${encodeURIComponent(selected)}`,list[i],percent=>{if($("uploadProgress"))$("uploadProgress").querySelector("progress").value=percent;if($("dropzoneProgress"))$("dropzoneProgress").querySelector("progress").value=percent;});
        if(!p?.id)throw new Error("PC chưa trả lại dự án hợp lệ.");imported.push(p);upsertProject(p);
      }
      $("createDialog").close();S.dirty={settings:false,script:false,subtitles:false};S.uploading=false;
      if(selected==="series"){
        S.seriesIds=[...(seriesContext?.ids||[]),...imported.map(p=>p.id)];
        if(seriesContext){const group=await api("/api/workbench/series/setup","POST",{ids:S.seriesIds,season:seriesContext.settings.season||"SS1",settings:seriesContext.settings});for(const p of group.projects||[])upsertProject(p);}
      }
      await openProject(seriesContext?.currentId||imported[0].id,true);toast(imported.length>1?`Đã nhập ${imported.length} tập phim.`:"Đã nhập nguồn.");
    }catch(error){fail(error);if(imported.length){toast(`Đã giữ lại ${imported.length} dự án nhập thành công.`);renderHome();}}
    finally{S.uploading=false;S.addSeriesContext=null;$("chooseMedia").disabled=false;all(".create-choice, #createDialog .modal-close-form button").forEach(el=>el.disabled=false);if($("uploadProgress"))$("uploadProgress").hidden=true;if($("dropzoneProgress"))$("dropzoneProgress").hidden=true;$("mediaInput").value="";updateNav();}
  }
  async function replaceSourceMedia(file) {
    if(!file||!S.current||S.uploading)return;
    S.uploading=true;toast("Đang thay tệp nguồn mới…");
    try{
      const r=await uploadFile(`/api/project/${S.current.id}/replace-source`,file);
      const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh,...(r.project||{})};upsertProject(S.current);
      renderWorkspace();toast("Đã thay phim nguồn mới.");
    }finally{S.uploading=false;$("replaceMediaInput").value="";}
  }
  function upsertProject(p) {const i=S.projects.findIndex(x=>x.id===p.id);if(i<0)S.projects.unshift(p);else S.projects[i]={...S.projects[i],...p};S.projects.sort((a,b)=>(b.updated||0)-(a.updated||0));}
  function settingsFor(project) {
    const key=pMode(project),preset=S.catalog.workflows?.find(x=>x.id===key)?.defaults||{};
    const merged={...BASE_SETTINGS,...(S.init.defaults||{}),...(S.init.preferences||{}),...preset,...(project.settings||{}),title:project.name,offline_pipeline:true};merged.durMode=Number(merged.duration)>0?"manual":"auto";return merged;
  }
  async function openDraftWorkspace(selected="review") {
    if(!await mayLeave())return;
    const wf=selected in MODES?selected:"review";
    S.mode=wf;S.createMode=wf;S.tab="source";S.editorSubtab="script";S.subtitles=null;S.subError="";S.script="";S.lines=[];S.seriesIds=[];S.dirty={settings:false,script:false,subtitles:false};S.timeDrafts.clear();
    S.current={id:null,name:`Dự án mới · ${MODES[wf].short}`,workflow:wf,_draft:true,seconds:0,settings:{}};
    S.settings=settingsFor(S.current);
    S.screen="workspace";persistNav();for(const [name,id] of Object.entries(screenIds))$(id).hidden=name!=="workspace";
    renderWorkspace();updateNav();window.scrollTo({top:0,behavior:"instant"});
  }
  async function openProject(pid, bypass=false) {
    if(!bypass&&!await mayLeave())return;
    S.screen="workspace";for(const [name,id] of Object.entries(screenIds))$(id).hidden=name!=="workspace";$("screenWorkspace").innerHTML=loading("Đang mở dự án…");
    try{
      const p=await api(`/api/project/${pid}`);S.current=p;S.mode=pMode(p);S.settings=settingsFor(p);S.script=String(p.workbench_script||p.settings?.workbench_script||"");S.lines=Array.isArray(p.lines)?[...p.lines]:[];
      S.quickSelected=new Set();S.srtQuickFilter=["review","series"].includes(S.mode)?"kept":"edges";S.dirty={settings:false,script:false,subtitles:false};S.tab="source";S.editorSubtab=p.cuts?.length?"timeline":"script";S.subtitles=null;S.subError="";S.cuePage=0;S.cueSearch="";S.cueFilter="all";S.previewOutput=false;S.secret={};S.timeDrafts.clear();
      const writerSecret=S.writerSecrets[S.settings.writer]||{};S.secret.writer_key=writerSecret.writer_key||"";S.secret.free_project_confirmed=!!writerSecret.free_project_confirmed;
      const savedVoice=S.init.defaults?.default_voice;if(savedVoice?.ref&&savedVoice.voice_provider===S.settings.voice_provider){S.secret.ref=savedVoice.ref;S.secret.reference_text=savedVoice.reference_text||"";S.secret.consent=savedVoice.consent===true;}
      if(S.mode==="series"&&!S.seriesIds.includes(pid)){const group=p.series_group739,season=p.season||p.settings?.season,title=p.settings?.series_title;S.seriesIds=group||season&&title?S.projects.filter(x=>pMode(x)==="series"&&(group?x.series_group739===group:(x.season||x.settings?.season)===season&&x.settings?.series_title===title)).sort((a,b)=>(a.episode||0)-(b.episode||0)||String(a.name).localeCompare(String(b.name),"vi",{numeric:true})).map(x=>x.id):[pid];if(!S.seriesIds.includes(pid))S.seriesIds.unshift(pid);}
      S.exportTrack=S.mode==="transcribe"?"source":"target";S.exportStrict=true;upsertProject(p);
      renderWorkspace();updateNav();window.scrollTo({top:0,behavior:"instant"});
      await loadSubtitles(false);if(S.screen==="workspace"&&S.current?.id===pid)renderContent();
    }catch(error){$("screenWorkspace").innerHTML=`<div class="alert error">${esc(messageOf(error))}</div><button class="button secondary" data-screen="projects">${icon("back")}Về dự án</button>`;$("saveDock").hidden=true;}
  }
  async function loadSubtitles(render=true) {
    if(!S.current)return;if(S.current._draft){if(render)toast("Hãy kéo thả hoặc chọn tệp nguồn ở bước 1. Nguồn trước.","error");return;}const pid=S.current.id;
    try{const doc=await api(`/api/workbench/${pid}/subtitles`);if(S.current?.id!==pid)return;S.subtitles=doc;S.subError="";S.dirty.subtitles=false;S.timeDrafts.clear();if(doc.cues?.length&&doc.source_language&&doc.source_language!=="auto"&&S.settings.source_language==="auto"){S.settings.source_language=doc.source_language;S.settings.dialogue_lang=doc.source_language;}}
    catch(error){if(S.current?.id!==pid)return;S.subError=messageOf(error);S.subtitles=null;}
    if(render&&S.screen==="workspace")renderContent();
  }
  function renderWorkspace() {
    if(!S.current)return;const p=S.current,d=mode();
    $("screenWorkspace").innerHTML=`<div class="workspace-heading"><button class="icon-button back-button" data-screen="projects" aria-label="Về danh sách dự án">${icon("back")}</button><span class="mode-icon mode-${S.mode}">${icon(d.icon)}</span><div class="title-wrap"><input id="workspaceTitle" class="workspace-title" data-setting="title" aria-label="Tên dự án" value="${esc(S.settings.title||p.name)}" maxlength="100"><div class="workspace-subtitle"><button class="workflow-switch" data-action="switch-mode" title="Đổi quy trình">${d.title}${icon("down")}</button><span>·</span><span>${duration(p.seconds)}</span><span>·</span><span>PC CPU</span></div></div><button class="button primary small" data-action="run-all" title="Tự động chạy hết các bước từ đầu đến xuất file">${icon("play")}Chạy tất cả</button><button class="icon-button" data-action="project-details" aria-label="Chi tiết nguồn">${icon("info")}</button></div><div id="workspaceRunning"></div><nav class="workspace-tabs" aria-label="Các bước dự án">${[["source","Nguồn"],["setup","Thiết lập"],["editor","Biên tập"],["export","Xuất"]].map(([id,title],i)=>`<button data-action="tab" data-tab="${id}" class="${S.tab===id?"active":""}" aria-current="${S.tab===id?"step":"false"}"><span class="step-num">${i+1}</span>${title}</button>`).join("")}</nav><div id="workspaceGrid" class="workspace-grid"><aside id="previewColumn" class="preview-column"></aside><div id="workspaceContent" class="workspace-content"></div></div>`;
    renderPreview();renderContent();renderRunning();updateDock();
  }
  function renderPreview() {
    if(!$('previewColumn')||!S.current)return;const p=S.current,source=safeUrl(p.source),isAudio=p.media_kind==="audio";
    if(p._draft){$("previewColumn").innerHTML=`<div class="preview-shell"><div class="preview-top"><span>${icon("eye")}XEM TRƯỚC NGUỒN</span><span>Chưa tải tệp</span></div><div class="audio-preview" style="min-height:200px">${icon(mode().icon)}<strong style="font-size:13px">${esc(mode().title)}</strong><small style="text-align:center;max-width:240px">Kéo thả hoặc chọn tệp nguồn ở khung bên phải để xem trước và bắt đầu xử lý.</small></div></div><div class="source-info"><div class="full"><span>TRẠNG THÁI</span><strong>Chờ nhập tệp nguồn</strong></div><div><span>QUY TRÌNH</span><strong>${mode().short}</strong></div><div><span>BƯỚC HIỆN TẠI</span><strong>1. Nguồn</strong></div></div>`;return;}
    $("previewColumn").innerHTML=`<div class="preview-shell"><div class="preview-top"><span>${icon(isAudio?"waveform":"eye")}${isAudio?"ÂM THANH NGUỒN":"XEM TRƯỚC NGUỒN"}</span><span>${esc(p.size||(isAudio?"Audio":"Video"))}</span></div>${isAudio?`<div class="audio-preview">${icon("waveform")}<audio id="sourcePlayer" src="${esc(source)}" controls preload="metadata"></audio></div>`:`<div class="video-wrap"><video id="sourcePlayer" src="${esc(source)}" controls playsinline preload="metadata"></video><div id="captionPreview" class="caption-preview" hidden></div></div>`}<div class="preview-bottom"><span id="previewClock" class="preview-clock">00:00 / ${clock(p.seconds)}</span><span>${isAudio?"Bản gốc":"Khung hình gốc"}</span><button class="icon-button" data-action="preview-fullscreen" aria-label="Mở toàn màn hình">${icon("expand")}</button></div></div><div class="source-info"><div class="full"><span>TỆP NGUỒN</span><strong>${esc(p.original||p.name)}</strong></div><div><span>THỜI LƯỢNG</span><strong>${duration(p.seconds)}</strong></div><div><span>QUY TRÌNH</span><strong>${mode().short}</strong></div><div class="full"><span>TRẠNG THÁI</span><strong>${esc(p.stage||"Đã nhập nguồn")}</strong></div></div><p class="preview-tip">${isSubtitleMode()?"Bấm ▶ ở một câu để nghe và đối chiếu ngay tại mốc đó.":"Đây là nguồn gốc. Thành phẩm và file xuất nằm ở mục 4. Xuất."}</p>`;
    const player=$("sourcePlayer");player?.addEventListener("timeupdate",updatePlayback);player?.addEventListener("error",()=>{const tip=$("previewColumn").querySelector(".preview-tip");if(tip){tip.style.display="block";tip.textContent="Trình duyệt chưa phát được codec này. Bạn vẫn có thể xử lý trên PC; mở nguồn bằng trình phát trên PC để đối chiếu.";}});
  }
  function updatePlayback() {
    const player=$("sourcePlayer");if(!player)return;const t=player.currentTime;$("previewClock").textContent=`${clock(t)} / ${clock(player.duration||S.current?.seconds)}`;
    const cue=S.subtitles?.cues?.find(c=>Number(c.start)<=t&&Number(c.end)>t),id=cue?String(cue.id):null;
    if(id!==S.activeCue){S.activeCue=id;all(".cue[data-cue-id]").forEach(node=>node.classList.toggle("active",node.dataset.cueId===id));}
    const caption=$("captionPreview");if(caption){const text=cue?(cue.text||cue.source||""):"";caption.textContent=text;caption.hidden=!text||S.tab!=="editor";}
    if(Number.isFinite(player._stopAt)&&t>=player._stopAt){player.pause();delete player._stopAt;}
  }
  function selectField(key,label,options,extra="",scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const value=bag[key];const pairs=Array.isArray(options)?options:Object.entries(options);
    const known=pairs.some(row=>String(Array.isArray(row)?row[0]:row)===String(value));
    const retained=!known&&value!==undefined&&value!==""?`<option value="${esc(value)}" selected disabled>${esc(value)} · Chọn lại</option>`:"";
    const attr=scope==="studio"?`data-studio-setting="${key}"`:`data-setting="${key}"`;
    return `<div class="field"><label for="${scope}-${key}">${label}</label><select id="${scope}-${key}" ${attr} ${extra}>${retained}${pairs.map(row=>{const [v,l]=Array.isArray(row)?row:[row,row];return `<option value="${esc(v)}" ${String(value)===String(v)?"selected":""}>${esc(l)}</option>`;}).join("")}</select></div>`;
  }
  function inputField(key,label,type="text",extra="",placeholder="",scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const attr=scope==="studio"?`data-studio-setting="${key}"`:`data-setting="${key}"`;
    return `<div class="field"><label for="${scope}-${key}">${label}</label><input id="${scope}-${key}" ${attr} type="${type}" value="${esc(bag[key]??"")}" ${extra} placeholder="${esc(placeholder)}"></div>`;
  }
  function textField(key,label,placeholder="",rows=3,scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const attr=scope==="studio"?`data-studio-setting="${key}"`:`data-setting="${key}"`;
    return `<div class="field"><label for="${scope}-${key}">${label}</label><textarea id="${scope}-${key}" ${attr} rows="${rows}" placeholder="${esc(placeholder)}">${esc(bag[key]??"")}</textarea></div>`;
  }
  function checkbox(key,label,description="",scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const attr=scope==="studio"?`data-studio-setting="${key}"`:`data-setting="${key}"`;
    return `<label class="inline-label"><input ${attr} type="checkbox" ${bag[key]?"checked":""}><span>${label}${description?`<small>${description}</small>`:""}</span></label>`;
  }
  function rangeField(key,label,min,max,step,suffix="",scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const attr=scope==="studio"?`data-studio-setting="${key}"`:`data-setting="${key}"`;
    return `<div class="field"><label for="${scope}-${key}">${label}</label><div class="range-row"><input id="${scope}-${key}" ${attr} type="range" min="${min}" max="${max}" step="${step}" value="${Number(bag[key]??min)}"><output id="output-${scope}-${key}">${esc(bag[key]??min)}${suffix}</output></div></div>`;
  }
  function recoveryBanner() {
    const rec=S.current?.recovery;if(!rec||runningForProject())return "";
    const act=rec.action||"script";
    const resumeText=act==="script"?"Tiếp tục viết":act==="voice"?"Tiếp tục tạo giọng":"Tiếp tục chạy tiếp";
    const stageText=rec.stage||jobLabel({action:act});
    const hasLines=(S.lines||[]).length>0,hasCuts=(S.current?.cuts||[]).length>0;
    return `<div class="soft-note amber" style="margin-bottom:14px;display:flex;flex-direction:column;align-items:stretch;gap:10px;border:1px solid rgba(251,191,36,.45)"><div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap"><div style="flex:1;min-width:240px"><strong>${icon("warning")}Tạm dừng ở bước: ${esc(stageText)}</strong><div style="margin-top:4px;font-size:13px;line-height:1.45">${esc(rec.message||"Phần đã xử lý được giữ lại. Bấm Tiếp tục để chạy nối tiếp từ đoạn đang dừng.")}</div></div><div class="button-row" style="flex-shrink:0"><button class="button small primary" data-action="resume-project-recovery">${icon("refresh")}${esc(resumeText)}</button>${hasLines&&!(S.tab==="editor"&&S.editorSubtab==="script")?`<button class="button small secondary" data-action="open-editor-script">${icon("edit")}Xem kịch bản (${S.lines.length})</button>`:""}${hasCuts&&!(S.tab==="editor"&&S.editorSubtab==="timeline")?`<button class="button small secondary" data-action="open-editor-timeline">${icon("film")}Xem Timeline (${S.current.cuts.length})</button>`:""}<button class="button small ghost" data-action="show-queue">${icon("file")}Xem Log</button></div></div></div>`;
  }
  function renderContent() {
    if(!$('workspaceContent')||!S.current)return;
    all(".workspace-tabs [data-tab]").forEach(el=>{el.classList.toggle("active",el.dataset.tab===S.tab);el.setAttribute("aria-current",el.dataset.tab===S.tab?"step":"false");});
    $("workspaceGrid").classList.toggle("editing",S.tab==="editor"&&isSubtitleMode());
    const banner=recoveryBanner();
    if(S.tab==="source")$("workspaceContent").innerHTML=banner+sourcePanel();
    if(S.tab==="setup")$("workspaceContent").innerHTML=banner+setupPanel();
    if(S.tab==="editor")$("workspaceContent").innerHTML=banner+editorPanel();
    if(S.tab==="export")$("workspaceContent").innerHTML=banner+exportPanel();
    if(S.tab==="editor"&&isSubtitleMode())renderCues();
    updatePlayback();updateDock();syncButtonLoading();
  }
  function syncButtonLoading() {
    const job=runningForProject();
    const map={extract:"extract",script:"review-script",review_saved:"review-saved",voice:"review-voice",auto:"run-all",export:"review-export",narration:"narration",translate:"translate",regen_cut:"regen-cut",revoice:"revoice-cut",regen_all_flagged:"regen-all-flagged",audit:"audit-voice"};
    const activeAct=job?(map[job.kind]||job.kind):null;
    document.querySelectorAll("[data-action]").forEach(btn=>{
      const busy=!!btn.dataset.busy||(activeAct&&btn.dataset.action===activeAct);
      btn.classList.toggle("is-loading",busy);
      if(activeAct&&btn.dataset.action===activeAct)btn.disabled=true;
    });
  }
  const TRAILER_CREDIT_RE=/(?:linkbio|encode\s*by|hân hạnh giới thiệu|vietsub\s*by|subteam|đăng ký kênh|subscribe|nhà tài trợ|quảng cáo|đội ngũ sản xuất|nguyên tác|diễn viên lồng tiếng|ca khúc chủ đề|giới thiệu tập sau|đón xem tập tiếp theo|opening|ending|credits?|trailer|teaser|3DCG|映像技術|背景|音楽|制作進行|絵コンテ|演出|作画監督|原画|動画|仕上|特効|声の出演|キャスト|スタッフ|原作|キャラクター原案|美術監督|撮影監督|色彩設計|編集|音響監督|シリーズ構成|プロデューサー|制作協力|音響制作|制作|著作|製作|エンタープライズ|提供|主題歌|エンディング|オープニング|予告|次回|監督|アニメーション|NHK)/i;
  function isTrailerCue(c,idx,total){if(["review","series"].includes(S.mode)&&S.subtitles?.review_filter740)return (S.subtitles.review_filter740.removed||[]).includes(idx+1);const edge=idx<10||idx>=Math.max(0,total-15);return edge&&TRAILER_CREDIT_RE.test(String(c?.source||"")+" "+String(c?.target||""));}
  function quickSrtList(cues,filter){const total=cues.length;return cues.map((c,i)=>({c,i})).filter(({c,i})=>filter==="kept"?!isTrailerCue(c,i,total):filter==="all"?true:filter==="flagged"?isTrailerCue(c,i,total):filter==="head"?i<15:filter==="tail"?i>=Math.max(0,total-30):(i<12||i>=Math.max(0,total-25)));}
  function quickSrtCheckPanel(){
    const cues=S.subtitles?.cues||[];if(!cues.length)return "";
    const filter=S.srtQuickFilter||"edges";
    const total=cues.length;
    const sel=S.quickSelected||(S.quickSelected=new Set());
    const flagged=cues.filter((c,i)=>isTrailerCue(c,i,total));
    const list=quickSrtList(cues,filter);
    return `<details class="srt-quick-check" style="margin-top:12px" ${flagged.length||sel.size?"open":""}><summary><span>Kiểm tra nhanh SRT đầu / cuối & lọc trailer <small style="color:var(--muted)">(theo bản đã lưu · ${flagged.length?`<strong style="color:#f59e0b">${flagged.length} câu trailer, nhạc hoặc credit</strong>`:"chưa thấy câu nghi trailer"})</small></span></summary><div class="srt-quick-body"><div class="button-row" style="margin-bottom:8px;flex-wrap:wrap">${["review","series"].includes(S.mode)?`<button class="button small ${filter==="kept"?"primary":"ghost"}" data-action="srt-quick-filter" data-filter="kept">Dùng để dựng (${total-flagged.length})</button>`:""}<button class="button small ${filter==="edges"?"primary":"ghost"}" data-action="srt-quick-filter" data-filter="edges">Đầu & Cuối</button><button class="button small ${filter==="head"?"primary":"ghost"}" data-action="srt-quick-filter" data-filter="head">15 câu đầu</button><button class="button small ${filter==="tail"?"primary":"ghost"}" data-action="srt-quick-filter" data-filter="tail">30 câu cuối</button><button class="button small ${filter==="flagged"?"primary":"ghost"}" data-action="srt-quick-filter" data-filter="flagged">Bộ lọc (${flagged.length})</button><button class="button small ${filter==="all"?"primary":"ghost"}" data-action="srt-quick-filter" data-filter="all">Tất cả (${total})</button><div class="spacer"></div><button class="button small secondary" data-action="save-all">${icon("save")}Lưu SRT đã chỉnh</button></div><div class="button-row" style="margin-bottom:10px;flex-wrap:wrap"><button class="button small ghost" data-action="quick-select-visible">Chọn toàn bộ kết quả (${list.length})</button>${sel.size?`<button class="button small ghost" data-action="quick-clear-select">Bỏ chọn</button><button class="button small danger" data-action="quick-remove-selected">${icon("trash")}Xóa đã chọn (${sel.size})</button>`:""}${flagged.length&&!["review","series"].includes(S.mode)?`<button class="button small danger" data-action="quick-remove-flagged">${icon("trash")}Xóa hết nghi trailer (${flagged.length})</button>`:""}</div>${list.length>Math.max(60,S.quickLimit740||60)?`<button class="button small ghost" data-action="more740">Hiện thêm 60 câu</button>`:""}<div class="srt-quick-list">${list.slice(0,Math.max(60,S.quickLimit740||60)).map(({c,i})=>`<div class="srt-quick-row ${isTrailerCue(c,i,total)?"is-flagged":""}"><input type="checkbox" data-quick-select="${esc(c.id)}" ${sel.has(String(c.id))?"checked":""} aria-label="Chọn câu ${i+1}"><span class="cue-index">#${i+1}</span><span class="srt-quick-time">${esc(clock(c.start,true))} → ${esc(clock(c.end,true))}</span><input type="text" data-quick-cue="${esc(c.id)}" value="${esc(c.source||"")}" aria-label="Câu SRT ${i+1}"><button class="button small ghost" title="Xóa từ câu này đến hết cuối phim" data-action="quick-remove-from-here" data-cue-index="${i}">Từ đây → cuối</button><button class="button small danger" data-action="quick-remove-cue" data-cue-id="${esc(c.id)}">${icon("trash")}Xóa</button></div>`).join("")}${list.length>(S.quickLimit740||60)?`<small style="color:var(--muted)">Đang hiển thị ${S.quickLimit740||60}/${list.length} câu. Bấm Hiện thêm để xem tiếp.</small>`:""}</div></div></details>`;
  }
  function cleanPanel740() {
    if(!["review","series"].includes(S.mode))return "";
    const r=S.subtitles?.review_filter740,n=S.subtitles?.cues?.length||0;
    const kept=r?.kept??n,enabled=S.settings.clean740!==false&&S.settings.skip!=="off";
    const reasons=Array.from(new Set((r?.cuts||[]).map(x=>x.reason)));
    return `<section class="panel kit740">
      <div class="panel-header"><h3>Phụ đề dùng để dựng</h3><span class="pill violet">${enabled?"Tự lọc":"Giữ nguyên"}</span></div>
      <div class="form-stack">
        ${checkbox("clean740","Tự bỏ trailer, OP/ED và credit","Loại cả hình và lời trong bản review. Giữ tệp gốc để khôi phục.")}
        ${checkbox("music740","Dò nhạc đầu và cuối phim","Dùng mô hình âm thanh nếu đã chạy CAI_NHAC_740.bat.")}
        <div class="field-row">${inputField("head740","Số câu trailer đầu tập này","number",'min="0" max="150" step="1"',"0 = tự nhận diện")}${selectField("skip","Cách chọn mốc",[["auto","Tự nhận diện"],["manual","Cắt theo mốc nhập"],["off","Tắt cắt"]])}</div>
        ${S.settings.skip==="manual"?inputField("ranges","Mốc loại trừ","text","","0-34, 21:45-22:30"):""}
        ${n?`<div class="soft-note">${r?.error?esc(r.error):`SRT đã lưu · còn <strong>${kept}/${n}</strong> câu · ${r?.changes?.length||0} chỉnh sửa · ${r?.warnings?.length||0} cảnh báo`} ${reasons.length?" · "+esc(reasons.join(", ")):""}</div>
        <div class="button-row"><button class="button small secondary" data-action="check740">Kiểm tra & tải SRT đã lọc</button><button class="button small ghost" data-action="intro740">Đặt 15 câu đầu là trailer</button></div>
        <small>Bảng dưới giữ lời gốc để đối chiếu. Lưu để tính lại mốc. Khi dựng, Studio kiểm tra thêm chương và tiếng phim.</small>`:""}
        <div id="filtered740"></div>
      </div></section>`;
  }
  function pathPanel740(){
    const n=S.seriesIds.length,d=Number(S.settings.duration)||Math.round((n||12)*7.5);
    return `<section class="panel kit740">
      <div class="panel-header"><h3>Lộ trình trọn bộ</h3><span class="pill violet">${n} tập</span></div>
      <div class="form-stack">
        <div class="button-row">${[60,90,120].map(m=>`<button class="button small ${d===m&&S.settings.plan740==="route"?"primary":"secondary"}" data-action="plan740" data-min="${m}">${m} phút</button>`).join("")}</div>
        ${n&&S.seriesIds.reduce((sum,id)=>sum+Number(S.projects.find(x=>x.id===id)?.seconds||0),0)<60*d?`<div class="soft-note amber">Phim đã chọn ngắn hơn mục tiêu. Thêm tập hoặc giảm số phút.</div>`:""}<small>Chọn số phút để bật Review trọn bộ, lọc nguồn và quét nhanh. ${d} phút cho ${n||12} tập tương đương ${(d/(n||12)).toLocaleString("vi-VN",{maximumFractionDigits:1})} phút mỗi tập. Độ dài thực theo lời đọc và cảnh có thể dùng.</small>
        ${selectField("plan740","Chọn tình tiết",[["auto","Tự động theo số tập và thời lượng"],["route","Chấm điểm offline · ưu tiên mạch chính"],["classic","AI chọn tuyến ngắn · tối đa 18 sự kiện/tập"]])}
        ${inputField("focus","Nhân vật hoặc tình tiết cần giữ","text",'maxlength="90"',"Tên nhân vật, manh mối, mục tiêu")}
        ${checkbox("fast740","Quét nhanh 6 khung/giây","Có thể bỏ sót chuyển cảnh rất ngắn. Tắt để quét 12 khung/giây.")}
        ${checkbox("gpu740","Thử mã hóa H.264 bằng GPU","Thử NVENC, QSV, AMF và dùng CPU khi không khả dụng.")}
        ${selectField("worker_count","Số tập chạy song song tối đa",[[1,"1 · Tiết kiệm RAM"],[2,"2 · Cân bằng"],[3,"3 · Máy nhiều RAM"]])}
      </div></section>`;
  }
  function publishPanel740(){
    return `<section class="panel kit740"><div class="panel-header"><h3>Tiêu đề & ảnh bìa YouTube</h3>${icon("spark")}</div><div class="form-stack">
        ${checkbox("metadata","Tạo gói YouTube cùng bản dựng","Ba ảnh 1280 × 720, tiêu đề, mô tả và hashtag. Để trống để lấy gợi ý.")}
        ${inputField("yt_title740","Tiêu đề A","text",'maxlength="98"',"ALL IN ONE | Biến cố chính của nhân vật")}
        <div class="field-row">${inputField("yt_hook740","Chữ trên ảnh","text",'maxlength="46"',"Cụm từ ngắn, dễ đọc")}${inputField("yt_frame740","Mốc ảnh A trong phim gốc","text",'maxlength="24"',"Giây hoặc tập@giây, ví dụ 2@82.5")}</div>
        ${textField("yt_description740","Mô tả","Hai câu gợi mở, không kể trước kết thúc",2)}
        ${inputField("yt_tags740","Hashtag","text",'maxlength="240"',"#ReviewAnime #TomTatAnime")}
        ${S.mode==="series"&&S.settings.series_mode!=="independent"?`<button class="button secondary" data-action="publish740">Cập nhật gói YouTube của bản tổng hợp gần nhất</button>`:""}
        <small>Đổi ảnh và nội dung mà không dựng lại video. Gói YouTube.zip chứa bản mới nhất.</small>
      </div></section>`;
  }
  function sourcePanel() {
    const p=S.current,d=mode(),sourceSub=!!p.subs||!!S.subtitles?.cues?.length;
    if(p._draft){
      const acceptHint=S.mode==="series"?"Kéo thả nhiều tập phim cùng lúc (tối đa 20 tập · MP4, MKV, MOV, AVI)":S.mode==="transcribe"?"Hỗ trợ Video (MP4, MKV, MOV) hoặc Âm thanh (MP3, WAV, M4A, FLAC)":"Hỗ trợ Video MP4, MKV, MOV, WebM hoặc AVI";
      return `<div class="panel"><div class="panel-header"><h3>1. Nhập ${d.source.toLowerCase()}</h3><span class="pill violet">${esc(d.short)}</span></div><div id="sourceDropzone" class="dropzone" tabindex="0" role="button" data-action="dropzone-pick" aria-label="Kéo thả hoặc bấm để tải tệp nguồn"><div class="drop-icon">${icon("upload")}</div><h4>Kéo thả video / âm thanh vào đây</h4><p>${acceptHint}</p><button type="button" class="button primary small" style="margin-top:6px" data-action="dropzone-pick">${icon("upload")}Chọn tệp từ máy</button><div id="dropzoneProgress" class="dropzone-progress" hidden><progress max="100" value="0"></progress><span>Đang tải lên…</span></div></div><div class="soft-note" style="margin-top:16px">${icon("info")}Bạn có thể cấu hình trước thông số ở tab <strong>2. Thiết lập</strong>, hoặc tải tệp nguồn lên ngay để mở khóa toàn bộ bước lấy SRT chuẩn và biên tập.</div><div class="step-actions"><button class="button secondary" data-action="tab" data-tab="setup">Xem trước 2. Thiết lập ${icon("arrow")}</button></div></div>`;
    }
    const srtHint=S.mode==="narration"?"Lấy SRT chuẩn theo mạch thuyết minh (giữ mốc câu & lời thoại gốc).":isSubtitleMode()?"Lấy SRT chuẩn phụ đề (ASR / OCR đối chiếu từng câu).":"Lấy SRT chuẩn từ phim (thoại + chữ trên hình) để AI bám sát nội dung.";
    return `<div class="panel"><div class="panel-header"><h3>${d.source}</h3><span class="pill green">Đã nhập</span></div><div class="file-tile"><span class="file-icon">${icon(p.media_kind==="audio"?"waveform":"film")}</span><div style="flex:1;min-width:0"><h4>${esc(p.original||p.name)}</h4><p>${duration(p.seconds)}${p.size?" · "+esc(p.size):""}</p></div><button class="button small secondary" data-action="replace-source">${icon("upload")}Thay phim nguồn</button></div><div class="divider-line"></div><div class="title-line"><h3>Bước lấy SRT chuẩn</h3><span class="pill violet">Bắt buộc / Khuyên dùng</span></div><p style="font-size:11px;color:var(--muted);margin-bottom:10px">${srtHint}</p><div class="import-row ${S.mode!=="vietsub"?"":""}"><button class="import-card" data-action="extract">${icon("waveform")}<strong>Lấy SRT chuẩn tự động</strong><small>Tách từ thoại / chữ trên hình</small></button><button class="import-card" data-action="import-subtitles" data-track="source">${icon("upload")}<strong>${["review","series"].includes(S.mode)?"Nhập SRT có sẵn":"Nhập lời gốc (SRT/VTT/ASS)"}</strong><small>Nếu bạn đã có file phụ đề</small></button>${S.mode==="vietsub"?`<button class="import-card" data-action="import-subtitles" data-track="target">${icon("translate")}<strong>Nhập bản Việt có sẵn</strong><small>Khớp mốc với lời gốc</small></button>`:""}</div><div class="source-status">${icon(sourceSub?"check":"info")}<span>${sourceSub?`${S.subtitles?.cues?.length||"Đã có"} câu SRT chuẩn trong dự án`:"Chưa có SRT chuẩn. Bấm 'Lấy SRT chuẩn tự động' hoặc sang Thiết lập."}</span></div>${cleanPanel740()}${sourceSub?quickSrtCheckPanel():""}${S.subError?`<div class="alert warn" style="margin-top:15px;margin-bottom:0">${esc(S.subError)}</div>`:""}<div class="step-actions"><button class="button ghost" data-action="media-check">${icon("shield")}Kiểm tra nguồn / rãnh tiếng</button><button class="button primary" data-action="tab" data-tab="setup">Sang bước 2: Thiết lập ${icon("arrow")}</button></div></div>${S.mode==="series"?seriesPanel():""}`;
  }
  const label743=v=>[v.name||v.id,v.language,v.engine,v.kind,v.name===v.id?"":v.id].filter(Boolean).join(" · ");
  function voiceFields(scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const allowed=["vieneu_tts","piper_tts","voicebox_tts","vieneu_clone","local"];
    const voices=S.init.voices||{};const providers=allowed.filter(x=>voices[x]).map(x=>[x,({vieneu_tts:"VieNeu · CPU",piper_tts:"Piper · CPU",voicebox_tts:"Voicebox · Offline",vieneu_clone:"VieNeu · Giọng mẫu",local:"OmniVoice · Giọng mẫu"})[x]]);
    if(!providers.length)providers.push(["vieneu_tts","VieNeu · CPU"],["piper_tts","Piper · CPU"]);
    const provider=voices[bag.voice_provider]||{},models=provider.models||{[bag.voice_model||"Piper CPU"]:[bag.voice||""]};
    const modelNames=Object.keys(models),names=models[bag.voice_model]||models[modelNames[0]]||[],cloned=["vieneu_clone","local"].includes(bag.voice_provider);
    return `<div class="field-row">${selectField("voice_provider","Bộ giọng",providers,"",scope)}${selectField("voice_model","Mô hình",modelNames.map(x=>[x,x]),"",scope)}</div>${!cloned?selectField("voice","Giọng đọc",bag.voice_provider==="voicebox_tts"?[["","Nạp rồi chọn giọng Việt"],...(S.vb743||[]).filter(v=>/^vi([-_]|$)/i.test(v.language)).map(v=>[v.id,label743(v)])]:names.map(x=>[x,x||"Mặc định"]),"",scope):`<div class="subpanel"><div class="title-line"><span class="field-label">Giọng mẫu cá nhân (Clone)</span><button class="button small secondary" data-action="upload-voice">${icon("upload")}Chọn mẫu thu âm</button></div><small>Thu âm 3–15 giây, chỉ một người nói rõ, ít tạp âm.</small><div class="reference-file" id="referenceStatus">${S.secret.ref?icon("check")+"Đã chọn bản thu mẫu":"Chưa có bản thu trong phiên này"}</div><div style="margin-top:12px"><label class="field"><span class="field-label">Lời nói trong mẫu</span><textarea data-secret="reference_text" rows="2" placeholder="Nhập chính xác câu nói trong file thu âm mẫu">${esc(S.secret.reference_text||"")}</textarea></label><label class="inline-label"><input type="checkbox" data-secret="consent" ${S.secret.consent?"checked":""}><span>Tôi có quyền sử dụng giọng nói này.</span></label></div></div>`}<div class="field-row">${rangeField("speed","Tốc độ đọc",.7,1.5,.01,"×",scope)}${rangeField("pause","Nghỉ giữa câu",0,1000,20," ms",scope)}</div>${selectField("audio","Lọc & tối ưu âm thanh",AUDIO_ENHANCE,"",scope)}<div class="button-row"><button class="button small secondary" data-action="voice-sample">${icon("speaker")}Nghe thử giọng</button>${cloned?`<button class="button small ghost" data-action="save-default-voice">${icon("save")}Lưu làm giọng mặc định</button><button class="button small ghost" data-action="delete-default-voice","delete-script-line","delete-cut","delete-selected-cuts","open-cut-error","retry-episode","resume-job">${icon("trash")}Xóa mặc định</button>`:""}<span class="pill muted">CPU · Offline</span></div><div id="voiceSample" class="voice-sample"></div>`;
  }
  function extractionFields() {
    return `<div class="field-row">${selectField("source_language","Ngôn ngữ lời gốc",LANGS)}${selectField("subtitle_mode","Lấy phụ đề từ",S.mode==="transcribe"?[["speech","Lời nói (ASR)"]]:[["auto","Tự chọn nguồn"],["speech","Lời nói (ASR)"],["screen","Chữ trên hình (OCR)"],["both","OCR và ASR đối chiếu"]])}</div><div class="field-row">${selectField("whisper","Mô hình nhận lời",[["large-v3-turbo","Whisper large-v3-turbo (Nhanh)"],["large-v3","Whisper large-v3 (Chính xác nhất)"],["medium","Whisper medium (Cân bằng)"],["small","Whisper small (Nhẹ)"]])}${selectField("subtitle_quality","Mức nhận dạng",[["accurate","Ưu tiên chính xác"],["balanced","Cân bằng"],["fast","Nhanh · cần rà kỹ"]])}</div><details class="advanced"><summary>${S.mode==="transcribe"?"Rãnh âm thanh":"Rãnh âm thanh & chữ trên hình"}</summary><div class="form-stack"><div class="field-row">${inputField("subtitle_audio_track","Rãnh âm thanh (từ 0)","number",'min="0" max="31" step="1"')}${S.mode!=="transcribe"?selectField("subtitle_screen_lang","Ngôn ngữ chữ OCR",LANGS.filter(x=>["vi","en","ja","zh","ko"].includes(x[0]))):""}</div>${S.mode!=="transcribe"?selectField("subtitle_region","Vùng chữ trên khung hình",[["bottom","Dưới khung hình"],["full","Toàn khung hình"]]):""}<small>Chọn đúng ngôn ngữ gốc khi đã biết để giảm nhận sai.</small></div></details>`;
  }
  function translationFields() {
    const engine=S.settings.translation_engine||"m2m100",status=S.catalog.capabilities?.translation||{};
    return `${selectField("translation_engine","Bộ dịch trên PC",[["m2m100","M2M100 · CPU INT8"],["ollama","Ollama · mô hình cục bộ"]])}${engine==="ollama"?selectField("translation_model","Mô hình Ollama",[["qwen2.5vl:3b","Qwen2.5-VL 3B"],["qwen2.5vl:7b","Qwen2.5-VL 7B"]]):`<div class="soft-note ${status.ready?"green":"amber"}">${icon(status.ready?"check":"info")}${status.ready?"M2M100 đã sẵn sàng trên PC. Dịch offline, bản dịch cần đối chiếu.":"Cài model một lần trên PC: CAI_DICH_CPU_739.bat hoặc cài trong mục Cài đặt & Công cụ."}</div>`}`;
  }
  function writerFields(scope="settings") {
    const bag=scope==="studio"?S.studioSettings:S.settings;
    const writers=S.init.writers||{},known=Object.entries(writers).map(([id,v])=>[id,v.name]);
    if(!known.length)known.push(["gemini","Google Gemini"]);known.push(["manual","Nhập kịch bản của tôi"]);
    const writer=bag.writer,baseModels=writers[writer]?.models||["auto"],extra=S.discoveredModels[writer]||[];
    const models=Array.from(new Set([...baseModels,...extra]));
    return `${selectField("writer","AI viết kịch bản",known,"",scope)}${writer==="ollama"?`${selectField("model","Model cục bộ",models.map(x=>[x,x]),"",scope)}<small>Chỉ dùng Ollama trên máy. Cần tải model đã chọn trước.</small><button class="button small secondary" data-action="check-writer">Kiểm tra Ollama</button>`:writer!=="manual"?`<div class="field-row">${selectField("model","Mô hình AI",models.map(x=>[x,x==="auto"?"Tự chọn mô hình hợp lệ":x]),"",scope)}${selectField("billing_mode","Chế độ API",[["free","Hạn mức miễn phí"],["paid","API có thanh toán"]],"",scope)}</div><div class="field"><label for="writerKey">API key</label><input id="writerKey" type="password" data-secret="writer_key" autocomplete="off" value="${esc(S.secret.writer_key||"")}" placeholder="Để trống nếu đã cấu hình trong .env"><small>Chỉ dùng trong phiên mở này, không lưu vào dự án.</small></div>${writer==="gemini"&&bag.billing_mode==="free"?`<label class="inline-label"><input type="checkbox" data-secret="free_project_confirmed" ${S.secret.free_project_confirmed?"checked":""}><span>Khóa API này dùng hạn mức miễn phí.</span></label>`:""}<div class="button-row"><button class="button small secondary" data-action="check-writer">${icon("link")}Kiểm tra kết nối</button><button class="button small ghost" data-action="load-models">${icon("refresh")}Nạp danh sách model</button></div>`:""}`;
  }
  function renderVisualAudioPanel() {
    return `<div class="panel"><div class="panel-header"><h3>Hình ảnh, Màu sắc & Nhạc nền</h3>${icon("sliders")}</div><div class="form-stack"><div class="field-row">${selectField("ratio","Tỷ lệ khung hình",[["16:9","16:9 · Ngang YouTube"],["9:16","9:16 · Dọc TikTok/Reels"],["1:1","1:1 · Vuông"],["4:5","4:5 · Bài đăng"]])}${selectField("resize","Độ phân giải",[[720,"720p HD"],[1080,"1080p Full HD"],[1440,"1440p 2K"],[2160,"2160p 4K"]])}</div><div class="field-row">${selectField("fps","Khung hình / giây",[[24,"24 FPS"],[25,"25 FPS"],[30,"30 FPS"],[50,"50 FPS"],[60,"60 FPS"]])}${selectField("color","Bộ lọc màu phim",COLORS)}</div><div class="field-row">${selectField("crop","Xử lý phụ đề gốc trên hình",[["off","Giữ nguyên hình"],["auto","Tự dò & cắt viền"],["manual","Tự cắt theo %"],["blur","Làm mờ dải dưới"]])}${selectField("cropfit","Bố cục khung hình",[["fit","Giữ toàn cảnh, nền mờ"],["face","Tự cắt theo khuôn mặt"]])}</div>${S.settings.crop==="manual"?`<div class="field-row">${inputField("top","Cắt viền trên (%)","number",'min="0" max="40"')}${inputField("bottom","Cắt viền dưới (%)","number",'min="0" max="40"')}</div>`:""}<div class="field-row">${rangeField("sharp","Độ nét hình ảnh",0,1,0.05)}${inputField("maxclip","Độ dài tối đa 1 cảnh (giây)","number",'min="3" max="60"')}</div><div class="field-row">${checkbox("zoom","Hiệu ứng Zoom nhẹ (Ken Burns)")}${checkbox("burn","Gắn phụ đề lời kể vào video")}</div><div class="field-row">${checkbox("intro","Thêm tiêu đề mở đầu (Intro)")}${checkbox("outro","Thêm màn hình kết thúc (Outro)")}</div><div class="subpanel"><div class="title-line"><span class="field-label">Nhạc nền (BGM)</span><button class="button small secondary" data-action="upload-music">${icon("upload")}Tải nhạc nền</button></div><div class="reference-file">${S.settings.music?icon("check")+"Đã gắn nhạc nền ("+esc(S.settings.music)+")":"Chưa chọn nhạc nền"}</div><div style="margin-top:10px">${rangeField("music_volume","Âm lượng nhạc nền (%)",0,100,1,"%")}</div></div><details class="advanced"><summary>Cắt đầu/cuối & khoảng cách cảnh</summary><div class="form-stack"><div class="field-row">${selectField("skip","Bỏ Intro/Outro phim gốc",[["auto","Tự dò đầu & cuối"],["off","Giữ nguyên"],["manual","Nhập mốc giây"]])}${inputField("gap","Khoảng cách tối thiểu giữa cảnh (giây)","number",'min="0" max="30"')}</div>${S.settings.skip==="manual"?inputField("ranges","Mốc giây bỏ qua","text","","Ví dụ: 0-90, 1320-1400"):""}</div></details></div></div>`;
  }
  function setupPanel() {
    if(S.mode==="vietsub"||S.mode==="transcribe")return `<div class="panel"><div class="panel-header"><h3>Nhận lời & thời gian</h3><span class="pill green">Offline</span></div><div class="form-stack">${extractionFields()}<div class="soft-note">${icon("info")}SRT nhúng hoặc bản có sẵn được ưu tiên. ASR/OCR tạo bản nháp để đối chiếu.</div></div></div>${S.mode==="vietsub"?`<div class="panel"><div class="panel-header"><h3>Dịch sang tiếng Việt</h3>${icon("translate")}</div><div class="form-stack">${selectField("target_language","Ngôn ngữ đích",LANGS.filter(x=>x[0]!=="auto"))}${translationFields()}${textField("glossary","Tên & cách xưng hô","Tên gốc = Tên Việt\nVí dụ: Frieren = Frieren",3)}<small>Bản dịch giữ nguyên mốc lời gốc. Từng câu dịch tự động vẫn cần được duyệt.</small></div></div>`:""}<div class="step-actions"><button class="button primary" data-action="primary">${icon("waveform")}Lấy lời gốc & sang Biên tập</button></div>`;
    if(S.mode==="narration")return `<div class="panel"><div class="panel-header"><h3>Lấy SRT chuẩn theo phim</h3><span class="pill green">Offline</span></div><div class="form-stack">${extractionFields()}</div></div><div class="panel"><div class="panel-header"><h3>Giọng thuyết minh</h3><span class="pill green">Offline</span></div><div class="form-stack">${voiceFields()}</div></div><div class="panel"><div class="panel-header"><h3>Âm thanh & Định dạng video</h3>${icon("speaker")}</div><div class="form-stack">${selectField("language","Ngôn ngữ lời dẫn",LANGS.filter(x=>["vi","en","ja","zh","ko"].includes(x[0])))}${rangeField("narration_mix","Âm lượng tiếng gốc",0,1,.05)}<div class="field-row">${selectField("ratio","Tỷ lệ khung hình",[["16:9","16:9 · Ngang"],["9:16","9:16 · Dọc"],["1:1","1:1 · Vuông"]])}${selectField("resize","Độ phân giải",[[720,"720p"],[1080,"1080p"],[1440,"1440p"]])}</div><div class="soft-note">${icon("info")}0 = chỉ giọng đọc. Giữ thời lượng video gốc; không tự tăng tốc giọng để ép vừa.</div></div></div><div class="step-actions"><button class="button secondary" data-action="extract">${icon("waveform")}Lấy SRT chuẩn</button><button class="button primary" data-action="tab" data-tab="editor">Sang bước 3: Biên tập lời dẫn ${icon("arrow")}</button></div>`;
    return `${S.mode==="series"?seriesPanel()+pathPanel740():""}<div class="panel"><div class="panel-header"><h3>Cấu hình nhanh</h3><span class="pill violet">1 bấm áp dụng</span></div><div class="preset-row">${Object.entries(PRESETS).map(([k,v])=>`<button class="preset-btn" data-action="apply-preset" data-preset="${k}">${esc(v.label)}</button>`).join("")}</div><div class="panel-header" style="margin-top:8px"><h3>Nội dung & Phong cách review</h3>${icon("film")}</div><div class="form-stack"><div class="field-row">${selectField("genre","Thể loại phim",S.init.genres||{"anime_recap":"Anime","movie_review":"Tự nhận diện"})}${selectField("style","Phong cách kể",STYLES)}</div><div class="field-row">${selectField("perspective","Ngôi kể",PERSPECTIVES)}${selectField("durMode","Thời lượng video",[["auto","Tự động theo mạch truyện & giọng"],["manual","Đặt số phút cụ thể"]])}${S.settings.durMode==="manual"?inputField("duration","Số phút mục tiêu","number",'min="0.5" max="240" step="0.5"',"Ví dụ: 5"):""}</div>${textField("name_map","Tên nhân vật & xưng hô","Tên gốc = Tên dùng trong lời kể",2)}${textField("story_context","Bối cảnh / ghi chú cốt truyện","Thông tin cần giữ đúng trong câu chuyện",2)}${inputField("story_url","Link tham khảo cốt truyện (không bắt buộc)","url","","https://...")}<details class="advanced"><summary>Đọc nguồn & kiểm duyệt nội dung</summary><div class="form-stack">${extractionFields()}${selectField("local_vision_policy","Đọc hình trên CPU",[["auto","Tự động · lấy mẫu theo thoại"],["full","Đọc đầy đủ · chậm hơn"],["dialogue","Dựa trên thoại · nhanh nhất"]])}${selectField("review_policy","Chế độ duyệt nội dung",[["automatic","Chạy tự động · xuất bản nháp"],["manual","Dừng ở các câu cần duyệt"]])}${checkbox("grounded","Bám sát hình ảnh & thoại thực tế trong phim")}${checkbox("ai_audit","Cho AI tự rà soát lại lỗi kịch bản")}</div></details></div></div><div class="panel"><div class="panel-header"><h3>AI Viết kịch bản</h3>${icon("spark")}</div><div class="form-stack">${writerFields()}</div></div><div class="panel"><div class="panel-header"><h3>Giọng kể</h3>${icon("mic")}</div><div class="form-stack">${voiceFields()}</div></div>${renderVisualAudioPanel()}<div class="step-actions"><button class="button primary" data-action="tab" data-tab="editor">Sang bước 3: Biên tập ${icon("arrow")}</button></div>`;
  }
  function seriesPanel() {
    const candidates=S.projects.filter(p=>p.media_kind!=="audio");const ordered=[...S.seriesIds,...candidates.map(x=>x.id).filter(id=>!S.seriesIds.includes(id))];
    return `<div class="panel" style="margin-bottom:16px"><div class="panel-header"><h3>Mùa & danh sách tập</h3><button class="button small ghost" data-action="add-series">${icon("plus")}Thêm tập</button></div><div class="form-stack"><div class="field-row">${inputField("series_title","Tên bộ phim","text",'maxlength="100"',"Tên phim")}${inputField("season","Mùa","text",'maxlength="80"',"SS1")}</div>${selectField("series_mode","Cách xử lý",[["independent","Xuất riêng từng tập"],["season","Review cả mùa"],["full","Review trọn bộ"]])}<small>Các tập được chọn sẽ xử lý theo đúng thứ tự bên dưới.</small></div><div class="series-list">${ordered.map(id=>{const p=candidates.find(x=>x.id===id);if(!p)return "";const index=S.seriesIds.indexOf(id),selected=index>=0;return `<div class="episode-row ${selected?"selected":""}"><input type="checkbox" data-episode="${esc(id)}" ${selected?"checked":""} aria-label="Chọn ${esc(p.name)}"><span class="episode-order">${selected?String(index+1).padStart(2,"0"):"—"}</span><div class="episode-name" title="${esc(p.name)}">${esc(p.name)}<small>${duration(p.seconds)}</small></div>${selected?`<div class="episode-controls"><button class="icon-button" data-action="episode-up" data-pid="${esc(id)}" aria-label="Đưa tập lên" ${index===0?"disabled":""}>${icon("up")}</button><button class="icon-button" data-action="episode-down" data-pid="${esc(id)}" aria-label="Đưa tập xuống" ${index===S.seriesIds.length-1?"disabled":""}>${icon("down")}</button></div>`:""}</div>`;}).join("")}</div><p class="select-summary">Đã chọn ${S.seriesIds.length}/20 tập</p></div>`;
  }
  function reviewLinesSection() {
    const pending=S.current?.review_lines||[];
    if(!pending.length)return "";
    return `<div class="divider-line"></div><div class="title-line"><h3>Câu cần duyệt (${pending.length})</h3><button class="button small secondary" data-action="approve-all-script-lines">${icon("check")}Duyệt tất cả câu chờ</button></div>${pending.map(row=>`<div class="review-line-card" data-review-sid="${row.sid}"><div class="line-head"><span class="pill amber">Câu #${row.sid} · Chờ duyệt</span><div class="button-row"><button class="button small secondary" data-action="regen-script-line" data-sid="${row.sid}">${icon("refresh")}AI viết lại</button><button class="button small danger" data-action="delete-script-line" data-sid="${row.sid}">${icon("trash")}Xóa</button><button class="button small primary" data-action="approve-script-line" data-sid="${row.sid}">${icon("check")}Duyệt câu này</button></div></div><textarea data-review-text="${row.sid}" rows="2">${esc(row.text||"")}</textarea>${row.evidence?`<details class="script-evidence"><summary>Xem bằng chứng hình & thoại gốc</summary><p style="white-space:pre-line;margin-top:6px">${esc(row.evidence)}</p></details>`:""}</div>`).join("")}`;
  }
  function timelineEditor() {
    const cuts=S.current?.cuts||[];
    if(!cuts.length)return `<div class="panel">${empty("Chưa có Timeline cảnh quay","Hãy tạo kịch bản trước, rồi bấm 'Tạo giọng & Timeline' để hệ thống tự cắt cảnh khớp theo giọng đọc.","review-voice","Tạo giọng & Timeline","film")}</div>`;
    const pendingCount=cuts.filter(c=>!c.approved).length;
    return `<div class="panel"><div class="editor-header"><div><h3>Timeline cảnh quay (${cuts.length} đoạn)</h3><small>${pendingCount?`${pendingCount} đoạn chưa duyệt`:"Tất cả đoạn đã được duyệt."}</small></div><div class="button-row"><button class="button small secondary" data-action="audit-voice">${icon("waveform")}Nghe lại bằng Whisper</button><button class="button small secondary" data-action="select-flagged-cuts">Chọn đoạn lỗi</button>${S.cutSelected?.size?`<button class="button small danger" data-action="delete-selected-cuts">${icon("trash")}Xóa đã chọn (${S.cutSelected.size})</button>`:""}<button class="button small secondary" data-action="regen-all-flagged">${icon("refresh")}Tạo lại đoạn lỗi</button>${pendingCount?`<button class="button small primary" data-action="approve-all-cuts">${icon("check")}Duyệt tất cả cảnh</button>`:`<button class="button small primary" data-action="tab" data-tab="export">${icon("arrow")}Sang bước 4: Xuất</button>`}</div></div><div class="cut-list">${cuts.map((c,idx)=>`<article class="cut-card ${c.approved?"approved":"needs-review"}" data-cut-sid="${c.sentence_id}"><div class="cut-head"><input type="checkbox" data-cut-select="${c.sentence_id}" ${S.cutSelected?.has(Number(c.sentence_id))?"checked":""} aria-label="Chọn đoạn ${idx+1}"><span class="cue-index">#${idx+1}</span><div class="cut-times"><input type="number" step="0.1" min="0" data-cut-in="${c.sentence_id}" value="${Number(c.source_in||0).toFixed(1)}" aria-label="Bắt đầu đoạn ${idx+1}"><span>→</span><input type="number" step="0.1" min="0" data-cut-out="${c.sentence_id}" value="${Number(c.source_out||0).toFixed(1)}" aria-label="Kết thúc đoạn ${idx+1}"></div><span class="pill ${c.approved?"green":"amber"}">${esc(c.match||(c.approved?"Đã duyệt":"Chờ duyệt"))}</span><div class="spacer"></div><button class="button small ghost" data-action="preview-cut" data-sid="${c.sentence_id}">${icon("play")}Xem thử</button><button class="button small ghost" data-action="regen-cut" data-sid="${c.sentence_id}">${icon("refresh")}Tạo lại</button><button class="button small ghost" data-action="revoice-cut" data-sid="${c.sentence_id}">${icon("mic")}Đọc lại lời</button><button class="button small ghost" data-action="segment-voice" data-sid="${c.sentence_id}">${icon("upload")}Up giọng</button><button class="button small danger" data-action="delete-cut" data-sid="${c.sentence_id}">${icon("trash")}Xóa</button><button class="button small ${c.approved?"secondary":"primary"}" data-action="approve-cut" data-sid="${c.sentence_id}">${icon("check")}${c.approved?"Lưu mốc":"Duyệt"}</button></div><textarea class="cut-narration" data-cut-text="${c.sentence_id}" rows="3" aria-label="Lời đoạn ${idx+1}">${esc(c.text||"")}</textarea>${c.audio?`<div class="cut-audio"><audio controls preload="metadata" src="${esc(safeUrl(c.audio))}"></audio></div>`:""}${(c.observations||c.dialogue||c.proof)?`<details class="cut-evidence"><summary>Đối chiếu hình & thoại gốc</summary><p style="white-space:pre-line;margin-top:6px">${esc([c.observations&&"Hình: "+c.observations,c.dialogue&&"Thoại: "+c.dialogue,c.proof&&"Bằng chứng: "+c.proof].filter(Boolean).join("\n"))}</p></details>`:""}</article>`).join("")}</div></div>`;
  }
  function isScriptCreditLine(text,i,total){const edge=i<10||i>=Math.max(0,total-16);return edge&&(TRAILER_CREDIT_RE.test(String(text||""))||/(?:đạo diễn kiêm biên kịch|bộ phận sản xuất|đơn vị phát hành|studio\s+[A-Z])/i.test(String(text||"")));}
  function scriptLinesBlock(){
    const lines=S.lines||[],total=lines.length,sel=S.scriptSelected||(S.scriptSelected=new Set());
    const flagged=lines.map((t,i)=>isScriptCreditLine(t,i,total)?i:-1).filter(i=>i>=0);
    return `<div class="button-row" style="margin-bottom:10px;flex-wrap:wrap">${flagged.length?`<button class="button small secondary" data-action="script-select-flagged">Chọn nghi credit (${flagged.length})</button><button class="button small danger" data-action="script-remove-flagged">${icon("trash")}Xóa hết nghi credit (${flagged.length})</button>`:""}${sel.size?`<button class="button small ghost" data-action="script-clear-select">Bỏ chọn</button><button class="button small danger" data-action="script-remove-selected">${icon("trash")}Xóa đã chọn (${sel.size})</button>`:""}</div><div class="script-lines">${lines.map((text,i)=>`<div class="script-line ${isScriptCreditLine(text,i,total)?"is-flagged":""}"><input type="checkbox" data-script-select="${i}" ${sel.has(i)?"checked":""} aria-label="Chọn đoạn ${i+1}"><span class="line-number">${String(i+1).padStart(2,"0")}</span><div style="flex:1;min-width:0"><textarea data-script-line="${i}" aria-label="Lời đoạn ${i+1}">${esc(text)}</textarea>${S.current.review_lines?.find(x=>x.text===text)?`<details class="script-evidence"><summary>Đối chiếu nguồn</summary><p style="white-space:pre-line">${esc(S.current.review_lines.find(x=>x.text===text)?.evidence||"")}</p></details>`:""}</div><div class="button-row" style="flex-direction:column;gap:4px;align-items:stretch"><button class="button small danger" data-action="script-remove-line" data-line-index="${i}">${icon("trash")}Xóa</button><button class="button small ghost" title="Xóa từ đoạn này đến hết cuối kịch bản" data-action="script-remove-from-here" data-line-index="${i}">Từ đây → cuối</button></div></div>`).join("")}</div>`;
  }
  function editorPanel() {
    if(isSubtitleMode())return subtitleEditor();
    const narration=S.mode==="narration",hasLines=S.lines.length>0,cutsCount=S.current?.cuts?.length||0;
    const subtabs=!narration?`<div class="subtabs" role="tablist"><button class="${S.editorSubtab==="script"?"active":""}" data-action="editor-subtab" data-subtab="script">Kịch bản ${hasLines?`(${S.lines.length})`:""}</button><button class="${S.editorSubtab==="timeline"?"active":""}" data-action="editor-subtab" data-subtab="timeline">Timeline cảnh quay (${cutsCount})</button></div>`:"";
    if(!narration&&S.editorSubtab==="timeline")return `${subtabs}${timelineEditor()}`;
    return `${subtabs}<div class="panel"><div class="editor-header"><div><h3>${narration?"Lời thuyết minh":"Kịch bản review"}</h3><small>${narration?"Mỗi dòng được tạo giọng và đo thời lượng riêng.":hasLines?`${S.lines.length} đoạn · sửa trực tiếp từng câu bên dưới`:"Viết tự động bằng AI từ nguồn phim, hoặc tự nhập lời của bạn."}</small></div>${!narration&&hasLines?`<span class="pill ${S.current.script_review_pending?"amber":"muted"}">${S.current.script_review_pending?"Cần đối chiếu":"Bản kịch bản"}</span>`:""}</div>${narration||!hasLines?`<label class="visually-hidden" for="scriptText">${narration?"Lời thuyết minh":"Kịch bản nhập tay"}</label><textarea id="scriptText" class="long-script" placeholder="${narration?"Nhập lời dẫn. Xuống dòng để chia các đoạn đọc…":"Nhập kịch bản của bạn, hoặc bấm Viết kịch bản để AI tự viết từ nguồn…"}">${esc(S.script)}</textarea><div class="script-stats"><span id="scriptWordCount">${wordCount(S.script)} từ</span><span>TXT · Unicode</span></div>`:`${scriptLinesBlock()}`}${!narration?reviewLinesSection():""}<div class="step-actions"><button class="button ghost" data-action="extract">${icon("waveform")}Lấy SRT chuẩn</button>${narration&&S.subtitles?.cues?.length?`<button class="button secondary" data-action="srt-to-script">${icon("text")}Đưa SRT (${S.subtitles.cues.length} câu) vào lời dẫn</button>`:""}${!narration?`<button class="button secondary" data-action="review-script">${icon("spark")}${hasLines?"Viết lại kịch bản":"Viết kịch bản AI"}</button>${hasLines?`<button class="button secondary" data-action="review-saved">${icon("shield")}AI duyệt lại</button>`:""}`:""}<button class="button primary" data-action="${narration?"narration":"review-voice"}">${icon("mic")}${narration?"Tạo giọng & SRT":"Tạo giọng & Timeline"}</button></div>${narration?`<div class="soft-note green" style="margin-top:18px">${icon("clock")}SRT lấy từ thời lượng giọng đã tạo; không đoán mốc theo số chữ.</div>`:""}</div>${narration?renderFilesSection(narrationFiles(),"Giọng & phụ đề đã tạo"):""}`;
  }
  function wordCount(text) {return String(text||"").trim().split(/\s+/u).filter(Boolean).length;}
  function visibleCueIssues(cue) {const issues=cue.issues||[];return S.mode==="transcribe"?issues.filter(i=>!["empty_target","translation_uncertain","unchanged_translation","glossary"].includes(i.code)):issues;}
  function qaStrip() {
    const q={...(S.subtitles?.qa||{})},cues=S.subtitles?.cues||[],unreviewed=cues.filter(c=>!c.reviewed).length;
    if(S.mode==="transcribe"){q.errors=cues.flatMap(visibleCueIssues).filter(i=>i.level==="error").length+(q.document_errors?.length||0);q.warnings=cues.flatMap(visibleCueIssues).filter(i=>i.level==="warning").length;}
    const notices=[...(q.document_errors||[]),...(q.document_warnings||[])];
    return `<div class="qa-strip"><span class="qa-chip">${icon("subtitles")}${cues.length} câu</span>${S.dirty.subtitles?`<span class="qa-chip amber">${icon("clock")}Kiểm tra lại khi lưu</span>`:q.errors?`<span class="qa-chip red">${icon("warning")}${q.errors} lỗi cần sửa</span>`:cues.length?`<span class="qa-chip green">${icon("check")}Mốc hợp lệ</span>`:""}${q.warnings?`<span class="qa-chip amber">${icon("info")}${q.warnings} lưu ý</span>`:""}${cues.length?`<span class="qa-chip ${unreviewed?"amber":"green"}">${icon(unreviewed?"clock":"check")}${unreviewed?unreviewed+" chưa duyệt":"Đã duyệt từng câu"}</span>`:""}</div>${notices.length?`<details class="advanced" style="margin-bottom:14px"><summary>Lưu ý về dữ liệu nguồn (${notices.length})</summary><div><p style="font-size:10px;white-space:pre-line;color:var(--yellow)">${notices.map(esc).join("\n")}</p></div></details>`:""}`;
  }
  function subtitleEditor() {
    const cues=S.subtitles?.cues||[];
    return `<div class="panel"><div class="editor-header"><div><h3>${S.mode==="vietsub"?"Đối chiếu Vietsub":"Lời nói & mốc thời gian"}</h3><small>${S.dirty.subtitles?"Có thay đổi chưa lưu":S.mode==="transcribe"?"Nghe lại, sửa lời và mốc khi cần.":"Lời gốc được giữ riêng với bản dịch."}</small></div><button class="icon-button" data-action="reload-subtitles" title="Tải lại phụ đề đã lưu" aria-label="Tải lại phụ đề">${icon("refresh")}</button></div>${S.subError?`<div class="alert error">${esc(S.subError)}</div>`:""}${S.subtitles?.stale_source?`<div class="alert error">Nguồn phim đã thay đổi. Nhập phụ đề đúng bản nguồn trước khi xuất.</div>`:""}<div class="editor-actions"><button class="button small secondary" data-action="extract">${icon("waveform")}Lấy lời gốc</button>${S.mode==="vietsub"?`<button class="button small secondary" data-action="translate" ${!cues.length?"disabled":""}>${icon("translate")}Dịch nội bộ</button>`:""}<button class="button small ghost" data-action="add-cue">${icon("plus")}Thêm câu</button>${cues.length?`<button class="button small ghost" data-action="approve-all-cues">${icon("check")}Duyệt tất cả câu</button>`:""}</div><div id="qaStrip">${qaStrip()}</div>${cues.length?`<div class="subtitle-toolbar"><input id="cueSearch" type="search" value="${esc(S.cueSearch)}" placeholder="Tìm trong lời gốc và bản Việt…" aria-label="Tìm câu phụ đề"><select id="cueFilter" aria-label="Lọc phụ đề"><option value="all" ${S.cueFilter==="all"?"selected":""}>Tất cả câu</option><option value="unreviewed" ${S.cueFilter==="unreviewed"?"selected":""}>Chưa duyệt</option><option value="issues" ${S.cueFilter==="issues"?"selected":""}>Có lưu ý</option>${S.mode!=="transcribe"?`<option value="empty" ${S.cueFilter==="empty"?"selected":""}>Chưa có bản Việt</option>`:""}</select></div><div id="cueList" class="subtitle-list"></div><div id="cuePagination" class="pagination"></div>`:`<div id="cueList">${empty("Chưa có phụ đề để biên tập","Lấy lời gốc hoặc nhập SRT có sẵn ở mục Nguồn.","import-subtitles","Nhập SRT","subtitles")}</div><div id="cuePagination"></div>`}<p class="review-legend">Duyệt = bạn đã đối chiếu lời và mốc với nguồn. Kiểm tra kỹ thuật không xác nhận đúng nghĩa bản dịch.</p></div>`;
  }
  function filteredCues() {
    const q=S.cueSearch.toLocaleLowerCase("vi");return (S.subtitles?.cues||[]).filter(c=>(!q||`${c.source||""} ${c.text||""}`.toLocaleLowerCase("vi").includes(q))&&(S.cueFilter==="all"||(S.cueFilter==="unreviewed"&&!c.reviewed)||(S.cueFilter==="issues"&&visibleCueIssues(c).length)||(S.cueFilter==="empty"&&!c.text?.trim())));
  }
  function renderCues() {
    if(!$("cueList")||!S.subtitles?.cues?.length)return;
    const rows=filteredCues();const pages=Math.max(1,Math.ceil(rows.length/S.cuePageSize));S.cuePage=Math.max(0,Math.min(S.cuePage,pages-1));
    const page=rows.slice(S.cuePage*S.cuePageSize,(S.cuePage+1)*S.cuePageSize);
    $("cueList").innerHTML=page.length?page.map(c=>{
      const index=S.subtitles.cues.indexOf(c),errors=visibleCueIssues(c).some(x=>x.level==="error"),notes=visibleCueIssues(c).map(x=>x.message||x.code).join(" · ");
      return `<article class="cue ${c.reviewed?"reviewed":""} ${errors?"has-error":""} ${String(c.id)===S.activeCue?"active":""}" data-cue-id="${esc(c.id)}"><div class="cue-top"><span class="cue-index">${index+1}</span><input class="cue-time ${S.timeDrafts.has(String(c.id)+":start")?"invalid":""}" data-cue-field="start" data-cue-id="${esc(c.id)}" value="${esc(S.timeDrafts.get(String(c.id)+":start")??clock(c.start,true))}" aria-label="Bắt đầu câu ${index+1}" inputmode="decimal"><span>→</span><input class="cue-time ${S.timeDrafts.has(String(c.id)+":end")?"invalid":""}" data-cue-field="end" data-cue-id="${esc(c.id)}" value="${esc(S.timeDrafts.get(String(c.id)+":end")??clock(c.end,true))}" aria-label="Kết thúc câu ${index+1}" inputmode="decimal"><button class="icon-button cue-play" data-action="play-cue" data-cue-id="${esc(c.id)}" aria-label="Nghe câu ${index+1}">${icon("play")}</button></div><div class="cue-texts ${S.mode==="transcribe"?"single":""}"><div class="cue-text-field"><label for="cue-source-${index}">Lời gốc</label><textarea id="cue-source-${index}" data-cue-field="source" data-cue-id="${esc(c.id)}" rows="2">${esc(c.source||"")}</textarea></div>${S.mode!=="transcribe"?`<div class="cue-text-field target"><label for="cue-target-${index}">${S.settings.target_language==="vi"?"Bản Việt":"Bản đích"}</label><textarea id="cue-target-${index}" data-cue-field="text" data-cue-id="${esc(c.id)}" rows="2" placeholder="Chưa có bản dịch">${esc(c.text||"")}</textarea></div>`:""}</div><div class="cue-bottom"><label class="cue-review"><input type="checkbox" data-cue-field="reviewed" data-cue-id="${esc(c.id)}" ${c.reviewed?"checked":""}>Đã đối chiếu</label><span class="cue-issue ${errors?"error":""}" title="${esc(notes)}">${esc(notes)}</span><button class="icon-button danger" data-action="remove-cue" data-cue-id="${esc(c.id)}" aria-label="Xóa câu ${index+1}">${icon("trash")}</button></div></article>`;
    }).join(""):`<div class="empty-state editor-empty"><h3>Không có câu phù hợp</h3><p>Đổi bộ lọc hoặc từ tìm kiếm.</p></div>`;
    $("cuePagination").innerHTML=`<span>${rows.length?S.cuePage*S.cuePageSize+1:0}–${Math.min((S.cuePage+1)*S.cuePageSize,rows.length)} / ${rows.length} câu</span><div class="pager-controls"><button class="button secondary" data-action="cue-prev" ${S.cuePage===0?"disabled":""}>${icon("back")}Trước</button><button class="button secondary" data-action="cue-next" ${S.cuePage===pages-1?"disabled":""}>Sau${icon("arrow")}</button></div>`;
  }
  function fileLinks(files) {
    const seen=new Set();return (files||[]).filter(f=>f&&safeUrl(f.url)&&!seen.has(f.url)&&seen.add(f.url)).map(f=>`<a class="download-file" href="${esc(downloadUrl(f.url))}" download>${icon(/\.(mp4|mkv|mov)$/i.test(f.name)?"film":/\.(wav|mp3|aac|flac)$/i.test(f.name)?"waveform":"file")}<span class="file-label">${esc(f.name)}</span><span class="file-ext">${esc((f.name.split(".").pop()||"").toUpperCase())}</span><span>${icon("download")}</span></a>`).join("");
  }
  function allFiles() {const p=S.current||{};return [...(p.files||[]),...(p.draft||[]),...(p.extras||[]),...(p.combined||[]),...(p.workbench_files||[]),...(p.narration_files||[]),...(S.subtitles?.files||[]),...(p._sessionFiles||[])];}
  function narrationFiles() {return allFiles().filter(f=>/narrat|thuyet|minh|voice|loi_doc/i.test(f.name)&&/\.(wav|srt|txt|mp3)$/i.test(f.name));}
  function renderFilesSection(files,title="Tệp đã xuất") {
    if(!files?.length)return "";const audio=files.find(f=>/\.(wav|mp3|flac|aac)$/i.test(f.name));
    const imgs=files.filter(f=>/\.(jpg|jpeg|png|webp)$/i.test(f.name));
    return `<div class="panel" style="margin-top:16px"><div class="panel-header"><h3>${title}</h3>${icon("folder")}</div>${audio?`<div class="voice-sample" style="margin-bottom:15px"><audio controls src="${esc(safeUrl(audio.url))}" preload="metadata"></audio></div>`:""}${imgs.length?`<div class="cover-grid" style="margin-bottom:15px">${imgs.map(img=>`<div class="cover-item"><img src="${esc(safeUrl(img.url))}" alt="${esc(img.name)}"><span>${esc(img.name)}</span></div>`).join("")}</div>`:""}<div class="file-list">${fileLinks(files)}</div></div>`;
  }
  function exportPanel() {
    if(isSubtitleMode())return `<div class="panel"><div class="panel-header"><h3>Xuất phụ đề</h3>${icon("download")}</div><div class="form-stack"><div class="field-row"><div class="field"><label for="exportTrack">Nội dung</label><select id="exportTrack">${(S.mode==="transcribe"?[["source","Lời gốc"]]:[["source","Lời gốc"],["target","Bản Việt / bản đích"],["bilingual","Song ngữ"]]).map(([v,l])=>`<option value="${v}" ${S.exportTrack===v?"selected":""}>${l}</option>`).join("")}</select></div><div class="field"><label for="exportFormat">Định dạng</label><select id="exportFormat">${["srt","vtt","ass"].map(v=>`<option value="${v}" ${S.exportFormat===v?"selected":""}>${v.toUpperCase()}</option>`).join("")}</select></div></div><div class="field"><label for="exportStrict">Trạng thái bàn giao</label><select id="exportStrict"><option value="true" ${S.exportStrict?"selected":""}>${S.exportTrack==="source"?"Nguồn đầy đủ · cần rà nội dung":"Bản đã duyệt"}</option><option value="false" ${!S.exportStrict?"selected":""}>${S.exportTrack==="source"?"Bản nháp · nguồn có thể chưa đầy đủ":"Bản nháp · có câu chưa duyệt"}</option></select></div><div class="soft-note ${S.exportStrict?"green":"amber"}">${icon(S.exportStrict?"shield":"info")}${S.exportTrack==="source"?"Xuất nguyên lời nguồn. ASR/OCR vẫn cần nghe đối chiếu; dữ liệu đủ không đồng nghĩa nội dung đã đúng.":S.exportStrict?"Bản đích phải được đối chiếu từng câu trước khi xuất bản đã duyệt.":"Tên tệp và trạng thái giữ nhãn bản nháp. Lời và mốc vẫn cần kiểm tra."}</div><button class="button primary wide" data-action="export-subtitles">${icon("download")}Xuất ${S.exportFormat.toUpperCase()}</button></div></div>${S.current.media_kind!=="audio"?`<div class="panel"><div class="panel-header"><h3>${S.mode==="transcribe"?"Xuất video có phụ đề lời nói":"Xuất video có Vietsub"}</h3>${icon("film")}</div><div class="export-options"><button class="export-option" data-action="render-soft">${icon("layers")}<h4>Sub rời · MKV</h4><p>Chép luồng hình và tiếng gốc. Bật/tắt phụ đề khi xem.</p></button><button class="export-option" data-action="render-burn">${icon("subtitles")}<h4>Gắn chữ · Video</h4><p>Mã hóa bằng CPU. Giữ kích thước và tốc độ khung hình nguồn.</p></button></div><p class="review-legend">Chép luồng không mã hóa lại hình. Gắn chữ cần mã hóa lại và phụ thuộc cấu hình CPU.</p></div>`:""}${renderFilesSection(allFiles().filter(f=>/\.(srt|ass|vtt|mkv|mp4|txt)$/i.test(f.name)))}`;
    if(S.mode==="narration")return `<div class="panel"><div class="panel-header"><h3>Bàn giao thuyết minh</h3>${icon("download")}</div><div class="export-options"><button class="export-option" data-action="narration">${icon("mic")}<h4>Giọng đọc + SRT</h4><p>Tạo giọng theo lời dẫn. SRT từ thời lượng audio thực.</p></button><button class="export-option" data-action="narration-video">${icon("film")}<h4>Video thuyết minh</h4><p>Giữ nguyên phim. Lời dài hơn phim cần chỉnh lại.</p></button></div><div class="button-row" style="margin-top:17px"><button class="button small secondary" data-action="narration-srt">${icon("subtitles")}Lấy SRT từ giọng đã tạo</button></div></div>${renderFilesSection(allFiles())}`;
    const cuts=S.current?.cuts||[],pendingCuts=cuts.filter(c=>!c.approved).length,pendingLines=(S.current?.review_lines||[]).length;
    const files=allFiles(),mp4=files.find(f=>/\.mp4$/i.test(f.name||"")&&!/preview/i.test(f.name||""))||files.find(f=>/\.mp4$/i.test(f.name||""));
    const ready=!pendingLines&&cuts.length>0&&pendingCuts===0;
    const checkBox=`<div class="soft-note ${ready?"green":"amber"}" style="display:flex;flex-direction:column;align-items:stretch;gap:10px"><div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap"><span>${icon(ready?"check":"warning")}<strong>${ready?`Đã duyệt xong toàn bộ (${cuts.length}/${cuts.length} cảnh) · Sẵn sàng xuất video MP4!`:!cuts.length?"Chưa có Timeline cảnh quay để xuất video":`Còn ${pendingLines?`${pendingLines} câu kịch bản `:""}${pendingLines&&pendingCuts?"và ":""}${pendingCuts?`${pendingCuts}/${cuts.length} cảnh Timeline `:""}chưa duyệt`}</strong></span><div class="button-row">${pendingLines?`<button class="button small secondary" data-action="open-editor-script">${icon("edit")}Xem Kịch bản (${pendingLines})</button><button class="button small primary" data-action="approve-all-script-lines">${icon("check")}Duyệt hết câu</button>`:""}${!cuts.length?`<button class="button small secondary" data-action="open-editor-script">${icon("edit")}Mở Kịch bản</button><button class="button small primary" data-action="review-voice">${icon("mic")}Tạo giọng & Timeline</button>`:pendingCuts?`<button class="button small secondary" data-action="open-editor-timeline">${icon("film")}Xem & check Timeline (${pendingCuts})</button><button class="button small primary" data-action="approve-all-cuts">${icon("check")}Duyệt tất cả cảnh</button>`:`<button class="button small secondary" data-action="open-editor-timeline">${icon("film")}Xem lại Timeline (${cuts.length})</button>`}</div></div></div>`;
    const previewBox=mp4?`<div class="panel"><div class="panel-header"><h3>Xem & kiểm tra Video đã xuất</h3><span class="pill green">${esc(mp4.name)}</span></div><video controls preload="metadata" style="width:100%;max-height:420px;border-radius:10px;background:#000" src="${esc(safeUrl(mp4.url))}"></video></div>`:"";
    return `<div class="panel"><div class="panel-header"><h3>Xuất thành phẩm Review</h3>${icon("film")}</div><div class="form-stack">${checkBox}<div class="soft-note">${icon("info")}Thông số hiện tại: <strong>${esc(S.settings.ratio)}</strong> · <strong>${esc(S.settings.resize)}p</strong> · <strong>${esc(S.settings.fps)} FPS</strong> · Màu: <strong>${esc(S.settings.color)}</strong>. Có thể chỉnh ở mục Thiết lập.</div>${checkbox("strict","Kiểm tra kỹ Timeline trước khi xuất video")}<div class="export-options"><button class="export-option" data-action="review-auto">${icon("play")}<h4>Chạy tự động toàn trình</h4><p>Tự chạy từ kịch bản, giọng đọc, cắt cảnh đến xuất MP4 + SRT.</p></button><button class="export-option" data-action="review-export">${icon("download")}<h4>Xuất từ Timeline đã có</h4><p>Ghép video MP4 & SRT từ các cảnh đã duyệt trong mục Biên tập.</p></button><button class="export-option" data-action="export-capcut">${icon("layers")}<h4>Xuất nháp CapCut (.zip)</h4><p>Tạo gói dự án CapCut để bạn mở và chỉnh hiệu ứng thêm trên PC.</p></button><button class="export-option" data-action="youtube-pack">${icon("spark")}<h4>Tạo gói YouTube</h4><p>Viết Tiêu đề, Mô tả, Hashtag và tạo 3 ảnh bìa (Thumbnail).</p></button></div></div></div>${publishPanel740()}${previewBox}${renderFilesSection(files)}`;
  }

  function renderVoiceScreen() {
    $("screenVoice").innerHTML=`<div class="screen-head"><div><div class="eyebrow">PHÒNG THU & GIỌNG ĐỌC</div><h1 id="voiceTitle">Quản lý Giọng đọc</h1><p>Chọn giọng đọc mặc định, nghe thử trên CPU hoặc tải mẫu giọng cá nhân (Voice Clone).</p></div><button class="button secondary" data-action="check-voicebox">${icon("waveform")}Kiểm tra Voicebox</button></div><div class="settings-grid"><div class="panel"><div class="panel-header"><h3>Cấu hình giọng đọc Studio</h3><span class="pill green">Offline CPU</span></div><div class="form-stack">${voiceFields("studio")}<div class="divider-line"></div>${S.current?`<button class="button primary" data-action="apply-studio-voice">${icon("check")}Áp dụng giọng này cho dự án đang mở</button>`:`<div class="soft-note">${icon("info")}Mở một dự án bất kỳ để áp dụng nhanh cấu hình giọng này.</div>`}</div></div><div class="form-stack"><div class="panel"><div class="panel-header"><h3>Hướng dẫn chọn bộ giọng</h3>${icon("info")}</div><div class="settings-list"><div class="tool-row"><span class="tool-icon">${icon("mic")}</span><div class="tool-copy"><strong>VieNeu · CPU</strong><small>Giọng đọc tiếng Việt tự nhiên, biểu cảm tốt cho Review phim.</small></div></div><div class="tool-row"><span class="tool-icon">${icon("waveform")}</span><div class="tool-copy"><strong>Piper · CPU</strong><small>Rất nhẹ và nhanh trên mọi máy tính, phù hợp test nhanh.</small></div></div><div class="tool-row"><span class="tool-icon">${icon("spark")}</span><div class="tool-copy"><strong>VieNeu / OmniVoice · Giọng mẫu</strong><small>Nhân bản từ file thu âm 3–15 giây của chính bạn.</small></div></div></div></div><div class="panel"><div class="panel-header"><h3>Trạng thái Voicebox Offline</h3>${icon("chip")}</div><div id="voiceboxStatus" class="connection-detail">Bấm "Kiểm tra Voicebox" ở góc trên để xem các profile giọng cục bộ.</div></div></div></div>`;
  }

  function renderAiScreen() {
    $("screenAi").innerHTML=`<div class="screen-head"><div><div class="eyebrow">TRÍ TUỆ NHÂN TẠO & MODEL</div><h1 id="aiTitle">Kết nối AI</h1><p>Cài đặt dịch vụ AI viết kịch bản, kiểm tra API Key hoặc dùng mô hình cục bộ Ollama.</p></div><button class="button secondary" data-action="check-local-vision">${icon("chip")}Kiểm tra Ollama cục bộ</button></div><div class="settings-grid"><div class="panel"><div class="panel-header"><h3>Dịch vụ AI viết kịch bản</h3>${icon("spark")}</div><div class="form-stack">${writerFields("studio")}<div class="divider-line"></div>${S.current?`<button class="button primary" data-action="apply-studio-ai">${icon("check")}Áp dụng AI này cho dự án đang mở</button>`:`<div class="soft-note">${icon("info")}API Key chỉ giữ trong phiên làm việc hiện tại để bảo mật.</div>`}</div></div><div class="form-stack"><div class="panel"><div class="panel-header"><h3>AI cục bộ trên PC (Ollama)</h3><span class="pill green">Không tốn quota</span></div><div class="form-stack">${selectField("local_vision_policy","Chế độ đọc hình",[["auto","Auto nhanh · SRT + ảnh chọn lọc"],["full","Đọc kỹ · mỗi cảnh 1 ảnh"],["dialogue","Chỉ đọc thoại/SRT"]],"","studio")}${selectField("local_vision_model","Mô hình Ollama",[["qwen2.5vl:3b","Qwen2.5-VL 3B (3.2 GB)"],["qwen2.5vl:7b","Qwen2.5-VL 7B (6 GB)"]],"","studio")}<div id="localVisionStatus" class="soft-note">${icon("info")}Dùng Ollama để phân tích hình ảnh và dịch offline mà không tốn giới hạn API.</div></div></div><div class="panel"><div class="panel-header"><h3>Nhịp gọi & Đa luồng CPU</h3>${icon("sliders")}</div><div class="form-stack"><div class="field-row">${inputField("ai_rpm","Nhịp gọi AI (lần/phút)","number",'min="1" max="120"',"","studio")}${inputField("tts_rpm","Nhịp tạo giọng (lần/phút)","number",'min="1" max="120"',"","studio")}</div><div class="field-row">${inputField("retries","Số lần thử lại khi lỗi","number",'min="0" max="10"',"","studio")}${inputField("worker_count","Số luồng xử lý song song","number",'min="1" max="8"',"","studio")}</div></div></div></div></div>`;
  }

  function markDirty(kind="settings") {S.dirty[kind]=true;updateDock();}
  function primaryLabel() {if(S.tab==="source")return "Đến thiết lập";if(S.tab==="setup")return isSubtitleMode()?"Lấy lời gốc":"Đến biên tập";if(S.tab==="editor"){if(isSubtitleMode())return "Đến xuất";if(S.mode==="narration")return "Tạo giọng & SRT";if(S.editorSubtab==="timeline"&&S.current?.cuts?.length&&S.current.cuts.every(c=>c.approved))return "Sang bước 4: Xuất";return "Tạo giọng & Timeline";}return isSubtitleMode()?"Xuất phụ đề":S.mode==="narration"?"Xuất thuyết minh":"Xuất review";}
  function updateDock() {
    if(!S.current)return;const dirty=hasDirty();$("saveDock").classList.toggle("dirty",dirty);$("saveIcon").innerHTML=icon(S.saving?"clock":dirty?"edit":"check");$("saveStatus").textContent=S.saving?"Đang lưu…":dirty?"Chưa lưu":"Đã lưu";$("saveDetail").textContent=dirty?"Lưu thiết lập và nội dung đã sửa":"Thiết lập của dự án";$("saveAllButton").disabled=S.saving||!!runningForProject();$("primaryAction").disabled=S.saving||!!runningForProject();$("primaryAction").innerHTML=`${icon(S.tab==="export"?"download":S.tab==="setup"&&isSubtitleMode()?"waveform":"arrow")}<span>${primaryLabel()}</span>`;
  }
  function cleanSettings() {const result={...S.settings,offline_pipeline:true,head_owner740:S.current?.id};for(const key of ["writer_key","voice_key","ref","consent","reference_text","free_project_confirmed"])delete result[key];return result;}
  function runSettings() {return {...S.settings,...S.secret,offline_pipeline:true,head_owner740:S.current?.id,dialogue_lang:S.settings.source_language||S.settings.dialogue_lang||"auto",series_order:"queue"};}
  function sourceLanguage() {const value=S.settings.source_language;return value&&value!=="auto"?value:S.subtitles?.source_language||"auto";}
  function freezeWorkspace(freeze) {
    if(freeze){for(const node of all("input,select,textarea,button",$("screenWorkspace"))){S.saveDisabledNodes.set(node,node.disabled);node.disabled=true;}}
    else{for(const [node,disabled] of S.saveDisabledNodes){if(node.isConnected)node.disabled=disabled;}S.saveDisabledNodes.clear();}
  }
  async function saveAll({quiet=false,skipLines=false}={}) {
    if(S.saving)throw new Error("Đang lưu thay đổi. Chờ hoàn tất rồi tiếp tục.");
    if(!S.current)return;const pid=S.current.id;
    const invalid=all("[data-cue-field].invalid");if(invalid.length||S.timeDrafts.size){invalid[0]?.focus();throw new Error("Sửa mốc thời gian không hợp lệ trước khi lưu.");}
    const subtitleChanged=S.dirty.subtitles||(isSubtitleMode()&&S.dirty.settings);
    S.saving=true;freezeWorkspace(true);updateDock();let subtitleSaved=false;
    try{
      if(S.dirty.settings||S.dirty.script||S.current.workflow!==S.mode){
        const payload={workflow:S.mode,settings:cleanSettings(),script:S.script};if(S.mode==="series")payload.settings.series_ids=S.seriesIds;
        const response=await api(`/api/project/${pid}/workflow`,"POST",payload);const p=response.project||response;if(p.id){S.current={...S.current,...p};upsertProject(S.current);}S.dirty.settings=false;
        if(S.mode==="narration"||!S.lines.length)S.dirty.script=false;
      }
      if(subtitleChanged&&S.subtitles){
        S.dirty.subtitles=true;
        const doc=await api(`/api/workbench/${pid}/subtitles`,"POST",{revision:S.subtitles.revision,cues:S.subtitles.cues,source_language:sourceLanguage(),target_language:S.settings.target_language||S.subtitles.target_language||"vi",glossary:S.settings.glossary||""});
        S.subtitles=doc;S.dirty.subtitles=false;subtitleSaved=true;
      }
      if(S.mode==="series"&&S.seriesIds.length){try{const group=await api("/api/workbench/series/setup","POST",{ids:S.seriesIds,season:S.settings.season||"SS1",settings:cleanSettings()});for(const p of group.projects||[]){upsertProject(p);if(S.current?.id===p.id)S.current={...S.current,...p};}}catch(error){S.dirty.settings=true;throw error;}}
      if(S.dirty.script&&S.lines.length&&!skipLines){const j=await api("/api/run/lines","POST",{...runSettings(),ids:[pid],lines:S.lines});trackJob(j,"lines",true);await awaitJob(j.id);S.dirty.script=false;}
      if(!quiet&&S.tab==="source"&&["review","series"].includes(S.mode)){await loadSubtitles(false);renderContent();}
      if(!quiet)toast("Đã lưu tất cả thay đổi.");updateNav();
    }finally{S.saving=false;freezeWorkspace(false);if(subtitleSaved&&S.tab==="editor"&&isSubtitleMode()){if($("qaStrip"))$("qaStrip").innerHTML=qaStrip();renderCues();}updateDock();}
  }

  const JOB_LABELS={extract:"Lấy lời gốc",translate:"Dịch phụ đề",render:"Xuất video phụ đề",subtitle_render:"Xuất video phụ đề",narration:"Tạo giọng thuyết minh",narration_srt:"Xuất SRT giọng đọc",narration_video:"Xuất video thuyết minh",script:"Viết kịch bản",voice:"Tạo giọng & Timeline",auto:"Dựng review",export:"Xuất review",lines:"Lưu kịch bản",extract_srt:"Lấy phụ đề nguồn",voice_srt:"Căn SRT giọng đọc",review_saved:"AI duyệt lại kịch bản",regen_cut:"Tạo lại cảnh",regen_all_flagged:"Tạo lại các cảnh lỗi",audit:"Nghe lại giọng (Whisper)",cut:"Xem thử đoạn",youtube:"Tạo gói YouTube"};
  function runningForProject(pid=S.current?.id) {return Array.from(S.jobs.values()).find(j=>!j.done&&(j.project_id===pid||j.ids?.includes(pid)));}
  function jobLabel(job) {return JOB_LABELS[job.kind||job.action]||"Xử lý dự án";}
  function normalizeJob(raw,prior={}) {
    const j={...prior,...raw};
    if(j.legacy){const rows=j.rows||[];j.percent=rows.length?rows.reduce((sum,r)=>sum+Number(r.percent||0),0)/rows.length:0;j.message=rows.find(r=>r.ok===undefined)?.message||rows[rows.length-1]?.message||j.message||"Đang xử lý";if(j.done){const errors=rows.filter(r=>r.ok===false);if(!j.error&&errors.length)j.error=errors.map(r=>`${r.name||"Dự án"}: ${r.message||r.error||"Chưa hoàn tất"}`).join("\n");}j.files=[...(j.combined||[]),...rows.flatMap(r=>r.files||[])];if(j.done&&j.combined?.length)j.message=raw.message||j.message;}
    j.percent=Math.max(0,Math.min(100,Number(j.percent)||0));return j;
  }
  function persistNav() {
    try{
      const nav={screen:S.screen,projectId:S.current?.id||null,tab:S.tab,editorSubtab:S.editorSubtab,mode:S.mode};
      localStorage.setItem("reviewstudio739_nav",JSON.stringify(nav));
    }catch(_){}
  }
  function persistJobs() {
    try{const rows=Array.from(S.jobs.values()).slice(-30).map(j=>({id:j.id,job_url:j.job_url,legacy:!!j.legacy,project_id:j.project_id,ids:j.ids,kind:j.kind,name:j.name,done:!!j.done,percent:j.percent,message:j.message,error:j.error,cancelled:j.cancelled,files:j.files,rows:j.rows,started_at:j.started_at}));localStorage.setItem("reviewstudio739_jobs",JSON.stringify(rows));}catch(_){}
  }
  function trackJob(response,kind,legacy=false,pid=S.current?.id) {
    if(!response?.id)throw new Error("Máy chủ chưa trả mã tác vụ.");
    const project=S.projects.find(p=>p.id===pid),j=normalizeJob({...response,kind,legacy,project_id:pid,name:project?.name||S.current?.name||"Dự án",job_url:safeUrl(response.job_url)||`/api/${legacy?"job":"workbench/jobs"}/${response.id}`,started_at:response.started_at||Date.now()/1000,done:false,message:"Đang chuẩn bị",percent:0});
    S.jobs.set(j.id,j);persistJobs();updateNav();renderRunning();updateDock();if(S.screen==="queue")renderQueue();scheduleJobs(100);return j;
  }
  function scheduleJobs(delay=1000) {if(S.jobTimer)return;S.jobTimer=setTimeout(async()=>{S.jobTimer=null;await pollJobs();if(Array.from(S.jobs.values()).some(j=>!j.done))scheduleJobs(1200);},delay);}
  async function pollOne(id) {
    if(S.jobRequests.has(id))return S.jobRequests.get(id);
    const promise=pollOneUnshared(id);S.jobRequests.set(id,promise);try{return await promise;}finally{S.jobRequests.delete(id);}
  }
  async function pollOneUnshared(id) {
    const prev=S.jobs.get(id);if(!prev||prev.done)return prev;
    try{
      const raw=await api(prev.job_url);const job=normalizeJob(raw,prev);job.connectionLost=false;S.jobs.set(id,job);
      if(job.done&&!prev.done){persistJobs();await jobCompleted(job);}
      return job;
    }catch(error){if(error.status===404){const j={...prev,done:true,error:"Trạng thái lượt chạy không còn trên máy chủ. Mở lại dự án để kiểm tra tệp đã tạo.",message:"Cần kiểm tra lại"};S.jobs.set(id,j);persistJobs();return j;}const j={...prev,connectionLost:true};S.jobs.set(id,j);return j;}
  }
  async function pollJobs() {
    const active=Array.from(S.jobs.values()).filter(j=>!j.done);await Promise.allSettled(active.map(j=>pollOne(j.id)));updateNav();renderRunning();updateDock();if(S.screen==="queue")renderQueue();
  }
  async function awaitJob(id) {
    for(;;){const j=await pollOne(id);if(!j)throw new Error("Không tìm thấy lượt lưu.");if(j.done){if(j.error||j.cancelled)throw new Error(j.error||"Đã dừng lượt lưu.");return j;}await new Promise(resolve=>setTimeout(resolve,600));}
  }
  async function jobCompleted(job) {
    const failed=!!job.error||job.cancelled;toast(failed?(job.cancelled?"Đã dừng tác vụ.":messageOf(job.error)):`${jobLabel(job)} đã hoàn tất.`,failed?"error":"success",failed?9000:5000);
    const pid=job.project_id;if(!pid)return;
    try{
      const fresh=await api(`/api/project/${pid}`),sessionFiles=[...(S.projects.find(p=>p.id===pid)?._sessionFiles||[]),...(job.files||[]),...(job.result?.files||[])];fresh._sessionFiles=sessionFiles;upsertProject(fresh);
      if(S.current?.id===pid){S.current={...S.current,...fresh};if(!S.dirty.settings)S.settings=settingsFor(S.current);if(!S.dirty.script){S.lines=Array.isArray(fresh.lines)?[...fresh.lines]:S.lines;S.script=String(fresh.workbench_script||fresh.settings?.workbench_script||S.script||"");}if(!S.dirty.subtitles)await loadSubtitles(false);if(S.screen==="workspace"){
          if(!failed){
            if(job.kind==="script"){S.tab="editor";S.editorSubtab="script";persistNav();}
            else if(["voice","regen_all_flagged"].includes(job.kind)){const allOk=fresh.cuts?.length&&fresh.cuts.every(c=>c.approved);if(allOk){S.tab="export";}else{S.tab="editor";S.editorSubtab="timeline";}persistNav();}
            else if(["auto","export","narration","narration_video"].includes(job.kind)){S.tab="export";persistNav();}
          }else if(fresh.recovery){
            if(job.kind==="script"||fresh.recovery.stage==="Viết lời"){S.tab="editor";S.editorSubtab="script";persistNav();}
            else if(job.kind==="voice"||fresh.recovery.stage==="Duyệt hình"){S.tab="editor";S.editorSubtab="timeline";persistNav();}
          }
        }
        if(S.screen==="workspace")renderContent();if(failed&&job.error)focusCutByError(messageOf(job.error));}
      if(S.screen==="home")renderHome();if(S.screen==="projects")renderProjectResults();
    }catch(_){}
  }
  function renderRunning() {
    if(!$("workspaceRunning"))return;const job=runningForProject();
    $("workspaceRunning").innerHTML=job?`<div class="project-running"><span class="spinner"></span><div class="run-info"><strong>${esc(jobLabel(job))} · ${Math.round(job.percent)}%</strong><small>${esc(job.connectionLost?"Mất kết nối · đang thử nối lại":job.message||"Đang xử lý")}</small><div class="progress-line"><span style="width:${job.percent}%"></span></div></div><button class="button small ghost" data-action="show-queue">Chi tiết</button><button class="button small secondary" data-action="cancel-job" data-jid="${esc(job.id)}">Dừng</button></div>`:"";
  }
  function renderQueue() {
    const rows=Array.from(S.jobs.values()).sort((a,b)=>(!a.done?-1:0)-(!b.done?-1:0)||(b.started_at||0)-(a.started_at||0)),active=rows.filter(j=>!j.done).length;
    $("screenQueue").innerHTML=`<div class="screen-head"><div><div class="eyebrow">TIẾN TRÌNH & NHẬT KÝ</div><h1 id="queueTitle">Tiến trình trên PC</h1><p>${active?`${active}/5 dự án đang chạy song song · CPU tự cân bằng giữ chất lượng`:"Theo dõi từng tác vụ, tệp đã xuất và nhật ký hệ thống."}</p></div><div class="button-row"><button class="button secondary" data-action="load-logs">${icon("file")}Xem Log hệ thống</button><button class="button secondary" data-action="refresh-jobs">${icon("refresh")}Cập nhật</button></div></div>${rows.length?`<div class="queue-list">${rows.map(j=>{const p=S.projects.find(x=>x.id===j.project_id),d=mode(pMode(p));return `<article class="job-card ${!j.done?"running":""}"><div class="job-card-head"><span class="mode-icon mode-${d.id}">${icon(d.icon)}</span><div><h3>${esc(j.name||p?.name||"Dự án")}</h3><small>${esc(jobLabel(j))}</small></div><span class="pill ${!j.done?"violet":j.error||j.cancelled?"amber":"green"}">${!j.done?"Đang chạy":j.cancelled?"Đã dừng":j.error?"Cần xử lý":"Đã xong"}</span></div>${!j.done?`<div class="job-progress"><div class="progress-line"><span style="width:${j.percent}%"></span></div><strong>${Math.round(j.percent)}%</strong></div>`:""}<p class="job-message">${esc(j.connectionLost?"Đang nối lại với PC…":j.message||"")}</p>${j.error?`<div class="job-error">${esc(j.error)}</div>`:""}${j.rows?.length?`<details class="job-details" ${j.rows.some(r=>r.ok===false)?"open":""}><summary>${j.rows.length} tập / hạng mục</summary>${j.rows.map(r=>`<div class="job-row ${r.ok===false?"has-error":""}"><div><strong>${esc(r.name)}</strong>${r.step?` <small style="color:var(--muted)">(${esc(r.step)})</small>`:""}${r.error_detail?`<div style="color:#fca5a5;font-size:11px;margin-top:3px">${esc(r.error_detail)}</div>`:""}</div><div class="button-row" style="align-items:center"><span>${Math.round(r.percent||0)}% · ${esc(r.message||"")}</span>${r.ok===false&&r.project_id?(r.failed_sid?`<button class="button small secondary" data-action="open-cut-error" data-pid="${esc(r.project_id)}" data-sid="${r.failed_sid}">${esc(r.fix_label||"Mở câu lỗi")}</button>`:`<button class="button small secondary" data-action="retry-episode" data-pid="${esc(r.project_id)}" data-job-action="${esc(j.action||"auto")}">${esc(r.fix_label||"Làm lại tập này")}</button>`):""}</div></div>`).join("")}</details>`:""}<div class="button-row" style="margin-top:15px"><button class="button small secondary" data-action="open-project" data-pid="${esc(j.project_id||j.ids?.[0]||"")}">Mở dự án ${icon("arrow")}</button>${!j.done?`<button class="button small ghost" data-action="cancel-job" data-jid="${esc(j.id)}">${icon("stop")}Dừng</button>`:(j.error||j.cancelled)&&j.legacy&&(j.project_id||j.ids?.[0])?`<button class="button small primary" data-action="resume-job" data-pid="${esc(j.project_id||j.ids?.[0]||"")}" data-job-action="${esc(j.kind||"auto")}">${icon("refresh")}Tiếp tục / Chạy lại</button>`:""}</div>${j.done&&j.files?.length?`<div class="file-list" style="margin-top:13px">${fileLinks(j.files)}</div>`:""}</article>`;}).join("")}</div>`:empty("Chưa có tác vụ","Bắt đầu lấy phụ đề, tạo giọng hoặc dựng video từ một dự án.","","","queue")}${S.logsText?`<div class="panel" style="margin-top:20px"><div class="panel-header"><h3>Log hệ thống gần nhất</h3><button class="button small ghost" data-action="load-logs">${icon("refresh")}Làm mới</button></div><pre class="log-box">${esc(S.logsText)}</pre></div>`:""}`;
  }
  async function cancelJob(id) {
    const j=S.jobs.get(id);if(!j||j.done)return;await api(j.legacy?`/api/cancel/${id}`:`/api/workbench/jobs/${id}/cancel`,"POST",{});j.message="Đang dừng an toàn…";toast("Đã gửi yêu cầu dừng.");renderRunning();if(S.screen==="queue")renderQueue();scheduleJobs(100);
  }
  async function workbenchRun(action) {
    if(!S.current)return;if(S.current._draft)throw new Error("Hãy tải video hoặc âm thanh ở bước 1. Nguồn trước.");if(runningForProject())throw new Error("Dự án đang chạy. Đợi hoàn tất hoặc dừng tác vụ trước.");
    await saveAll({quiet:true});
    if(action==="narration"&&!S.script.trim())throw new Error("Nhập lời thuyết minh ở mục Biên tập.");
    const response=await api(`/api/workbench/${S.current.id}/run`,"POST",{action,settings:runSettings(),script:S.script});trackJob(response,action);toast("Tác vụ đã bắt đầu trên PC.");
  }
  async function reviewRun(action,extra={}) {
    if(!S.current)return;if(S.current._draft)throw new Error("Hãy tải video hoặc âm thanh ở bước 1. Nguồn trước.");if(runningForProject())throw new Error("Dự án đang chạy. Đợi hoàn tất hoặc dừng trước.");
    await saveAll({quiet:true});const ids=S.mode==="series"&&["auto","script"].includes(action)?S.seriesIds:[S.current.id];if(!ids.length)throw new Error("Chọn ít nhất một tập.");
    const settings=runSettings();if(settings.writer==="manual"){settings.manual=S.script;if(["auto","script"].includes(action)&&!settings.manual.trim())throw new Error("Nhập kịch bản ở mục Biên tập.");}
    if(S.mode!=="series")settings.series_mode="independent";
    const response=await api(`/api/run/${action}`,"POST",{...settings,...extra,ids});const job=trackJob(response,action,true,ids[0]);job.ids=ids;persistJobs();toast("Tác vụ đã bắt đầu trên PC.");
  }
  async function translateSubtitles() {
    if(runningForProject())throw new Error("Chờ tác vụ của dự án hoàn tất trước khi dịch.");await saveAll({quiet:true});
    if(sourceLanguage()==="auto")throw new Error("Chọn ngôn ngữ lời gốc ở Thiết lập trước khi dịch.");
    const r=await api(`/api/workbench/${S.current.id}/translate`,"POST",{engine:S.settings.translation_engine||"m2m100",model:S.settings.translation_model||"qwen2.5vl:3b",glossary:S.settings.glossary||"",source_language:sourceLanguage(),target_language:S.settings.target_language||"vi"});trackJob(r,"translate");
  }
  async function exportSubtitles() {
    if(!S.current)return;await saveAll({quiet:true});const r=await api(`/api/workbench/${S.current.id}/subtitles/export`,"POST",{format:S.exportFormat,track:S.exportTrack,strict:S.exportStrict});
    const files=r.files||[];if(!files.length)throw new Error("Chưa có tệp xuất. Kiểm tra lại các câu phụ đề.");
    S.current._sessionFiles=[...(S.current._sessionFiles||[]),...files];if(r.qa&&S.subtitles)S.subtitles.qa=r.qa;upsertProject(S.current);toast(S.exportStrict?"Đã xuất phụ đề.":"Đã xuất bản nháp phụ đề.");S.tab="export";renderContent();
  }
  async function renderSubtitleVideo(type) {
    if(runningForProject())throw new Error("Dự án đang chạy, vui lòng chờ.");await saveAll({quiet:true});
    const r=await api(`/api/workbench/${S.current.id}/subtitles/render`,"POST",{mode:type,strict:S.exportStrict,track:S.exportTrack});trackJob(r,"subtitle_render");
  }
  function showDetails(title,content,isHtml=false) {$("detailTitle").textContent=title;if(isHtml)$("detailContent").innerHTML=content;else $("detailContent").innerHTML=`<pre>${esc(content)}</pre>`;$("detailDialog").showModal();}
  async function checkMedia() {
    const result=await api(`/api/project/${S.current.id}/media-check`);const m=result.media||result;
    const summary=`Tệp: ${m.file||S.current.original}\n`+(m.probe_error?`Lỗi đọc: ${m.probe_error}\n`:`Độ phân giải: ${m.width||"?"}x${m.height||"?"} · ${m.fps||"?"} FPS · Codec: ${m.video_codec||"?"}\nRãnh âm thanh: ${m.audio_streams??"?"}\nPhụ đề nhúng: ${m.subtitle_streams??0}\n`)+(m.health738?`Sức khỏe nguồn (738): ${m.health738.ok?"Đạt":"Có lỗi giải mã"} ${m.health738.detail||""}\n`:"");
    showDetails("Chẩn đoán nguồn & rãnh tiếng",`<p style="margin-bottom:12px;white-space:pre-line">${esc(summary)}</p><details class="advanced"><summary>Xem dữ liệu kỹ thuật (JSON)</summary><pre>${esc(JSON.stringify(m,null,2))}</pre></details>`,true);
  }
  async function importSubtitles(file) {
    if(!file||!S.current)return;if(runningForProject())throw new Error("Chờ tác vụ hiện tại hoàn tất trước khi nhập phụ đề.");await saveAll({quiet:true});
    const pid=S.current.id,track=S.subtitleImportTrack,form=new FormData();form.append("file",file);
    if(["review","series"].includes(S.mode)&&track==="source"){
      if(!file.name.toLowerCase().endsWith(".srt"))throw new Error("Phụ đề nguồn cho review cần định dạng SRT.");await api(`/api/srt/${pid}`,"POST",form);await api(`/api/workbench/${pid}/subtitles/adopt`,"POST",{track:"imported",source_language:sourceLanguage(),target_language:S.settings.target_language||"vi"});
    }else await api(`/api/workbench/${pid}/subtitles/import?track=${encodeURIComponent(track)}&source_language=${encodeURIComponent(sourceLanguage())}&target_language=${encodeURIComponent(S.settings.target_language||"vi")}${Number.isInteger(S.subtitles?.revision)?"&revision="+S.subtitles.revision:""}`,"POST",form);
    const fresh=await api(`/api/project/${pid}`);S.current={...S.current,...fresh};upsertProject(S.current);await loadSubtitles(false);if(isSubtitleMode())S.tab="editor";renderContent();toast(track==="source"?"Đã nhập lời gốc.":"Đã nhập bản dịch.");
  }
  async function addCue() {
    if(!S.subtitles)throw new Error(S.subError||"Chưa mở được dữ liệu phụ đề.");
    const duration=Number(S.current.seconds)||0;if(duration<=0)throw new Error("Nguồn chưa có thời lượng hợp lệ.");
    const start=Math.min(Math.max(0,$("sourcePlayer")?.currentTime||0),Math.max(0,duration-.1)),end=Math.min(duration,start+2);
    const id="c739_"+(globalThis.crypto?.randomUUID?crypto.randomUUID().replaceAll("-",""):Date.now().toString(36));
    S.subtitles.cues.push({id,start:Number(start.toFixed(3)),end:Number(end.toFixed(3)),source:"",text:"",reviewed:false,issues:[]});S.subtitles.cues.sort((a,b)=>a.start-b.start);S.cueFilter="all";S.cueSearch="";S.cuePage=Math.floor(S.subtitles.cues.findIndex(c=>c.id===id)/S.cuePageSize);markDirty("subtitles");renderContent();toast("Đã thêm câu tại vị trí phát. Nhập lời và kiểm tra mốc.");
  }
  function findCue(id) {return S.subtitles?.cues?.find(c=>String(c.id)===String(id));}
  async function removeCue(id) {
    const answer=await ask({title:"Xóa câu phụ đề?",message:"Câu này sẽ được bỏ khỏi bản đang sửa. Thay đổi chỉ ghi xuống dự án khi bạn lưu.",buttons:[{label:"Giữ lại",value:false},{label:"Xóa câu",value:true,style:"danger"}]});if(!answer)return;
    S.subtitles.cues=S.subtitles.cues.filter(c=>String(c.id)!==String(id));S.timeDrafts.delete(String(id)+":start");S.timeDrafts.delete(String(id)+":end");markDirty("subtitles");renderContent();
  }
  function playCue(id) {
    const cue=findCue(id),player=$("sourcePlayer");if(!cue||!player)return;player.currentTime=Number(cue.start);player._stopAt=Number(cue.end);player.play().catch(()=>toast("Bấm phát trong khung nguồn để nghe.","error"));
  }
  async function voiceSample() {
    const wrap=$("voiceSample");if(wrap)wrap.innerHTML=`<div class="inline-loading"><span class="spinner"></span>Đang tạo giọng thử trên CPU…</div>`;
    const bag=S.screen==="voice"?S.studioSettings:runSettings();
    try{const sample=(S.script.trim()||S.lines[0]||"Đây là giọng đọc của Review Studio. Cùng bắt đầu câu chuyện của bạn.").slice(0,350);const result=await api("/api/check/sample","POST",{...bag,...S.secret,sample});if(!result.file)throw new Error("Chưa có tệp giọng thử.");if($("voiceSample"))$("voiceSample").innerHTML=`<audio controls preload="metadata" src="/audio/${encodeURIComponent(result.file)}"></audio><small>${esc(result.message||"")}</small>`;}
    catch(error){if($("voiceSample"))$("voiceSample").innerHTML=`<div class="alert error">${esc(messageOf(error))}</div>`;throw error;}
  }
  async function uploadVoice(file) {
    if(!file)return;const vp=S.screen==="voice"?S.studioSettings.voice_provider:S.settings.voice_provider;const kind=vp==="vieneu_clone"?"clone":"ref",form=new FormData();form.append("file",file);const r=await api(`/api/audio?kind=${kind}`,"POST",form);S.secret.ref=r.file;if(r.transcript)S.secret.reference_text=r.transcript;if(S.screen==="voice")renderVoiceScreen();else renderContent();toast("Đã nhập mẫu giọng cho phiên này.");
  }
  async function deleteProject(pid) {
    const project=S.projects.find(p=>p.id===pid);if(!project)return;
    const answer=await ask({title:"Xóa dự án này?",message:`${project.name}\nNguồn, bản dựng và dữ liệu trong dự án sẽ bị xóa khỏi PC.`,buttons:[{label:"Giữ lại",value:false},{label:"Xóa dự án",value:true,style:"danger"}]});if(!answer)return;
    await api(`/api/project/${pid}`,"DELETE");S.projects=S.projects.filter(p=>p.id!==pid);if(S.current?.id===pid){S.current=null;S.dirty={settings:false,script:false,subtitles:false};}if(S.screen==="home")renderHome();if(S.screen==="projects")renderProjectResults();updateNav();toast("Đã xóa dự án.");
  }
  async function startInstall(target="missing",operation="install") {
    const r=await api("/api/system/install","POST",{target,operation});
    S.installJob={id:r.id,done:false,message:"Đang bắt đầu cài đặt...",logs:[]};
    renderSettings();
    if(S.installTimer)clearInterval(S.installTimer);
    S.installTimer=setInterval(async()=>{
      try{
        const st=await api(`/api/system/install/${r.id}`);
        S.installJob=st;
        if(S.screen==="settings")renderSettings();
        if(st.done){clearInterval(S.installTimer);S.installTimer=null;toast(st.ok?"Đã cài đặt xong.":"Cài đặt có lỗi, xem log bên dưới.",st.ok?"success":"error");await refresh({quiet:true});}
      }catch(_){}
    },1200);
  }
  function renderSettings() {
    const c=S.catalog.capabilities||{},cpu=c.cpu||S.init.cpu_info||{},asr=c.asr||{},ocr=c.ocr||{},ffmpeg=c.ffmpeg??S.init.tools?.ffmpeg;
    const cores=cpu.cpu_threads||cpu.logical_cores||cpu.cores||cpu.threads||"—",slots=cpu.heavy_slots||cpu.slots||"—",ram=cpu.available_ram_gib??cpu.available_gib;
    function toolRow(title,detail,ready,kind) {return `<div class="tool-row"><span class="tool-icon">${icon(kind)}</span><div class="tool-copy"><strong>${title}</strong><small>${detail}</small></div><span class="pill ${ready?"green":"amber"}">${ready?"Sẵn sàng":"Cần cài đặt"}</span></div>`;}
    const cachedModels=(asr.models||[]).filter(m=>typeof m==="string"||m.cached);const localModels=cachedModels.length?cachedModels.map(m=>typeof m==="string"?m:m.name||m.id||"").join(", "):"Chưa xác nhận model cục bộ";
    const depsItems=S.depsData?.items||[];
    $("screenSettings").innerHTML=`<div class="screen-head"><div><div class="eyebrow">HỆ THỐNG & CÔNG CỤ</div><h1 id="settingsTitle">Cài đặt & Công cụ PC</h1><p>Quản lý phần mềm xử lý trên PC, cài đặt gói còn thiếu và kết nối Android.</p></div><div class="button-row"><button class="button secondary" data-action="refresh-capabilities">${icon("refresh")}Kiểm tra lại</button></div></div><div class="settings-grid"><div class="form-stack"><div class="panel"><div class="panel-header"><h3>Tài nguyên CPU</h3><span class="pill green">Chạy trên CPU</span></div><div class="metric-grid"><div class="metric"><strong>${esc(cores)}</strong><span>Luồng CPU</span></div><div class="metric"><strong>${ram!=null?Number(ram).toFixed(1):"—"}</strong><span>GB RAM khả dụng</span></div><div class="metric"><strong>${esc(slots)}</strong><span>Tác vụ nặng cùng lúc</span></div></div><p class="settings-description">Studio tự chia luồng theo CPU và RAM của máy.</p></div><div class="panel"><div class="panel-header"><h3>Bộ xử lý & Cài đặt</h3>${icon("chip")}</div>${depsItems.length?depsItems.map(item=>toolRow(esc(item.name),esc(item.detail||item.version||""),!!item.installed,"chip")).join(""):`${toolRow("FFmpeg", "Giải mã, ghép và xuất video.",!!ffmpeg,"film")}${toolRow("faster-whisper",esc(localModels),!!asr.installed,"waveform")}${toolRow("OCR cục bộ","Đọc phụ đề nằm trên hình.",!!(ocr.installed||ocr.vse||ocr.tesseract),"subtitles")}${toolRow("M2M100 · CPU INT8",c.translation?.ready?"Dịch nội bộ offline.":"Cần cài đặt để dịch Vietsub offline.",!!c.translation?.ready,"translate")}${toolRow("Giọng đọc CPU","VieNeu / Piper.",Array.isArray(c.voices)?c.voices.some(v=>v.ready||v.installed):false,"mic")}`}<div class="button-row" style="margin-top:18px"><button class="button small primary" data-action="install-missing">${icon("download")}Cài phần còn thiếu</button><button class="button small secondary" data-action="update-all-deps">${icon("refresh")}Cập nhật tất cả</button><button class="button small ghost" data-action="dependency-details">${icon("info")}Kiểm tra chi tiết</button></div>${S.installJob?`<div style="margin-top:14px"><div class="soft-note ${S.installJob.done?(S.installJob.ok?"green":"amber"):""}">${esc(S.installJob.message||"Đang cài đặt...")}</div>${S.installJob.logs?.length?`<pre class="log-box" style="margin-top:8px">${esc(S.installJob.logs.join("\n"))}</pre>`:""}</div>`:""}</div></div><div class="form-stack"><div class="panel"><div class="panel-header"><h3>Kết nối PC & Android</h3>${icon("wifi")}</div><div class="connection-detail">Mở Studio trên PC bằng <code>run_ui.bat</code>.<br>Trên Android, dùng địa chỉ và mã đăng nhập do <code>run_android.bat</code> hiển thị (hai thiết bị chung mạng Wi-Fi).<br>Toàn bộ video và tác vụ nặng được xử lý trên PC.</div><div class="divider-line"></div><label class="inline-label"><input id="compactEditor" type="checkbox" ${S.settingsDraft.compact?"checked":""}><span>Giao diện gọn<small>Ẩn bớt chú thích dưới các ô thiết lập.</small></span></label><button class="button small secondary" data-action="save-ui">${icon("save")}Lưu thiết lập hiển thị</button></div><div class="panel"><div class="panel-header"><h3>Giao diện Classic</h3>${icon("sliders")}</div><p class="settings-description" style="margin-top:0">Bạn vẫn có thể mở giao diện Classic cũ nếu quen dùng bố cục dạng bảng.</p><a class="button small secondary" href="/classic" target="_blank" rel="noopener">Mở giao diện Classic ${icon("external")}</a></div></div></div>`;
  }
  async function refresh({quiet=false}={}) {
    if(S.screen==="workspace"&&hasDirty()&&!quiet){toast("Còn thay đổi chưa lưu. Lưu dự án trước khi tải lại.","error");return;}
    const results=await Promise.allSettled([api("/api/init"),api("/api/workflows"),api("/api/workbench/jobs"),api("/api/system/deps")]);
    if(results[0].status==="rejected"){setConnected(false);throw results[0].reason;}
    S.init=results[0].value;S.projects=Array.isArray(S.init.projects)?S.init.projects:[];if(results[1].status==="fulfilled")S.catalog=results[1].value;
    else if(!quiet)toast("Chưa nạp được danh mục công cụ mới. Kiểm tra bạn đang chạy server 7.40.","error");
    if(results[3].status==="fulfilled")S.depsData=results[3].value;
    setConnected(true);$("versionLabel").textContent=S.catalog.version||S.init.version||"7.40";const cpu=S.catalog.capabilities?.cpu||S.init.cpu_info||{};$("sidebarCpu").textContent=(cpu.cpu_threads||cpu.threads||cpu.cores||cpu.logical_cores)?`${cpu.cpu_threads||cpu.threads||cpu.cores||cpu.logical_cores} luồng · ${cpu.heavy_slots||cpu.slots||1} tác vụ nặng`:"Xử lý cục bộ trên PC";
    for(const raw of S.init.running||[]){if(!S.jobs.has(raw.id)){const j=normalizeJob(raw,{legacy:true,kind:raw.action,project_id:raw.ids?.[0],job_url:`/api/job/${raw.id}`,name:S.projects.find(p=>p.id===raw.ids?.[0])?.name});S.jobs.set(j.id,j);}}
    if(results[2].status==="fulfilled"){for(const raw of results[2].value.jobs||[]){const j=normalizeJob(raw,{...(S.jobs.get(raw.id)||{}),legacy:false,job_url:`/api/workbench/jobs/${raw.id}`,name:S.projects.find(p=>p.id===raw.project_id)?.name});S.jobs.set(j.id,j);}}
    if(S.current){const p=S.projects.find(p=>p.id===S.current.id);if(p)S.current={...S.current,...p};}
    if(S.screen==="home")renderHome();if(S.screen==="projects")renderProjects();if(S.screen==="voice")renderVoiceScreen();if(S.screen==="ai")renderAiScreen();if(S.screen==="queue")renderQueue();if(S.screen==="settings")renderSettings();updateNav();if(Array.from(S.jobs.values()).some(j=>!j.done))scheduleJobs(100);$("globalError").hidden=true;
  }
  async function primaryAction() {
    if(S.tab==="source"){S.tab="setup";renderContent();return;}
    if(S.tab==="setup"){if(isSubtitleMode()){await workbenchRun("extract");S.tab="editor";}else S.tab="editor";renderContent();return;}
    if(S.tab==="editor"){if(isSubtitleMode()||(S.mode!=="narration"&&S.editorSubtab==="timeline"&&S.current?.cuts?.length&&S.current.cuts.every(c=>c.approved))){S.tab="export";persistNav();renderContent();}else if(S.mode==="narration")await workbenchRun("narration");else await reviewRun("voice");return;}
    if(isSubtitleMode())await exportSubtitles();else if(S.mode==="narration")await workbenchRun("narration_video");else await reviewRun("auto");
  }
  async function handleAction(button) {
    const action=button.dataset.action;
    switch(action){
      case "new":openCreate();break;
      case "new-mode":await openDraftWorkspace(button.dataset.mode);break;
      case "dropzone-pick":{
        if(S.uploading)break;
        S.createMode=S.mode;
        $("mediaInput").multiple=S.mode==="series";
        $("mediaInput").accept=S.mode==="transcribe"?"video/*,audio/*,.mkv,.avi,.m4v,.flac,.wav,.mp3,.m4a,.aac,.ogg":"video/*,.mkv,.avi,.m4v";
        $("mediaInput").click();
        break;
      }
      case "add-series":{if(S.seriesIds.length>=20)throw new Error("Nhóm này đã có 20 tập. Tạo nhóm mới để thêm tập.");await saveAll({quiet:true});const context={ids:[...S.seriesIds],settings:cleanSettings(),currentId:S.current.id};openCreate("series");S.addSeriesContext=context;break;}
      case "select-create-mode":S.createMode=button.dataset.mode;renderCreate();break;
      case "choose-media":$("mediaInput").multiple=S.createMode==="series";$("mediaInput").accept=S.createMode==="transcribe"?"video/*,audio/*,.mkv,.avi,.m4v,.flac,.wav,.mp3,.m4a,.aac,.ogg":"video/*,.mkv,.avi,.m4v";$("mediaInput").click();break;
      case "replace-source":$("replaceMediaInput").click();break;
      case "refresh":await refresh();break;
      case "open-project":if(button.dataset.pid)await openProject(button.dataset.pid);break;
      case "delete-project":await deleteProject(button.dataset.pid);break;
      case "project-filter":S.filter=button.dataset.value;all(".filter-chip").forEach(el=>{el.classList.toggle("active",el.dataset.value===S.filter);el.setAttribute("aria-pressed",String(el.dataset.value===S.filter));});renderProjectResults();break;
      case "tab":S.tab=button.dataset.tab;renderContent();break;
      case "editor-subtab":S.editorSubtab=button.dataset.subtab;persistNav();renderContent();break;
      case "open-editor-script":S.tab="editor";S.editorSubtab="script";persistNav();renderContent();break;
      case "open-editor-timeline":S.tab="editor";S.editorSubtab="timeline";persistNav();renderContent();break;
      case "save-all":await saveAll();break;
      case "primary":await primaryAction();break;
      case "extract":await workbenchRun("extract");break;
      case "srt-to-script":{
        const cues=S.subtitles?.cues||[];if(!cues.length)throw new Error("Chưa có SRT chuẩn để chép sang lời dẫn.");
        S.script=cues.map(c=>(c.text||c.source||"").trim()).filter(Boolean).join("\n");
        markDirty("script");renderContent();toast(`Đã đưa ${cues.length} câu SRT vào lời dẫn.`);
        break;
      }
      case "translate":await translateSubtitles();break;
      case "export-subtitles":await exportSubtitles();break;
      case "render-soft":await renderSubtitleVideo("soft");break;
      case "render-burn":await renderSubtitleVideo("burn");break;
      case "narration":await workbenchRun("narration");break;
      case "narration-srt":await workbenchRun("narration_srt");break;
      case "narration-video":await workbenchRun("narration_video");break;
      case "review-script":await reviewRun("script");break;
      case "review-saved":await reviewRun("review_saved");break;
      case "review-voice":await reviewRun("voice");break;
      case "review-auto":await reviewRun("auto");break;
      case "run-all":{
        if(S.mode==="transcribe")await workbenchRun("extract");
        else if(S.mode==="vietsub"){
          if(S.subtitles?.cues?.length){await translateSubtitles();}
          else{await workbenchRun("extract");toast("Đang lấy lời gốc, xong sẽ chuyển sang dịch/xuất.");}
        }
        else if(S.mode==="narration")await workbenchRun("narration_video");
        else await reviewRun("auto");
        break;
      }
      case "review-export":await reviewRun("export");break;
      case "intro740":
        if((S.subtitles?.cues?.length||0)<=15)throw new Error("Cần hơn 15 câu để áp dụng.");
        S.srtQuickFilter="kept";Object.assign(S.settings,{clean740:true,skip:"auto",head740:15,head_owner740:S.current.id});markDirty();await saveAll({quiet:true});await loadSubtitles();toast("Đã đặt 15 câu đầu là trailer cho tập này.");break;
      case "check740":{
        await saveAll({quiet:true});await loadSubtitles(false);
        const data=await api(`/api/workbench/${S.current.id}/clean740`,"POST",cleanSettings());
        renderContent();const out=$("filtered740");if(out)out.innerHTML=`<strong>Còn ${data.kept} câu · ${data.warnings} cảnh báo</strong>${fileLinks(data.files)}`;break;}
      case "plan740":{
        Object.assign(S.settings,{series_mode:"full",duration:Number(button.dataset.min),durMode:"manual",fast740:true,clean740:true,music740:true,skip:"auto",plan740:"route",metadata:true,vision:true,edit_profile:"lucia_story_v1",grounded:true,local_vision_policy:"auto",review_policy:"automatic"});
        markDirty();renderContent();toast("Đã áp dụng lộ trình trọn bộ. Kiểm tra thứ tự tập trước khi chạy.");break;}
      case "publish740":
      case "youtube-pack":{
        if(S.mode!=="series"||S.settings.series_mode==="independent"){await reviewRun("youtube");break;}
        await saveAll({quiet:true});const id=S.seriesIds[0];if(!id)throw new Error("Chọn tập đầu của bộ đã dựng.");
        const data=await api(`/api/workbench/${id}/publish740`,"POST",cleanSettings());
        upsertProject(data.project);if(S.current.id===id)S.current=data.project;else S.current._sessionFiles=data.files;
        S.tab="export";renderContent();toast("Đã cập nhật gói YouTube riêng. Video giữ nguyên.");break;}
      case "export-capcut":{await saveAll({quiet:true});const r=await api(`/api/project/${S.current.id}/export-capcut`,"POST",{});if(r.url){S.current._sessionFiles=[...(S.current._sessionFiles||[]),{name:r.file||"capcut_draft.zip",url:r.url}];renderContent();}toast("Đã xuất nháp CapCut.");break;}
      case "apply-preset":{const p=PRESETS[button.dataset.preset];if(!p)break;Object.assign(S.settings,p);delete S.settings.label;markDirty();renderContent();toast("Đã áp dụng cấu hình: "+p.label);break;}
      case "approve-script-line":{const sid=Number(button.dataset.sid);const ta=document.querySelector(`[data-review-text="${sid}"]`);const r=await api(`/api/project/${S.current.id}/approve-script-line`,"POST",{sid,text:ta?ta.value:undefined});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;renderContent();toast(r.message||"Đã duyệt câu.");break;}
      case "approve-all-script-lines":{const r=await api(`/api/project/${S.current.id}/approve-script-line`,"POST",{approve_all:true});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;renderContent();toast(r.message||"Đã duyệt tất cả câu.");break;}
      case "regen-script-line":{const sid=Number(button.dataset.sid);const ta=document.querySelector(`[data-review-text="${sid}"]`);const r=await api(`/api/project/${S.current.id}/regen-script-line`,"POST",{sid,text:ta?ta.value:undefined,writer_options:runSettings()});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;renderContent();toast(r.message||"AI đã viết lại câu.");break;}
      case "approve-cut":{const sid=Number(button.dataset.sid);const cinEl=document.querySelector(`[data-cut-in="${sid}"]`),coutEl=document.querySelector(`[data-cut-out="${sid}"]`);const r=await api(`/api/project/${S.current.id}/approve-cut`,"POST",{sid,cin:cinEl?Number(cinEl.value):undefined,cout:coutEl?Number(coutEl.value):undefined});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};const allOk=fresh.cuts?.length&&fresh.cuts.every(c=>c.approved);if(allOk){S.tab="export";persistNav();}renderContent();toast(allOk?"Đã duyệt xong toàn bộ · chuyển sang Bước 4: Xuất.":(r.message||"Đã duyệt đoạn."));break;}
      case "delete-script-line":{const sid=Number(button.dataset.sid);const r=await api(`/api/project/${S.current.id}/delete-script-line`,"POST",{sid});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;renderContent();toast(r.message||`Đã xóa câu #${sid}.`);break;}
      case "delete-cut":{const sid=Number(button.dataset.sid);const r=await api(`/api/project/${S.current.id}/delete-cut`,"POST",{sid});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;renderContent();toast(r.message||`Đã xóa đoạn #${sid}.`);break;}
      case "more740":S.quickLimit740=(S.quickLimit740||60)+60;renderContent();break;
      case "srt-quick-filter":{S.quickLimit740=60;S.srtQuickFilter=button.dataset.filter||"edges";renderContent();break;}
      case "quick-remove-cue":{const ql=document.querySelector(".srt-quick-list")?.scrollTop||0,wy=window.scrollY;S.quickSelected?.delete(String(button.dataset.cueId));await removeCue(button.dataset.cueId);renderContent();const ql2=document.querySelector(".srt-quick-list");if(ql2)ql2.scrollTop=ql;window.scrollTo(0,wy);break;}
      case "quick-select-visible":{const cues=S.subtitles?.cues||[];const sel=S.quickSelected||(S.quickSelected=new Set());for(const {c} of quickSrtList(cues,S.srtQuickFilter||"edges"))sel.add(String(c.id));renderContent();break;}
      case "quick-clear-select":{S.quickSelected?.clear();renderContent();break;}
      case "quick-remove-selected":{const sel=S.quickSelected;if(!sel?.size||!S.subtitles?.cues)break;const n=sel.size;if(["series","review"].includes(S.mode)&&n<=150&&n<S.subtitles.cues.length&&S.subtitles.cues.slice(0,n).every(c=>sel.has(String(c.id)))){
        Object.assign(S.settings,{head740:n,clean740:true,skip:"auto",head_owner740:S.current.id});sel.clear();S.srtQuickFilter="kept";markDirty();await saveAll({quiet:true});await loadSubtitles();toast("Đã loại cả hình và lời của "+n+" câu đầu khỏi bản dựng.");break;}
        S.subtitles.cues=S.subtitles.cues.filter(c=>!sel.has(String(c.id)));sel.clear();markDirty("subtitles");renderContent();toast(`Đã xóa ${n} câu SRT. Bấm Lưu SRT đã chỉnh để lưu.`);break;}
      case "quick-remove-flagged":{if(!S.subtitles?.cues)break;const total=S.subtitles.cues.length;const before=S.subtitles.cues.length;S.subtitles.cues=S.subtitles.cues.filter((c,i)=>!isTrailerCue(c,i,total));S.quickSelected?.clear();markDirty("subtitles");renderContent();toast(`Đã xóa ${before-S.subtitles.cues.length} câu nghi trailer/credit. Bấm Lưu SRT đã chỉnh để lưu.`);break;}
      case "quick-remove-from-here":{const idx=Number(button.dataset.cueIndex);if(!S.subtitles?.cues||idx<=0)break;const dropped=S.subtitles.cues.length-idx;S.subtitles.cues=S.subtitles.cues.slice(0,idx);S.quickSelected?.clear();markDirty("subtitles");renderContent();toast(`Đã cắt bỏ ${dropped} câu từ #${idx+1} đến cuối. Bấm Lưu SRT đã chỉnh để lưu.`);break;}
      case "script-select-flagged":{const wy=window.scrollY;const sel=S.scriptSelected||(S.scriptSelected=new Set());S.lines.forEach((t,i)=>{if(isScriptCreditLine(t,i,S.lines.length))sel.add(i);});renderContent();window.scrollTo(0,wy);break;}
      case "script-clear-select":{const wy=window.scrollY;S.scriptSelected?.clear();renderContent();window.scrollTo(0,wy);break;}
      case "script-remove-line":{const idx=Number(button.dataset.lineIndex);if(S.lines.length<=1){toast("Kịch bản cần giữ lại ít nhất 1 đoạn.","error");break;}const wy=window.scrollY;S.lines.splice(idx,1);S.scriptSelected?.clear();markDirty("script");renderContent();window.scrollTo(0,wy);toast(`Đã xóa đoạn #${idx+1}. Bấm Lưu tất cả để ghi xuống dự án.`);break;}
      case "script-remove-from-here":{const idx=Number(button.dataset.lineIndex);if(idx<=0||idx>=S.lines.length){toast("Cần giữ lại ít nhất đoạn đầu tiên.","error");break;}const wy=window.scrollY;const dropped=S.lines.length-idx;S.lines=S.lines.slice(0,idx);S.scriptSelected?.clear();markDirty("script");renderContent();window.scrollTo(0,wy);toast(`Đã cắt bỏ ${dropped} đoạn từ #${idx+1} đến cuối. Bấm Lưu tất cả để ghi xuống dự án.`);break;}
      case "script-remove-selected":{const sel=S.scriptSelected;if(!sel?.size)break;const kept=S.lines.filter((_,i)=>!sel.has(i));if(!kept.length){toast("Kịch bản cần giữ lại ít nhất 1 đoạn.","error");break;}const wy=window.scrollY;const n=S.lines.length-kept.length;S.lines=kept;sel.clear();markDirty("script");renderContent();window.scrollTo(0,wy);toast(`Đã xóa ${n} đoạn đã chọn. Bấm Lưu tất cả để ghi xuống dự án.`);break;}
      case "script-remove-flagged":{const total=S.lines.length,kept=S.lines.filter((t,i)=>!isScriptCreditLine(t,i,total));if(!kept.length){toast("Kịch bản cần giữ lại ít nhất 1 đoạn.","error");break;}const wy=window.scrollY;const n=total-kept.length;S.lines=kept;S.scriptSelected?.clear();markDirty("script");renderContent();window.scrollTo(0,wy);toast(`Đã xóa ${n} đoạn nghi credit/trailer. Bấm Lưu tất cả để ghi xuống dự án.`);break;}
      case "select-flagged-cuts":{const sel=S.cutSelected||(S.cutSelected=new Set());for(const c of (S.current?.cuts||[]))if(!c.approved)sel.add(Number(c.sentence_id));renderContent();break;}
      case "delete-selected-cuts":{const sids=Array.from(S.cutSelected||[]);if(!sids.length)break;const r=await api(`/api/project/${S.current.id}/delete-cuts`,"POST",{sids});S.cutSelected.clear();const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;renderContent();toast(r.message||`Đã xóa ${sids.length} đoạn.`);break;}
      case "open-cut-error":{await openProject(button.dataset.pid,true);focusCutByError(`Câu ${button.dataset.sid}`);break;}
      case "retry-episode":{const pid=button.dataset.pid,act=button.dataset.jobAction||"auto";await openProject(pid,true);await reviewRun(act);break;}
      case "resume-job":{const pid=button.dataset.pid,act=button.dataset.jobAction||"auto";await openProject(pid,true);await reviewRun(act,{resume:true});break;}
      case "resume-project-recovery":{const rec=S.current?.recovery;await reviewRun(rec?.action||"script",{resume:true});break;}
      case "approve-all-cuts":{const r=await api(`/api/project/${S.current.id}/approve-all`,"POST",{});const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};S.lines=fresh.lines||S.lines;S.tab="export";persistNav();renderContent();toast(r.message||"Đã duyệt tất cả cảnh · đã chuyển sang Bước 4: Xuất.");break;}
      case "preview-cut":await reviewRun("cut",{sid:Number(button.dataset.sid)});break;
      case "regen-cut":{const sid=Number(button.dataset.sid);const ta=document.querySelector(`[data-cut-text="${sid}"]`);await reviewRun("regen_cut",{sid,line:ta?ta.value.trim():undefined});break;}
      case "revoice-cut":{const sid=Number(button.dataset.sid);const ta=document.querySelector(`[data-cut-text="${sid}"]`);await reviewRun("revoice",{sid,line:ta?ta.value.trim():undefined});break;}
      case "regen-all-flagged":await reviewRun("regen_all_flagged");break;
      case "audit-voice":await reviewRun("audit");break;
      case "segment-voice":S.segmentVoiceSid=Number(button.dataset.sid);$("segmentVoiceInput").click();break;
      case "approve-all-cues":{if(!S.subtitles?.cues?.length)break;for(const c of S.subtitles.cues)c.reviewed=true;markDirty("subtitles");renderContent();toast("Đã đánh dấu duyệt tất cả câu phụ đề. Bấm Lưu để ghi xuống dự án.");break;}
      case "media-check":await checkMedia();break;
      case "project-details":showDetails("Nguồn dự án",`${S.current.original}\n${duration(S.current.seconds)} · ${S.current.size||S.current.media_kind||"Video"}\n${S.current.stage||"Đã nhập"}`);break;
      case "switch-mode":showDetails("Chọn quy trình cho nguồn này",`<div class="create-modes">${Object.values(MODES).filter(d=>S.current.media_kind!=="audio"||d.id==="transcribe").map(d=>`<button class="create-choice mode-${d.id} ${S.mode===d.id?"selected":""}" data-action="apply-workflow" data-mode="${d.id}"><span class="mode-icon">${icon(d.icon)}</span><span class="choice-text"><strong>${d.title}</strong><small>${d.description}</small></span>${S.mode===d.id?icon("check"):icon("chevron")}</button>`).join("")}</div>`,true);break;
      case "apply-workflow":{const selected=button.dataset.mode;if(selected===S.mode){$("detailDialog").close();break;}await saveAll({quiet:true});const pid=S.current.id;await api(`/api/project/${pid}/workflow`,"POST",{workflow:selected,settings:{}});$("detailDialog").close();await openProject(pid,true);toast("Đã chuyển quy trình. Thiết lập cũ vẫn được giữ riêng.");break;}
      case "import-subtitles":S.subtitleImportTrack=button.dataset.track||"source";$("subtitleInput").accept=["review","series"].includes(S.mode)&&S.subtitleImportTrack==="source"?".srt":".srt,.vtt,.ass,.ssa";$("subtitleInput").click();break;
      case "reload-subtitles":if(S.dirty.subtitles){const answer=await ask({title:"Tải lại phụ đề đã lưu?",message:"Các sửa đổi phụ đề chưa lưu sẽ bị bỏ.",buttons:[{label:"Ở lại",value:false},{label:"Tải lại",value:true,style:"primary"}]});if(!answer)break;}await loadSubtitles();break;
      case "add-cue":await addCue();break;
      case "remove-cue":await removeCue(button.dataset.cueId);break;
      case "play-cue":playCue(button.dataset.cueId);break;
      case "cue-prev":S.cuePage--;renderCues();$("cueList")?.scrollIntoView({block:"start",behavior:"smooth"});break;
      case "cue-next":S.cuePage++;renderCues();$("cueList")?.scrollIntoView({block:"start",behavior:"smooth"});break;
      case "preview-fullscreen":{const el=$("sourcePlayer");if(el?.requestFullscreen)await el.requestFullscreen();else if(el?.webkitEnterFullscreen)el.webkitEnterFullscreen();break;}
      case "show-queue":await navigate("queue");break;
      case "cancel-job":await cancelJob(button.dataset.jid);break;
      case "refresh-jobs":await pollJobs();break;
      case "load-logs":{const r=await api(S.current?`/api/project/${S.current.id}/logs`:"/api/logs");S.logsText=(r.logs||r.lines||[]).join("\n")||r.text||JSON.stringify(r,null,2);renderQueue();break;}
      case "refresh-capabilities":await refresh();break;
      case "install-missing":await startInstall("missing","install");break;
      case "update-all-deps":await startInstall("all","update");break;
      case "dependency-details":{const r=await api("/api/system/deps");S.depsData=r;renderSettings();showDetails("Tình trạng công cụ chi tiết",JSON.stringify(r,null,2));break;}
      case "voice-sample":await voiceSample();break;
      case "upload-voice":$("voiceInput").click();break;
      case "upload-music":$("musicInput").click();break;
      case "save-default-voice":{const bag=S.screen==="voice"?S.studioSettings:S.settings;const r=await api("/api/default-voice","POST",{ref:S.secret.ref,reference_text:S.secret.reference_text,consent:S.secret.consent,voice_provider:bag.voice_provider,voice_model:bag.voice_model});toast(r.message||"Đã lưu giọng mẫu làm mặc định.");break;}
      case "delete-default-voice":{const r=await api("/api/default-voice","DELETE");toast(r.message||"Đã xóa giọng mẫu mặc định.");break;}
      case "check-voicebox":{const r=await api("/api/voicebox/profiles","POST",{});if(r.ok){S.vb743=r.voices||[];if(S.screen==="voice")renderVoiceScreen();}if($("voiceboxStatus"))$("voiceboxStatus").textContent=r.ok?`Voicebox sẵn sàng (${(r.voices||[]).length} giọng): ${(r.voices||[]).map(label743).join(" | ")||"Chưa có profile"}`:`Voicebox chưa chạy: ${r.error||"Kiểm tra cài đặt"}`;break;}
      case "apply-studio-voice":{if(!S.current)break;for(const k of ["voice_provider","voice_model","voice","speed","pause","audio"])S.settings[k]=S.studioSettings[k];markDirty();toast("Đã áp dụng giọng đọc cho dự án đang mở.");break;}
      case "apply-studio-ai":{if(!S.current)break;for(const k of ["writer","model","billing_mode","local_vision_policy","local_vision_model","ai_rpm","tts_rpm","retries","worker_count"])S.settings[k]=S.studioSettings[k];markDirty();toast("Đã áp dụng cấu hình AI cho dự án đang mở.");break;}
      case "check-writer":{const bag=S.screen==="ai"?S.studioSettings:runSettings();const r=await api("/api/check/writer","POST",{...bag,...S.secret});toast(r.message||"Kết nối AI thành công.");break;}
      case "load-models":{const bag=S.screen==="ai"?S.studioSettings:runSettings();const r=await api("/api/check/models","POST",{...bag,...S.secret});if(Array.isArray(r.models)){S.discoveredModels[bag.writer]=r.models;if(S.screen==="ai")renderAiScreen();else renderContent();toast(`Đã nạp ${r.models.length} model cho ${bag.writer}.`);}else toast(r.message||"Đã kiểm tra danh sách model.");break;}
      case "check-local-vision":{const bag=S.screen==="ai"?S.studioSettings:runSettings();const r=await api("/api/check/local_vision","POST",{...bag,...S.secret});if($("localVisionStatus"))$("localVisionStatus").textContent=r.message||JSON.stringify(r);toast(r.message||"Đã kiểm tra Ollama cục bộ.");break;}
      case "episode-up":case "episode-down":{const i=S.seriesIds.indexOf(button.dataset.pid),n=i+(action==="episode-up"?-1:1);if(i>=0&&n>=0&&n<S.seriesIds.length){[S.seriesIds[i],S.seriesIds[n]]=[S.seriesIds[n],S.seriesIds[i]];markDirty();renderContent();}break;}
      case "save-ui":S.settingsDraft.compact=!!$("compactEditor")?.checked;try{localStorage.setItem("reviewstudio739_ui",JSON.stringify(S.settingsDraft));}catch(_){throw new Error("Trình duyệt không cho lưu thiết lập giao diện.");}document.body.classList.toggle("compact-editor",S.settingsDraft.compact);toast("Đã lưu giao diện trên thiết bị này.");break;
    }
  }
  document.addEventListener("click",async(event)=>{
    const nav=event.target.closest("[data-screen]");if(nav){event.preventDefault();try{await navigate(nav.dataset.screen);}catch(error){fail(error);}return;}
    const button=event.target.closest("[data-action]");if(!button||button.disabled)return;event.preventDefault();
    if(button.dataset.busy)return;
    const asyncActions=new Set(["save-all","primary","extract","translate","export-subtitles","render-soft","render-burn","narration","narration-srt","narration-video","review-script","review-saved","review-voice","review-auto","run-all","review-export","youtube-pack","export-capcut","approve-script-line","approve-all-script-lines","regen-script-line","approve-cut","approve-all-cuts","preview-cut","regen-cut","revoice-cut","regen-all-flagged","audit-voice","voice-sample","save-default-voice","delete-default-voice","check-voicebox","check-writer","load-models","check-local-vision","media-check","dependency-details","refresh-capabilities","install-missing","update-all-deps","load-logs"]);
    if(asyncActions.has(button.dataset.action)){button.dataset.busy="1";button.disabled=true;button.classList.add("is-loading");}
    try{await handleAction(button);}catch(error){fail(error);}finally{delete button.dataset.busy;if(button.isConnected){button.disabled=false;button.classList.remove("is-loading");}syncButtonLoading();updateDock();}
  });
  document.addEventListener("input",(event)=>{
    const node=event.target;
    if(node.id==="projectSearch"){S.search=node.value;renderProjectResults();return;}
    if(node.id==="cueSearch"){S.cueSearch=node.value;S.cuePage=0;renderCues();return;}
    if(node.id==="scriptText"){S.script=node.value;markDirty("script");if($("scriptWordCount"))$("scriptWordCount").textContent=`${wordCount(S.script)} từ`;return;}
    if(node.dataset.scriptLine!==undefined){S.lines[Number(node.dataset.scriptLine)]=node.value;markDirty("script");return;}
    if(node.dataset.quickSelect!==undefined){const sel=S.quickSelected||(S.quickSelected=new Set());if(node.checked)sel.add(String(node.dataset.quickSelect));else sel.delete(String(node.dataset.quickSelect));const ql=document.querySelector(".srt-quick-list")?.scrollTop||0,wy=window.scrollY;renderContent();const ql2=document.querySelector(".srt-quick-list");if(ql2)ql2.scrollTop=ql;window.scrollTo(0,wy);return;}
    if(node.dataset.scriptSelect!==undefined){const sel=S.scriptSelected||(S.scriptSelected=new Set());const idx=Number(node.dataset.scriptSelect);if(node.checked)sel.add(idx);else sel.delete(idx);const wy=window.scrollY;renderContent();window.scrollTo(0,wy);return;}
    if(node.dataset.cutSelect!==undefined){const sel=S.cutSelected||(S.cutSelected=new Set());const sid=Number(node.dataset.cutSelect);if(node.checked)sel.add(sid);else sel.delete(sid);const wy=window.scrollY;renderContent();window.scrollTo(0,wy);return;}
    if(node.dataset.quickCue!==undefined){const c=(S.subtitles?.cues||[]).find(x=>String(x.id)===String(node.dataset.quickCue));if(c){c.source=node.value;markDirty("subtitles");}return;}
    if(node.dataset.secret){const key=node.dataset.secret;S.secret[key]=node.type==="checkbox"?node.checked:node.value;if(key==="writer_key"){S.secret.free_project_confirmed=false;const confirmed=document.querySelector('[data-secret="free_project_confirmed"]');if(confirmed)confirmed.checked=false;}if(["writer_key","free_project_confirmed"].includes(key)){const w=S.screen==="ai"?S.studioSettings.writer:S.settings.writer;S.writerSecrets[w]={writer_key:S.secret.writer_key||"",free_project_confirmed:!!S.secret.free_project_confirmed};}return;}
    if(node.dataset.studioSetting){
      const key=node.dataset.studioSetting,value=node.type==="checkbox"?node.checked:["range","number"].includes(node.type)?Number(node.value):node.value;S.studioSettings[key]=value;
      if(node.type==="range"&&$("output-studio-"+key))$("output-studio-"+key).textContent=`${value}${key==="speed"?"×":key==="pause"?" ms":key==="music_volume"?"%":""}`;
      return;
    }
    if(node.dataset.setting){
      const key=node.dataset.setting,value=node.type==="checkbox"?node.checked:["range","number"].includes(node.type)?Number(node.value):node.value;S.settings[key]=value;if(key==="head740")S.settings.head_owner740=S.current.id;
      if(key==="source_language")S.settings.dialogue_lang=value;
      if(node.type==="range"&&$("output-settings-"+key))$("output-settings-"+key).textContent=`${value}${key==="speed"?"×":key==="pause"?" ms":key==="music_volume"?"%":""}`;
      markDirty();return;
    }
    if(node.dataset.cueField){
      const cue=findCue(node.dataset.cueId),field=node.dataset.cueField;if(!cue)return;
      if(["start","end"].includes(field)){
        const time=parseTime(node.value);const valid=Number.isFinite(time)&&time>=0&&time<=Number(S.current.seconds)+.05;node.classList.toggle("invalid",!valid);node.setAttribute("aria-invalid",String(!valid));const draftKey=String(cue.id)+":"+field;if(valid){cue[field]=time;S.timeDrafts.delete(draftKey);}else S.timeDrafts.set(draftKey,node.value);
      }else if(field==="reviewed")cue.reviewed=node.checked;else cue[field]=node.value;
      if(field!=="reviewed")cue.reviewed=false;const card=node.closest(".cue");card?.classList.toggle("reviewed",!!cue.reviewed);const checkbox=card?.querySelector('[data-cue-field="reviewed"]');if(checkbox)checkbox.checked=!!cue.reviewed;
      markDirty("subtitles");if($("qaStrip"))$("qaStrip").innerHTML=qaStrip();updatePlayback();return;
    }
  });
  document.addEventListener("change",(event)=>{
    const node=event.target;
    if(node.id==="cueFilter"){S.cueFilter=node.value;S.cuePage=0;renderCues();return;}
    if(node.id==="exportTrack"){S.exportTrack=node.value;renderContent();return;}
    if(node.id==="exportFormat"){S.exportFormat=node.value;renderContent();return;}
    if(node.id==="exportStrict"){S.exportStrict=node.value==="true";renderContent();return;}
    if(node.dataset.episode){const pid=node.dataset.episode;if(node.checked&&!S.seriesIds.includes(pid)){if(S.seriesIds.length>=20){node.checked=false;toast("Tối đa 20 tập trong một lượt.","error");return;}S.seriesIds.push(pid);}else if(!node.checked)S.seriesIds=S.seriesIds.filter(x=>x!==pid);markDirty();renderContent();return;}
    if(node.dataset.studioSetting){
      const key=node.dataset.studioSetting;
      if(key==="voice_provider"){const models=S.init.voices?.[S.studioSettings.voice_provider]?.models||{};S.studioSettings.voice_model=Object.keys(models)[0]||"";S.studioSettings.voice=models[S.studioSettings.voice_model]?.[0]||"";renderVoiceScreen();}
      if(key==="voice_model"){S.studioSettings.voice=S.init.voices?.[S.studioSettings.voice_provider]?.models?.[S.studioSettings.voice_model]?.[0]||"";renderVoiceScreen();}
      if(key==="writer"){S.studioSettings.model=S.init.writers?.[S.studioSettings.writer]?.models?.[0]||"auto";renderAiScreen();}
      if(key==="billing_mode")renderAiScreen();
      return;
    }
    if(node.dataset.setting){
      const key=node.dataset.setting;
      if(key==="voice_provider"){const models=S.init.voices?.[S.settings.voice_provider]?.models||{};S.settings.voice_model=Object.keys(models)[0]||"";S.settings.voice=models[S.settings.voice_model]?.[0]||"";renderContent();}
      if(key==="voice_model"){S.settings.voice=S.init.voices?.[S.settings.voice_provider]?.models?.[S.settings.voice_model]?.[0]||"";renderContent();}
      if(key==="writer"){S.settings.model=S.init.writers?.[S.settings.writer]?.models?.[0]||"auto";const secret=S.writerSecrets[S.settings.writer]||{};S.secret.writer_key=secret.writer_key||"";S.secret.free_project_confirmed=!!secret.free_project_confirmed;renderContent();}
      if(key==="durMode"){if(S.settings.durMode==="auto")S.settings.duration=0;else if(!Number(S.settings.duration))S.settings.duration=5;renderContent();}if(key==="billing_mode"||key==="translation_engine"||key==="crop"||key==="skip"||key==="series_mode"||key==="duration")renderContent();
    }
    if(["start","end"].includes(node.dataset.cueField)&&!node.classList.contains("invalid")){const cue=findCue(node.dataset.cueId);if(cue)node.value=clock(cue[node.dataset.cueField],true);}
  });
  $("mediaInput").addEventListener("change",()=>{uploadMedia($("mediaInput").files).catch(fail);});
  $("replaceMediaInput").addEventListener("change",()=>{replaceSourceMedia($("replaceMediaInput").files[0]).catch(fail);});
  $("subtitleInput").addEventListener("change",async()=>{try{await importSubtitles($("subtitleInput").files[0]);}catch(error){fail(error);}finally{$("subtitleInput").value="";}});
  $("voiceInput").addEventListener("change",async()=>{try{await uploadVoice($("voiceInput").files[0]);}catch(error){fail(error);}finally{$("voiceInput").value="";}});
  $("segmentVoiceInput").addEventListener("change",async()=>{const f=$("segmentVoiceInput").files[0];if(!f||!S.current||!S.segmentVoiceSid)return;try{const form=new FormData();form.append("file",f);const r=await api(`/api/project/${S.current.id}/segment-voice?sid=${S.segmentVoiceSid}`,"POST",form);const fresh=await api(`/api/project/${S.current.id}`);S.current={...S.current,...fresh};renderContent();toast(r.message||"Đã thay giọng cho đoạn này.");}catch(error){fail(error);}finally{$("segmentVoiceInput").value="";S.segmentVoiceSid=null;}});
  $("musicInput").addEventListener("change",async()=>{const f=$("musicInput").files[0];if(!f)return;try{const form=new FormData();form.append("file",f);const r=await api("/api/audio?kind=music","POST",form);S.settings.music=r.file;markDirty();renderContent();toast("Đã tải lên nhạc nền.");}catch(error){fail(error);}finally{$("musicInput").value="";}});
  $("createDialog").addEventListener("cancel",event=>{if(S.uploading)event.preventDefault();});
  window.addEventListener("beforeunload",event=>{if(hasDirty()||S.uploading||S.saving){event.preventDefault();event.returnValue="";}});
  window.addEventListener("keydown",event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="s"&&S.current&&S.screen==="workspace"){event.preventDefault();saveAll().catch(fail);}});
  document.addEventListener("dragover",(event)=>{const dz=event.target.closest("#sourceDropzone");if(!dz)return;event.preventDefault();dz.classList.add("dragover");});
  document.addEventListener("dragleave",(event)=>{const dz=event.target.closest("#sourceDropzone");if(!dz)return;dz.classList.remove("dragover");});
  document.addEventListener("drop",(event)=>{const dz=event.target.closest("#sourceDropzone");if(!dz)return;event.preventDefault();dz.classList.remove("dragover");const files=event.dataTransfer?.files;if(files?.length){S.createMode=S.mode;uploadMedia(files).catch(fail);}});
  async function boot() {
    fillIcons();$("screenHome").innerHTML=loading("Đang kết nối Studio…");
    try{S.settingsDraft=JSON.parse(localStorage.getItem("reviewstudio739_ui")||"{}");document.body.classList.toggle("compact-editor",!!S.settingsDraft.compact);}catch(_){S.settingsDraft={};}
    try{const rows=JSON.parse(localStorage.getItem("reviewstudio739_jobs")||sessionStorage.getItem("reviewstudio739_jobs")||"[]");for(const r of rows){if(/^[a-f0-9]{32}$/.test(r.id||"")&&safeUrl(r.job_url))S.jobs.set(r.id,r);}}catch(_){}
    try{
      const srv=await api("/api/jobs");
      for(const r of (srv?.jobs||[])){
        if(!r?.id)continue;
        const norm=normalizeJob({...r,kind:r.action||r.kind,legacy:true,project_id:r.ids?.[0]||r.project_id,job_url:`/api/job/${r.id}`},S.jobs.get(r.id)||{});
        S.jobs.set(r.id,norm);
      }
      persistJobs();
    }catch(_){}
    try{
      await refresh({quiet:true});
      try{
        const nav=JSON.parse(localStorage.getItem("reviewstudio739_nav")||"null");
        if(nav?.screen==="workspace"&&nav.projectId&&S.projects.some(x=>x.id===nav.projectId)){
          await openProject(nav.projectId,true);
          if(nav.tab)await setTab(nav.tab);
          if(nav.editorSubtab){S.editorSubtab=nav.editorSubtab;renderContent();}
        }else if(nav?.screen&&nav.screen!=="home"){
          await navigate(nav.screen);
        }
      }catch(_){}
    }catch(error){setConnected(false);$("globalError").hidden=false;$("globalError").textContent=messageOf(error);$("screenHome").innerHTML=empty("Chưa kết nối được với PC","Mở run_ui.bat trên PC, rồi bấm Làm mới.","refresh","Làm mới","wifi");}
  }
  boot();
})();
