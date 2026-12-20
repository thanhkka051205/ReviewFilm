const zoneLabels745 = {
  intro: ["Mở đầu", "warn"],
  recap: ["Nhắc lại tập trước", "warn"],
  ad: ["Quảng cáo / Logo", "bad"],
  credit: ["Credit / Nhạc kết", "warn"],
  preview: ["Trailer tập sau", "bad"],
  post_credit: ["Cảnh hậu danh đề · Giữ", "good"],
  silence_head: ["Đầu không sub", "muted"],
  silence_tail: ["Cuối không sub", "muted"],
  chapter: ["Chương phim", "muted"],
  suspect_sub: ["Sub cần xem", "warn"],
};
function subBadge745(x) {
  if (x.subs && x.approved744 >= x.subs) return ["Đã duyệt " + x.subs, "ok"];
  if (x.subs) return ["Đã dịch " + x.subs, ""];
  if (x.raw_count) return ["Sub gốc " + x.raw_count, "miss"];
  return ["Chưa sub", ""];
}
function publishChecklist745() {
  const p = D.preview || {};
  const m = p.meta || {};
  const sc = D.script || {};
  const items = [
    ["Kịch bản", !!(sc.lines && sc.lines.length), sc.lines?.length ? sc.lines.length + " câu" : "Cần chuẩn bị"],
    ["Thumbnail", !!p.thumbnail, p.thumbnail ? "Đã tạo ảnh 1280×720" : "Chưa có ảnh"],
    ["Tiêu đề", !!(m.title && m.title.trim()), m.title ? m.title.trim().length + "/100 ký tự" : "Còn thiếu"],
    ["Mô tả", !!(m.description && m.description.trim()), m.description ? m.description.trim().length + "/4800 ký tự" : "Còn thiếu"],
    ["Hashtag", !!(m.hashtags && m.hashtags.trim()), m.hashtags ? m.hashtags.trim().split(/\s+/).filter(Boolean).length + " hashtag" : "Còn thiếu"],
    ["Thẻ video", !!(m.tags && m.tags.trim()), m.tags ? m.tags.split(",").map(s => s.trim()).filter(Boolean).length + " thẻ" : "Còn thiếu"],
  ];
  const ok = items.filter(([, pass]) => pass).length;
  return `<div class="check745"><div class="bar"><b>Kiểm tra hồ sơ đăng (${ok}/6 mục đạt)</b><small>${ok === 6 ? "Đủ điều kiện kiểm tra xuất" : "Hoàn thiện các mục còn thiếu"}</small></div><div class="pills745">${items.map(([label, pass, note]) => `<span class="pill745 ${pass ? "ok" : "miss"}">${pass ? "✓" : "!"} ${label} · ${E(note)}</span>`).join("")}</div></div>`;
}

"use strict";
const $ = (q) => document.querySelector(q),
  all = (q) => [...document.querySelectorAll(q)];
const E = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const modes = {
  review: "Review phim",
  narration: "Thuyết minh video",
  vietsub: "Dịch sub / Tạo Vietsub",
};
const status = {
  done: "Xong",
  paused: "Đã lưu",
  error: "Có lỗi",
  running: "Đang chạy",
  dirty: "Chờ cập nhật",
  ready: "Chờ duyệt",
  waiting: "Đang chờ",
};
const desc = [
  "Chọn cảnh chính, kể lại mạch phim và dựng lời đọc cho một tập hoặc cả bộ.",
  "Giữ diễn biến gốc, đồng bộ lời đọc với mốc thoại và điều chỉnh âm thanh.",
  "Dịch và chỉnh phụ đề từng tập, xuất SRT riêng hoặc gắn chữ lên video.",
];
const icons = [
  "M3 5h18v14H3zM3 9h18M7 5l2 4m4-4 2 4m-5 3v4l4-2z",
  "M4 10v4M8 6v12m4-15v18m4-15v12m4-8v4",
  "M2 5h20v14H2zM5 12h4m3 0h6M5 15h9m3 0h2",
];
const tabs = [
  "Thiết lập",
  "Phụ đề",
  "Đầu & đuôi",
  "Kịch bản",
  "Cảnh",
  "Timeline",
  "Đăng video",
  "Duyệt & xuất",
];
let B,
  D,
  init,
  active = 0,
  tab = 0,
  poll,
  toastTimer,
  uploads = [],
  pending = [],
  failed = [],
  opMode,
  adding = false,
  dirty = false,
  epoch = 0,
  cursor = 0,
  work = false;
const row = () => B.rows[active],
  o = () => B.opts;
const T = (t) => {
  t = +t || 0;
  return [Math.floor(t / 3600), Math.floor((t % 3600) / 60), Math.floor(t % 60)]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
};
const btn = (a, label, cls = "", attr = "") =>
  `<button type="button" class="${cls}" data-a="${a}" ${attr}>${label}</button>`;
const link = (f) =>
  `<a class="link" href="${E(f.url)}?download=true" download>${E(f.name)} ↓</a>`;
function say(m) {
  const node = $("#notice");
  node.textContent = m;
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (node.hidden = true), 6200);
}
async function api(url, body) {
  const options = { headers: { "X-Studio": "4" } };
  if (body !== undefined) {
    options.method = "POST";
    if (body instanceof FormData) options.body = body;
    else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
  }
  const r = await fetch(url, options);
  let v = await r.json().catch(() => ({}));
  if (!r.ok)
    throw Error(
      typeof v.detail === "string"
        ? v.detail
        : "Không thể hoàn thành yêu cầu · " + r.status,
    );
  return v;
}
function path(t = "") {
  return "/api/batches741/" + B.id + t;
}
function canLeave() {
  return !dirty || confirm("Có chỉnh sửa chưa lưu. Bỏ thay đổi này?");
}
async function home() {
  ++epoch;
  clearTimeout(poll);
  dirty = false;
  B = null;
  D = null;
  localStorage.removeItem("last741");
  $("#desk").hidden = true;
  $("#home").hidden = false;
  let results = [], homeErr = "";
  try {
    results = await api("/api/batches741");
  } catch (e) {
    homeErr = e.message || "Không tải được danh sách lô cũ.";
  }
  $("#home").innerHTML =
    `<span class="eyebrow">Bàn dựng video</span><h1>Bạn muốn làm gì hôm nay?</h1><div class="modes">${Object.keys(
      modes,
    )
      .map((k, i) =>
        btn(
          "new",
          `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="${icons[i]}"/></svg><b>${modes[k]}</b><span>${desc[i]}</span><em>${k === "narration" ? "Video hoặc kịch bản và ảnh" : "Chọn video"} →</em>`,
          "mode",
          'data-mode="' + k + '"',
        ),
      )
      .join(
        "",
      )}</div><h2>Lô gần đây</h2>${homeErr ? `<p class="bad">Lỗi đọc lô cũ: ${E(homeErr)}</p>` : ""}${results.map((x) => `<div class="recent746 bar">${btn("open", `<div class="wrap"><b>${E(x.name)}</b><br><small>${modes[x.mode]} · ${x.n} video · ${new Date(x.updated * 1000).toLocaleString("vi-VN")}${x.error ? " · " + E(x.error) : ""}</small></div><span>${status[x.status] || "Đã nhận"} →</span>`, "recent bar grow746", 'data-id="' + x.id + '"')}${btn("delBatch746", "Xóa", "bad del746", 'data-id="' + x.id + '" data-name="' + E(x.name) + '" title="Xóa dữ liệu lô này"')}</div>`).join("") || "<p>Chọn chế độ phía trên để bắt đầu. Có thể dùng lại video đã nhập trước đây.</p>"}`;
}
async function loadInit() {
  init = await api("/api/init");
}
async function uploadDialog(mode, more) {
  adding = more;
  opMode = mode;
  uploads = [];
  pending = [];
  failed = [];
  $("#fromText").hidden = mode !== "narration";
  $("#fromText").open = false;
  $("#storyStatus").textContent = "";
  $("#heading").textContent = modes[mode];
  $("#import").showModal();
  $("#old").innerHTML = "Đang đọc…";
  showUploads();
  await loadInit();
  $("#old").innerHTML =
    init.projects
      .filter(
        (x) =>
          x.media_kind !== "audio" &&
          (!adding || !B.rows.some((r) => r.id === x.id)),
      )
      .map(
        (x) =>
          `<label class="check"><input type="checkbox" value="${x.id}">${E(x.original)} · ${T(x.seconds)}</label>`,
      )
      .join("") || "Chưa có dự án khác.";
}
function showUploads() {
  $("#uploaded").innerHTML =
    uploads
      .map(
        (x, i) =>
          `<div>${i + 1}. ${E(x.original)} <small>${T(x.seconds)}</small></div>`,
      )
      .join("") + failed.map((x) => `<p class="bad">${E(x)}</p>`).join("");
  $("#summary").textContent =
    `${uploads.length} video đã nhận · ${pending.length} phụ đề`;
}
const nameKey = (f) =>
  f
    .replace(/\.[^.]+$/, "")
    .replace(/[._ -](vi|vie|vn|vietnamese|vietsub)$/i, "")
    .normalize("NFC")
    .toLocaleLowerCase();
