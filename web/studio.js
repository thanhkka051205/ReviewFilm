"use strict";
const $ = (id) => document.getElementById(id),
  all = (q) => Array.from(document.querySelectorAll(q)),
  vis = (id, show) => ($(id).hidden = !show),
  val = (id) => $(id).value,
  put = (id, t) => ($(id).textContent = t || ""),
  esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (k) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[k],
    );
const paths = {
  film: "M3 4h18v16H3z M3 9h18M8 4l2 5m4-5 2 5M10 12l4 2.5-4 2.5Z",
  wave: "M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4",
  folder: "M3 6q0-2 2-2h5l2 3h8q2 0 2 2v9q0 2-2 2H5q-2 0-2-2zM3 10h19",
  spark: "M11 3q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9zM19 2v5m-2.5-2.5h5",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 3q-1 .4-1 2M12 17h.01",
  plus: "M12 4v16M4 12h16",
  play: "M6 4l14 8-14 8z",
  upload: "M12 15V3M7 8l5-5 5 5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
  media: "M3 5h18v14H3zM8 5v14m8-14v14M3 10h5m8 0h5M3 14h5m8 0h5",
  pen: "M15 5l4 4M4 20l5-1L21 7q2-2-2-5-1-1-3 1L5 15z",
  time: "M2 6h9v4H2zM13 6h9v4h-9zM2 14h5v4H2zm7 0h13v4H9z",
  sliders:
    "M3 6h5m4 0h9M3 12h12m4 0h2M3 18h2m4 0h12M8 4h4v4H8zm7 6h4v4h-4zM5 16h4v4H5z",
  mic: "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 11a7 7 0 1 0 14 0M12 18v4M8 22h8",
  right: "M9 5l7 7-7 7",
  headphones: "M3 13a9 9 0 0 1 18 0v6h-5v-7h5M3 12h5v7H3z",
  plug: "M8 7V2m8 5V2M5 7h14v4a7 7 0 0 1-14 0ZM12 18v4",
  shield: "M12 2L4 5v6q0 7 8 11 8-4 8-11V5ZM9 11l2 2 5-5",
  subs: "M3 5h18v14H3zM6 12h3m3 0h6M6 15h8m3 0h1",
};
function icon(n) {
  return `<svg viewBox="0 0 24 24" fill="${n == "play" ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[n]}"/></svg>`;
}
all("i[data-i]").forEach((el) => (el.innerHTML = icon(el.dataset.i)));
let data,
  queue = [],
  cur = null,
  idx = 0,
  manual = false,
  ratio = "16:9",
  dirty = false,
  inFlight = "",
  uploading = false,
  timer,
  ref = "",
  music = "",
  recording,
  keys = {},
  lastWriter,
  lastVoice;
const toast = (t) => {
  clearTimeout(timer);
  put("toast", t);
  vis("toast", 1);
  timer = setTimeout(() => vis("toast", 0), 4600);
};
function fail(e) {
  put("error", (e.message || e) + "  ×");
  vis("error", true);
  $("error").scrollIntoView({ block: "nearest" });
}
$("error").onclick = () => vis("error", false);
function attempt(fn) {
  return async (...a) => {
    vis("error", false);
    try {
      await fn(...a);
    } catch (e) {
      fail(e);
    }
  };
}
function click(id, fn) {
  $(id).onclick = attempt(fn);
}
function opts(id, items, v) {
  let select = $(id);
  select.replaceChildren(
    ...items.map((x) =>
      Array.isArray(x) ? new Option(x[1], x[0]) : new Option(x, x),
    ),
  );
  if (v !== undefined && items.some((k) => (Array.isArray(k) ? k[0] : k) == v))
    select.value = v;
}
async function request(url, body, method = "POST") {
  let form = body instanceof FormData,
    r = await fetch(
      url,
      body === undefined
        ? {}
        : {
            method,
            headers: {
              "X-Studio": "4",
              ...(form ? {} : { "Content-Type": "application/json" }),
            },
            body: form ? body : JSON.stringify(body),
          },
    );
  let d = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }));
  if (!r.ok)
    throw Error(
      typeof d.detail === "string"
        ? d.detail
        : "Dữ liệu chưa hợp lệ. Kiểm tra lại các trường.",
    );
  return d;
}
function upload(url, file) {
  let f = new FormData();
  f.set("file", file);
  return request(url, f);
}
function route() {
  const page = ["ai", "projects", "voice"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "studio";
  all("main > section").forEach((s) => (s.hidden = s.id != page));
  all("nav a").forEach((a) =>
    a.classList.toggle("on", a.dataset.page === page),
  );
  if (page == "projects") attempt(refresh)();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
const stamp = (n) =>
  `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, "0")}`;
function box(msg, cls = "") {
  return `<div class="${cls}">${esc(msg)}</div>`;
}
function fileLinks(list) {
  return (list || [])
    .map(
      (f) =>
        `<a class="${f.name.endsWith(".zip") ? "zip" : ""}" download href="${esc(f.url)}?download=1"><i data-i="download">${icon("download")}</i>${esc(f.name)}</a>`,
    )
    .join("");
}
function showProjectList() {
  let visible = data.projects.filter((p) =>
    p.name.toLowerCase().includes(val("search").toLowerCase()),
  );
  put("count", String(data.projects.length));
  $("library").innerHTML =
    visible
      .map(
        (p) =>
          `<article class="card"><div class="between"><h3>${esc(p.name)}</h3><span class="tag">${esc(p.recovery ? "Chờ tiếp tục" : p.stage)}</span></div><p>${stamp(p.seconds)} · ${esc(p.size)} · ${new Date(p.updated * 1000).toLocaleString("vi-VN")}</p><div class="row"><button data-open="${p.id}" class="soft">Mở dự án</button><button data-select="${p.id}">Thêm vào lượt dựng</button><button data-del="${p.id}" style="color:#b91c1c">Xóa dự án</button></div><div class="links">${fileLinks(p.files.length ? p.files : p.draft)}</div>${p.combined?.length ? '<h3>Trọn bộ</h3><div class="links">' + fileLinks(p.combined) + "</div>" : ""}</article>`,
      )
      .join("") || "<p>Chưa có dự án phù hợp.</p>";
  all("[data-open]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        if (!leave()) return;
        let p = data.projects.find((p) => p.id === el.dataset.open);
        queue = [p];
        await openProject(p.id, true);
        location.hash = "studio";
      })),
  );
  all("[data-select]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        let p = data.projects.find((p) => p.id === el.dataset.select);
        if (queue.length >= 20) throw Error("Tối đa 20 phim.");
        if (!queue.some((q) => q.id === p.id)) queue.push(p);
        if (!cur) await openProject(p.id, true);
        renderQueue();
        toast(`Đã chọn ${queue.length} phim.`);
      })),
  );
  all("[data-del]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        if (inFlight || uploading)
          throw Error("Hãy đợi tác vụ đang chạy hoàn tất.");
        const p = data.projects.find((x) => x.id === el.dataset.del);
        if (
          !p ||
          !confirm(`Xóa vĩnh viễn dự án "${p.name}" và toàn bộ tệp đã tạo?`)
        )
          return;
        await deleteProjectById(p.id);
      })),
  );
}
async function refresh() {
  data = await request("/api/init");
  showProjectList();
}
function leave() {
  if (inFlight || uploading) {
    toast("Hãy đợi tác vụ đang chạy hoàn tất.");
    return false;
  }
  return !dirty || confirm("Lời vừa sửa chưa lưu. Tiếp tục và bỏ thay đổi?");
}
function renderQueue() {
  put("amount", `${queue.length} / 20 video`);
  vis("addmore", queue.length);
  vis("batch", queue.length > 1);
  vis("drop", !cur);
  vis("player", !!cur);
  $("queue").innerHTML = queue
    .map(
      (p, i) =>
        `<div class="${p.id === cur?.id ? "active" : ""}"><button class="open" data-q="${i}"><span>${i + 1}. ${esc(p.name)}<small>${stamp(p.seconds)} · ${esc(p.recovery ? "Chờ tiếp tục" : p.stage)} · ${esc(p.subs || "Không có SRT rời")}</small></span></button><button class="small" title="Bỏ khỏi lượt dựng, vẫn giữ dự án" data-rm="${i}">×</button></div>`,
    )
    .join("");
  all("[data-q]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        if (leave()) await openProject(queue[+el.dataset.q].id, true);
      })),
  );
  all("[data-rm]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        if (!leave()) return;
        let [p] = queue.splice(+el.dataset.rm, 1);
        if (p.id === cur?.id) await openProject(queue[0]?.id, true);
        renderQueue();
      })),
  );
  estimate();
}
function estimate() {
  let msg = "Thời lượng được chốt sau khi đo giọng đọc.";
  if (val("durMode") !== "auto")
    msg = "Thời lượng do bạn đặt. Khi chênh lệch quá lớn, hãy sửa độ dài lời.";
  else if (cur)
    msg = cur.cuts?.length
      ? `Đã đo ${stamp(cur.cuts.at(-1).end)} tới cuối phần lời.`
      : `Dự trù khoảng ${stamp(cur.target)}. Chốt sau khi đo giọng đọc.`;
  put("estimate", msg);
}
function movie(url, title) {
  $("screen").onerror = () =>
    put(
      "caption",
      title + " · Trình duyệt không phát được MP4 này. Hãy tải tệp để xem.",
    );
  $("screen").muted = url === cur?.source;
  $("screen").src = encodeURI(url);
  put("caption", title);
}
function source() {
  if (cur) {
    movie(cur.source, cur.size + " · " + stamp(cur.seconds));
    $("screen").onerror = () =>
      put(
        "caption",
        "Trình duyệt không phát được định dạng gốc. Bấm Xem thử bố cục để tạo đoạn MP4.",
      );
  }
}
async function saveCurrentProject() {
  if (!cur) throw Error("Chưa mở dự án nào.");
  if (dirty) await run("lines");
  const res = await request(`/api/project/${cur.id}/save`, {
    settings: settings(),
  });
  cur = res.project;
  await refresh();
  renderQueue();
  toast(res.message || "Đã lưu dự án.");
}
async function deleteProjectById(id) {
  const res = await request(`/api/project/${id}`, {}, "DELETE");
  queue = queue.filter((q) => q.id !== id);
  if (cur?.id === id) {
    dirty = false;
    await openProject(queue[0]?.id || null, true);
  }
  await refresh();
  renderQueue();
  toast(res.message || "Đã xóa dự án.");
}
async function openProject(id, restore = false) {
  const prev = cur?.id;
  cur = id ? await request("/api/project/" + id) : null;
  if (cur) queue = queue.map((p) => (p.id === id ? cur : p));
  if (restore && cur?.settings?.writer) loadSettings(cur.settings);
  describeProfile();
  if (prev !== id) {
    idx = 0;
    $("title").value = cur?.settings?.title || "";
    $("manual").value =
      cur?.settings?.writer == "manual" ? cur.review || "" : "";
    put("auditText", "");
    vis("cutVideo", false);
  }
  if (cur && prev !== id) source();
  if (!cur) {
    $("screen").onerror = null;
    $("screen").removeAttribute("src");
    $("screen").load();
  }
  $("title").placeholder = cur?.name || "Tự lấy tên theo phim";
  renderQueue();
  vis("saveProject", Boolean(cur));
  put(
    "boardInfo",
    cur?.imported
      ? "Đã giữ mốc từ JSON. Bấm Tạo giọng và timeline để căn từng câu. Mốc ước tính cần duyệt."
      : cur?.missing?.length
        ? "Thiếu đối chiếu hình tại " +
          cur.missing.length +
          " cảnh. Đã bỏ qua " +
          cur.gaps.length +
          " cảnh không có cả thoại. Xem báo cáo kiểm tra."
        : "Nhập lời và mốc của đúng bản phim rồi tạo giọng, không cần khóa AI.",
  );
  vis("deleteProject", Boolean(cur));
  vis("written", cur?.lines?.length > 0 || cur?.draft?.length > 0);
  vis("timeline", cur?.cuts?.length > 0);
  vis("outputs", cur?.files?.length > 0 || cur?.combined?.length > 0);
  $("linesBox").innerHTML = (cur?.lines || [])
    .map(
      (x, i) =>
        `<textarea aria-label="Đoạn ${i + 1}" rows="2">${esc(x)}</textarea>`,
    )
    .join("");
  dirty = false;
  put("lineCount", `${cur?.lines?.length || 0} đoạn lời`);
  put("report", cur?.report);
  $("docs").innerHTML = fileLinks(cur?.draft);
  $("downloads").innerHTML =
    fileLinks(cur?.files) +
    (cur?.combined?.length ? "<h3>Trọn bộ</h3>" + fileLinks(cur.combined) : "");
  renderRescue();
  if (cur?.cuts?.length) renderCuts(Math.min(idx, cur.cuts.length - 1));
}
let stillTimer;
function showStills() {
  clearTimeout(stillTimer);
  if (!cur?.cuts?.length) return;
  stillTimer = setTimeout(() => {
    if (!cur?.cuts?.length) return;
    const at = (id, time) => {
      $(id).src =
        "/api/still/" + cur.id + "?ms=" + Math.max(0, Math.round(1000 * time));
    };
    at("stillIn", +val("cin"));
    at("stillOut", +val("cout") - 0.043);
  }, 230);
}
function renderCuts(i) {
  idx = i;
  let lines = cur.cuts,
    c = lines[i];
  put(
    "summary",
    `${lines.length} đoạn · ${lines.filter((x) => !x.approved && !x.match.startsWith("AI")).length} cần duyệt`,
  );
  for (const [id, html] of [
    [
      "strip",
      lines.map(
        (x, i) =>
          `<button data-c="${i}" style="width:${Math.min(220, (x.end - x.start) * 20)}px">${esc(x.code)}</button>`,
      ),
    ],
    [
      "cutlist",
      lines.map(
        (x, i) =>
          `<button data-c="${i}"><span class="cuttime">${stamp(x.start)} ${x.approved ? "✓" : x.match.startsWith("AI") ? "AI" : "•"}</span><span>${esc(x.text)}</span></button>`,
      ),
    ],
  ]) {
    let el = $(id);
    el.innerHTML = html.join("");
    Array.from(el.children).forEach((b, n) => {
      b.classList.toggle("on", n === i);
      b.onclick = () => renderCuts(n);
    });
    let b = el.children[i];
    if (id == "strip")
      el.scrollLeft = b.offsetLeft - el.offsetLeft - el.clientWidth / 2;
    else el.scrollTop = b.offsetTop - el.offsetTop - 80;
  }
  $("segmentAudio").src = c.audio;
  $("line").value = c.text;
  $("cin").value = c.source_in;
  $("cout").value = c.source_out;
  put("cutName", `Đoạn ${i + 1} · ${(c.end - c.start).toFixed(2)} giây`);
  put("match", c.match);
  vis("proofBox", !!(c.proof || c.dialogue || c.observations));
  put("kind", cur.source_kind || "Thoại gốc");
  put("dialogue", c.dialogue || "Không có lời thoại tại mốc này.");
  put("visual", c.observations || "Chưa có mô tả hình.");
  put("proof", c.proof || "Cần duyệt sau khi đổi cảnh hoặc sửa lời.");
  opts(
    "candidate",
    [
      ["", "Chỉnh mốc trực tiếp"],
      ...cur.candidates.map((v) => [
        v.index,
        `Cảnh ${v.index} · ${v.start.toFixed(2)} – ${v.end.toFixed(2)} giây`,
      ]),
    ],
    c.clip_id ?? "",
  );
  vis("cutVideo", false);
  $("cutVideo").pause();
  showStills();
}
function setmode(v) {
  manual = v;
  vis("autoText", !v);
  vis("manualBox", v);
  all("#writingMode button").forEach((b) =>
    b.classList.toggle("on", b.dataset.mode == (v ? "manual" : "ai")),
  );
  $("script").innerHTML =
    `<i data-i="pen">${icon(v ? "pen" : "spark")}</i>${v ? "Dùng lời đã nhập" : "Viết kịch bản"}`;
  put(
    "writerBadge",
    manual ? "Tự nhập lời" : data.writers[val("writer")]?.name,
  );
  describeProfile();
}
function setRatio(r) {
  ratio = r;
  all("#ratio button").forEach((b) =>
    b.classList.toggle("on", b.dataset.value === r),
  );
}
function modelMenu(ids) {
  opts("modelList", ids);
  $("modelChips").innerHTML = ids
    .slice(0, 6)
    .map((v) => `<button class="chip small">${esc(v)}</button>`)
    .join("");
  all(".chip").forEach(
    (b) =>
      (b.onclick = () => {
        $("model").value = b.textContent;
        put("testResult", "");
      }),
  );
}
function writerChanged() {
  if (lastWriter) keys["w" + lastWriter] = val("writer_key");
  lastWriter = val("writer");
  $("writer_key").value = keys["w" + lastWriter] || "";
  let w = data.writers[lastWriter];
  $("model").value = w.models[0];
  $("vision_model").value = "";
  $("vision").checked = !["groq", "ollama", "custom"].includes(lastWriter);
  vis("visionBox", $("vision").checked);
  vis("keyBox", lastWriter != "ollama");
  modelMenu(w.models);
  put("testResult", "");
  put(
    "aiHint",
    lastWriter === "ollama"
      ? "Dùng máy chủ Ollama đang mở trên PC. Hãy nạp danh sách model đã cài."
      : lastWriter === "custom"
        ? "Đặt LLM_BASE_URL trong tệp .env trên PC. Nhập local nếu máy chủ nội bộ không yêu cầu khóa."
        : w.configured
          ? "Đã có khóa cấu hình trên PC."
          : "Dùng khóa API của " + w.name + ".",
  );
  setmode(false);
}
function voiceInfo() {
  let mode = val("voice_provider"),
    label = data.voices[mode].name;
  let who =
    val("voice_id") && ["api", "elevenlabs_tts"].includes(mode)
      ? val("voice_id")
      : val("speaker");
  if (mode === "edge_tts" && who === "vi-VN-NamMinhNeural") who = "Nam Minh";
  if (mode === "piper_tts") who = "VAIS";
  if (
    mode === "elevenlabs_tts" &&
    $("speaker").selectedOptions[0]?.value === who
  )
    who = $("speaker").selectedOptions[0]?.textContent;
  put("voiceName", who || label);
  put("voiceService", label + " · " + val("voice_model"));
  put("quickResult", "");
  describeProfile();
}
function chooseVoiceModel(v) {
  let kind = val("voice_provider"),
    m = data.voices[kind].models[val("voice_model")] || [];
  const vietnameseNames = {
    "vi-VN-NamMinhNeural": "Nam Minh · Việt Nam",
    "vi_VN-vais1000-medium": "VAIS · Tiếng Việt",
    "en-US-GuyNeural": "Guy · Mỹ",
    "en-US-JennyNeural": "Jenny · Mỹ",
    "ja-JP-KeitaNeural": "Keita · Nhật",
    "ko-KR-InJoonNeural": "InJoon · Hàn",
    "zh-CN-YunxiNeural": "Yunxi · Trung",
  };
  opts(
    "speaker",
    m.map((id) => [id, vietnameseNames[id] || id]),
    v,
  );
  vis("voiceBox", m.length);
  vis("idBox", ["elevenlabs_tts", "api"].includes(kind));
  $("voice_id").value = v || "";
  if (kind === "elevenlabs_tts" && v && m.length === 0) $("voice_id").value = v;
  voiceInfo();
}
function voiceChanged(restoreModel, speaker) {
  if (lastVoice) keys["v" + lastVoice] = val("voice_key");
  lastVoice = val("voice_provider");
  $("voice_key").value = keys["v" + lastVoice] || "";
  let k = lastVoice,
    d = data.voices[k];
  opts("voice_model", Object.keys(d.models), restoreModel);
  vis("refBox", k == "local");
  put(
    "revoice",
    k === "local" ? "Thu lại riêng câu này" : "Đọc lại lời đã sửa",
  );
  vis("cloneRetakeHint", k === "local");
  vis("piperBox", k == "piper_tts");
  vis("regionBox", k == "azure_tts");
  vis("voiceKeyBox", d.key);
  vis("fetchVoices", ["elevenlabs_tts", "azure_tts"].includes(k));
  vis("directionBox", ["openai_tts", "gemini_tts"].includes(k));
  put(
    "voiceHint",
    d.configured
      ? "Đã có khóa cấu hình trên PC."
      : k === "api"
        ? "Dùng OMNIVOICE_API_URL trong .env. Khóa tùy theo máy chủ."
        : ["openai_tts", "gemini_tts"].includes(k)
          ? "Có thể bỏ trống khi dùng chung khóa với model viết cùng hãng."
          : "Cần khóa dịch vụ cho giọng này.",
  );
  put(
    "piperState",
    data.piper
      ? "Đã có dữ liệu VAIS trên PC."
      : "Cài một lần để đọc ngoại tuyến.",
  );
  vis("piper", !data.piper);
  chooseVoiceModel(speaker);
}
function ranges() {
  all("output").forEach((o) => {
    let k = o.getAttribute("for");
    o.textContent =
      val(k) +
      (["speed", "tempo"].includes(k) ? "×" : k === "sharp" ? "" : "%");
  });
}
function optionsChanged() {
  vis("duration", val("durMode") === "manual");
  vis("cropBox", val("crop") === "manual");
  vis("rangeBox", val("skip") === "manual");
  vis("visionBox", $("vision").checked);
  $("worker_count").disabled = !!val("series");
  estimate();
  ranges();
}
const ids =
    "title genre style characters story_url story_context source_audio skip ranges crop top bottom cropfit resize fps sharp color language direction region speed pause music_volume audio whisper model vision_model worker_count ai_rpm tts_rpm retries clone_device clone_preset cpu_threads".split(
      " ",
    ),
  flags =
    "strict intro outro zoom metadata vision economy grounded search_names".split(
      " ",
    );