async function upload(files) {
  $("[data-a=create]").disabled = true;
  $("[data-a=pick]").disabled = true;
  failed = [];
  try {
    for (const f of [...files].sort((a, b) =>
      a.name.localeCompare(b.name, "vi", { numeric: true }),
    )) {
      if (/\.(srt|vtt|ass)$/i.test(f.name)) {
        pending.push(f);
        continue;
      }
      $("#summary").textContent = "Đang nhận " + f.name;
      const fd = new FormData();
      fd.append("file", f);
      try {
        const item = await api("/api/workbench/media?workflow=" + opMode, fd);
        item.filename = f.name;
        uploads.push(item);
      } catch (e) {
        failed.push(f.name + " · " + e.message);
      }
      showUploads();
    }
  } finally {
    showUploads();
    $("[data-a=create]").disabled = false;
    $("[data-a=pick]").disabled = false;
    $("#uploads").value = "";
  }
}
async function attach(pid, file) {
  const fd = new FormData();
  fd.append("file", file);
  B = await api(path("/sub/" + pid + "?rev=" + B.rev), fd);
}
async function create() {
  if (
    failed.length &&
    !confirm("Một số tệp tải lỗi. Chỉ mở các video đã nhận?")
  )
    return;
  const picks = all("#old input:checked").map((x) =>
    init.projects.find((y) => y.id === x.value),
  );
  const added = [...uploads, ...picks].sort((a, b) =>
    a.original.localeCompare(b.original, "vi", { numeric: true }),
  );
  const ids = [
    ...(adding ? B.rows.map((r) => r.id) : []),
    ...added.map((x) => x.id),
  ];
  if (!added.length || ids.length > 20)
    throw Error("Chọn thêm video. Tối đa 20 tập trong một lô.");
  const opts = {
    mode: opMode,
    shotcraft744: "deep",
    cloud_sub: true,
    qc_auto_srt: true,
    qc_auto_blur: false,
    qc_use_qwen_vl: false,
    translation: "auto",
    writer: "auto",
    rewrite: opMode === "review" ? "auto" : "none",
    whisper: init.installed_whisper743?.[0] || "large-v3-turbo",
    original: opMode === "vietsub" ? 100 : opMode === "narration" ? 15 : 0,
    combined: opMode === "review" && ids.length > 1,
  };
  B = adding
    ? await api(path("/save"), { ids, rev: B.rev })
    : await api("/api/batches741", { ids, opts });
  let unmatched = [];
  for (const f of pending) {
    const same = added.filter(
      (x) =>
        nameKey(x.filename || x.original.replace(/^Film_/, "")) ===
        nameKey(f.name),
    );
    if (
      same.length !== 1 ||
      pending.filter((x) => nameKey(x.name) === nameKey(f.name)).length > 1
    ) {
      unmatched.push(f.name);
      continue;
    }
    try {
      await attach(same[0].id, f);
    } catch (e) {
      unmatched.push(f.name + " · " + e.message);
    }
  }
  $("#import").close();
  await enter(B.id);
  if (unmatched.length)
    alert(
      "Chưa gắn được các tệp sau. Chọn từng tập → Phụ đề → Nhập SRT để gắn đúng nguồn.\n" +
        unmatched.join("\n"),
    );
}
async function enter(id) {
  clearTimeout(poll);
  active = 0;
  cursor = 0;
  tab = 0;
  dirty = false;
  D = null;
  if (B?.id !== id) {
    directory744 = null;
    autoCopy744 = null;
    copyMessage744 = "";
  }
  B = await api("/api/batches741/" + id);
  localStorage.setItem("last741", id);
  if (!init) await loadInit();
  $("#home").hidden = true;
  $("#desk").hidden = false;
  if (B.ticket || B.status === "done") tab = 7;
  else if (B.status === "error") {
    active = Math.max(
      0,
      B.rows.findIndex((x) => x.status === "error"),
    );
    tab = target744(row());
  }
  await refresh();
}
function chrome() {
  const r = row(),
    n = B.stage,
    ready = B.status === "ready",
    running = B.running;
  $("#mode").textContent =
    modes[o().mode] + "  /  " + (o().combined ? "Bản tổng hợp" : "Xuất riêng");
  $("#project").textContent = o().title || r.name.replace(/^Film_/, "");
  $("#count").textContent = B.rows.length + " video";
  $("[data-a=more]").disabled = running;
  $("#actions").innerHTML = running
    ? btn("stop", "Dừng sau tác vụ", "bad")
    : btn("delBatch746", "Xóa lô", "bad", 'data-id="' + B.id + '" data-name="' + E(o().title || r.name) + '"') + btn("ai744", "Dịch & AI") +
      btn("run1", "Lấy sub toàn bộ · tiếng Việt") +
      btn("run2", "Kiểm tra đầu/đuôi") +
      btn(
        "run7",
        B.status === "error"
          ? "Chạy lại phần lỗi"
          : ready
            ? "Cập nhật bản duyệt"
            : "Chạy đến bước duyệt",
        "main",
      );
  const next =
    B.status === "error"
      ? "Đang dừng · " +
        B.rows.filter((r) => r.status === "error").length +
        " tập lỗi"
      : n < 8
        ? "Tiếp theo · " + B.stages[n + 1]
        : "Bước cuối";
  const bs745 = B.batch_summary || { total: B.rows.length, completed: B.completed, errors: B.rows.filter((x) => x.status === "error").length, running: B.rows.filter((x) => x.status === "running").length, waiting: B.rows.filter((x) => x.status === "waiting").length, with_vi: B.rows.filter((x) => x.subs > 0).length };
  const firstErr745 = B.rows.findIndex((x) => x.status === "error");
  const cur756 = row() || B.rows[0] || { seconds: 0, name: "", message: "" };
  const opts756 = o();
  const detailMap756 = { concise: "Cô đọng", balanced: "Cân bằng", detailed: "Chi tiết" };
  const modeLabel756 = detailMap756[opts756.detail_level] || "Cân bằng";
  const targetLabel756 =
    opts756.duration_mode === "manual" && (+opts756.target_seconds > 0 || +opts756.duration > 0)
      ? T(+opts756.target_seconds > 0 ? +opts756.target_seconds : +opts756.duration * 60)
      : "Auto";
  const aiBadge756 =
    opts756.gemini_billing_mode === "paid" ? "Gemini Paid" : "Gemini Auto";
  const errRow756 = firstErr745 >= 0 ? B.rows[firstErr745] : null;
  const stagePct756 = B.rows.length ? Math.round((100 * B.completed) / B.rows.length) : 0;
  const stageRows756 = B.stages
    .slice(1)
    .map((s, i) => {
      const idx = i + 1;
      const isErr = B.status === "error" && n === idx;
      const isDone = n > idx || (n === idx && B.completed >= B.rows.length && B.status !== "error");
      const isNow = n === idx && !isDone && !isErr;
      const cls = isDone ? "done" : isErr ? "err" : isNow ? "now" : "wait";
      const icon = isDone ? "✓" : isErr ? "!" : isNow ? "↻" : "";
      const stTxt = isDone
        ? "Hoàn tất"
        : isErr
          ? "Cần sửa"
          : isNow
            ? "Đang xử lý"
            : "Chờ";
      const tStr = B.timings[idx] !== undefined ? ` · ${B.timings[idx]}s` : "";
      return `<div class="v756-step ${cls}"><span class="v756-dot">${icon}</span><span class="v756-step-name">${E(s)}</span><span class="v756-step-state">${stTxt}${tStr}</span></div>`;
    })
    .join("");
  const recoverCard756 = errRow756
    ? `<div class="v756-recover">
         <div class="v756-recover-head">
           <span>🔧 Tự động phục hồi · Tập ${firstErr745 + 1}</span>
           ${btn("choose", "Mở tập lỗi", "warn", 'data-i="' + firstErr745 + '"')}
         </div>
         <p class="v756-recover-msg">${E(errRow756.message || B.message || "Giữ lại các cảnh đã hợp lệ. Chỉ phân tích và viết lại phần bị lỗi.")}</p>
         <div class="v756-bar"><div style="width:${Math.max(12, errRow756.percent || stagePct756 || 35)}%"></div></div>
         <div class="v756-recover-foot"><span>${E(aiBadge756)} · kiểm tra bằng chứng</span><span>Sẵn sàng thử lại</span></div>
       </div>`
    : "";
  $("#progress").innerHTML = `
    <section class="v756-dash">
      ${B.notice744 ? `<p class="warn">${E(B.notice744)}</p>` : ""}
      <div class="v756-top">
        <div>
          <span class="v756-eyebrow">Dự án hiện tại</span>
          <div class="v756-title">${E(opts756.title || B.name || "Anime Review YouTube")}</div>
        </div>
        <span class="v756-badge">${E(aiBadge756)}</span>
      </div>
      <div class="v756-kpis">
        <div class="v756-kpi"><span>Video nguồn</span><b>${T(cur756.seconds)}</b></div>
        <div class="v756-kpi"><span>Thời lượng đích</span><b>${E(targetLabel756)}</b></div>
        <div class="v756-kpi"><span>Chế độ</span><b>${E(modeLabel756)}</b></div>
      </div>
      <div class="v756-card">
        <div class="v756-card-head">
          <b>Tiến trình xử lý</b>
          <small>${bs745.completed}/${bs745.total} video · ${E(next)}</small>
        </div>
        <div class="v756-steps">${stageRows756}</div>
        <div class="v756-bar v756-bar-thin"><div style="width:${stagePct756}%"></div></div>
        <div class="v756-status ${B.status === "error" ? "bad" : ready ? "good" : "muted"}">${E(B.message)}</div>
      </div>
      ${recoverCard756}
      <nav class="v756-quick">
        <button data-a="tab" data-i="0" class="v756-qbtn ${tab === 0 ? "active" : ""}"><span>⚙</span>Thiết lập</button>
        <button data-a="tab" data-i="3" class="v756-qbtn ${tab === 3 ? "active" : ""}"><span>▤</span>Nội dung</button>
        <button data-a="tab" data-i="7" class="v756-qbtn ${tab === 7 ? "active" : ""}"><span>✓</span>Kiểm duyệt</button>
        <button data-a="tab" data-i="7" class="v756-qbtn"><span>↓</span>Xuất video</button>
      </nav>
    </section>`;
  const c = $("#cards"),
    top = c.scrollTop,
    left = c.scrollLeft;
  c.innerHTML = B.rows
    .map(
      (x, i) =>
        (() => { const [sb, sc] = subBadge745(x); return `<div class="card ${active === i ? "sel" : ""} ${x.status === "error" ? "err745" : ""}" data-a="choose" data-i="${i}" tabindex="0"><div><img loading="lazy" alt="" src="/api/still/${x.id}?ms=${Math.min(2500, Math.round(x.seconds * 320))}"><small>${T(x.seconds)}</small></div><div><b title="${E(x.name)}">Tập ${i + 1} · ${E(x.name.replace(/^Film_/, ""))}</b><div class="inline"><span class="pill745 ${sc}">${E(sb)}</span><small>${x.done}/8 bước</small></div><span class="${x.status === "error" ? "bad" : x.status === "done" ? "good" : ""}">${status[x.status]} · ${E(x.message)}</span>${running ? "" : btn("watch", "▶", "", 'data-i="' + i + '" title="Xem nguồn"') + btn("up", "↑", "", 'data-i="' + i + '" title="Đưa lên"') + btn("down", "↓", "", 'data-i="' + i + '" title="Đưa xuống"') + btn("remove", "×", "", 'data-i="' + i + '" title="Bỏ khỏi lô"')}</div></div>`; })(),
    )
    .join("");
  c.scrollTop = top;
  c.scrollLeft = left;
  $("#tabs").innerHTML = tabs
    .map((s, i) =>
      o().mode !== "review" && i === 4
        ? ""
        : btn(
            "tab",
            i === 3 && o().mode === "vietsub" ? "Bản dịch" : s,
            i === tab ? "active" : "",
            'data-i="' + i + '"',
          ),
    )
    .join("");
}
async function refresh() {
  const token = ++epoch;
  dirty = false;
  chrome();
  clearTimeout(poll);
  if (B.running) {
    $("#panel").innerHTML =
      `<h2>${B.stages[B.stage]}</h2><p>Đang xử lý lô. Kết quả mỗi tập được lưu riêng trước khi sang bước tiếp.</p>${B.rows.map((r, i) => `<div class="entry"><b>${i + 1}. ${E(r.name)}</b><div class="progress"><div style="width:${r.status === "waiting" ? 0 : r.percent || 0}%"></div></div><small>${E(r.message)}</small></div>`).join("")}`;
    poll = setTimeout(async () => {
      try {
        const next = await api(path());
        if (token !== epoch) return;
        B = next;
        if (!B.running && B.status === "error") {
          const fail = B.rows.findIndex((r) => r.status === "error");
          if (fail >= 0) active = fail;
        }
        if (!B.running)
          tab =
            B.status === "error"
              ? target744(row())
              : {
                  1: 1,
                  2: 2,
                  3: o().mode === "review" ? 4 : 2,
                  4: 3,
                  5: 3,
                  6: 5,
                  7: 7,
                  8: 7,
                }[B.stage] || 0;
        await refresh();
      } catch (e) {
        say(e.message + " · Mở lại lô để kiểm tra.");
      }
    }, 950);
    return;
  }
  const val = await api(path("/detail/" + row().id));
  if (token !== epoch) return;
  D = val;
  cursor = 0;
  panel();
  if (tab === 7 && B.status === "done" && autoCopy744 === B.id) {
    autoCopy744 = null;
    $("article").scrollIntoView({ block: "start" });
    await copyFiles744();
  }
}
const input = (name, label, v, kind = "text", attr = "") =>
  `<label class="field">${label}<input name="${name}" type="${kind}" value="${E(v)}" ${attr}></label>`;
const area = (k, label, v, attr = "") =>
  `<label class="field wide">${label}<textarea name="${k}" ${attr}>${E(v)}</textarea></label>`;
const check = (k, label, v) =>
  `<label class="check"><input type="checkbox" name="${k}" ${v ? "checked" : ""}>${label}</label>`;
const select = (k, label, opts, v = o()[k]) =>
  `<label class="field">${label}<select name="${k}">${Object.entries(opts)
    .map(
      ([key, val]) =>
        `<option value="${E(key)}" ${String(v) === key ? "selected" : ""}>${E(val)}</option>`,
    )
    .join("")}</select></label>`;
const num = (k, label, min, max, step = 1) => {
  const raw = o()[k];
  const val = raw === undefined || raw === null || raw === "" ? (min > 0 ? min : 0) : raw;
  return input(k, label, val, "number", `min="${min}" max="${max}" step="${step}" title="Từ ${min} đến ${max}"`);
};
const lang = {
  auto: "Tự nhận diện",
  vi: "Tiếng Việt",
  ja: "Tiếng Nhật",
  zh: "Tiếng Trung",
  ko: "Tiếng Hàn",
  en: "Tiếng Anh",
};
const sourceModes = {
  auto: "Tự động · SRT, nhúng, OCR hoặc thoại",
  speech: "Nghe thoại · Whisper",
  screen: "Chữ trên hình · OCR",
  both: "OCR và thoại",
};
const foot = (a, label, help = "") =>
  `<div class="foot bar"><small>${help}</small>${btn(a, label, "main")}</div>`;