function settings() {
  let k = val("voice_provider"),
    v = ["api", "elevenlabs_tts"].includes(k)
      ? val("voice_id").trim()
      : val("speaker");
  let s = {
    ratio,
    writer: manual ? "manual" : val("writer"),
    voice_provider: k,
    voice_model: val("voice_model"),
    voice: v,
    series: !!val("series"),
    duration: val("durMode") === "auto" ? 0 : +val("duration"),
    export_srt: val("extra") ? [val("extra")] : [],
    music,
    ref,
  };
  for (let id of ids) s[id] = val(id);
  for (let id of flags) s[id] = $(id).checked;
  return s;
}
function applyDefaultVoice(dv) {
  if (!dv || !dv.ref) return;
  ++uploadVersion.ref;
  resetBench();
  ref = dv.ref;
  $("reference_text").value = dv.reference_text || "";
  $("consent").checked = !!dv.consent;
  put("refState", dv.message || "Đang dùng giọng mẫu mặc định.");
  put("defaultVoiceState", "Đã lưu giọng mẫu mặc định trên PC.");
  vis("clearDefaultVoice", true);
}
function loadSettings(s) {
  resetBench();
  $("clone_preset").value = "fast";
  $("clone_device").value = "default";
  $("cpu_threads").value = "0";
  $("profile").value = "";
  if (!ref && data?.defaults?.default_voice)
    applyDefaultVoice(data.defaults.default_voice);
  music = s.music || "";
  put("musicState", music ? "Dùng tệp nhạc của dự án." : "");
  $("music").value = "";
  if (s.writer && s.writer != "manual" && s.writer !== val("writer")) {
    $("writer").value = s.writer;
    writerChanged();
  }
  if (s.voice_provider) {
    $("voice_provider").value = s.voice_provider;
    voiceChanged(s.voice_model, s.voice);
  }
  for (let id of ids) if (s[id] !== undefined) $(id).value = s[id];
  benchHint();
  if (!["large-v3-turbo", "large-v3", "medium"].includes($("whisper").value))
    $("whisper").value = "large-v3-turbo";
  for (let k of ["story_url", "story_context", "characters", "ranges"])
    $(k).value = s[k] || "";
  $("source_audio").value = s.source_audio || "auto";
  $("search_names").checked = !!s.search_names;
  $("grounded").checked = s.grounded !== false;
  for (let id of flags) if (s[id] !== undefined) $(id).checked = s[id];
  $("series").value = s.series ? "1" : "";
  $("tempo").value = val("speed");
  $("extra").value = s.export_srt?.[0] || "";
  $("durMode").value = s.duration ? "manual" : "auto";
  $("duration").value = s.duration || 6;
  setRatio(s.ratio || "16:9");
  setmode(s.writer === "manual");
  optionsChanged();
}
function payload() {
  let o = settings();
  return {
    ...o,
    voice_key:
      val("voice_key") ||
      (o.voice_provider === val("writer") + "_tts" &&
      ["openai", "gemini"].includes(val("writer"))
        ? val("writer_key")
        : ""),
    writer_key: val("writer_key"),
    reference_text: val("reference_text"),
    consent: $("consent").checked,
  };
}

async function ingest(files) {
  if (!files.length || !leave()) return;
  let vids = files.filter((f) => !f.name.toLowerCase().endsWith(".srt")),
    subs = files.filter((f) => f.name.toLowerCase().endsWith(".srt"));
  if (vids.length + queue.length > 20) throw Error("Một lượt tối đa 20 phim.");
  uploading = true;
  vis("working", true);
  vis("cancel", false);
  put("progress", "");
  try {
    let last;
    for (let [n, f] of vids.entries()) {
      put("workTitle", `Đang nhập ${n + 1}/${vids.length} · ${f.name}`);
      last = await upload("/api/video", f);
      queue.push(last);
      renderQueue();
    }
    const stem = (name) => name.replace(/\.[^.]+$/, "").toLowerCase();
    for (let f of subs) {
      let match = queue.filter((p) => p.name.toLowerCase() == stem(f.name));
      let p =
        match.length === 1
          ? match[0]
          : !vids.length && subs.length === 1
            ? cur
            : vids.length == 1 && subs.length == 1
              ? last
              : null;
      if (!p)
        throw Error(
          "Không xác định được tập cho " +
            f.name +
            ". Chọn tập rồi thêm lại SRT.",
        );
      const d = await upload("/api/srt/" + p.id, f);
      Object.assign(p, d);
    }
  } finally {
    uploading = false;
    vis("working", false);
    vis("cancel", true);
    if (queue.length) await openProject(cur?.id || queue[0].id);
    await refresh();
  }
}
function setBusy(id) {
  inFlight = id;
  vis("working", !!id);
  all(".run").forEach((b) => (b.disabled = !!id));
  $("cancel").disabled = id === "sending";
  for (let key of [
    "profile",
    "resumeJob",
    "switchLocal",
    "setupPiper",
    "loadBoard",
    "saveProject",
    "deleteProject",
  ])
    $(key).disabled = !!id;
  vis("rescue", !id && !!cur?.recovery);
}
async function watch(id) {
  setBusy(id);
  vis("cancel", true);
  put("workTitle", "Đang chuẩn bị");
  put("progress", "");
  $("working").scrollIntoView({ block: "nearest" });
  try {
    let j;
    do {
      j = await request("/api/job/" + id);
      put(
        "workTitle",
        j.message ||
          `${j.rows.filter((r) => r.ok).length}/${j.rows.length} phim · Đang xử lý`,
      );
      const wasOpen = new Set(
        [...$("progress").querySelectorAll("details.logBox[open]")].map(
          (el) => el.dataset.idx,
        ),
      );
      $("progress").innerHTML = j.rows
        .map((r, idx) => {
          const logs = (r.logs || []).slice(-120);
          const openAttr =
            r.ok === false || wasOpen.has(String(idx)) ? "open" : "";
          const logHtml = logs.length
            ? `<details class="logBox" data-idx="${idx}" ${openAttr} style="margin:6px 0 10px"><summary style="cursor:pointer;font-size:12px;color:#555">Log chi tiết (${logs.length} dòng) · <button type="button" class="copyLogBtn" data-idx="${idx}" style="font-size:11px;padding:1px 6px">Sao chép log</button></summary><pre style="max-height:190px;overflow:auto;background:#111;color:#e5e7eb;padding:8px 10px;border-radius:8px;font-size:11px;line-height:1.4;white-space:pre-wrap;margin:6px 0 0">${esc(logs.join("\n"))}</pre></details>`
            : "";
          return `<div class="jobTitle ${r.ok === false ? "bad" : ""}"><strong>${esc(r.name)}</strong><span>${esc(r.message)} · ${r.percent}%</span></div><progress max="100" value="${r.percent}"></progress>${logHtml}`;
        })
        .join("");
      $("progress")
        .querySelectorAll(".copyLogBtn")
        .forEach((btn) => {
          btn.onclick = (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            const r = j.rows[Number(btn.dataset.idx)] || {};
            navigator.clipboard?.writeText((r.logs || []).join("\n"));
            toast("Đã sao chép log chi tiết.");
          };
        });
      if (!j.done) await new Promise((r) => setTimeout(r, 650));
    } while (!j.done);
    let row = j.rows[0],
      d = row.data || {};
    if (!["frame", "preview", "audit"].includes(j.action)) {
      await refresh();
      queue = queue.map((p) => data.projects.find((q) => q.id === p.id) || p);
      const failed = j.rows.findIndex((r) => r.quota || r.recoverable);
      await openProject(j.ids[Math.max(0, failed)]);
      const actual = j.rows[Math.max(0, failed)]?.data?.effective_voice;
      if (actual) {
        $("voice_provider").value = actual.voice_provider;
        voiceChanged(actual.voice_model, actual.voice);
        describeProfile();
      }
      if (failed >= 0 && cur?.recovery) {
        setBusy("");
        renderRescue();
        location.hash = "studio";
        $("rescue").scrollIntoView({ block: "center" });
        return;
      }
    }
    if (j.error) throw Error(j.error);
    if (j.rows.some((r) => !r.ok))
      throw Error(
        j.rows
          .filter((r) => !r.ok)
          .map((r) => r.name + " · " + r.message)
          .join(" / "),
      );
    if (d.preview) {
      if (j.action === "frame") {
        movie(d.preview + "?v=" + Date.now(), d.hint);
        $("player").scrollIntoView({ block: "nearest" });
        $("screen")
          .play()
          .catch(() => {});
      } else {
        vis("cutVideo", true);
        $("cutVideo").src = d.preview;
        $("cutVideo")
          .play()
          .catch(() => {});
        $("cutVideo").scrollIntoView({ block: "nearest" });
      }
    }
    if (d.audit)
      put(
        "auditText",
        d.audit.length
          ? d.audit.map((x) => x.join(" · ")).join("\n")
          : "Whisper chưa phát hiện khác biệt.",
      );
    toast(j.message || row.message);
    if (j.action == "voice" || j.action == "revoice")
      $("timeline").scrollIntoView({ block: "start" });
    if (j.action == "script") $("written").scrollIntoView({ block: "nearest" });
    if (d.film) {
      movie(cur.files.find((x) => x.name === d.film).url, d.hint);
      $("outputs").scrollIntoView({ block: "nearest" });
    }
  } finally {
    setBusy("");
  }
}
async function run(action, resuming = false, board = null) {
  if (!cur) throw Error("Chọn video nguồn trước.");
  if (inFlight || uploading) throw Error("Đang xử lý dự án.");
  if (dirty && action != "lines")
    throw Error("Bấm Lưu lời đã sửa trước khi chạy tiếp.");
  let s = payload();
  if (
    action == "auto" &&
    !resuming &&
    queue.some((x) => x.draft?.length) &&
    !confirm(
      "Chạy tự động sẽ viết lại kịch bản. Dùng Xuất MP4 nếu muốn giữ lời đang có. Viết lại?",
    )
  )
    return;
  if (action == "auto" || action == "script") {
    if (
      !manual &&
      !(resuming && cur.recovery?.audio && cur.recovery?.ids?.length === 1) &&
      !s.writer_key &&
      !data.writers[s.writer].configured
    ) {
      location.hash = "ai";
      throw Error(
        "Nhập khóa của dịch vụ viết hoặc chọn Tự nhập lời trong mục Dựng phim.",
      );
    }
    if (manual) s.manual = val("manual");
    if (board) s.board = board;
    if (
      manual &&
      !board &&
      !resuming &&
      cur.imported &&
      !confirm(
        "Viết lại từ lời nhập tay sẽ bỏ mốc JSON. Để giữ mốc, bấm Hủy rồi chọn Tạo giọng và timeline. Tiếp tục viết lại?",
      )
    )
      return;
  }
  if (["lines"].includes(action))
    s.lines = all("#linesBox textarea").map((t) => t.value);
  if (["cut", "preview", "revoice"].includes(action)) {
    s.sid = cur.cuts[idx].sentence_id;
    s.line = val("line");
    s.cin = val("cin");
    s.cout = val("cout");
  }
  if (action == "frame")
    s.at =
      $("screen").getAttribute("src") === encodeURI(cur.source)
        ? $("screen").currentTime || 0
        : 0;
  s.ids = action == "auto" ? queue.map((p) => p.id) : [cur.id];
  if (resuming) {
    if (!cur.recovery) throw Error("Mở lại dự án đang tạm dừng.");
    s.ids = cur.recovery.ids;
    s.resume = true;
    queue = s.ids
      .map((id) => data.projects.find((p) => p.id === id))
      .filter(Boolean);
  }
  if (
    ["voice", "auto", "revoice"].includes(action) &&
    s.voice_provider === "piper_tts" &&
    !data.piper
  ) {
    location.hash = "voice";
    throw Error("Bấm Tải giọng VAIS một lần trên máy tính rồi quay lại dựng.");
  }
  setBusy("sending");
  try {
    let response = await request("/api/run/" + action, s);
    await watch(response.id);
  } finally {
    setBusy("");
  }
}
let benchmark = null,
  benchVersion = 0;