let profiles743 = [];
function profileLabel(v) {
  return [
    v.name || v.id,
    v.language || "Chưa rõ ngôn ngữ",
    v.engine,
    v.kind,
    v.id !== v.name ? v.id : "",
  ]
    .filter(Boolean)
    .join(" · ");
}
function voices(provider, voice) {
  const bag = init.voices[provider]?.models || {},
    names = Object.values(bag)[0] || [];
  if (provider === "vieneu_clone") {
    const s0 = o();
    const vm = s0.voice_model || "VieNeu-TTS v3 Turbo";
    const refVal = s0.ref || "";
    const rtVal = s0.reference_text || "";
    const ctVal = s0.cit_threads ?? 0;
    const csVal = !!s0.consent;
    return (
      `<div class="wide clone750">` +
      select("voice_model", "Mô hình VieNeu Clone", {
        "VieNeu-TTS v3 Turbo": "VieNeu-TTS v3 Turbo (48kHz · khuyên dùng, rõ & hay)",
        "VieNeu-TTS v3 Nano": "VieNeu-TTS v3 Nano (nhẹ CPU)",
      }, vm) +
      `<label class="field">Mẫu giọng tham chiếu (.wav / .mp3 / .m4a)` +
      `<div class="inline"><input name="ref" value="${E(refVal)}" placeholder="Chưa tải mẫu giọng" readonly>` +
      `<input type="file" id="cloneFile750" accept=".wav,.mp3,.m4a,.aac,.flac,.ogg,.webm" hidden>` +
      `${btn("uploadClone750", "Tải mẫu giọng", "primary749")}</div></label>` +
      `<label class="field">Lời mẫu đúng từng chữ (giúp clone chuẩn, ít lỗi đọc)<input name="reference_text" value="${E(rtVal)}" placeholder="Gõ chính xác câu nói trong file mẫu giọng…" maxlength="1000"></label>` +
      `${num("cit_threads", "Số luồng CPU (0 = tự động)", 0, 32)}` +
      `${check("consent", "Tôi xác nhận có quyền sử dụng mẫu giọng này", csVal)}` +
      `<small class="muted">Hỗ trợ mẫu 2,5–30 giây (tốt nhất 5–15 giây sạch tiếng nền, trọn câu, không nhạc/vang, nói tự nhiên và điền đúng lời mẫu).</small>` +
      `</div>`
    );
  }
  if (provider === "voicebox_tts") {
    const vi = profiles743.filter((v) =>
      /^(vi|vie|vietnamese)([-_]|$)/i.test(v.language),
    );
    const choices = [
      ["", "Chọn giọng Việt…"],
      ...vi.map((v) => [v.id, profileLabel(v)]),
    ];
    if (voice && !vi.some((v) => v.id === voice))
      choices.push([voice, voice + " · nạp để kiểm tra"]);
    return (
      select("voice", "Giọng Voicebox", Object.fromEntries(choices), voice) +
      btn("vb743", "Nạp danh sách giọng") +
      `<small>${profiles743.length ? vi.length + " giọng Việt / " + profiles743.length + " giọng. " + (vi.length ? "" : "Dùng Piper hoặc VieNeu để đọc tiếng Việt.") : "Nạp giọng để xem tên, ngôn ngữ và bộ máy đọc."}</small>` +
      (profiles743.length
        ? `<details><summary>Xem tất cả hồ sơ</summary>${profiles743.map((v) => "<p>" + E(profileLabel(v)) + "</p>").join("")}</details>`
        : "")
    );
  }
  return select(
    "voice",
    "Giọng đọc",
    Object.fromEntries([
      ["", names[0] ? names[0] + " · mặc định" : "Mặc định"],
      ...names.filter(Boolean).map((n) => [n, n]),
    ]),
    voice,
  );
}
function scriptStatus743(info) {
  if (!info?.engine) return "";
  return `<div class="entry"><b>${E(info.engine)}</b> · ${E(info.provider)} · dùng lại ${info.reused} cảnh${info.warning ? `<p class="warn">${E(info.warning)}</p>` : ""}</div>`;
}
const ocr742 = {
  smart: "Tự động · FFmpeg + Tesseract, dự phòng Paddle",
  raster: "FFmpeg + Tesseract 7.43",
  paddle: "Paddle trực tiếp · bỏ qua VideoSubFinder",
  tesseract: "Tesseract hệ thống",
  vse: "VSE · VideoSubFinder cũ",
};
const ocrLanguages = {
  auto: "Tự dò · 5 ngôn ngữ",
  vi: "Việt",
  ja: "Nhật",
  zh: "Trung giản thể",
  en: "Anh",
  ko: "Hàn",
};
const refs742 = (text) =>
  text
    .split(/\s+/)
    .filter((url) => /^https:\/\//i.test(url))
    .map(
      (url, i) =>
        `<a target="_blank" rel="noopener noreferrer" class="link" href="${E(url)}">Nguồn ${i + 1} ↗</a>`,
    )
    .join(" ");
function film742(s) {
  return `<div class="bar"><h2>Hồ sơ phim</h2><small>Áp dụng cho lô đang mở</small></div>
<div class="fields">${input("title", "Tên phim · sửa trực tiếp", s.title)}${input("year", "Năm phát hành", s.year)}
<div class="inline wide">${btn("fromFile", "Lấy tên tập đang chọn")}${btn("lookupLocal", "Hồ sơ có sẵn")}${btn("lookupGemini", "Google qua Gemini", "main")}${btn("lookupOpenai", "OpenAI · tìm web")}${btn("lookupGoogle", "Google AI Mode ↗")}</div>
<small id="profileStatus" class="wide">Tra cứu theo tên và năm. Hai nút API chỉ điền ô trống, có thể tính phí. Đối chiếu rồi lưu. Google AI Mode mở trang tìm kiếm.</small>
<div class="inline wide" id="lookupRefs">${refs742(s.sources || "")}</div></div>
<details id="filmInfo"><summary>Thông tin, tên chuẩn và nguồn đối chiếu</summary><div class="fields">${input("original_title", "Tên gốc", s.original_title)}${input("country", "Quốc gia", s.country)}${input("genre_text", "Thể loại phim", s.genre_text)}${input("focus", "Nhân vật và tình tiết ưu tiên", s.focus)}${area("characters", "Nhân vật · Tên | vai trò", s.characters)}${area("story_context", "Bối cảnh phim", s.story_context)}${area("glossary", "Bảng tên · tên gốc = tên Việt", s.glossary)}${area("sources", "Liên kết tham khảo", s.sources)}</div></details>`;
}
function config() {
  const s = o(),
    review = s.mode === "review",
    dub = s.mode !== "vietsub";
  return `<section class="ai744" id="ai744"><div class="bar"><h2>Dịch & AI</h2><small id="keyState" class="${B.has_key744 ? "good" : "warn"}">${B.has_key744 ? (B.session_key744 ? "Có khóa tạm trong Studio" : "Có khóa từ .env") : "Chưa có khóa Gemini"}</small></div>
 <div class="fields">${select("translation", "Dịch phụ đề", { auto: "Auto · Gemini cả tập → Ollama", gemini: "Gemini · toàn bộ SRT theo tập", ollama: "Ollama · cục bộ", m2m100: "M2M100 · cục bộ", original: "Chỉ nhận bản tiếng Việt" })}
 ${select("gemini_billing_mode", "Chế độ chi phí Gemini", {free:"Free Tier",paid:"Trả phí theo dự án"})}
 ${select("gemini_model", "Gemini · dịch và viết", { "": "Theo .env, nếu trống tự chọn", auto: "Auto · dùng danh sách của khóa hiện tại", ...(s.gemini_model ? {[s.gemini_model]:s.gemini_model} : {}) })}
 ${btn("models764", "Kiểm tra danh sách Gemini của khóa")}
 ${check("gemini_free_confirmed764", "Tôi xác nhận khóa hiện tại thuộc dự án Free Tier", !!s.gemini_free_confirmed764)}
 ${check("gemini_paid_confirmed764", "Cho phép phát sinh phí Gemini cho lô này khi chọn Trả phí", !!s.gemini_paid_confirmed764)}
 ${check("allow_ollama_fallback764", "Cho phép chuyển sang Ollama cục bộ khi Gemini lỗi", !!s.allow_ollama_fallback764)}

 ${select("shotcraft744", "Video Shotcraft · kiểm tra tại máy", { deep: "Kỹ · từng bước + giải mã toàn phim", fast: "Nhanh · từng bước + tối đa 18 khung", off: "Chỉ dùng kiểm tra chuẩn của Studio" })}
 ${select("model", "Ollama · mô hình trên máy", { [s.model]: s.model, "qwen2.5vl:3b": "Qwen 2.5 VL · 3B", "qwen2.5vl:7b": "Qwen 2.5 VL · 7B" })}
 ${check("cloud_sub", "Cho phép Gemini nhận toàn bộ SRT từng tập khi cần dịch, tên phim, bảng tên và dữ kiện cảnh khi viết.", s.cloud_sub)}
 ${check("qc_strict_block", "Chặn xuất khi thiếu kiểm tra bắt buộc (Anime YouTube Full luôn bật)", !!s.qc_strict_block)}
 ${check("qc_auto_srt", "Kiểm duyệt 4 lớp: Tự truyền file .srt cho anchor-sub-sync đo lệch nhịp (>150ms)", s.qc_auto_srt !== false)}
 ${check("qc_auto_blur", "Kiểm duyệt 4 lớp: Gợi ý lệnh làm mờ qua SafeVision (không tự đổi hình)", !!s.qc_auto_blur)}
 ${check("qc_use_qwen_vl", "Kiểm duyệt 4 lớp: Tự bật Qwen2.5-VL (Ollama cục bộ) soi đè chữ, OP/ED và khớp cảnh", !!s.qc_use_qwen_vl)}
 <small class="wide">Chế độ Kỹ kiểm tra thêm rãnh âm và hình thành phẩm, có thể tăng thời gian xuất. Lỗi dữ liệu chặn bước tiếp. Cảnh tối, lời lặp hoặc giọng nhỏ được đánh dấu để bạn xem.</small>
 <small class="wide">Tự lấy bản dịch về đúng tập và giữ giờ gốc. Khi Gemini không dùng được, Auto thử Ollama đã cài. Hạn mức và phí tùy dự án API. Kiểm tra tài khoản trước khi chạy.</small>
 <div class="inline wide"><input type="password" autocomplete="off" id="key744" placeholder="Khóa Gemini chỉ cho phiên này" aria-label="Khóa Gemini">${btn("key744", "Dùng khóa tạm")}${btn("clearKey744", "Bỏ khóa tạm")}</div>
 <small class="wide">Khóa tạm dùng chung đến khi tắt Studio trên máy này. Để dùng lâu dài, lưu GEMINI_API_KEY trong .env rồi mở lại Studio. Bộ viết cũ 7.42 dùng khóa .env.</small>
 <div class="inline wide">${btn("settings", "Lưu thiết lập")}${btn("saveRun744", "Lưu và lấy sub toàn bộ", "main")}${review ? btn("gotoWriter744", "Mô hình viết ↓") : ""}</div></div></section>${film742(s)}<h3 class="subhead">Phụ đề tiếng Việt · cả lô</h3><div class="fields">${select("combined", "Phạm vi xuất", { false: "Mỗi tập một bộ tệp", true: "Ghép theo thứ tự · dùng một timeline" }, s.combined)}
 ${select("source_language", "Ngôn ngữ nguồn", lang)}${select("subtitle_mode", "Lấy phụ đề", sourceModes)}
 ${select("subtitle_screen_lang", "Chữ trên màn hình", ocrLanguages)}${select("subtitle_ocr", "Bộ đọc chữ", ocr742)}
${check("rescue743", "Phục hồi SRT Việt có nhiều mảnh OCR hỏng · lưu bản trước và nhật ký", s.rescue743)}<small class="wide">Giữ bản gốc riêng. Whisper đã tìm thấy trên máy · ${E(init.installed_whisper743?.join(", ") || "chưa thấy mẫu, chạy BAT_DAU_744.bat hoặc TAI_WHISPER_741.bat")}. Với video lồng tiếng, chọn Nghe thoại và ngôn ngữ Tiếng Việt. Nếu chọn OCR và thoại, cả hai nguồn phải đủ. Chế độ tự động có thể dùng thoại khi thiếu chữ hình. ${D.ocr_ready ? "Đã nạp được bộ OCR 5 ngôn ngữ." : "Chạy CAI_OCR_742.bat để kích hoạt OCR trực tiếp."}</small>${select("subtitle_quality", "Chất lượng nhận dạng", { fast: "Nhanh", balanced: "Cân bằng", accurate: "Kỹ" })}
 ${select("whisper", "Whisper đã tải trên máy", { tiny: "Tiny", base: "Base", small: "Small", medium: "Medium", "large-v3-turbo": "Large v3 Turbo" })}${num("subtitle_audio_track", "Rãnh tiếng · bắt đầu từ 0", 0, 20)}${num("workers", "Số tập chạy song song tối đa", 1, 3)}${check("music", "Dò nhạc hai đầu bằng Sherpa ONNX", s.music)}${review ? check("fast740", "Quét nhanh 6 khung hình/giây", s.fast740) : ""}${select("subtitle_region", "Vùng OCR", { bottom: "Phía dưới", full: "Toàn khung hình" })}${check("gpu", "Thử mã hóa GPU, dự phòng CPU", s.gpu)}</div>
 <h3 class="subhead">${review ? "Cốt truyện và độ dài" : "Giữ trọn diễn biến"}</h3><div class="fields">
 ${
   review
     ? select("genre", "Thể loại", init.genres) +
       select("engine743", "Bộ viết kịch bản", {
         acs: "Tự động · AI Content Studio",
         mn: "Movie Narrator · theo từng diễn biến",
         mix: "Kết hợp · ACS + Movie Narrator",
         classic: "Studio 7.42 · bộ viết cũ",
       }) +
       select("writer", "Mô hình viết", {
         auto: "Auto · Gemini → Ollama",
         ollama: "Ollama · trên máy",
         gemini: "Gemini · ưu tiên Free Tier (.env)",
         extract: "Trích lời nguồn · tự biên tập, không AI",
       }) +
       check(
         "local743",
         "Dùng Ollama đã cài khi Gemini bị giới hạn hoặc chưa cấu hình",
         s.local743,
       ) +
       check(
         "draft743",
         "Cho phép dùng trích đoạn nguồn làm nháp khi AI chưa đạt · đánh dấu để duyệt",
         s.draft743,
       ) +
       `<small class="wide">${B.has_key744 ? "Đã có khóa Gemini." : "Chưa thấy khóa Gemini. Điền GEMINI_API_KEY trong .env và mở lại Studio."} AI Content Studio chấm điểm và viết theo cảnh. Movie Narrator chuyển diễn biến thành lời kể. Chọn Kết hợp để áp dụng cả hai trong một lượt gọi. Auto kết hợp chỉnh nhịp ngay khi viết review để tiết kiệm lượt gọi. Bộ cũ 7.42 dùng cấu hình riêng.</small>
       <div class="fields wide" id="mnOpts" ${["mn", "mix"].includes(s.engine743) ? "" : "hidden"}>
       ${select("perspective743", "Góc kể Movie Narrator", { omniscient: "Ngôi thứ ba", detective: "Điều tra", character: "Theo nhân vật" })}
       ${input("focus743", "Nhân vật trọng tâm", s.focus743)}
       ${select("pace743", "Nhịp kể", { brisk: "Nhanh, gọn", measured: "Rõ ràng", languid: "Chậm, lắng đọng" })}</div>` +
       select("local_vision_policy", "Đọc cảnh", {
         dialogue: "Dựa trên sub và điểm chuyển hình",
         auto: "Đọc ảnh khi cần · Ollama",
         full: "Đọc ảnh đầy đủ · Ollama",
       }) +
       num("duration", "Phút mục tiêu · 0 tự tính", 0, 600) +
       `<div class="inline wide">${[2, 3, 5, 60, 90, 120].map((n) => btn("minutes", n + " phút", "", 'data-i="' + n + '"')).join("")}<small>Áp dụng cho mỗi thành phẩm</small></div>`
     : ""
 }
 ${dub ? select("rewrite", "Chỉnh lời theo nhịp drama", { auto: "Auto · Gemini → Ollama", none: "Không viết lại", ollama: "Ollama · trên máy", gemini: "Gemini · theo nhóm cảnh" }) : ""}
 ${check("permission", "Tôi có quyền dùng nguồn để dựng 1:1 hoặc viết lại", s.permission)}
 </div>
 <h3 class="subhead">Self-Healing Quality Control v7.63</h3>
 <div class="fields wide preset750bar">
  <div class="inline">
   ${btn("applyYt753", "Áp dụng: Anime Review YouTube – Full Story AI (16:9 · 7.5 phút)", "primary749")}
   ${btn("audit753", "Kiểm tra đọc sub & điểm chất lượng")}
  </div>
  <small id="deep753Out" class="muted">Thời lượng tự động theo mật độ nội dung (Cô đọng / Cân bằng / Chi tiết) · Gemini Auto ưu tiên model phù hợp · ưu tiên 0 đoạn đọc nguyên sub.</small>
 </div>
 <h3 class="subhead">Mẫu cấu hình tái sử dụng</h3>
 <div class="fields wide preset750bar">
  <div class="inline">
   <select id="presetPick750"><option value="">-- Chọn mẫu đã lưu --</option>${presets750.map((p) => `<option value="${E(p.name)}">${E(p.name)}</option>`).join("")}</select>
   ${btn("applyPreset750", "Áp dụng mẫu")}
   ${btn("delPreset750", "Xóa mẫu", "bad748")}
  </div>
  <div class="inline">
   <input id="presetName750" placeholder="Tên mẫu (vd: Anime Vietsub 9:16 + Clone)" maxlength="80">
   ${btn("savePreset750", "Lưu mẫu hiện tại", "primary749")}
   ${btn("loadPresets750", "Tải lại danh sách")}
  </div>
 </div>
 ${
   dub
     ? `<h3 class="subhead">Giọng và âm thanh</h3><div class="fields">${select("voice_provider", "Bộ giọng", { piper_tts: "Piper CPU", vieneu_tts: "VieNeu", vieneu_clone: "VieNeu · Giọng mẫu (Clone)", voicebox_tts: "Voicebox trên PC" })}<div id="voiceList">${voices(s.voice_provider, s.voice)}</div>
 <div class="wide">${init.piper ? "" : btn("piper743", "Cài Piper tiếng Việt")}<label class="field">Câu nghe thử<input id="voiceText743" maxlength="320" value="Lan mở cánh cửa. Điều gì đang chờ cô ở phía sau?"></label><div class="inline">${btn("hear743", "▶ Nghe thử giọng")}<span id="sound743"></span></div></div>${num("speed", "Tốc độ giọng", 0.7, 1.3, 0.01)}${num("voice_gain", "Âm lượng giọng (%)", 0, 180)}${review ? num("pause", "Nghỉ giữa câu (ms)", 0, 1000) : ""}</div>`
     : ""
 }
 <h3 class="subhead">Hình và phụ đề</h3><div class="fields">${num("original", "Âm gốc (%)", 0, 100)}${select("transition", "Chuyển giữa các đoạn", { cut: "Cắt thẳng", fade: "Mờ dần 3 khung mỗi đầu" })}
 ${select("look", "Ánh sáng và màu", { neutral: "Màu gốc", warm: "Ấm · sáng nhẹ", cool: "Lạnh · tương phản", noir: "Đen trắng" })}${select("framing", "Bố cục", { fit: "Giữ trọn khung", fill_blur: "Đầy khung nền mờ (giữ trọn cảnh)", close: "Cận giữa nhẹ", left: "Cận trái", right: "Cận phải", push: "Tiến chậm vào giữa" })}
 ${select("format", "Xuất thành phẩm", { ...(review ? {} : { copy: "1:1 · giữ luồng hình + sub mềm MKV + SRT" }), both: "Video có chữ + SRT", video: "Chỉ video có chữ", srt: "Chỉ SRT" })}${select("resize", "Độ phân giải cạnh ngắn", { 360: "360p", 540: "540p", 720: "720p", 1080: "1080p" })}
 ${select("ratio", "Khung hình", { source: "Theo tập đầu", "16:9": "16:9", "9:16": "9:16", "1:1": "1:1" })}${num("fontsize", "Cỡ chữ theo khung cao 720", 18, 82)}${input("color", "Màu chữ", s.color, "color")}${num("outline", "Độ dày viền", 0, 7)}${num("margin", "Cách đáy theo khung cao 720", 8, 290)}
 ${check("normalize_loudness", "Cân âm lượng bản xuất · mục tiêu −14 LUFS / đỉnh thực ≤ −1 dBTP", !!s.normalize_loudness)}
 ${check("burn_sub", "Hiện phụ đề chữ lên video (tắt để không che hình)", s.burn_sub !== false)}${check("background", "Nền dưới chữ", s.background)}${check("mask", "Che dải 22% phía dưới để tránh sub cũ", s.mask)}</div>
 <div class="note">${!review ? "Với 1:1, chọn xuất riêng từng tập, giữ màu và khung gốc, tắt che chữ, không cắt cảnh. Giữ nguyên độ phân giải và tốc độ khung hình. " : ""}${dub ? "Khi xuất SRT cho bản có giọng, mốc theo thời lượng đọc thật. " : ""}SRT nguồn tải riêng ở tab Phụ đề. Bản xuất theo timeline sau cắt.</div>${foot("settings", "Lưu thiết lập", "Video gốc và phụ đề nguồn vẫn được giữ.")}`;
}

function missing(n) {
  return `<div class="note">Chưa có dữ liệu mới ở bước ${n}. ${n === 1 ? "Lấy sub cho lô hoặc gắn SRT theo tập." : "Bấm chạy tiếp để cập nhật phần còn thiếu."}</div>`;
}
const point = (a, b, label = "Xem cảnh") =>
  btn("point", label, "", `data-from="${+a}" data-to="${+b}"`);
const number = (k, x) =>
  input(
    k,
    k === "a"
      ? "Từ (s)"
      : k === "b"
        ? "Đến (s)"
        : k === "offset"
          ? "Lệch đầu sub (s)"
          : "Lệch cuối sub (s)",
    +Number(x || 0).toFixed(3),
    "number",
    'step="0.001"',
  );
let lines = [],
  coords = [],
  pageSize = 24;
let presets750 = [];
let filter744 = "all",
  find744 = "";
function target744(r) {
  if (r.status === "error")
    return (
      [0, 1, 2, o().mode === "review" ? 4 : 2, 3, 3, 5, 6, 7][
        r.error_stage || B.stage
      ] ?? 1
    );
  return 1;
}
function focus744() {
  const r = row(),
    err = r.status === "error",
    bad = B.rows.map((x, i) => i).filter((i) => B.rows[i].status === "error");
  const next = bad.find((i) => i > active) ?? bad[0];
  if (!err && tab !== 1) return "";
  return `<div class="focus744 ${err ? "fault" : ""}"><div class="bar"><b>${err ? "Lỗi bước " + (r.error_stage || B.stage) + " · " : ""}Tập ${active + 1} · ${E(r.name.replace(/^Film_/, ""))}</b>${next !== undefined && next !== active ? btn("choose", "Tập lỗi tiếp theo →", "", "data-i=" + next) : ""}</div>
 <p class="${err ? "bad" : "muted"}">${E(r.message)}${err && r.raw_count ? " · Đã giữ " + r.raw_count + " câu gốc" : ""}</p>
 <div class="inline">${btn("ai744", "Dịch & AI")}${tab !== 1 ? btn("tab", "Xem sub", "", "data-i=1") : ""}${err ? btn("run" + Math.min(7, r.error_stage || B.stage), "Thử lại bước lỗi") : ""}${err && tab === 1 && D.track744?.pending ? btn("filter744", "Xem " + D.track744.pending + " câu cần dịch", "warn", "data-filter=pending") : ""}</div></div>`;
}
function matching744() {
  const idx = lines.map((x, i) => i);
  if (tab !== 1) return idx;
  return idx.filter((i) => {
    const x = lines[i];
    return (
      (filter744 === "all" ||
        (filter744 === "pending" && x.pending) ||
        (filter744 === "name" && (x.name744 || x.asName || x.has_name744)) ||
        (filter744 === "issue" && (x.why.length || x.pending) && !x.checked) ||
        (filter744 === "checked" && x.checked)) &&
      (!find744 ||
        [x.original, x.source, String(i + 1)].some((t) =>
          t?.toLocaleLowerCase().includes(find744),
        ))
    );
  });
}
function table() {
  if (!lines.length) return "";
  const filtered = matching744(),
    n = filtered.length;
  cursor = Math.max(
    0,
    Math.min(cursor, Math.floor(Math.max(n - 1, 0) / pageSize) * pageSize),
  );
  const page = filtered.slice(cursor, cursor + pageSize).map((i) => lines[i]);
  const mark =
    tab !== 1
      ? ""
      : `<div class="inline tools744">${Object.entries({
          all: "Tất cả",
          pending: "Cần dịch",
          issue: "Cần xem",
          name: "Tên riêng",
          checked: "Đã duyệt",
        })
          .map(([key, label]) =>
            btn(
              "filter744",
              label,
              key === filter744 ? "chosen744" : "",
              'data-filter="' + key + '"',
            ),
          )
          .join(
            "",
          )}${btn("checkAll744", "Duyệt tất cả đang lọc")}${btn("uncheck744", "Bỏ duyệt")}</div>`;
  if (!n) return mark + "<p>Không có câu nào khớp bộ lọc.</p>";
  return `${mark}<div class="bar"><small>${cursor + 1}–${cursor + page.length} / ${n}</small><div class="inline">${btn("prev", "←", "", "" + (cursor ? "" : "disabled"))}${btn("next", "→", "", cursor + pageSize >= n ? "disabled" : "")}</div></div>
 <div class="scroll" id="list">${page
   .map((x, index) => {
     const i = filtered[index + cursor],
       j = i + 1,
       src = tab === 1,
       a = src ? x.start : x.a,
       b = src ? x.end : x.b;
     const messages = (D.edges.issues || [])
       .filter((q) => q.index === j)
       .map((q) => q.reason);
     const flags = src ? [...new Set([...x.why, ...messages])] : [];
     const alert = flags.length ? { reason: flags.join(" · ") } : null;
     return `<div class="entry" data-line="${i}"><div class="bar"><b>#${j} · ${T(a)}</b><div class="inline">${point(a, b)}${src ? btn("delCue748", "Xóa", "bad748", `data-line="${i}"`) : ""}</div></div>${src && alert ? '<small class="warn">' + E(alert.reason) + "</small>" : ""}${src && /[øœñïðÿšžƒˆ˜¤®«»⁄*@#$€£]/.test(x.source || "") ? '<small class="warn">Nghi lỗi OCR (ký tự lạ)</small>' : ""}
 ${src ? `<small class="original744">Gốc · ${E(x.original)}</small><div class="inline">${check("checked", "Đã duyệt", x.checked)}${check("asName", "Giữ như tên riêng", x.asName)}${x.name744 ? '<small class="good">Tên gọi · giữ nguyên</small>' : ""}</div>` : `<small>${x.draft ? "Nháp từ nguồn · cần biên tập · " : ""}Đối chiếu ${E(x.citation || "")} · ${E(x.evidence)}</small>`}
 <div class="inline">${number("a", a)}${number("b", b)}${!src && D.voice.rows?.[i] ? `<audio controls preload="none" src="${E(D.voice.rows[i].url)}"></audio>` : ""}</div>
 ${area(src ? "source" : "text", src ? (x.pending ? "Chưa dịch · sửa thành lời Việt hoặc để Auto dịch" : "Phụ đề Việt") : o().mode === "vietsub" ? "Lời hiển thị" : "Lời đọc", src ? x.source : x.text)}
 ${!src && o().mode === "review" ? `<details><summary>Màu và bố cục riêng cho cảnh</summary><div class="fields">${select("look", "Màu riêng", { "": "Theo lô", neutral: "Gốc", warm: "Ấm", cool: "Lạnh", noir: "Đen trắng" }, x.look || "")}${select("framing", "Khung riêng", { "": "Theo lô", fit: "Giữ trọn", fill_blur: "Nền mờ", close: "Cận nhẹ", left: "Cận trái", right: "Cận phải", push: "Tiến chậm" }, x.framing || "")}</div></details>` : ""}
 ${!src ? `<details><summary>Chữ hiển thị và thời điểm</summary>${area("sub", "Để trống để dùng nguyên lời", x.sub || "")}<div class="inline">${number("offset", x.offset)}${number("endOffset", x.endOffset)}</div></details>` : ""}</div>`;
   })
   .join("")}</div>`;
}
function sourcePanel() {
  const s = D.track744 || {},
    settings = D.source_options;
  filter744 = "all";
  find744 = "";

  lines = structuredClone(s.cues || []);
  return `<div class="bar"><h2>Vietsub · Tập ${active + 1}</h2>${btn("attach", "Nhập SRT / VTT / ASS")}</div>
 <div class="inline">${D.raw_url ? link({ name: "SRT gốc chưa dịch", url: D.raw_url }) : ""}${s.cues ? btn("editor744", "Subtitle Edit · sửa ngay") + btn("polish749", "Chuẩn hóa sub (Gemini tự sửa)", "primary749") + btn("polishOllama750", "Sửa sub bằng Ollama (Offline)") : ""}</div>
 ${D.backups743?.length ? `<div class="entry"><b>Đã phục hồi OCR · đối chiếu mốc bị loại trước khi xuất</b><p>Nhập lại bản gốc khi cần và bỏ chọn phục hồi trong Thiết lập.</p>${D.backups743.map(link).join(" · ")}</div>` : ""}
 <details id="subopt"><summary>Nguồn riêng cho tập này</summary><div class="fields">${select("source_language", "Ngôn ngữ", lang, settings.source_language || o().source_language)}${select("subtitle_mode", "Chọn nguồn", sourceModes, settings.subtitle_mode || o().subtitle_mode)}${select("subtitle_screen_lang", "Chữ trên hình", ocrLanguages, settings.subtitle_screen_lang || o().subtitle_screen_lang)}${select("subtitle_ocr", "Bộ đọc chữ", ocr742, settings.subtitle_ocr || o().subtitle_ocr)}${select("subtitle_region", "Vùng chữ", { bottom: "Phía dưới", full: "Toàn khung" }, settings.subtitle_region || o().subtitle_region)}</div><div class="inline">${btn("sourceopt", "Lưu cho tập này")}${btn("force", "Lấy lại riêng tập này", "warn")}</div></details>
 ${
   s.cues
     ? `<div class="bar"><p>${E(s.origin)} · ${E(s.language)} · ${s.cues.length} câu</p>${D.source.url ? link({ name: "Vietsub theo mốc phim gốc", url: D.source.url }) : '<b class="warn">Bản làm việc · chưa hoàn tất</b>'}</div>
 <div class="note">${s.pending} câu cần dịch · ${lines.filter((c) => c.checked).length} đã duyệt. ${s.names.length ? "Tên cần đối chiếu · " + E(s.names.join(", ")) : ""} ${E(s.error)}
 <small>Giữ nguyên hàng gốc để đối chiếu. Chỉnh lời và mốc bên dưới. Duyệt không thay cho dịch và không xóa cảnh.</small></div>
 <details><summary>Nhận dạng lại một đoạn bị lỗi</summary>
 <div class="inline"><label>Câu đầu <input type="number" min="1" class="tiny" id="firstFix" value="1"></label><label>Câu cuối <input type="number" min="1" class="tiny" id="lastFix" value="1"></label>
 <select id="fixMethod"><option value="speech">Whisper · nghe lời</option><option value="screen">OCR · đọc chữ</option></select>${btn("repair", "Sửa riêng đoạn trên")}</div>
 <small>Chỉ ghi thay phạm vi chọn khi nhận dạng thành công. Lưu bản cũ vào lịch sử.</small></details>
 <div class="inline" id="editor744"><input id="search744" placeholder="Tìm tên, câu hoặc số thứ tự" aria-label="Tìm phụ đề">${btn("search744", "Tìm trong tập")}${btn("clearSearch744", "Xóa tìm")}</div>
 <div id="table">${table()}</div>${foot("source", "Lưu sub và kiểm tra lại", "Giữ lời gốc. Chỉnh mốc áp dụng cho cả hai bản. Chỉ câu đủ điều kiện mới được duyệt.")}`
     : missing(1)
 }`;
}
function ranges() {
  return (
    coords
      .map(
        (x, i) =>
          `<div class="inline" data-zone="${i}">${number("a", x[0])}${number("b", x[1])}${point(...x, "Xem")}${btn("drop", "Khôi phục", "", `data-i="${i}"`)}</div>`,
      )
      .join("") || "<small>Đang giữ toàn bộ hình nguồn.</small>"
  );
}
function edgePanel() {
  const d = D.edges;
  if (!d.candidates) return missing(2) + btn("run2", "Kiểm tra đầu/đuôi");
  coords = structuredClone(d.zones);
  const es = d.summary || { auto_cut: d.candidates.filter(c => c.cut).length, review: d.candidates.filter(c => !c.cut).length, post_credit: d.candidates.filter(c => c.zone_type === "post_credit").length };
  return `<h2>Kiểm tra đầu và đuôi · Tập ${active + 1}</h2><p>${E(d.note)}. Mốc tính bằng giây trên phim gốc. Các đoạn ngoài danh sách cắt sẽ được giữ.</p>
 <div class="pills745"><span class="pill745 ${es.auto_cut ? "miss" : "ok"}">Đề xuất cắt: ${es.auto_cut}</span><span class="pill745">Cần duyệt: ${es.review}</span>${es.post_credit ? `<span class="pill745 ok">Hậu danh đề / kết mở: ${es.post_credit}</span>` : ""}</div>
 <div class="inline">${point(0, Math.min(60, row().seconds), "Xem đầu")}${point(Math.max(0, row().seconds - 90), row().seconds, "Xem đuôi")}${btn("add", "+ Nhập khoảng cắt")}${btn("clear", "Giữ toàn bộ")}${btn("reset", "Tự dò lại")}</div>
 <h3 class="subhead">Khoảng sẽ loại ${d.confirmed ? "· đã xác nhận" : ""}</h3><div id="ranges">${ranges()}</div>
 <details open><summary>${d.candidates.length} vùng đề xuất · xem cả trước và sau</summary><div class="scroll">${
   d.candidates
     .map(
       (
         x,
         i,
       ) => { const [zl, zc] = zoneLabels745[x.zone_type] || ["Cần xem", "warn"]; return `<div class="entry"><div class="bar"><b>${x.start}–${x.end}s · ${x.confidence}</b><div class="inline"><span class="pill745 ${zc === "good" ? "ok" : zc === "bad" ? "miss" : ""}">${zl}</span><span class="${x.cut ? "warn" : "good"}">${x.cut ? "Đề xuất cắt" : "Giữ để duyệt"}</span></div></div><p>${E(x.reason)}</p><small>${E(x.context)}</small><small>${E(x.signals.join(" · ") || "Cần xem trực tiếp")}</small>
 <div class="inline">${point(x.start, x.end, "Xem ±3s")}${btn("accept", "Thêm vào vùng cắt", "", 'data-i="' + i + '"')}${btn("keep", "Giữ đoạn này", "", 'data-i="' + i + '"')}</div></div>`; },
     )
     .join("") || "<small>Chưa thấy đoạn đủ dấu hiệu.</small>"
 }</div></details>
 <details><summary>${d.issues.length} cảnh báo phụ đề</summary><div class="scroll">${d.issues.map((x) => `<div class="entry"><b>#${x.index} · ${E(x.reason)}</b><p>${E(x.text)}</p>${point(x.start, x.end)} ${btn("jump", "Sửa câu", "", 'data-i="' + (x.index - 1) + '"')}</div>`).join("")}</div></details>
 ${foot("zones", "Lưu mốc và cập nhật", "Chỉ áp dụng cho tập đang chọn. Có thể khôi phục từng phần.")}`;
}
function scriptPanel() {
  const draft =
    o().mode === "vietsub"
      ? ""
      : `<details><summary>Nhập kịch bản thô hoặc SRT lời đọc · tập ${active + 1}</summary><p>Thay lời nguồn của tập này, lưu bản trước vào lịch sử. Văn bản được chia theo dấu câu và căn theo số từ. Nhập SRT để dùng mốc chính xác. Bật viết lại drama trong Thiết lập nếu cần.</p><textarea id="draft742" rows="7" style="width:100%" placeholder="Dán lời kể hoặc SRT vào đây"></textarea>${btn("draft", "Dùng kịch bản cho tập này")}</details>`;
  if (!D.script.lines)
    return draft + missing(4) + btn("run4", "Chuẩn bị lời cả lô");
  lines = structuredClone(D.script.lines);
  return (
    draft +
    scriptStatus743(D.script.writer_info) +
    (D.script.writer_info?.drafts
      ? btn("retry743", "Nhờ AI viết lại các cảnh trích nguồn")
      : "") +
    `<h2>${o().mode === "vietsub" ? "Duyệt bản dịch" : "Lời đọc và cảnh nguồn"}</h2><p>Kiểm tra tên, ý chính và dẫn chứng trước khi xuất. Chỉnh mốc bằng giây nguồn. Chữ hiển thị có thể khác lời đọc.</p><div id="table">${table()}</div>${foot("lines", "Lưu và cập nhật", "Giọng được lấy lại theo nội dung câu, cấu hình và bản thu.")}`
  );
}
function scenes() {
  if (!D.script.choices?.length)
    return missing(4) + btn("run4", "Phân tích và viết lời");
  return `<h2>Cảnh gốc và lựa chọn dựng</h2><p>Đánh dấu để giữ. Thay đổi ở đây sẽ lập lại lời kể theo tuyến mới.</p><div class="scroll">${D.script.choices.map((x) => `<div class="entry"><div class="bar">${check(x.id, x.a.toFixed(2) + " – " + x.b.toFixed(2) + " giây", x.keep)}${point(x.a, x.b)}</div><p>${E(x.evidence)}</p><small>${E(x.reason)}</small></div>`).join("")}</div>${foot("selection", "Lưu lựa chọn và cập nhật", "Mỗi tập cần ít nhất một cảnh.")}`;
}
function timeline() {
  const t = D.timeline;
  if (!t.cues) return missing(6);
  return `<div class="bar"><h2>Timeline · ${t.duration.toFixed(3)}s</h2><small>${t.parts.length} đoạn hình · ${o().transition === "cut" ? "Cắt thẳng" : "Mờ 3 khung"}</small></div>
 <p>Đồng hồ từng tập sau cắt. Khi ghép, Studio cộng thời lượng thực của các tập trước.</p>
 <details><summary>${t.warnings.length} cảnh báo</summary><div class="scroll">${t.warnings.map((x) => `<p class="warn">${E(x)}</p>`).join("")}</div></details>
 <div class="screen"><video controls playsinline id="sample" src="${E(row().url)}" preload="metadata"></video><div id="overlay"></div></div>
 <small>Bản xem nhanh trên phim gốc. Xem câu tương ứng và nghe thử giọng riêng. Dùng bản xuất để xem hiệu ứng, trộn âm và chữ đã gắn.</small>
 <div class="scroll">${t.cues.map((x, i) => `<div class="entry"><div class="bar"><b>#${i + 1} · ${x.start}–${x.end}s</b><small>Nguồn ${x.a.toFixed(2)}–${x.b.toFixed(2)}s ${x.tempo > 1 ? "· đọc " + x.tempo.toFixed(2) + "×" : ""}</small></div><div class="clip"><div style="left:${(x.start / t.duration) * 100}%;width:${((x.end - x.start) / t.duration) * 100}%"></div></div><p>${E(x.text)}</p><div class="inline">${btn("proof", "Thử 360p", "", 'data-i="' + i + '"')}${btn("sample", "Xem chữ", "", 'data-i="' + i + '"')}${btn("fixline", "Sửa câu", "", 'data-i="' + i + '"')}${x.voice ? `<audio preload="none" controls src="${E(x.voice)}"></audio>` : ""}</div></div>`).join("")}</div>`;
}
function publish() {
  const p = D.preview;
  if (!p.meta)
    return (
      missing(7) + btn("resetmeta", "Xóa tùy chỉnh ảnh và tiêu đề nếu sai")
    );
  const m = p.meta;
  return `<h2>${o().combined ? "Thông tin đăng bản tổng hợp" : "Thông tin đăng tập " + (active + 1)}</h2>${publishChecklist745()}<div class="two"><div><img class="cover" src="${E(p.thumbnail)}" alt="Xem trước thumbnail"><small>Ảnh 1280 × 720 · Mốc đang dùng ${E(p.picked)}</small>${p.warnings.map((s) => `<p class="warn">${E(s)}</p>`).join("")}${p.chapters ? `<h3>Chương theo bản dựng</h3><p style="white-space:pre-line">${E(p.chapters)}</p>` : ""}</div>
 <div>${input("frame", "Khung bìa · tập@giây hoặc để trống", m.frame, "text", 'placeholder="2@82.5"')}${input("hook", "Chữ trên ảnh", m.hook, "text", 'maxlength="46"')}${area("title", "Tiêu đề", m.title, 'maxlength="100"')}${area("description", "Mô tả", m.description, 'rows="6" maxlength="4800"')}${area("hashtags", "Hashtag · cách nhau bằng dấu cách", m.hashtags)}${area("tags", "Thẻ video · từ khóa cách nhau bằng dấu phẩy", m.tags)}</div></div>${foot("meta", "Cập nhật thông tin và xem ảnh", "Gói xuất mới dùng thông tin đã lưu. Nếu chỉ thay nội dung đăng, MP4 được dùng lại.")}`;
}
let directory744 = null,
  autoCopy744 = null,
  copyMessage744 = "",
  copying744 = false;
function folder744() {
  return `<section class="dest744"><div class="bar"><b>Nơi lưu thành phẩm</b>${btn("folder744", "Chọn thư mục…")}</div>
 <small id="folder744">${directory744 ? "Đã chọn · " + E(directory744.name) + " · tự chép video và các tệp rời sau khi xuất." : "Studio giữ bản xuất trong thư mục dự án. Chọn thư mục khác để lưu thêm một bản."}</small>
 <small>Chọn thư mục trước hoặc sau khi xuất trong Chrome hoặc Edge trên máy chạy Studio. Có thể tải riêng từng tệp hoặc ZIP bên dưới.</small>
 <div class="inline">${B.rows.some((x) => x.files?.length) ? btn("copy744", "Lưu tất cả tệp rời", "main") + btn("zip744", "Lưu gói ZIP") : ""}${directory744 ? btn("detach744", "Bỏ chọn thư mục") : ""}</div>
 <p id="copyState744" role="status">${E(copyMessage744)}</p></section>`;
}
async function chooseFolder744() {
  if (!window.showDirectoryPicker)
    throw Error(
      "Trình duyệt chưa hỗ trợ chọn thư mục. Mở bằng Chrome hoặc Edge tại localhost hoặc tải từng tệp bằng liên kết.",
    );
  try {
    directory744 = await window.showDirectoryPicker({
      mode: "readwrite",
      id: "studio744",
    });
  } catch (e) {
    if (e.name === "AbortError") return false;
    throw e;
  }
  copyMessage744 = "";
  return true;
}
function copyNote744(t) {
  copyMessage744 = t;
  if ($("#copyState744")) $("#copyState744").textContent = t;
}
async function copyFiles744(zipOnly = false) {
  if (copying744) return;
  if (!directory744 && !(await chooseFolder744())) return;
  const dir = directory744;
  const jobs = B.rows.flatMap((r, i) =>
    (r.files || [])
      .filter((f) => zipOnly === /\.zip$/i.test(f.name))
      .map((f) => ({
        f,
        sub: o().combined
          ? "Tong_hop"
          : "Tap_" + String(i + 1).padStart(2, "0"),
      })),
  );
  if (!jobs.length) throw Error("Chưa có tệp đã xuất.");
  const name = "Studio_" + B.id.slice(0, 6) + "_" + Date.now();
  copying744 = true;
  let done = 0;
  try {
    const out = await dir.getDirectoryHandle(name, { create: true });
    for (const { f, sub } of jobs) {
      copyNote744(`Đang lưu ${done + 1}/${jobs.length} · ${E(f.name)}`);
      const folder = await out.getDirectoryHandle(sub, { create: true });
      const url = new URL(f.url, location.href);
      if (
        url.origin !== location.origin ||
        !url.pathname.startsWith("/media/") ||
        /[/\\:]/.test(f.name)
      )
        throw Error("Đường dẫn không hợp lệ.");
      const resp = await fetch(url);
      if (!resp.ok || !resp.body) throw Error("Không đọc được " + f.name);
      const file = await folder.getFileHandle(f.name, { create: true });
      await resp.body.pipeTo(await file.createWritable());
      const size = Number(resp.headers.get("content-length"));
      if (size && (await file.getFile()).size !== size)
        throw Error("Dung lượng sai ở " + f.name);
      done++;
    }
    copyNote744(`Đã lưu ${done} tệp vào ${dir.name}/${name}`);
  } catch (e) {
    copyNote744(
      `Đã chép ${done}/${jobs.length} tệp. ${e.message}. Bản gốc vẫn ở Studio. Chọn lại thư mục hoặc tải ZIP.`,
    );
  } finally {
    copying744 = false;
  }
}
function output744() {
  const auto = o().review_profile === "anime_youtube_full" || o().qc_strict_block;
  const gateItems = B.rows.flatMap((r, i) => Object.values(r.gate764 || {}).map(g => ({g,i,r})));
  const gateBad = gateItems.filter(({g}) => !g.passed);
  const fixed = B.rows.reduce((n, r) => n + (r.repair764?.repaired || 0), 0);
  const gateSummary = auto ? `<details><summary>Kiểm soát tự động · ${gateBad.length} cổng chưa đạt · ${fixed} WAV đã sửa và xác minh</summary><small>${E(B.stages?.[B.stage] || "")} · ${E(B.status)}</small>${
    gateBad.map(({g,i,r}) => `<p>Tập ${i + 1} · ${E(g.gate)} · ${E(g.status)} · ${E(r.gemini_model_used764 || "Chưa có phản hồi Gemini")}</p>${
      (g.blockers || []).map(x => `<small>${E(x.message)}</small>`).join("")
    }`).join("")
  }</details>` : "";
  const videos = B.rows.flatMap((r, i) =>
    (r.files || [])
      .filter((f) => /\.(mp4|mkv)$/i.test(f.name))
      .map((f) => ({ f, i })),
  );
  if (!videos.length) {
    if (auto && B.status !== "done" && !B.running) return gateSummary + btn("auto764", "Tự kiểm tra và xuất khi đạt", "main");
    if (B.status === "done" && o().format === "srt")
      return '<div class="note">Đã xuất SRT riêng. Để có video, chọn Thiết lập → Xuất thành phẩm → Video có chữ + SRT và chuẩn bị lại.</div>';
    if (B.ticket)
      return '<div class="note">Bước 7 đã sẵn sàng. Kiểm tra cả lô rồi xác nhận cuối trang để chạy bước 8.</div>';
    const first = B.rows.findIndex((r) => r.status === "error");
    return `<div class="focus744"><b>Chưa xuất video</b><p>${first >= 0 ? "Lô đang dừng ở bước " + B.stage + " · " + E(B.rows[first].message) : "Cần hoàn tất các bước 1–7 trước khi duyệt và xuất."}</p>${first >= 0 ? btn("choose", "Mở tập lỗi " + (first + 1), "main", "data-i=" + first) : btn("run7", "Chuẩn bị đến bước 7", "main")}</div>`;
  }
  return videos
    .map(
      ({
        f,
        i,
      }) => `<section class="movie744" id="result744-${i}"><div class="bar"><b class="good">${o().combined ? "Video tổng hợp · " + B.rows.length + " tập" : "Thành phẩm · Tập " + (i + 1)}</b>${link(f)}</div><video controls playsinline preload="${videos.length === 1 ? "metadata" : "none"}" src="${E(f.url)}"></video>
 ${/\.mkv$/i.test(f.name) ? "<small>Trình duyệt có thể không đọc được MKV hoặc sub mềm. Tải xuống và mở bằng VLC.</small>" : ""}
 <div class="inline">${(B.rows[i].qc744?.["8"]?.notes || [])
   .map((t) => {
     const m = t.match(/khung (\d+) \(([\d.]+)s\)/);
     return m
       ? btn(
           "seeFrame744",
           "Xem khung " + m[1],
           "warn",
           "data-i=" + i + " data-time=" + m[2],
         )
       : "";
   })
   .join("")}</div>
 <div class="inline">${B.rows[i].files
   .filter((q) => /\.(zip|srt)$/i.test(q.name))
   .map(link)
   .join("")}</div></section>`,
    )
    .join("");
}
function resetPanel744() {
  const parts = {
    raw: "1A · Đọc lại nguồn",
    1: "1B · Dịch lại, giữ OCR và thoại",
    ...Object.fromEntries(
      B.stages.slice(2).map((s, i) => [i + 2, i + 2 + " · " + s]),
    ),
    all: "Làm mới tất cả từ nguồn",
  };
  const part = String(
    row().error_stage && row().status === "error"
      ? row().error_stage
      : [1, 1, 2, 4, 3, 6, 7, 8][tab],
  );
  return `<details class="redo744"><summary>Đặt lại một bước hoặc cả lô · xem bản trước</summary>
 <div class="fields"><label class="field">Phạm vi<select id="scope744"><option value="${row().id}">Tập ${active + 1}</option><option value="all">Cả lô · ${B.rows.length} tập</option></select></label>
 <label class="field">Tính lại<select id="part744">${["raw", "1", "2", "3", "4", "5", "6", "7", "8", "all"].map((k) => `<option value="${k}" ${k === part ? "selected" : ""}>${E(parts[k])}</option>`).join("")}</select></label></div>
 <small>Giữ video, SRT nhập và chỉnh sửa tay. 1A đọc lại OCR/thoại nếu nguồn được nhận dạng. Bước 7–8 của bản ghép áp dụng chung. Bước 8 vẫn cần duyệt lại.</small>
 <label class="check"><input id="clear744" type="checkbox">Bỏ cả chỉnh sửa tay của bước chọn sau khi sao lưu</label>
 <div class="inline">${btn("redo744", "Đặt lại và chạy lại", "warn")}${btn("reset744", "Chỉ đặt lại")}</div>
 ${D.previous744?.length ? `<div class="entry"><b>Bản xuất trước · chưa cập nhật theo lần sửa này</b><div class="inline">${D.previous744.map(link).join("")}</div></div>` : ""}
 ${(D.archives744 || []).map((x) => `<div class="entry"><b>Bản trước · ${E(new Date(x.at * 1000).toLocaleString("vi-VN"))} · bước ${E(x.parts.join(", "))}</b><div class="inline">${x.files.map(link).join("")}</div></div>`).join("")}</details>`;
}
function qcPanel744(r, i) {
  if (!o().shotcraft744 || o().shotcraft744 === "off") return "";
  const steps = r.qc744 || {},
    keys = ["raw", "1", "2", "3", "4", "5", "6", "7", "8"].filter(
      (k) => steps[k],
    );
  const count = keys.reduce((n, k) => n + steps[k].count, 0);
  const sheet = r.files?.find((x) => x.name === "Shotcraft_xem_nhanh.jpg");
  const report = r.files?.find((x) => x.name === "Shotcraft_bao_cao.txt");
  if (!keys.length) return "";
  return `<details class="qc744" ${tab === 7 && count && B.rows.length === 1 ? "open" : ""}><summary>Shotcraft · ${o().shotcraft744 === "deep" ? "Kỹ" : "Nhanh"} · ${keys.length}/9 lượt kiểm tra · <span class="${count ? "warn" : "good"}">${count} lưu ý</span></summary>
 ${keys
   .map((k) => {
     const q = steps[k],
       n = k === "raw" ? 1 : +k;
     const to = [0, 1, 2, o().mode === "review" ? 4 : 2, 3, 3, 5, 6, 7][n];
     return `<div class="qcLine744"><div class="bar"><b class="${q.count ? "warn" : "good"}">${k === "raw" ? "1A" : k === "1" ? "1B" : k} · ${E(q.code)} · ${E(q.summary)}</b>${btn("jumpTab", n === 8 ? "Kết quả" : "Xem bước", "", "data-i=" + i + " data-t=" + to)}</div>${q.notes.map((x) => `<small>${E(x)}</small>`).join("")}${q.count > q.notes.length ? `<small>Còn ${q.count - q.notes.length} lưu ý. Mở bước tương ứng để đối chiếu.</small>` : ""}</div>`;
   })
   .join("")}
 ${sheet ? `<a href="${E(sheet.url)}" target="_blank" rel="noopener"><img loading="lazy" class="qcSheet744" src="${E(sheet.url)}" alt="Khung hình có số và mốc giây"></a>` : ""}
 ${report ? link(report) : ""}
 <small>1A kiểm tra nguồn, 1B kiểm tra bản dịch. Tên, nghĩa câu và mục đích cảnh cần người xem đối chiếu.</small></details>`;
}
function approval() {
  const p = D.preview;
  let html =
    output744() +
    folder744() +
    (B.rows.every((r) => r.done >= 1)
      ? `<div class="entry"><div class="bar"><b>Đã duyệt ${B.rows.reduce((s, r) => s + (r.approved744 || 0), 0)} / ${B.rows.reduce((s, r) => s + r.subs, 0)} câu</b>${btn("approve744", "Xác nhận đã xem sub cả lô")}</div><small>Dùng sau khi đã đối chiếu. Cảnh báo được giữ lại, bước xuất vẫn cần xác nhận riêng.</small></div>`
      : "") +
    `<h2>Kiểm tra trước xuất</h2><p>${o().combined ? "Ghép thành một video" : "Mỗi tập một thành phẩm"} · ${{ copy: "1:1 · MKV giữ nguyên hình và SRT", srt: "SRT riêng", both: "Video gắn chữ và SRT", video: "Video gắn chữ" }[o().format]} · ${o().format === "copy" ? "Khung gốc" : o().resize + "p"} · Giọng ${o().mode === "vietsub" ? "bỏ qua" : E(o().voice || o().voice_provider) + " " + o().speed + "×"} · Âm gốc ${o().original}%</p>`;
  if (p.meta)
    html += publishChecklist745() + `<div class="entry"><div class="two"><img src="${E(p.thumbnail)}" class="cover" alt="Bìa thành phẩm"><div><b>${E(p.meta.title)}</b><p>${E(p.meta.description)}</p><b>Hashtag</b><p>${E(p.meta.hashtags)}</p><b>Thẻ video</b><p>${E(p.meta.tags)}</p>${btn("tab", "Chỉnh thông tin", "", 'data-i="6"')}</div></div>
 <b>${T(p.duration)} · ${p.lines} câu</b>${p.warnings.map((s) => `<p class="warn">${E(s)}</p>`).join("")}</div>`;
  html += B.rows
    .map(
      (
        x,
        i,
      ) => `<div class="entry"><div class="bar"><b>${i + 1}. ${E(x.name)}</b>${btn("choose", "Xem tập", "", 'data-i="' + i + '"')}</div><small>${E(x.message)} · ${x.subs ? x.subs + " sub Việt" : x.raw_count ? x.raw_count + " câu gốc · chưa Việt hóa" : "Chưa có sub"} · ${x.done >= 6 ? T(x.length) : "Chưa có timeline"} · ${x.done >= 7 ? "Bìa và thông tin đã tạo" : "Cần chuẩn bị"}</small>
 ${x.subs ? `<small>Đã duyệt ${x.approved744 || 0} / ${x.subs} câu</small>` : ""}${scriptStatus743(x.writer_info)}${qcPanel744(x, i)}
 <div class="inline">${btn("jumpTab", "Sửa phụ đề", "", "data-i=" + i + " data-t=1")}${x.done >= 2 ? btn("jumpTab", (x.suspects || 0) + " đề xuất cắt/giữ", x.suspects ? "warn" : "", "data-i=" + i + " data-t=2") : ""}${x.done >= 4 ? btn("jumpTab", "Đối chiếu lời", "", "data-i=" + i + " data-t=3") : ""}${x.done >= 6 ? btn("jumpTab", (x.checks || 0) + " cảnh báo timeline", x.checks ? "warn" : "", "data-i=" + i + " data-t=5") : ""}${x.done >= 7 ? btn("jumpTab", "Kiểm tra bìa", "", "data-i=" + i + " data-t=6") : ""}</div>
 ${(x.files || []).length ? `<div class="inline">${x.files.map(link).join("")}</div>` : ""}</div>`,
    )
    .join("");
  html += `<details><summary>Lịch sử thời gian từng bước</summary>${B.history
    .slice()
    .reverse()
    .map(
      (x) =>
        `<div>${E(x.phase || B.stages[x.stage])} · ${x.ok}/${x.total} · ${x.seconds}s · ${x.workers} luồng · ${x.errors} lỗi</div>`,
    )
    .join("")}</details>`;
  return (
    html +
    (B.ticket
      ? `<div class="foot"><label class="check"><input type="checkbox" id="approve">Tôi đã xem bản dựng, các cảnh báo và thông tin đăng của cả lô.</label>${btn("run8", "Duyệt và xuất " + B.rows.length + " tập", "main", "disabled")}</div>`
      : B.status === "done"
        ? '<p class="good">Đã xuất. Tệp có sẵn tại từng tập hoặc ở tập đầu nếu ghép.</p>'
        : missing(7))
  );
}
function panel() {
  $("#panel").innerHTML =
    focus744() +
    (tab !== 7 ? qcPanel744(row(), active) : "") +
    [
      config,
      sourcePanel,
      edgePanel,
      scriptPanel,
      scenes,
      timeline,
      publish,
      approval,
    ][tab]() +
    resetPanel744();
  $("#tabs .active")?.scrollIntoView({ inline: "nearest", block: "nearest" });
}
function readFields(parent = "#panel") {
  const obj = {};
  all(parent + " [name]").forEach((x) => {
    if (x.type === "number" && (x.value === "" || x.value === null)) {
      const fallback = o()?.[x.name];
      x.value = fallback !== undefined && fallback !== null && fallback !== "" ? String(fallback) : (x.min !== "" ? x.min : "0");
    }
    if (!x.checkValidity()) {
      const lbl = (x.closest("label")?.firstChild?.textContent || x.name).trim();
      const range = x.type === "number" && x.min !== "" && x.max !== "" ? ` (từ ${x.min} đến ${x.max})` : "";
      throw Error(`Hãy kiểm tra ô «${lbl}»${range}.`);
    }
    obj[x.name] =
      x.type === "checkbox"
        ? x.checked
        : x.type === "number"
          ? Number(x.value)
          : x.name === "combined"
            ? x.value === "true"
            : x.value;
  });
  return obj;
}
function savePage() {
  all("#list [data-line]").forEach((e) => {
    let x = lines[e.dataset.line];
    let v = readFields('#list [data-line="' + e.dataset.line + '"]');
    if (tab === 1) {
      if (x.source !== v.source) {
        x.text = "";
        x.reviewed = false;
      }
      Object.assign(x, {
        source: v.source,
        start: v.a,
        end: v.b,
        checked: v.checked,
        asName: v.asName,
      });
    } else Object.assign(x, v);
  });
}
function readRanges() {
  coords = all("[data-zone]").map((r) =>
    [...r.querySelectorAll("input")].map((x) => Number(x.value)),
  );
}
function watch(i, a = 0, b = null) {
  const item = B.rows[i];
  const v = $("#viewer video");
  const start = Math.max(0, a - 3),
    end = Math.min(item.seconds, (b ?? 96) + 3);
  const fallback = () => {
    v.onerror = null;
    v.onloadedmetadata = () => v.play().catch(() => {});
    v.ontimeupdate = null;
    v.src = path("/proxy/" + item.id + "?start=" + start + "&end=" + end);
  };
  v.onerror = () => {
    if ($("#viewer").open) fallback();
  };
  v.src = item.url;
  $("#caption").textContent = item.name;
  $("#timing").textContent =
    b == null
      ? "Nguồn " + T(item.seconds)
      : "Mốc " + a + " đến " + b + " giây · có khoảng đệm hai bên";
  $("#viewer").showModal();
  v.onloadedmetadata = () => {
    v.currentTime = Math.max(0, a - 3);
    v.play().catch(() => {});
  };
  v.ontimeupdate = () => {
    if (b != null && v.currentTime >= b + 3) v.pause();
  };
}
async function launch(end, force = null, auto764 = false) {
  if ($("#key744")?.value.trim())
    throw Error("Bạn đã nhập khóa nhưng chưa bấm Dùng khóa tạm.");
  if (dirty) throw Error("Lưu chỉnh sửa đang mở trước khi chạy.");
  if (end === 8 && !auto764 && !$("#approve")?.checked)
    throw Error("Cần duyệt trước khi xuất.");
  B = await api(path("/run"), { end, rev: B.rev, force, ticket: B.ticket, auto764 });
  autoCopy744 = end === 8 && directory744 ? B.id : null;
  if (end === 8) copyMessage744 = "";
  await refresh();
}
async function sendEdit(kind, value, end) {
  B = await api(path("/edit"), {
    kind,
    value,
    pid: row().id,
    rev: B.rev,
    revision: D.track744?.revision ?? D.source.revision,
  });
  dirty = false;
  say("Đã lưu. Đang cập nhật các bước liên quan.");
  await launch(end);
}

async function act(el) {
  const a = el.dataset.a,
    i = Number(el.dataset.i || 0);
  if (a === "seeFrame744") {
    const video = $("#result744-" + i + " video");
    video.pause();
    video.currentTime = +el.dataset.time;
    video.scrollIntoView({ block: "center" });
    return;
  }
  if (a === "folder744" || a === "detach744") {
    if (a === "detach744") {
      directory744 = null;
      copyMessage744 = "";
    } else if (!(await chooseFolder744())) return;
    $(".dest744").outerHTML = folder744();
    return;
  }
  if (a === "copy744" || a === "zip744") return copyFiles744(a === "zip744");
  if (a === "redo744" || a === "reset744") {
    if (dirty) throw Error("Lưu chỉnh sửa trước khi đặt lại.");
    const part = $("#part744").value,
      pid = $("#scope744").value,
      clear_manual = $("#clear744").checked;
    if (
      !confirm(
        (pid === "all" ? "Cả lô" : "Tập " + (active + 1)) +
          " · " +
          $("#part744").selectedOptions[0].textContent +
          "? " +
          (clear_manual
            ? "Bỏ cả chỉnh sửa tay tương ứng sau khi sao lưu."
            : "Giữ các chỉnh sửa tay."),
      )
    )
      return;
    B = await api(path("/reset744"), { pid, part, rev: B.rev, clear_manual });
    if (a === "redo744")
      return launch(
        part === "raw" ? 1 : part === "all" ? 7 : Math.min(7, +part),
      );
    return refresh();
  }
  if (a === "gotoWriter744") {
    $("[name=writer]").scrollIntoView({ block: "center" });
    $("[name=writer]").focus();
    return;
  }
  if (a === "key744" || a === "clearKey744") {
    let key = a === "key744" ? $("#key744").value.trim() : "";
    if (a === "key744" && !key) throw Error("Chưa nhập khóa.");
    const resp = await api("/api/ai744/key", { key });
    $("#key744").value = "";
    B.has_key744 = resp.configured;
    B.session_key744 = resp.session;
    $("#keyState").textContent = resp.session
      ? "Có khóa tạm · chưa kiểm tra hạn mức"
      : resp.configured
        ? "Dùng khóa từ .env"
        : "Chưa có khóa Gemini";
    $("#keyState").className = resp.configured ? "good" : "warn";
    return;
  }
  if (a === "ai744") {
    if (tab !== 0) {
      if (!canLeave()) return;
      dirty = false;
      tab = 0;
      chrome();
      panel();
    }
    $("#ai744").scrollIntoView({ block: "start" });
    return;
  }
  if (a === "retry743") return launch(4);
  if (a === "piper743") {
    el.disabled = true;
    el.textContent = "Đang tải Piper…";
    try {
      const r = await api("/api/check/piper", {});
      init.piper = true;
      el.remove();
      say(r.message);
    } finally {
      el.disabled = false;
      el.textContent = "Cài Piper tiếng Việt";
    }
    return;
  }
  if (a === "vb743") {
    const slot = $("#voiceList"),
      selected = $('[name="voice"]').value;
    el.disabled = true;
    el.textContent = "Đang nạp Voicebox…";
    try {
      const r = await api("/api/voicebox/profiles", {});
      if (!r.ok) throw Error(r.error || r.detail);
      profiles743 = r.voices || [];
      if (
        slot.isConnected &&
        $('[name="voice_provider"]').value === "voicebox_tts"
      )
        slot.innerHTML = voices("voicebox_tts", selected);
    } finally {
      el.disabled = false;
      el.textContent = "Nạp danh sách giọng";
    }
    return;
  }
  if (a === "hear743") {
    const p = $("#sound743"),
      s = readFields();
    if (s.voice_provider === "voicebox_tts" && !s.voice)
      throw Error("Nạp danh sách và chọn một giọng tiếng Việt.");
    p.textContent = "Đang tạo mẫu…";
    el.disabled = true;
    try {
      const r = await api("/api/check/sample", {
        voice_provider: s.voice_provider,
        voice_model: s.voice_model || "VieNeu-TTS v3 Turbo",
        voice: s.voice,
        ref: s.ref || "",
        reference_text: s.reference_text || "",
        consent: !!s.consent,
        cit_threads: Number(s.cit_threads || 0),
        speed: s.speed,
        pause: s.pause || 0,
        language: "vi",
        sample: $("#voiceText743").value,
      });
      if (!r.file) throw Error(r.message || "Thiếu tệp giọng thử.");
      if (p.isConnected)
        p.innerHTML = `<audio autoplay controls src="/audio/${encodeURIComponent(r.file)}"></audio><small>${E(r.message)}</small>`;
    } catch (err) {
      p.textContent = err.message;
      throw err;
    } finally {
      el.disabled = false;
    }
    return;
  }
  if (
    [
      "home",
      "choose",
      "up",
      "down",
      "remove",
      "more",
      "attach",
      "force",
      "tab",
      "jumpTab",
      "jump",
      "fixline",
      "reset",
      "resetmeta",
    ].includes(a) &&
    !canLeave()
  )
    return;
  if (a === "home") return home();
  if (a === "new" || a === "more")
    return uploadDialog(el.dataset.mode || o().mode, a === "more");
  if (a === "story") {
    const fd = new FormData(),
      pics = [...$("#storyImages").files].sort((a, b) =>
        a.name.localeCompare(b.name, "vi", { numeric: true }),
      ),
      script = $("#storyLines").value.trim();
    const msg = $("#storyStatus");
    if (!script || !pics.length) {
      msg.textContent = "Nhập kịch bản và chọn ảnh.";
      return;
    }
    fd.append("title", $("#storyName").value.trim());
    fd.append("script", script);
    for (const pic of pics) fd.append("images", pic);
    msg.textContent = "Đang tạo video theo thứ tự ảnh…";
    try {
      const item = await api("/api/storyboard742", fd);
      uploads.push(item);
      showUploads();
      msg.textContent =
        "Đã tạo nguồn và căn lời ban đầu. Bấm Mở bàn dựng để tạo giọng.";
      for (const id of ["#storyLines", "#storyImages", "#storyName"])
        $(id).value = "";
    } catch (e) {
      msg.textContent = e.message;
    }
    return;
  }
  if (a === "pick") {
    $("#uploads").click();
    return;
  }
  if (a === "create") return create();
  if (a === "delBatch746") {
    const id = el.dataset.id, name = el.dataset.name || id.slice(0, 8);
    if (!confirm("Xóa toàn bộ dữ liệu xử lý của lô \"" + name + "\"?\n(Video gốc vẫn được giữ lại. Bấm OK để xóa lô.)")) return;
    const delSrc = confirm("Bạn có muốn xóa LUÔN cả video gốc đã tải lên trong lô này không?\n• OK = Xóa sạch cả video gốc\n• Cancel = Chỉ xóa dữ liệu lô, giữ lại video gốc");
    await api("/api/batches741/" + id + "/delete", { delete_sources: delSrc });
    if (B && B.id === id) {
      localStorage.removeItem("last741");
      B = null;
      return home();
    }
    say("Đã xóa dữ liệu lô " + name);
    return home();
  }
  if (a === "open") return enter(el.dataset.id);
  if (a === "close") {
    el.closest("dialog").close();
    return;
  }
  if (a === "watch") return watch(i);
  if (a === "point")
    return watch(active, Number(el.dataset.from), Number(el.dataset.to));
  if (B.running) {
    if (a === "stop") {
      await api(path("/stop"), {});
      say("Đang dừng lô…");
    }
    return;
  }
  if (a === "run7" && B.stage === 8 && B.status === "error" && B.ticket) {
    tab = 7;
    chrome();
    panel();
    say("Xác nhận lại ở cuối trang để tiếp tục xuất các tệp còn thiếu.");
    return;
  }
  if (a === "auto764") return launch(8, null, true);
  if (a === "models764") {
    const result = await api("/api/deep756/models?billing_mode=" + encodeURIComponent(o().gemini_billing_mode || "free"));
    const menu = $("select[data-o='gemini_model']") || [...document.querySelectorAll("select")]
      .find(el => el.getAttribute("data-k") === "gemini_model" || el.name === "gemini_model" || el.id === "gemini_model");
    const models = result.models || [];
    if (menu) models.forEach(m => {
      if (![...menu.options].some(x => x.value === m.id))
        menu.add(new Option(m.id + " · " + m.label, m.id));
    });
    say(models.length ? models.map(m => m.id + " · " + m.label).join(", ") : "Không xác minh được model từ khóa hiện tại.");
    return;
  }
  if (a.startsWith("run")) return launch(+a.slice(3));
  if (a === "choose" || a === "jumpTab") {
    active = i;
    tab = a === "jumpTab" ? +el.dataset.t : target744(row());
    await refresh();
    $("article").scrollIntoView({ block: "start" });
    return;
  }
  if (["up", "down", "remove"].includes(a)) {
    const ids = B.rows.map((r) => r.id);
    const current = row().id;
    if (a === "remove") {
      if (ids.length === 1) throw Error("Lô cần ít nhất một video.");
      ids.splice(i, 1);
    } else {
      const j = i + (a === "up" ? -1 : 1);
      if (j < 0 || j >= ids.length) return;
      [ids[j], ids[i]] = [ids[i], ids[j]];
    }
    B = await api(path("/save"), { rev: B.rev, ids });
    active = Math.max(0, ids.indexOf(current));
    await refresh();
    return;
  }
  if (a === "tab" || a === "jump" || a === "fixline") {
    tab = a === "tab" ? i : a === "jump" ? 1 : 3;
    cursor = a === "tab" ? 0 : Math.floor(i / pageSize) * pageSize;
    dirty = false;
    chrome();
    panel();
    if (a !== "tab")
      $('[data-line="' + i + '"]')?.scrollIntoView({ block: "center" });
    return;
  }
  if (a === "minutes") {
    $("[name=duration]").value = i;
    dirty = true;
    return;
  }
  if (a === "fromFile") {
    const input = $("#panel [name=title]");
    const found = row().inferred_title;
    if (
      found &&
      (!input.value.trim() ||
        input.value === found ||
        confirm("Đổi tên dùng chung cho lô thành " + found + "?"))
    ) {
      input.value = found;
      dirty = true;
    }
    return;
  }
  if (a.startsWith("lookup")) {
    const title = $("#panel [name=title]").value.trim(),
      year = $("#panel [name=year]").value.trim();
    if (!title) throw Error("Nhập tên phim.");
    if (a === "lookupGoogle") {
      window.open(
        "https://www.google.com/search?udm=50&q=" +
          encodeURIComponent(
            title + " " + year + " phim nhân vật cốt truyện nguồn chính thức",
          ),
        "_blank",
        "noopener,noreferrer",
      );
      return;
    }
    const provider =
      a === "lookupLocal"
        ? "local"
        : a === "lookupGemini"
          ? "gemini"
          : "openai";
    if (
      provider !== "local" &&
      !confirm(
        "Gửi tên phim và năm tới " +
          provider +
          " để tìm trên web? API có thể tính phí.",
      )
    )
      return;
    const status = $("#profileStatus");
    status.textContent = "Đang tra cứu…";
    try {
      const result = await api("/api/lookup742", { provider, title, year, gemini_model:o().gemini_model, gemini_billing_mode:o().gemini_billing_mode, gemini_free_confirmed764:!!o().gemini_free_confirmed764, gemini_paid_confirmed764:!!o().gemini_paid_confirmed764 });
      if (
        $("#panel [name=title]").value.trim() !== title ||
        $("#panel [name=year]").value.trim() !== year
      )
        throw Error("Tên hoặc năm đã đổi. Hãy tra lại.");
      let count = 0;
      for (const [key, value] of Object.entries(result.fields)) {
        const input = $('#panel [name="' + key + '"]');
        if (input && !input.value.trim() && value) {
          input.value = value;
          count++;
        }
      }
      $("#lookupRefs").innerHTML = refs742(result.refs.join(" "));
      $("#filmInfo").open = true;
      status.textContent =
        "Đã điền " +
        count +
        " ô trống. Đối chiếu liên kết, tên và vai trò trước khi lưu.";
      if (count) dirty = true;
    } catch (e) {
      status.textContent = e.message;
      throw e;
    }
    return;
  }
  if (a === "draft") {
    const value = $("#draft742").value.trim();
    if (!value) throw Error("Chưa nhập kịch bản.");
    if (
      !confirm(
        "Dùng lời này thay cho phụ đề làm việc của tập đang chọn? Bản trước sẽ được lưu trong lịch sử.",
      )
    )
      return;
    B = await api(path("/edit"), {
      kind: "draft",
      value,
      pid: row().id,
      rev: B.rev,
      revision: D.wb_revision,
    });
    dirty = false;
    return launch(4);
  }
  if (a === "settings" || a === "saveRun744") {
    if ($("#key744")?.value.trim())
      throw Error("Bấm Dùng khóa tạm trước khi lưu.");

    B = await api(path("/save"), { rev: B.rev, opts: readFields() });
    dirty = false;
    if (a === "saveRun744") return launch(1);
    say("Đã lưu thiết lập.");
    return refresh();
  }
  if (a === "force") {
    if (
      confirm(
        "Nhận dạng lại riêng tập này từ video? Bản sub đã chỉnh sẽ được lưu vào lịch sử.",
      )
    ) {
      dirty = false;
      return launch(1, row().id);
    }
    return;
  }
  if (a === "attach") {
    $("#srt").click();
    return;
  }
  if (a === "repair") {
    if (dirty) throw Error("Lưu sub trước khi nhận dạng lại.");
    const repair = {
      pid: row().id,
      revision: D.track744?.revision ?? D.source.revision,
      ids: [+$("#firstFix").value, +$("#lastFix").value],
      method: $("#fixMethod").value,
    };
    B = await api(path("/run"), { rev: B.rev, end: 1, repair });
    return refresh();
  }
  if (a === "sourceopt")
    return sendEdit("source_options", readFields("#subopt"), 1);
  if (a === "approve744") {
    if (dirty) throw Error("Lưu thay đổi trước khi duyệt.");
    if (
      !confirm(
        "Bạn đã xem lời Việt của tất cả " +
          B.rows.length +
          " tập và muốn đánh dấu đã duyệt? Các cảnh báo giữ nguyên. Việc này không duyệt xuất video.",
      )
    )
      return;
    B = await api(path("/approve744"), { rev: B.rev });
    await refresh();
    say("Đã lưu xác nhận trên bản tiếng Việt của cả lô.");
    return;
  }
  if (a === "polish749" || a === "polishOllama750") {
    const r = B.rows[active];
    if (!r) return;
    const prov = a === "polishOllama750" ? "ollama" : "auto";
    const label = prov === "ollama" || !o().cloud_sub ? "Ollama cục bộ" : "Gemini (thử Ollama khi lỗi máy chủ hoặc hạn mức)";
    if (!confirm("Chuẩn hóa phụ đề tập " + (active + 1) + " bằng " + label + "?\nGiữ nguyên bản gốc và các mốc thời gian.")) return;
    el.disabled = true;
    say("Đang chuẩn hóa phụ đề bằng " + label + "…");
    try {
      const res = await api(path("/polish_sub"), { pid: r.id, provider: prov });
      B = res;
      const info = res.polish749 || {};
      say((info.via || prov).toUpperCase() + ": đã sửa " + (info.fixed ?? 0) + "/" + (info.total ?? 0) + " câu. " + (info.unresolved ? info.unresolved + " câu chưa xác nhận; giữ nguyên." : ""));
      await refresh();
    } catch (e) {
      say(e.message || "Không thể chuẩn hóa phụ đề.", true);
    } finally {
      el.disabled = false;
    }
    return;
  }
  if (a === "uploadClone750") {
    const inp = $("#cloneFile750");
    if (!inp) return;
    inp.onchange = async () => {
      const file = inp.files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file);
      say("Đang tải mẫu giọng VieNeu Clone…");
      try {
        const data = await api("/api/audio?kind=clone", fd);
        const refInp = $('[name="ref"]');
        const rtInp = $('[name="reference_text"]');
        if (refInp) refInp.value = data.file || "";
        if (B?.opts) B.opts.ref = data.file || "";
        if (rtInp && data.transcript) rtInp.value = data.transcript;
        if (B?.opts && data.transcript) B.opts.reference_text = data.transcript;
        dirty = true;
        say("Đã tải mẫu giọng: " + (data.file || "") + ". Nhớ tick xác nhận quyền sử dụng rồi bấm «Lưu thiết lập».");
      } catch (e) {
        say(e.message || "Lỗi tải mẫu giọng.", true);
      }
      inp.value = "";
    };
    inp.click();
    return;
  }
  if (a === "loadPresets750") {
    try {
      const res = await api("/api/presets750");
      presets750 = res.presets || [];
      panel();
      say("Đã tải " + presets750.length + " mẫu cấu hình.");
    } catch (e) { say(e.message, true); }
    return;
  }
  if (a === "savePreset750") {
    const name = ($("#presetName750")?.value || "").trim();
    if (!name) { say("Nhập tên mẫu trước khi lưu.", true); return; }
    try {
      const res = await api("/api/presets750", { name, opts: readFields() });
      presets750 = res.presets || [];
      panel();
      say("Đã lưu mẫu cấu hình «" + name + "».");
    } catch (e) { say(e.message, true); }
    return;
  }
  if (a === "applyPreset750") {
    const name = $("#presetPick750")?.value || "";
    const found = presets750.find((p) => p.name === name);
    if (!found) { say("Chọn một mẫu đã lưu trước.", true); return; }
    Object.assign(B.opts, found.opts || {});
    dirty = true;
    panel();
    say("Đã áp dụng mẫu «" + name + "». Nhấn «Lưu thiết lập» để ghi vào lô này.");
    return;
  }
  if (a === "applyYt753") {
    try {
      const res = await api("/api/deep753/preset", {});
      Object.assign(B.opts, res.opts || {});
      dirty = true;
      panel();
      say("Đã áp dụng chế độ «" + (res.name || "Anime Review YouTube – Full Story AI") + "». Nhấn «Lưu thiết lập» để ghi vào lô.");
    } catch (e) { say(e.message, true); }
    return;
  }
  if (a === "audit753") {
    const outEl = $("#deep753Out");
    try {
      const scLines = (D?.script?.lines || []).map((x) => x.text || x.narration_text || "");
      const srcCues = (D?.source?.cues || D?.cues || []).map((x) => x.source || x.text || "");
      if (!scLines.length) {
        say("Chưa có kịch bản ở tập đang chọn để kiểm tra.", true);
        return;
      }
      const res = await api("/api/deep753/audit_script", { script_lines: scLines, source_cues: srcCues });
      const q = res.quality_score || {};
      const sc = res.sub_check || {};
      const msg = `Điểm chất lượng: ${q.total ?? 0}/100 · Đọc sub: ${sc.sub_reading_count ?? 0} đoạn (${((sc.quote_ratio || 0) * 100).toFixed(1)}%) · Trùng lặp: ${(sc.duplicates || []).length} · Rác OCR: ${(res.garbage_cues || []).length} · Sáo rỗng: ${(sc.cliches || []).length}` + ((q.blockers || []).length ? " · CHẶN: " + q.blockers.join(" | ") : " · Đạt điều kiện kiểm tra.");
      if (outEl) outEl.textContent = msg;
      say(msg, !!(q.blockers || []).length);
    } catch (e) { say(e.message, true); }
    return;
  }
  if (a === "delPreset750") {
    const name = $("#presetPick750")?.value || "";
    if (!name || !confirm("Xóa mẫu «" + name + "»?")) return;
    try {
      const res = await api("/api/presets750/delete", { name });
      presets750 = res.presets || [];
      panel();
      say("Đã xóa mẫu «" + name + "».");
    } catch (e) { say(e.message, true); }
    return;
  }
  if (a === "delCue748") {
    const idx = Number(el.dataset.line);
    if (lines.length <= 1) {
      say("Phải giữ ít nhất một câu phụ đề.", true);
      return;
    }
    if (!Number.isInteger(idx) || idx < 0 || idx >= lines.length) return;
    savePage();
    lines.splice(idx, 1);
    dirty = true;
    $("#table").innerHTML = table();
    say("Đã xóa câu khỏi bảng. Bấm «Lưu sub và kiểm tra lại» để lưu.");
    return;
  }
  if (a === "editor744") {
    $("#editor744").scrollIntoView({ block: "start" });
    $("#search744").focus({ preventScroll: true });
    return;
  }
  if (
    [
      "search744",
      "filter744",
      "clearSearch744",
      "checkAll744",
      "uncheck744",
    ].includes(a)
  ) {
    savePage();
    if (a === "filter744") filter744 = el.dataset.filter;
    if (a === "clearSearch744") {
      $("#search744").value = "";
      filter744 = "all";
    }
    if (a === "checkAll744" || a === "uncheck744") {
      let count = 0;
      for (const k of matching744()) {
        const x = lines[k];
        if (
          a === "checkAll744" &&
          x.pending &&
          x.source === x.original &&
          !x.asName
        )
          continue;
        x.checked = a === "checkAll744";
        count++;
      }
      dirty = dirty || count > 0;
      say(
        "Đã đánh dấu " +
          count +
          " câu. Câu chưa dịch được giữ lại. Bấm Lưu sub để ghi.",
      );
    } else find744 = $("#search744").value.trim().toLocaleLowerCase();
    cursor = 0;
    $("#table").innerHTML = table();
    if (a === "filter744") $("#editor744").scrollIntoView({ block: "start" });
    return;
  }
  if (a === "prev" || a === "next") {
    savePage();
    cursor += a === "prev" ? -pageSize : pageSize;
    $("#table").innerHTML = table();
    return;
  }
  if (a === "source" || a === "lines") {
    savePage();
    return sendEdit(a, lines, a === "source" ? 1 : 7);
  }
  if (a === "reset") return sendEdit("zones", null, 2);
  if (a === "zones") {
    readRanges();
    return sendEdit(a, coords, 2);
  }
  if (["drop", "accept", "keep", "clear", "add"].includes(a)) {
    readRanges();
    const x = D.edges.candidates[i];
    if (a === "clear") coords = [];
    if (a === "add") coords.push([0, Math.min(1, row().seconds)]);
    if (a === "drop") coords.splice(i, 1);
    if (a === "accept") coords.push([x.start, x.end]);
    if (a === "keep")
      coords = coords.flatMap(([l, r]) =>
        r <= x.start || l >= x.end
          ? [[l, r]]
          : [
              [l, Math.min(r, x.start)],
              [Math.max(l, x.end), r],
            ].filter(([a, b]) => b > a),
      );
    dirty = true;
    $("#ranges").innerHTML = ranges();
    say("Đã sửa danh sách. Bấm Lưu mốc để áp dụng.");
    return;
  }
  if (a === "selection" || a === "meta") return sendEdit(a, readFields(), 7);
  if (a === "resetmeta") return sendEdit("resetmeta", {}, 7);
  if (a === "proof") {
    const v = $("#viewer video");
    v.ontimeupdate = null;
    v.onerror = () => {
      if ($("#viewer").open)
        $("#timing").textContent =
          "Không tạo được đoạn thử. Kiểm tra FFmpeg, mốc và nguồn.";
    };
    $("#caption").textContent = "Bản xem nhanh • câu " + (i + 1);
    $("#timing").textContent = "Đang tạo đoạn thử 360p, tối đa 45 giây…";
    $("#viewer").showModal();
    v.onloadedmetadata = () => {
      $("#timing").textContent =
        "Thử đúng kiểu chữ. Khi có giọng đọc, nghe riêng giọng. Bản xuất sẽ trộn âm và chuyển cảnh.";
      v.play().catch(() => {});
    };
    v.src = path("/proof/" + row().id + "/" + i + "?rev=" + B.rev);
    return;
  }
  if (a === "sample") {
    const v = $("#sample"),
      overlay = $("#overlay"),
      q = D.timeline.cues[i],
      s = o();
    v.currentTime = q.a;
    v.ontimeupdate = () => {
      if (v.currentTime >= q.b) v.pause();
    };
    overlay.textContent = q.text;
    const scale = v.clientHeight / 720;
    Object.assign(overlay.style, {
      fontSize: Math.max(10, s.fontsize * scale) + "px",
      bottom: s.margin / 7.2 + "%",
      color: s.color,
      background: s.background ? "#101010df" : "transparent",
      textShadow: s.outline
        ? "0 0 " + s.outline + "px black,1px 1px 2px black"
        : "none",
    });
    v.play().catch(() => {});
    v.scrollIntoView({ block: "center" });
    return;
  }
}
document.addEventListener("click", async (ev) => {
  const el = ev.target.closest("[data-a]");
  if (!el) return;
  if (work) {
    if (
      el.closest("#actions") ||
      ["tab", "choose", "jumpTab"].includes(el.dataset.a)
    ) {
      while (work) await new Promise((r) => setTimeout(r, 40));
      if (!B || B.running) return;
    } else return;
  }
  work = true;
  document.body.dataset.busy = "yes";
  try {
    await act(el);
  } catch (e) {
    if ($("dialog[open]")) alert(e.message);
    else say(e.message);
  } finally {
    work = false;
    document.body.dataset.busy = "no";
  }
});
document.addEventListener("input", (ev) => {
  if (
    ev.target.closest("#panel") &&
    (ev.target.name || ev.target.id === "draft742")
  )
    dirty = true;
});
document.addEventListener("change", async (ev) => {
  const x = ev.target;
  try {
    if (x.id === "uploads") await upload(x.files);
    if (x.id === "srt" && x.files.length) {
      const pid = row().id,
        file = x.files[0];
      x.value = "";
      await attach(pid, file);
      await refresh();
      say("Đã nhập SRT. Bấm Lấy sub toàn bộ hoặc chạy đến bước duyệt.");
    }
    if (x.id === "approve") $("[data-a=run8]").disabled = !x.checked;
    if (x.name === "engine743")
      $("#mnOpts").hidden = !["mn", "mix"].includes(x.value);
    if (
      ["voice_provider", "voice", "speed", "pause"].includes(x.name) &&
      $("#sound743")
    )
      $("#sound743").replaceChildren();
    if (x.name === "voice_provider") {
      if (B?.opts) B.opts.voice_provider = x.value;
      $("#voiceList").innerHTML = voices(x.value, "");
    }
  } catch (e) {
    say(e.message);
  }
});
$("#viewer").addEventListener("close", () => {
  const v = $("#viewer video");
  v.onerror = null;
  v.onloadedmetadata = null;
  v.ontimeupdate = null;
  v.pause();
  v.removeAttribute("src");
  v.load();
});
window.addEventListener("beforeunload", (e) => {
  if (dirty || copying744) {
    e.preventDefault();
    e.returnValue = "";
  }
});
(async () => {
  try {
    const id = localStorage.getItem("last741");
    if (id) await enter(id);
    else await home();
  } catch (e) {
    say(e.message);
    await home();
  }
})();