function benchHint() {
  const gpu = val("clone_device") !== "cpu";
  put(
    "cloneHint",
    (gpu ? "Nếu máy dùng GPU, số bước và luồng CPU không áp dụng. " : "") +
      (val("clone_preset") === "standard"
        ? "Giữ phép tính FP32."
        : "Tự chọn BF16 nếu CPU hỗ trợ. Số bước thấp có thể làm thay đổi phát âm."),
  );
}
function resetBench() {
  ++benchVersion;
  benchmark = null;
  put("cloneResult", "");
  benchHint();
}
function forecastClone() {
  if (!benchmark || !$("cloneForecast")) return;
  const minutes = Number(val("benchMinutes")),
    budget = Number(val("benchBudget"));
  if (!(minutes >= 0.1 && minutes <= 600 && budget >= 0.1 && budget <= 1440)) {
    put("cloneForecast", "Kiểm tra lại số phút dự kiến.");
    return;
  }
  const time = minutes * benchmark.rtf,
    left = budget - time - benchmark.load / 60;
  put(
    "cloneForecast",
    "Ước tính đọc " +
      minutes.toLocaleString("vi-VN") +
      " phút lời cần " +
      time.toFixed(1) +
      " phút. Tính cả lúc chuẩn bị vừa đo, " +
      (left > 0
        ? "còn khoảng " + left.toFixed(1) + " phút cho các bước khác."
        : "riêng phần giọng đã dùng hết thời gian dự kiến.") +
      " Chưa đo khâu viết, phân tích phim và xuất MP4. Thời lượng video vẫn theo dự án.",
  );
}
async function measureClone() {
  resetBench();
  const marker = benchVersion;
  put("cloneResult", "Đang chuẩn bị giọng mẫu và đọc hai câu…");
  try {
    await test("cloneBench", "clone_bench", (r) => {
      if (marker !== benchVersion) return;
      benchmark = r;
      $("cloneResult").innerHTML =
        "<strong>" +
        esc(r.runtime) +
        "</strong><div>Chuẩn bị " +
        r.load.toFixed(1) +
        " giây · Tạo " +
        r.seconds.toFixed(2) +
        " giây lời trong " +
        r.elapsed.toFixed(2) +
        " giây. Mỗi giây lời cần " +
        r.rtf.toFixed(2) +
        ' giây xử lý.</div><div id="cloneForecast"></div><audio controls preload="metadata" src="/audio/' +
        esc(r.file) +
        '"></audio><small>' +
        esc(r.lines.join(" ")) +
        "</small>";
      forecastClone();
    });
  } catch (e) {
    if (marker === benchVersion)
      $("cloneResult").innerHTML = box(e.message, "bad");
  }
}
async function test(btn, kind, task) {
  let el = $(btn),
    old = el.innerHTML;
  el.textContent = "Đang kiểm tra…";
  el.disabled = true;
  try {
    let info = payload();
    if (kind == "models" || kind == "writer") info.writer = val("writer");
    if (kind == "sample") {
      info.sample = val("sample");
      info.writer = val("writer");
    }
    let response = await request("/api/check/" + kind, info);
    task(response);
  } catch (e) {
    if (["writer", "models"].includes(kind))
      $("testResult").innerHTML = box(e.message, "bad");
    else if (kind == "sample")
      $(btn == "quickSample" ? "quickResult" : "samples").innerHTML =
        box(e.message, "bad") +
        $(btn == "quickSample" ? "quickResult" : "samples").innerHTML;
    else throw e;
  } finally {
    el.innerHTML = old;
    el.disabled = false;
  }
}
async function sound(btn) {
  let name = $("voiceName").textContent + " · " + val("speed") + "×",
    slot = btn === "quickSample" ? "quickResult" : "samples";
  await test(btn, "sample", (r) => {
    const link = "/audio/" + r.file;
    let html = `<div><strong>${esc(name)}</strong><p>${esc(r.message)}</p><audio controls src="${link}"></audio><a href="${link}?download=1" download>Tải WAV</a></div>`;
    if (slot === "quickResult") $("quickResult").innerHTML = html;
    $("samples").insertAdjacentHTML("afterbegin", html);
    $(slot)
      .querySelector("audio")
      .play()
      .catch(() => {});
  });
}
const uploadVersion = { ref: 0, music: 0 };
async function setAudio(file, k) {
  const marker = ++uploadVersion[k];
  if (k == "ref") {
    ref = "";
    $("reference_text").value = "";
    $("consent").checked = false;
    resetBench();
  } else music = "";
  put(k + "State", file ? "Đang nạp…" : "");
  if (!file) return;
  let r = await upload("/api/audio?kind=" + k, file);
  if (marker !== uploadVersion[k]) return;
  if (k == "ref") ref = r.file;
  else music = r.file;
  put(k + "State", (k === "ref" ? file.name + " · " : "") + r.message);
}
function describeProfile() {
  if (!data || !val("voice_provider")) return;
  const w = val("writer"),
    v = val("voice_provider"),
    piper = v === "piper_tts";
  const first = manual ? "Tự nhập lời" : data.writers[w]?.name;
  const who = $("voiceName").textContent || data.voices[v].name;
  const guess =
    val("source_audio") === "auto" &&
    $("grounded").checked &&
    !!cur &&
    /[_ .-](nhap|nháp|draft)(?:[_ .-]?\d+)?$/i.test(cur.name);
  vis("draftHint", guess && !cur.subs);
  const dubbed = guess || val("source_audio") === "dubbed";
  put(
    "sourceInfo",
    dubbed
      ? "Bỏ tiếng cũ. Ưu tiên SRT hoặc phụ đề nhúng. Khi thiếu cả hai, cần bật đọc hình."
      : $("vision").checked
        ? "Ưu tiên SRT cùng tập, phụ đề nhúng rồi đến Whisper. Đối chiếu chữ trên khung hình trước khi cắt."
        : "Đang dùng SRT hoặc Whisper. Bật đọc hình trong Kết nối AI để đối chiếu chữ trên phim.",
  );
  put("profileTitle", first + "  ·  " + who);
  let info;
  if (manual)
    info =
      "Dán lời dẫn có sẵn cho một phim. Duyệt lại từng cảnh trên timeline.";
  else if (w === "ollama")
    info =
      "Chạy Ollama trên PC và tải model đã chọn. Nên kèm SRT để có dữ liệu thoại.";
  else if (w === "gemini")
    info = $("vision").checked
      ? "Đối chiếu hình và thoại. Hạn mức và phí theo dự án Google."
      : "Dùng SRT hoặc Whisper, không gửi khung hình. Duyệt lại các cảnh đề xuất.";
  else info = "Kiểm tra model, tài khoản và chi phí trước khi dựng cả bộ.";
  if (piper)
    info += data.piper
      ? " VAIS chạy trên PC."
      : " Tải VAIS một lần để dùng ngoại tuyến.";
  else if (v === "edge_tts") info += " Edge cần mạng.";
  else if (!["local", "api"].includes(v))
    info += " Giọng API có thể tính phí theo lượt dùng.";
  put("profileInfo", info);
  vis("setupPiper", piper && !data.piper);
}
function usePiper() {
  $("voice_provider").value = "piper_tts";
  $("language").value = "vi";
  voiceChanged();
}
function applyProfile() {
  let k = val("profile");
  if (!k) return;
  const local = k === "manual" || k === "ollama";
  const lean = local || k === "save";
  if (k !== "manual") {
    $("writer").value =
      k === "pro" ? "openai" : k === "ollama" ? "ollama" : "gemini";
    writerChanged();
    $("model").value = {
      speed: "gemini-3.5-flash-lite",
      edge: "gemini-3.5-flash-lite",
      save: "gemini-3.5-flash-lite",
      full: "auto",
      ollama: "qwen3:8b",
      pro: "gpt-5.4-mini",
    }[k];
  }
  setmode(k === "manual");
  $("worker_count").value = 1;
  $("language").value = "vi";
  $("vision").checked = !lean;
  $("grounded").checked = true;
  if (k === "speed" || k === "edge") {
    $("resize").value = "720";
    $("fps").value = "30";
  }
  $("economy").checked = lean || k === "speed";
  $("metadata").checked = false;
  $("extra").value = "";
  $("ai_rpm").value = lean ? 8 : 15;
  $("tts_rpm").value = 10;
  $("retries").value = 2;
  if (lean || k === "speed") usePiper();
  else if (k === "edge") {
    $("voice_provider").value = "edge_tts";
    voiceChanged("Edge Neural", "vi-VN-NamMinhNeural");
  } else {
    $("voice_provider").value = k === "pro" ? "openai_tts" : "gemini_tts";
    if (k === "pro") voiceChanged("gpt-realtime-2.1-mini", "cedar");
    else voiceChanged("gemini-3.8-flash-tts", "Charon");
  }
  optionsChanged();
  describeProfile();
  toast("Đã áp dụng cấu hình cho lời dẫn tiếng Việt.");
}
function renderRescue() {
  const r = cur?.recovery;
  vis("rescue", !!r && !inFlight);
  if (!r) return;
  const voice = !!r.audio;
  put(
    "recoveryCode",
    { edge: "Edge TTS", vision: "Đọc hình", script: "Viết lời" }[r.reason] ||
      "HTTP 429",
  );
  put("rescueTitle", cur.name + " · Đã tạm dừng");
  const advice = voice
    ? "Đã có kịch bản. Giữ nguyên giọng để dùng lại câu đã đọc, hoặc đổi sang Piper để đọc lại toàn bài."
    : "Có thể đổi dịch vụ viết. Khi tiếp tục, ứng dụng dùng lại các kết quả đã lưu nếu dữ liệu và model khớp.";
  put(
    "rescueInfo",
    r.message +
      " " +
      advice +
      (r.ids.length > 1
        ? " Tiếp tục cả lượt " + r.ids.length + " phim, giữ phim đã xuất."
        : ""),
  );
  put(
    "resumeJob",
    r.ids.length > 1
      ? "Tiếp tục cả lượt"
      : voice
        ? "Tiếp tục với lời đã lưu"
        : "Tiếp tục viết",
  );
  vis("switchLocal", voice && val("voice_provider") !== "piper_tts");
}
async function downloadPiper(btn) {
  await test(btn, "piper", (r) => {
    data.piper = true;
    vis("piper", false);
    put("piperState", r.message);
    describeProfile();
    toast(r.message);
  });
}
function bind() {
  $("source_audio").onchange = describeProfile;
  $("grounded").onchange = describeProfile;
  $("profile").onchange = applyProfile;
  click("setupPiper", () => downloadPiper("setupPiper"));
  click("resumeJob", () => run(cur.recovery.action, true));
  click("switchLocal", () => {
    $("profile").value = "";
    usePiper();
    renderRescue();
    if (!data.piper) $("setupPiper").scrollIntoView({ block: "center" });
    toast("Đã chọn Piper. Bấm tiếp tục khi đã có dữ liệu VAIS.");
  });
  for (const id of [
    "writer",
    "voice_provider",
    "speaker",
    "voice_model",
    "vision",
    "economy",
    "model",
    "language",
    "ai_rpm",
    "tts_rpm",
    "retries",
    "worker_count",
  ]) {
    $(id).addEventListener("change", () => {
      $("profile").value = "";
      queueMicrotask(() => {
        describeProfile();
        renderRescue();
      });
    });
  }
  click("help", () => $("guide").showModal());
  click("close", () => $("guide").close());
  click("add", () => $("file").click());
  click("addsub", () => $("srt").click());
  click("source", source);
  click("drop", () => $("file").click());
  $("drop").onkeydown = (e) => {
    if (e.target === $("drop") && [" ", "Enter"].includes(e.key)) {
      e.preventDefault();
      $("file").click();
    }
  };
  $("drop").ondragover = (e) => {
    e.preventDefault();
    $("drop").classList.add("hover");
  };
  $("drop").ondragleave = () => $("drop").classList.remove("hover");
  $("drop").ondrop = attempt(async (e) => {
    e.preventDefault();
    $("drop").classList.remove("hover");
    await ingest([...e.dataTransfer.files]);
  });
  for (let k of ["file", "srt"])
    $(k).onchange = attempt(async (e) => {
      let fs = [...e.target.files];
      e.target.value = "";
      await ingest(fs);
    });
  for (let k of ["music", "ref"])
    $(k).onchange = attempt(async (e) => {
      const file = e.target.files[0];
      e.target.value = "";
      if (file) await setAudio(file, k);
    });
  click("saveProject", saveCurrentProject);
  click("loadBoard", () => {
    if (!cur) throw Error("Chọn video nguồn trước khi nhập bảng.");
    if (inFlight || uploading || dirty)
      throw Error("Hãy hoàn tất tác vụ và lưu lời đang sửa trước khi nhập.");
    $("boardFile").click();
  });
  $("boardFile").onchange = attempt(async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > 5000000) throw Error("Bảng dựng lớn hơn 5 MB.");
    let board;
    try {
      board = JSON.parse((await file.text()).replace(/^﻿/, ""));
    } catch {
      throw Error("Tệp JSON chưa đúng định dạng. Hãy chọn bảng dựng UTF-8.");
    }
    if (!Array.isArray(board?.scenes) || !board.scenes.length)
      throw Error("Bảng dựng thiếu danh sách scenes.");
    if (
      cur.draft?.length &&
      !confirm("Thay lời và mốc của dự án bằng bảng dựng này?")
    )
      return;
    const oldMode = manual,
      oldGenre = val("genre");
    setmode(true);
    if (board.genre === "Hoạt hình 3D Trung Quốc")
      $("genre").value = "donghua_3d";
    try {
      await run("script", false, board);
      $("manual").value = cur.review || "";
      $("voiceRun").scrollIntoView({ block: "center" });
    } catch (err) {
      setmode(oldMode);
      $("genre").value = oldGenre;
      throw err;
    }
  });
  click(
    "deleteProject",
    attempt(async () => {
      if (!cur) return;
      if (inFlight || uploading)
        throw Error("Hãy đợi tác vụ đang chạy hoàn tất.");
      if (!confirm(`Xóa vĩnh viễn dự án "${cur.name}" và toàn bộ tệp đã tạo?`))
        return;
      await deleteProjectById(cur.id);
    }),
  );
  click("new", async () => {
    if (!leave()) return;
    music = "";
    $("music").value = "";
    put("musicState", "");
    queue = [];
    await openProject(null);
    $("characters").value = "";
    $("story_url").value = "";
    $("story_context").value = "";
    $("source_audio").value = "auto";
    $("search_names").checked = false;
    describeProfile();
    $("manual").value = "";
    $("title").value = "";
    $("ranges").value = "";
    toast("Đã mở dự án mới. Dự án cũ vẫn được giữ.");
  });
  click("refresh", refresh);
  $("search").oninput = showProjectList;
  all("#ratio button").forEach(
    (b) => (b.onclick = () => setRatio(b.dataset.value)),
  );
  all("#writingMode button").forEach(
    (b) =>
      (b.onclick = () => {
        $("profile").value = "";
        setmode(b.dataset.mode === "manual");
      }),
  );
  $("writer").onchange = writerChanged;
  $("voice_provider").onchange = () => {
    voiceChanged();
    if (["piper_tts", "edge_tts", "azure_tts"].includes(val("voice_provider")))
      $("language").value = "vi";
  };
  $("language").onchange = () => {
    if (val("voice_provider") === "edge_tts") {
      const match = [...$("speaker").options].find((x) =>
        x.value.startsWith(val("language") + "-"),
      );
      if (match) {
        $("speaker").value = match.value;
        voiceInfo();
      }
    }
  };
  $("voice_model").onchange = () => chooseVoiceModel();
  $("speaker").onchange = () => {
    if (val("voice_provider") === "edge_tts")
      $("language").value = val("speaker").slice(0, 2);
    if (val("voice_provider") === "elevenlabs_tts")
      $("voice_id").value = val("speaker");
    voiceInfo();
  };
  $("voice_id").oninput = voiceInfo;
  all("[data-demo]").forEach(
    (b) =>
      (b.onclick = () => {
        $("voice_provider").value = b.dataset.demo;
        voiceChanged();
        toast("Đã chọn " + $("voiceName").textContent);
      }),
  );
  for (let k of ["durMode", "skip", "crop", "vision", "series"])
    $(k).onchange = optionsChanged;
  all("input[type=range]").forEach(
    (el) =>
      (el.oninput = () => {
        if (el.id === "tempo") $("speed").value = el.value;
        if (el.id === "speed") $("tempo").value = el.value;
        ranges();
      }),
  );
  for (let id of ["model", "writer_key", "vision_model", "vision"])
    $(id).oninput = () => put("testResult", "");
  click("fetchModels", () =>
    test("fetchModels", "models", (r) => {
      const selected = val("model");
      modelMenu(r.items.map((x) => x[0]));
      $("testResult").innerHTML = box(r.message);
      $("model").value = r.items.some((x) => x[0] === selected)
        ? selected
        : r.items[0][0];
      $("model").focus();
    }),
  );
  click("fetchVoices", () =>
    test("fetchVoices", "voices", (r) => {
      opts("speaker", r.items);
      vis("voiceBox", true);
      $("speaker").onchange();
      toast(r.message);
    }),
  );
  click("connect", () =>
    test(
      "connect",
      "writer",
      (r) =>
        ($("testResult").innerHTML = box(r.message, r.partial ? "warn" : "")),
    ),
  );
  click("piper", () => downloadPiper("piper"));
  for (let id of ["sampleBtn", "quickSample"]) click(id, () => sound(id));
  for (const id of [
    "clone_device",
    "clone_preset",
    "cpu_threads",
    "speed",
    "tempo",
    "reference_text",
    "consent",
    "voice_provider",
  ]) {
    $(id).addEventListener("input", resetBench);
  }
  for (const id of ["benchMinutes", "benchBudget"])
    $(id).addEventListener("input", forecastClone);
  benchHint();
  click("cloneBench", measureClone);
  click("transcribeRef", () => {
    const source = ref;
    return test("transcribeRef", "transcribe_ref", (r) => {
      if (source && source === ref && r.transcript) {
        resetBench();
        $("reference_text").value = r.transcript;
        optionsChanged();
      }
    });
  });
  click("saveDefaultVoice", async () => {
    const r = await request("/api/default-voice", {
      ref,
      reference_text: val("reference_text"),
      consent: $("consent").checked,
    });
    if (data && data.defaults) data.defaults.default_voice = r.default_voice;
    applyDefaultVoice(r.default_voice);
    toast(r.message);
  });
  click("clearDefaultVoice", async () => {
    const res = await fetch("/api/default-voice", {
      method: "DELETE",
      headers: { "X-Studio": "4" },
    });
    const r = await res.json().catch(() => ({}));
    if (!res.ok) throw Error(r.detail || `HTTP ${res.status}`);
    if (data && data.defaults) data.defaults.default_voice = null;
    vis("clearDefaultVoice", false);
    put("defaultVoiceState", "");
    toast(r.message || "Đã xóa giọng mẫu mặc định.");
  });
  click("record", async () => {
    if (recording?.state == "recording") {
      recording.stop();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
      throw Error("Trình duyệt chưa cho phép mic. Hãy tải bản ghi âm có sẵn.");
    let stream = await navigator.mediaDevices.getUserMedia({ audio: true }),
      chunks = [];
    const recorder = (recording = new MediaRecorder(stream));
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = attempt(async () => {
      stream.getTracks().forEach((t) => t.stop());
      put("record", "Thu âm");
      await setAudio(
        new File(chunks, "mau.webm", { type: recorder.mimeType }),
        "ref",
      );
    });
    recorder.start();
    put("record", "Dừng thu");
    setTimeout(() => {
      if (recorder.state == "recording") recorder.stop();
    }, 29000);
  });
  click("prev", () => renderCuts(Math.max(0, idx - 1)));
  click("next", () => renderCuts(Math.min(cur.cuts.length - 1, idx + 1)));
  $("candidate").onchange = () => {
    const a = cur.candidates.find((c) => String(c.index) == val("candidate")),
      c = cur.cuts[idx];
    if (a) {
      $("cin").value = a.start;
      $("cout").value = Math.min(a.end, a.start + c.end - c.start).toFixed(3);
      showStills();
    }
  };
  $("cin").oninput = $("cout").oninput = showStills;
  const pane = document.querySelector("#studio aside");
  new ResizeObserver(() => {
    pane.style.setProperty("--height", pane.offsetHeight + "px");
  }).observe(pane);
  $("linesBox").oninput = () => {
    dirty = true;
  };
  all(".run").forEach((el) =>
    click(el.id, () => run(el.id === "voiceRun" ? "voice" : el.id)),
  );
  click("cancel", async () => {
    if (inFlight) {
      let t = await request("/api/cancel/" + inFlight, {});
      toast(t.message);
      $("cancel").disabled = true;
    }
  });
  document.addEventListener(
    "play",
    (e) =>
      all("audio,video").forEach((a) => {
        if (a !== e.target) a.pause();
      }),
    true,
  );
}
async function start() {
  await refresh();
  opts(
    "writer",
    Object.entries(data.writers).map(([k, v]) => [k, v.name]),
  );
  opts(
    "voice_provider",
    Object.entries(data.voices).map(([k, v]) => [k, v.name]),
  );
  opts(
    "genre",
    Object.entries(data.genres).map(([k, v]) => [k, v]),
    "movie_review",
  );
  $("region").value = data.region;
  const d = data.defaults || {};
  if (d.default_voice) applyDefaultVoice(d.default_voice);
  if (d.writer) $("writer").value = d.writer;
  writerChanged();
  if (d.model) $("model").value = d.model;
  if (d.vision_model) $("vision_model").value = d.vision_model;
  if (d.voice_provider) $("voice_provider").value = d.voice_provider;
  voiceChanged(d.voice_model, d.voice);
  for (let k of ["ai_rpm", "tts_rpm", "retries"])
    if (d[k] !== undefined) $(k).value = d[k];
  describeProfile();
  bind();
  optionsChanged();
  route();
  if (!data.tools.ffmpeg || !data.tools.ffprobe)
    fail("Thiếu FFmpeg hoặc ffprobe trên PC.");
  if (data.running.length) {
    const job = data.running[0];
    queue = job.ids.map((id) => data.projects.find((p) => p.id === id));
    await openProject(job.ids[0], true);
    await watch(job.id);
  }
}
attempt(start)();
