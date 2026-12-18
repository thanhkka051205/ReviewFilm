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
function fmtDuration(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  if (s < 60) return `${s} giây`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return m ? `${h} giờ ${m} phút` : `${h} giờ`;
  return r >= 5 ? `${m} phút ${r} giây` : `${m} phút`;
}
function fmtClock(etaSec) {
  const dt = new Date(Date.now() + Math.max(0, Number(etaSec) || 0) * 1000);
  return dt.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}
function askConfirm({
  title = "Xác nhận thao tác",
  tag = "Xác nhận",
  message = "",
  details = [],
  confirmText = "Xác nhận",
  cancelText = "Hủy bỏ",
  danger = false,
} = {}) {
  const dlg = $("confirmModal");
  if (!dlg || typeof dlg.showModal !== "function") {
    return Promise.resolve(window.confirm(message || title));
  }
  put("confirmTitle", title);
  put("confirmTag", tag);
  $("confirmTag").className = "modalTag" + (danger ? " danger" : "");
  put("confirmMessage", message);
  const meta = $("confirmMeta");
  if (details && details.length) {
    meta.hidden = false;
    meta.innerHTML = details
      .map(
        ([k, v]) =>
          `<div class="modalRow"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`,
      )
      .join("");
  } else {
    meta.hidden = true;
    meta.innerHTML = "";
  }
  const okBtn = $("confirmOk");
  const cancelBtn = $("confirmCancel");
  okBtn.textContent = confirmText;
  okBtn.className = danger ? "dangerBtn" : "primary";
  cancelBtn.textContent = cancelText;
  return new Promise((resolve) => {
    let settled = false;
    const finish = (val) => {
      if (settled) return;
      settled = true;
      if (dlg.open) dlg.close();
      resolve(val);
    };
    okBtn.onclick = () => finish(true);
    cancelBtn.onclick = () => finish(false);
    $("confirmCloseX").onclick = () => finish(false);
    dlg.oncancel = (e) => {
      e.preventDefault();
      finish(false);
    };
    dlg.showModal();
  });
}
function showDoneModal(j, row, d) {
  const dlg = $("doneModal");
  if (!dlg || typeof dlg.showModal !== "function") return;
  const actionLabels = {
    auto: "Xuất video hoàn chỉnh",
    script: "Viết kịch bản & rà tên",
    voice: "Tạo giọng đọc & timeline",
    revoice: "Cập nhật giọng đoạn",
    regen_cut: "Tạo lại nhanh đoạn",
    regen_all_flagged: "Tạo lại toàn bộ đoạn lỗi",
    cut: "Dựng đoạn cắt",
    capcut: "Xuất nháp CapCut (Zoom 105%)",
  };
  const label = actionLabels[j.action] || "Hoàn thành";
  put("doneTag", d.draft && d.film ? "Đã xuất bản nháp · kiểm tra nội dung khi cần" : "Hoàn thành 100%");
  $("doneTag")?.classList.toggle("ok", !(d.draft && d.film));
  put("doneTitle", `${row.name || cur?.name || "Dự án"} · ${label}`);
  put("doneMessage", d.hint || row.message || "Tác vụ đã xử lý xong.");
  const rows = [
    ["Dự án", row.name || cur?.name || "—"],
    ["Tác vụ", label],
    ["Thời gian xử lý", fmtDuration(row.elapsed ?? row.elapsed_sec ?? 0)],
  ];
  if (cur?.draft?.length)
    rows.push(["Số câu / cảnh", `${cur.draft.length} câu`]);
  if (d.effective_voice?.voice) {
    rows.push([
      "Giọng đọc",
      `${d.effective_voice.voice} (${d.effective_voice.voice_provider})`,
    ]);
  } else if (val("voice_provider")) {
    rows.push([
      "Giọng đọc",
      val("voice") ||
        val("voice_id") ||
        val("speaker") ||
        val("voice_provider"),
    ]);
  }
  $("doneMeta").innerHTML = rows
    .map(
      ([k, v]) =>
        `<div class="modalRow"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`,
    )
    .join("");
  const filesBox = $("doneFiles");
  const files = (cur?.files || []).filter((f) =>
    ["mp4", "srt", "txt"].some((ext) =>
      f.name.toLowerCase().endsWith("." + ext),
    ),
  );
  if (files.length) {
    filesBox.hidden = false;
    filesBox.innerHTML = files
      .map(
        (f) =>
          `<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.name)}</a>`,
      )
      .join("");
  } else {
    filesBox.hidden = true;
    filesBox.innerHTML = "";
  }
  const watchBtn = $("doneWatch");
  watchBtn.hidden = !d.film;
  watchBtn.onclick = () => {
    dlg.close();
    $("outputs").scrollIntoView({ block: "nearest" });
    $("screen")
      ?.play()
      .catch(() => {});
  };
  $("doneClose").onclick = () => dlg.close();
  $("doneCloseX").onclick = () => dlg.close();
  renderDoneReviewBox(j, d);
  dlg.showModal();
}

async function refreshSysDeps() {
  if (!$("sysDepsList")) return;
  try {
    const res = await request("/api/system/deps");
    const items = res.items || [];
    const missing = items.filter((x) => x.bulk_install !== false && x.can_install && !x.installed);
    if ($("missingDepsBanner")) {
      vis("missingDepsBanner", missing.length > 0);
      if (missing.length > 0) {
        put(
          "missingDepsTitle",
          `Còn thiếu ${missing.length} thành phần dữ liệu hệ thống`,
        );
        put(
          "missingDepsDesc",
          `Chưa cài: ${missing.map((x) => x.name).join(", ")}. Có thể cài từng mục; bộ cài dùng phiên bản tương thích.`,
        );
      }
    }
    if ($("installMissingDeps")) {
      vis("installMissingDeps", missing.length > 0);
      $("installMissingDeps").textContent =
        `Cài phần còn thiếu (${missing.length})`;
    }
    $("sysDepsList").innerHTML = items
      .map((item) => {
        const badge = item.installed
          ? `<span class="depBadge">${esc(item.version ? "Đã cài · " + item.version : "Đã cài")}</span>`
          : `<span class="depBadge missing">Chưa cài</span>`;
        const btn = (item.installed ? item.can_update : item.can_install)
          ? `<button type="button" class="${item.installed ? "small" : "primary small"} sysDepActionBtn" data-dep="${esc(item.id)}" data-operation="${item.installed ? "update" : "install"}">${item.installed ? "Cập nhật" : "Cài đặt"}</button>`
          : "";
        return `<div class="sysDepRow"><div class="sysDepInfo"><strong>${esc(item.name)}</strong><small>${esc(item.detail)}</small></div><div class="sysDepRight">${badge}${btn}</div></div>`;
      })
      .join("");
    $("sysDepsList")
      .querySelectorAll(".sysDepActionBtn")
      .forEach((btn) => {
        btn.onclick = () => runSysInstall(btn.dataset.dep, btn.dataset.operation);
      });
  } catch (err) {
    put("sysDepsList", "Không kiểm tra được trạng thái hệ thống.");
  }
}
let sysInstalling = false;
async function runSysInstall(target, operation = "install") {
  if (sysInstalling) return;
  sysInstalling = true;
  all(".sysDepActionBtn, #installMissingDeps, #installAllDeps").forEach(b => b.disabled = true);
  const box = $("sysInstallLogBox");
  const pre = $("sysInstallLogPre");
  if (box) {
    box.hidden = false;
    box.open = true;
  }
  put("sysInstallStatus", "Đang bắt đầu cài đặt / cập nhật...");
  if (pre) pre.textContent = "";
  try {
    const start = await request("/api/system/install", { target, operation }, "POST");
    let st;
    do {
      await new Promise((r) => setTimeout(r, 900));
      st = await request("/api/system/install/" + start.id);
      put("sysInstallStatus", st.message || "Đang xử lý...");
      if (pre) {
        pre.textContent = (st.logs || []).join("\n");
        pre.scrollTop = pre.scrollHeight;
      }
    } while (!st.done);
    toast(st.message || "Hoàn tất cài đặt.");
    await refreshSysDeps();
  } catch (err) {
    put("sysInstallStatus", "Lỗi cài đặt: " + (err.message || err));
    toast(err.message || "Cài đặt thất bại.");
  } finally {
    sysInstalling = false;
    all(".sysDepActionBtn, #installMissingDeps, #installAllDeps").forEach(b => b.disabled = false);
  }
}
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
  all("section").forEach((s) => (s.hidden = s.id != page));
  all("nav a").forEach((a) =>
    a.classList.toggle("on", a.dataset.page === page),
  );
  if (page == "projects") attempt(refresh)();
  window.scrollTo(0, 0);
  requestAnimationFrame(()=>window.scrollTo(0,0));
}
window.addEventListener("hashchange", route);
const stamp = (n) =>
  `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, "0")}`;
function box(msg, cls = "") {
  return `<div class="${cls}">${esc(msg)}</div>`;
}
function fileLinks(list) {
  return (list || [])
    .map((f) => {
      const dl = `<a class="${f.name.endsWith(".zip") ? "zip" : ""}" download href="${esc(f.url)}?download=1"><i data-i="download">${icon("download")}</i>${esc(f.name)}</a>`;
      const isText = /\.(srt|txt|json)$/i.test(f.name);
      const pv = isText
        ? `<button type="button" class="small" data-preview="${esc(f.url)}" data-name="${esc(f.name)}">Xem</button>`
        : "";
      return dl + pv;
    })
    .join("");
}
async function openTextPreview(url, name) {
  try {
    const r = await fetch(url);
    if (!r.ok) throw Error("Không đọc được file " + (name || ""));
    const txt = await r.text();
    put("textPreviewTitle", name || "Xem nội dung");
    put("textPreviewBody", txt || "(File trống)");
    $("textPreviewModal").showModal();
  } catch (err) {
    toast(err.message || "Không mở được file.");
  }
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
        if (!(await leave())) return;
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
          !(await askConfirm({
            title: "Xóa vĩnh viễn dự án",
            tag: "Cảnh báo",
            danger: true,
            confirmText: "Xóa vĩnh viễn",
            message: `Bạn có chắc muốn xóa toàn bộ dự án "${p.name}" và các tệp đã tạo? Hành động này không thể hoàn tác.`,
            details: [
              ["Dự án", p.name],
              ["Trạng thái", p.stage || "Đã lưu"],
            ],
          }))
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
async function leave() {
  if (inFlight || uploading) {
    toast("Hãy đợi tác vụ đang chạy hoàn tất.");
    return false;
  }
  if (!dirty) return true;
  return await askConfirm({
    title: "Lời sửa chưa được lưu",
    tag: "Chưa lưu",
    confirmText: "Bỏ thay đổi & tiếp tục",
    message:
      "Bạn vừa chỉnh sửa lời đọc nhưng chưa bấm Lưu lời đã sửa. Nếu chuyển đi, các thay đổi vừa sửa sẽ bị bỏ.",
    details: [["Dự án hiện tại", cur?.name || "—"]],
  });
}
function renderQueue() {
  put("amount", `${queue.length} / 20 video`);
  vis("addmore", queue.length);
  vis("batch", queue.length > 1);
  vis("drop", !cur);
  vis("player", !!cur);
  vis("previewEmpty", !cur);
  vis("subtitleBatchBox", queue.length>0);
  $("queue").innerHTML = queue
    .map(
      (p, i) =>
        `<div class="${p.id === cur?.id ? "active" : ""}"><button class="open" data-q="${i}"><span>${i + 1}. ${esc(p.name)}<small>${stamp(p.seconds)} · ${esc(p.recovery ? "Chờ tiếp tục" : p.stage)} · ${esc(p.subs || "Không có SRT rời")}</small></span></button><button class="small" title="Bỏ khỏi lượt dựng, vẫn giữ dự án" data-rm="${i}">×</button></div>`,
    )
    .join("");
  all("[data-q]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        if (await leave()) await openProject(queue[+el.dataset.q].id, true);
      })),
  );
  all("[data-rm]").forEach(
    (el) =>
      (el.onclick = attempt(async () => {
        if (!(await leave())) return;
        let [p] = queue.splice(+el.dataset.rm, 1);
        if (p.id === cur?.id) await openProject(queue[0]?.id, true);
        renderQueue();
      })),
  );
  estimate();
}
function estimate() {
  let msg = "Thời lượng được chốt sau khi đo giọng đọc.";
  if (cur?.render_seconds && cur?.files?.length)
    msg = "MP4 đã xuất dài " + stamp(cur.render_seconds) + ".";
  else if (cur?.cuts?.length)
    msg = "Đã đo " + stamp(cur.cuts.at(-1).end) + " tới cuối phần lời.";
  else if (val("durMode") !== "auto")
    msg = "Thời lượng do bạn đặt. Khi chênh lệch quá lớn, hãy sửa độ dài lời.";
  else if (cur?.lines?.length && ["vi","en"].includes(val("language"))) {
    const words = cur.lines.join(" ").trim().split(/\s+/u).filter(Boolean).length;
    const speed = Math.max(0.5, +val("speed") || 1);
    const base = val("language") === "vi" ? 3.8 : 2.9;
    const pause = Math.max(0,cur.lines.length-1) * (Number(val("pause")) || 0) / 1000;
    msg = "Theo bản lời đã lưu, khoảng " + stamp(words / base / speed + pause) + ". Đo lại khi có giọng.";
  } else if (cur)
    msg = "Dự trù khoảng " + stamp(cur.target) + ". Chốt sau khi đo giọng đọc.";
  put("estimate", msg);
}
function movie(url, title) {
  $("screen").onerror = () =>
    put(
      "caption",
      title + " · Trình duyệt không phát được MP4 này. Hãy tải tệp để xem.",
    );
  $("screen").muted = url === cur?.source;
  const sep = url.includes("?") ? "&" : "?";
  $("screen").src = encodeURI(url) + (url.endsWith(".mp4") || url.includes(".mp4?") ? `${sep}t=${Date.now()}` : "");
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
  if (restore && cur?.recovery?.compilation_settings?.writer) loadSettings(cur.recovery.compilation_settings);
  else if (restore && cur?.settings?.writer) loadSettings(cur.settings);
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
  const ar = cur?.audit_rows || [],
    names = cur?.cast || [];
  vis("auditSummary", ar.length + names.length > 0);
  put(
    "auditCount",
    ar.length
      ? ar.filter((x) => x.status === "Đạt").length +
          " đạt · " +
          ar.filter((x) => x.status === "Đã viết lại").length +
          " đã viết lại · " +
          ar.filter((x) => x.status === "Chờ duyệt").length +
          " chờ duyệt"
      : "Tên cần đối chiếu",
  );
  put(
    "castSummary",
    names
      .map((c) => [c.source_name, c.name].filter(Boolean).join(" → "))
      .join("  ·  "),
  );
  const pendingAudit = ar.filter((x) => x.status === "Chờ duyệt");
  if ($("openReviewModalBtn")) {
    vis("openReviewModalBtn", pendingAudit.length > 0);
    $("openReviewModalBtn").textContent = `Kiểm tra thủ công (${pendingAudit.length})`;
    $("openReviewModalBtn").onclick = () => openManualReviewModal("script", 55);
  }
  $("auditRows").replaceChildren(
    ...ar
      .filter((x) => x.status !== "Đạt")
      .map((x) => {
        let b = document.createElement("button");
        b.className = "small";
        b.type = "button";
        b.textContent = "Câu " + x.id + " · " + x.status + " · " + x.reason;
        b.onclick = () => all("#linesBox textarea")[x.id - 1]?.focus();
        return b;
      }),
  );
  $("docs").innerHTML = fileLinks(cur?.draft);
  let extra72 = cur?.extras || [];
  $("source72").innerHTML = fileLinks([...extra72,...(cur?.draft||[])].filter(x=>/^(input\.srt|source_accurate\.srt|loi_thoai_goc\.(srt|txt)|loi_phu_de\.txt|source_(screen|embedded)\.(srt|txt)|subtitle_report732\.json|media_check733\.json)$/.test(x.name)).filter((x,i,a)=>a.findIndex(y=>y.url===x.url)===i));
  $("subtitleBatchLinks").innerHTML=fileLinks((cur?.combined||[]).filter(x=>x.name==="Phu_de_va_loi_thoai.zip"));
  $("publish72").innerHTML = extra72.filter(x=>x.name.endsWith(".jpg")).map(x=>
    '<img loading="lazy" alt="'+esc(x.name)+'" src="'+esc(x.url)+'?v='+Date.now()+'">').join("") +
    '<div class="links">'+fileLinks(extra72.filter(x=>!x.name.endsWith(".srt")&&!/^loi_(thoai|phu_de)/.test(x.name)))+'</div>';
  vis("keepRecording", !!cur?.cuts?.length);
  $("recordingHint").textContent = cur?.cuts?.length ? cur.cuts.length+" câu đã thu. Giữ bản thu và điểm cắt, bỏ thời lượng đặt tay cho lượt này. Đổi giọng bằng Tạo giọng và timeline." : "Cần có timeline để xuất theo bản thu.";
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
function needsReview(x) {
  if (!x) return false;
  if (x.approved) return false;
  return !x.match || !x.match.startsWith("AI") || x.match.startsWith("Cần");
}
function renderCuts(i) {
  idx = i;
  let lines = cur.cuts,
    c = lines[i];
  const flagged = lines
    .map((x, pos) => ({ x, pos }))
    .filter(({ x }) => needsReview(x));
  const autoReview = val("edit_profile") === "lucia_story_v1" && !$("strict").checked;
  put("summary", `${lines.length} đoạn · ${flagged.length} ${autoReview ? "chưa xác minh" : "cần duyệt"}`);
  if ($("reviewAlertBox")) {
    vis("reviewAlertBox", flagged.length > 0);
    if (flagged.length > 0) {
      put(
        "reviewAlertTitle",
        autoReview ? `Có ${flagged.length} đoạn chưa xác minh độc lập · không chặn xuất nếu hình và WAV hợp lệ` : `⚠ Có ${flagged.length} đoạn cần kiểm tra / duyệt${cur.review_pending ? " trước khi xuất video" : ""}`,
      );
      $("reviewPills").innerHTML = flagged
        .map(
          ({ x, pos }) =>
            `<button type="button" class="reviewPill ${pos === i ? "on" : ""}" data-jump="${pos}" title="${esc(x.match || "Cần duyệt")}">Đoạn ${pos + 1} (${stamp(x.start)})</button>`,
        )
        .join("");
      all("#reviewPills button").forEach((b) => {
        b.onclick = () => renderCuts(+b.dataset.jump);
      });
    }
  }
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
          `<button data-c="${i}"><span class="cuttime">${stamp(x.start)} ${x.approved ? "✓" : needsReview(x) ? "⚠" : "AI"}</span><span>${esc(x.text)}</span></button>`,
      ),
    ],
  ]) {
    let el = $(id);
    el.innerHTML = html.join("");
    Array.from(el.children).forEach((b, n) => {
      b.classList.toggle("on", n === i);
      b.classList.toggle("warn", needsReview(lines[n]));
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
  put("match", c.match + (c.shots?.length ? ` · ${c.shots.length} góc: ${c.shots.map(a=>a.map(x=>x.toFixed(2)).join("–")).join(" | ")}s (đổi điểm vào/ra sẽ chuyển về một đoạn liên tục)` : ""));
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
  const vid = $("cutVideo");
  if (needsReview(c) && cur?.original && Number.isFinite(+c.source_in)) {
    const srcUrl = `/media/${cur.id}/${encodeURIComponent(cur.original)}`;
    if (!vid.src.endsWith(srcUrl)) vid.src = srcUrl;
    const tIn = Math.max(0, +c.source_in);
    const tOut = Math.max(tIn + 0.2, +c.source_out || tIn + 2);
    const seekCut = () => {
      try { vid.currentTime = tIn; } catch {}
    };
    if (vid.readyState >= 1) seekCut();
    else vid.onloadedmetadata = seekCut;
    vid.ontimeupdate = () => {
      if(c.shots?.length){ const t=vid.currentTime; const next=c.shots.find(a=>a[0]>t+.03); if(!c.shots.some(a=>a[0]-.03<=t&&t<a[1])){if(next){vid.currentTime=next[0];return;} vid.pause();vid.currentTime=tIn;return;} }
      if (vid.currentTime >= tOut) {
        vid.pause();
        vid.currentTime = tIn;
      }
    };
    vis("cutVideo", true);
  } else {
    vis("cutVideo", false);
    vid.pause();
  }
  showStills();
  if ($("approveOne")) {
    const req = needsReview(c);
    $("approveOne").textContent = c.approved
      ? "✓ Đoạn này đã duyệt"
      : "✓ Duyệt đoạn này";
    $("approveOne").classList.toggle("primary", req);
    vis("approveResume", !!(cur.review_pending || flagged.length > 0));
  }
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
let liveModels = null;
let liveModelStamp = "";
function defaultBilling(kind) { return ["gemini", "openrouter"].includes(kind) ? "free" : kind === "openai" ? "paid" : "all"; }
function modelStamp() { return JSON.stringify([val("writer"), val("writer_key")]); }
let confirmTicket735=0, confirmTimer735=null, confirmedScope735="";
function keyScope735(){return JSON.stringify([val("writer"),val("billing_mode"),val("writer_key")]);}
function syncSavedFree735(reset=false){
  const scope=keyScope735(), ticket=++confirmTicket735;
  clearTimeout(confirmTimer735);
  const el=$("free_project_confirmed");
  if(reset || scope!==confirmedScope735) el.checked=false;
  if(val("writer")!=="gemini" || val("billing_mode")!=="free") return;
  if(!reset && scope===confirmedScope735) return;
  confirmTimer735=setTimeout(async()=>{
    try{
      const r=await request("/api/preferences/confirmation",{writer:val("writer"),billing_mode:val("billing_mode"),writer_key:val("writer_key")});
      if(ticket===confirmTicket735 && scope===keyScope735() && r.confirmed){el.checked=true;confirmedScope735=scope;}
    }catch{ /* Keep explicit confirmation off if verification fails. */ }
  },180);
}
function desktopLayout735(){
  const v=val("desktopLayout");$("editWorkspace").dataset.workspace=v;
}
async function saveAll735(){
  if(inFlight||uploading)throw Error("Hãy dừng tác vụ trước khi lưu thay đổi.");
  const b=$("saveAll735");b.disabled=true;put("saveStatus","Đang lưu…");
  try{
    if(cur) await saveCurrentProject();
    const o=settings();
    const r=await request("/api/preferences/save",{settings:o,writer:val("writer"),writer_key:val("writer_key"),free_project_confirmed:$("free_project_confirmed").checked,layout:val("desktopLayout")});
    if(r.confirmed) confirmedScope735=keyScope735();
    put("saveStatus","Đã lưu · "+new Date().toLocaleTimeString("vi-VN"));
    toast(cur?"Đã lưu dự án và thiết lập mặc định.":r.message);
  }catch(e){put("saveStatus","Chưa lưu hoàn tất");throw e;}finally{b.disabled=false;}
}
function allowedPrice(mode, price) {
  return mode === "all" || (mode === "free" && ["dual","free","local"].includes(price)) || (mode === "paid" && ["dual","paid"].includes(price));
}
function syncModelPolicy() {
  const latest = val("model_policy") === "latest";
  vis("modelPolicyBox", true); vis("geminiAuto", false);
  if (!latest && $("manualAISettings")) $("manualAISettings").open=true;
  vis("backupModelBox", !latest && val("billing_mode")!=="free");
  if (latest) {
    $("model").value = "auto";
    $("vision_model").value = "";
    $("backup_model").value = "";
  }
  for (const id of ["model", "vision_model", "backup_model"]) $(id).disabled = latest;
}
function reviewModelAllowed(id, googleOnly=false) {
  const name=String(id||"").toLowerCase().replace(/^models\//, "").split("/").pop().split(":")[0];
  if (!name || name === "auto") return true;
  if (!name.startsWith("gemini-")) return !googleOnly;
  const m=name.match(/^gemini-(\d+)(?:\.(\d+))?(?:\.\d+)?(?:-|$)/);
  return !!m && (+m[1] < 3 || (+m[1] === 3 && +(m[2]||0) <= 6));
}
function modelMenu(ids) {
  ids=ids.filter(id=>reviewModelAllowed(id,val("writer")==="gemini"));
  opts("modelList", ids);
  opts("visionModelList", ids);
  $("modelChips").innerHTML = ids.slice(0, 6).map((v) => `<button class="chip small" type="button">${esc(v)}</button>`).join("");
  document.querySelectorAll("#modelChips .chip").forEach(b => b.onclick = () => {
    $("model_policy").value = b.textContent === "auto" ? "latest" : "manual";
    syncModelPolicy(); $("model").value = b.textContent; put("testResult", "");
  });
}
function renderBillingCatalog() {
  const mode=val("billing_mode"), provider=val("writer");
  if (!reviewModelAllowed(val("model"),provider==="gemini")) {
    $("model_policy").value="latest"; syncModelPolicy();
  }
  if (!reviewModelAllowed(val("vision_model"),provider==="gemini")) $("vision_model").value="";
  if (!reviewModelAllowed(val("backup_model"))) $("backup_model").value="";
  vis("freeProjectBox", mode === "free" && provider === "gemini");
  vis("backupKeyBox", mode!=="free"); vis("backupModelBox", mode!=="free" && val("model_policy")==="manual");
  if(keyScope735()!==confirmedScope735)syncSavedFree735();
  put("billingHint", mode === "free" ? (provider === "gemini" ? "Chỉ model có Free Tier; phải dùng khóa dự án chưa bật billing. Danh sách API không xác định được loại dự án. Không tự chuyển sang trả phí hoặc dùng tìm kiếm AI tính phí." : "Chỉ model được xác minh giá $0 / chạy trên PC. Không chuyển sang nhóm trả phí. Chi phí giọng TTS cài riêng.") : mode === "paid" ? "Dùng model có gói trả phí (gồm model hỗ trợ cả hai gói). API có thể tính phí. Tự chuyển chỉ trong nhóm phù hợp." : "Hiển thị cả model chưa rõ giá; API có thể tính phí. Không dùng nhóm này nếu cần giới hạn chi phí.");
  if (!liveModels || liveModelStamp !== modelStamp()) {
    vis("liveModelPanel", false);
    // Before discovery there is no reliable entitlement/price list. Keep Auto and allow explicit IDs.
    modelMenu(["auto"]); return;
  }
  const all=(liveModels.models || []).filter(r=>reviewModelAllowed(r.id,provider==="gemini")), rows=all.filter(r=>allowedPrice(mode,r.price));
  const q=val("catalogSearch").toLowerCase().trim();
  const shown=rows.filter(r=>r.id.toLowerCase().includes(q));
  const entries=(arr)=>[["auto","Auto · mới nhất trước, giữ model chạy tốt"],...arr.map(r=>[r.id,r.id+" · "+r.label+(r.vision===true?" · ảnh":r.vision===false?" · chữ":" · ảnh chưa rõ")+(r.status==="deprecated"?" · sắp ngừng":r.status==="restricted_legacy"?" · dự án cũ":"")])];
  vis("liveModelPanel", true);
  put("liveModelSummary", `${rows.length}/${all.length} model phù hợp · Miễn phí: ${all.filter(r=>allowedPrice("free",r.price)).length} · Trả phí: ${all.filter(r=>allowedPrice("paid",r.price)).length} · Chưa rõ giá: ${all.filter(r=>r.price==="unknown").length} · ${liveModels.failures || 0} khóa chưa nạp được.`);
  modelMenu(["auto",...rows.map(r=>r.id)]);
  opts("visionModelList",["auto",...rows.filter(r=>r.vision!==false).map(r=>r.id)]);
  opts("catalogModel",entries(shown),val("model") || "auto");
  opts("catalogVision",entries(shown.filter(r=>r.vision!==false)),val("vision_model") || "auto");
  if (val("model") !== "auto" && !rows.some(r=>r.id===val("model"))) {
    $("model_policy").value="latest"; syncModelPolicy();
  }
  if (val("vision_model") && val("vision_model")!=="auto" && !rows.some(r=>r.id===val("vision_model")&&r.vision!==false)) $("vision_model").value="";
}
function writerChanged() {
  if (lastWriter) keys["w" + lastWriter] = val("writer_key");
  lastWriter = val("writer");
  $("model_policy").value = ["gemini", "openai", "openrouter"].includes(lastWriter) ? "latest" : "manual";
  $("billing_mode").value = defaultBilling(lastWriter);
  confirmedScope735=""; $("free_project_confirmed").checked = false; liveModels=null;
  $("writer_key").value = keys["w" + lastWriter] || "";
  let w = data.writers[lastWriter];
  $("model").value = w.models[0];
  $("vision_model").value = "";
  $("vision").checked = !["groq", "ollama", "custom"].includes(lastWriter);
  vis("visionBox", $("vision").checked);
  vis("keyBox", lastWriter != "ollama");
  modelMenu(w.models);
  syncModelPolicy(); renderBillingCatalog();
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
let wholeTake = "",
  wholeSrt = "";
const ticket = { ref: 0, music: 0, take: 0, take_srt: 0 };
function listen(id, token) {
  let el = $(id);
  if (token) el.src = "/audio/" + encodeURIComponent(token);
  else el.removeAttribute("src");
  vis(id, Boolean(token));
}
function voiceInfo() {
  let mode = val("voice_provider"),
    label = data.voices[mode].name;
  let who =
    val("voice_id") && ["api", "elevenlabs_tts", "vibevoice_tts", "voicebox_tts"].includes(mode)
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
  put(
    "presetInfo",
    mode === "vieneu_clone"
      ? "Tạo giọng riêng từ bản thu được phép sử dụng."
      : data.voice_details?.[val("voice_model")]?.[who] || "",
  );
  all("[data-voice-mode]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.voiceMode === mode)),
  );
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
  vis("idBox", ["elevenlabs_tts", "api", "vibevoice_tts", "voicebox_tts"].includes(kind));
  $("voice_id").value = v || "";
  if (kind === "elevenlabs_tts" && v && m.length === 0) $("voice_id").value = v;
  voiceInfo();
}
function voiceChanged(restoreModel, speaker) {
  if(!data.voices[val("voice_provider")]) {$("voice_provider").value="vieneu_tts";restoreModel=undefined;speaker=undefined;}
  if (lastVoice) keys["v" + lastVoice] = val("voice_key");
  lastVoice = val("voice_provider");
  $("voice_key").value = keys["v" + lastVoice] || "";
  let k = lastVoice,
    d = data.voices[k];
  opts("voice_model", Object.keys(d.models), restoreModel);
  vis("refBox", ["local", "vieneu_clone"].includes(k));
  vis("cpuBox", ["vieneu_tts", "vieneu_clone"].includes(k));
  vis("voiceboxConnect", k === "voicebox_tts");
  vis("fullTake", k === "external");
  vis("sampleBtn", k !== "external");
  vis("quickSample", k !== "external");
  vis("revoice", k !== "external");
  put(
    "cloneHelp",
    k === "vieneu_clone"
      ? "VieNeu nhận mẫu 3–15 giây. Lời mẫu có thể để trống."
      : "OmniVoice cần nhập đúng lời trong bản ghi.",
  );
  if (k === "external" && !restoreModel)
    $("speed").value = $("tempo").value = "1";
  vis("piperBox", k == "piper_tts");
  vis("regionBox", k == "azure_tts");
  vis("voiceKeyBox", d.key);
  vis("fetchVoices", ["elevenlabs_tts", "azure_tts"].includes(k));
  vis("directionBox", ["openai_tts", "gemini_tts"].includes(k));
  put(
    "voiceHint",
    k === "voicebox_tts" ? "Không cần khóa API; cần model đã tải trên máy." : d.configured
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
  $("worker_count").disabled = ["continuity","1"].includes(val("series"));
  const condensed = ["season", "full"].includes(val("series"));
  $("worker_count").value=String(Math.max(1,Math.min(3,Number(val("worker_count"))||2)));
  vis("seriesTitleBox", condensed);
  put("seriesHint", condensed ? "Đọc dẫn chứng mọi tập → chọn tuyến sự kiện chung → viết và dựng. Thời lượng đặt tay là mục tiêu cả bản tổng hợp, không phải mỗi tập. Tệp riêng ở tập đầu. Tự xuất nháp; tối đa 20 tập." : val("series") === "continuity" ? "Viết nối tiếp theo thứ tự, xuất video riêng từng tập. Tối đa 20 tập." : val("series") === "1" ? "Nối bản review của từng tập, không cô đọng cả mùa. Tối đa 20 tập." : "Mỗi tập độc lập. Tối đa 20 tập.");
  estimate();
  ranges();
}
const ids =
    "local_vision_policy local_vision_model edit_profile perspective focus audio_track subtitle_mode subtitle_ocr subtitle_quality subtitle_screen_lang subtitle_region title genre style name_map dialogue_lang cit_threads characters story_url story_context source_audio skip ranges crop top bottom cropfit resize fps sharp color language direction region speed pause music_volume audio whisper model_policy billing_mode model vision_model backup_model worker_count ai_rpm tts_rpm retries".split(
      " ",
    ),
  flags =
    "yt_ai strict intro outro zoom metadata vision economy grounded search_names ai_audit burn free_project_confirmed".split(
      " ",
    );
function settings() {
  let k = val("voice_provider"),
    v = ["api", "elevenlabs_tts", "vibevoice_tts", "voicebox_tts"].includes(k)
      ? val("voice_id").trim()
      : val("speaker");
  let s = {
    ratio,
    offline_pipeline: true,
    writer: manual ? "manual" : val("writer"),
    voice_provider: k,
    voice_model: val("voice_model"),
    voice: v,
    series: !!val("series"),
    series_mode: val("series") === "1" ? "join" : val("series") || "independent",
    series_order: val("series_order"),
    series_title: val("series_title"),
    duration: val("durMode") === "auto" ? 0 : +val("duration"),
    export_srt: val("extra") ? val("extra").split(",") : [],
    translation_writer: val("writer"),
    take: k === "external" ? wholeTake : "",
    take_srt: k === "external" ? wholeSrt : "",
    music,
    ref,
  };
  for (let id of ids) s[id] = val(id);
  for (let id of flags) s[id] = $(id).checked;
  s.search_names=false;s.yt_ai=false;s.yt_lookup=false;s.story_url="";if(s.subtitle_ocr==="gemini")s.subtitle_ocr="auto";
  if (s.edit_profile === "lucia_story_v1") {
    s.grounded = true;
    s.review_policy_version = 29;
    s.review_policy = s.strict ? "manual" : "automatic";
    s.intro = s.outro = s.zoom = false;
    s.crop = s.color = "off"; s.cropfit = "fit";
  }
  return s;
}
function applyDefaultVoice(dv) {
  if (!dv || !dv.ref) return;
  ++ticket.ref;
  ref = dv.ref;
  listen("refPreview", ref);
  $("reference_text").value = dv.reference_text || "";
  $("consent").checked = !!dv.consent;
  put("refState", dv.message || "Đang dùng giọng mẫu mặc định.");
  put("defaultVoiceState", "Đã lưu giọng mẫu mặc định trên PC.");
  vis("clearDefaultVoice", true);
}
function loadSettings(s) {
  ++ticket.take;
  ++ticket.take_srt;
  wholeTake = s.take || "";
  wholeSrt = s.take_srt || "";
  $("take").value = $("take_srt").value = "";
  put("takeState", wholeTake ? "Đang dùng bản thu đã lưu." : "");
  put("take_srtState", wholeSrt ? "Đang dùng SRT của bản thu." : "");
  listen("takePreview", wholeTake);
  if (s.writer === "manual" && data.writers[s.translation_writer]) {
    $("writer").value = s.translation_writer;
    writerChanged();
  }
  $("name_map").value = s.name_map || "";
  $("dialogue_lang").value = s.dialogue_lang || "auto";
  for(const [k,v] of Object.entries({subtitle_mode:"auto",subtitle_ocr:"auto",subtitle_quality:"balanced",subtitle_screen_lang:"vi",subtitle_region:"bottom"})) $(k).value=s[k]||v;
  $("ai_audit").checked = s.ai_audit === true || (s.edit_profile !== "lucia_story_v1" && s.ai_audit !== false);
  $("cit_threads").value = s.cit_threads || "0";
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
    if (!data.voices[s.voice_provider]) {$("voice_provider").value="vieneu_tts";voiceChanged("VieNeu-TTS v3 Turbo","Thiện Minh");}
    else if (s.voice_provider === "cit_tts") {
      $("voice_provider").value = "vieneu_tts";
      voiceChanged();
      toast("CIT API đã bỏ. Chọn lại giọng trước khi tạo lời đọc mới. WAV đã lưu không đổi.");
    } else if (data.voices[s.voice_provider]) {
      $("voice_provider").value = s.voice_provider;
      voiceChanged(s.voice_model === "Voicebox Local API" ? "Voicebox Offline" : s.voice_model, s.voice);
    }
  }
  $("edit_profile").value = s.edit_profile || "legacy";
  for (let id of ids) if (s[id] !== undefined) $(id).value = s[id];
  $("model_policy").value = s.model_policy || (["gemini", "openai", "openrouter"].includes(val("writer")) ? "latest" : "manual");
  $("billing_mode").value = ["free","paid","all"].includes(s.billing_mode) ? s.billing_mode : defaultBilling(val("writer"));
  // Reconfirm per session/key, rather than trusting a saved project that may use a different API key.
  syncSavedFree735();
  syncModelPolicy(); renderBillingCatalog();
  if (!["large-v3-turbo", "large-v3", "medium"].includes($("whisper").value))
    $("whisper").value = "large-v3-turbo";
  for (let k of ["story_url", "story_context", "characters", "ranges"])
    $(k).value = s[k] || "";
  $("source_audio").value = s.source_audio || "auto";
  $("search_names").checked = s.search_names !== false;
  $("grounded").checked = s.grounded !== false;
  for (let id of flags) if (id !== "free_project_confirmed" && s[id] !== undefined) $(id).checked = s[id];
  if (val("edit_profile") === "lucia_story_v1") $("strict").checked = s.review_policy_version === 29 && s.review_policy === "manual";
  $("audio_track").value = s.subtitle_audio_track != null ? Math.max(1,Number(s.subtitle_audio_track)+1) : Math.max(1,Number(s.audio_track)||1);
  $("perspective").value = s.perspective || "story";
  $("focus").value = s.focus || "";
  $("yt_lookup").checked = false;
  $("yt_ai").checked = false;
  $("search_names").checked=false;
  $("story_url").value="";
  if(!val("subtitle_ocr"))$("subtitle_ocr").value="auto";
  if(!val("local_vision_policy"))$("local_vision_policy").value="auto";
  if(!val("local_vision_model"))$("local_vision_model").value="qwen2.5vl:3b";
  $("series").value = ({join:"1",continuity:"continuity",season:"season",full:"full",independent:""})[s.series_mode] ?? (s.series ? "1" : "");
  $("series_order").value = s.series_order === "queue" ? "queue" : "name";
  $("series_title").value = s.series_title || "";
  $("tempo").value = val("speed");
  $("extra").value = s.export_srt?.join(",") || "";
  if (!$("extra").value) $("extra").value = s.export_srt?.[0] || "";
  $("durMode").value = s.duration ? "manual" : "auto";
  $("duration").value = s.duration || 6;
  setRatio(s.ratio || "16:9");
  setmode(s.writer === "manual");
  updateReferenceUI(false);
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
    backup_writer_key: val("backup_writer_key"),
    reference_text: val("reference_text"),
    consent: $("consent").checked,
  };
}

async function mapSubtitleFiles(files, current) {
  if(!files.length)return [];
  const dlg=$("subtitleMapDialog"), rows=$("subtitleMapRows");
  rows.replaceChildren(); put("subtitleMapError", "");
  for(const [i,f] of files.entries()) {
    const wrap=document.createElement("label");wrap.className="sub-map-row";
    const label=document.createElement("span");label.textContent=f.name;wrap.append(label);
    const sel=document.createElement("select");sel.dataset.fileIndex=i;
    sel.add(new Option("Bỏ qua / chưa xác định",""));
    queue.forEach((p,n)=>sel.add(new Option(`${n+1}. ${p.name}${p.subs?" (thay SRT cũ)":""}`,p.id)));
    // Generic names must not silently map to the active episode in a batch.
    sel.value=Batch731.suggest(f.name,queue,files.length===1?current:"");
    wrap.append(sel);rows.append(wrap);
  }
  return new Promise(resolve=>{
    let done=false;
    const finish=x=>{if(done)return;done=true;dlg.removeEventListener("close",onClose);resolve(x);};
    const onClose=()=>finish([]);dlg.addEventListener("close",onClose,{once:true});
    $("subtitleMapApply").onclick=()=>{
      const pairs=Array.from(rows.querySelectorAll("select")).filter(el=>el.value).map(el=>[files[+el.dataset.fileIndex],el.value]);
      if(!pairs.length){put("subtitleMapError","Chọn ít nhất một tập hoặc bấm Hủy.");return;}
      if(new Set(pairs.map(x=>x[1])).size!==pairs.length){put("subtitleMapError","Có hai file gán vào cùng một tập. Hãy chọn lại.");return;}
      finish(pairs);dlg.close();
    };dlg.showModal();
  });
}
async function ingest(files) {
  if (!files.length || !(await leave())) return;
  if(inFlight || uploading)throw Error("Đang xử lý dự án.");
  let subs=files.filter(f=>/\.(srt|txt)$/i.test(f.name)), vids=files.filter(f=>! /\.(srt|txt)$/i.test(f.name));
  if (vids.length + queue.length > 20) throw Error("Một lượt tối đa 20 phim.");
  uploading=true;vis("working",true);vis("cancel",false);put("progress", "");
  let errors=[],added=0,imported=0,selected=cur?.id;
  try {
    // Limit concurrent uploads to avoid saturating disk or memory with twenty movies.
    for(let i=0;i<vids.length;i+=2){
      put("workTitle",`Đang nhập ${i+1}–${Math.min(i+2,vids.length)}/${vids.length} phim`);
      const part=vids.slice(i,i+2);
      const results=await Promise.allSettled(part.map(f=>upload("/api/video",f)));
      results.forEach((r,j)=>{if(r.status==="fulfilled"){queue.push(r.value);added++;}else errors.push(part[j].name+": "+r.reason.message);});renderQueue();
    }
    if(subs.length&&!queue.length)throw Error("Thêm video tương ứng trước khi nhập SRT/TXT.");
    if(subs.length){
      const pairs=await mapSubtitleFiles(subs,selected);
      for(let i=0;i<pairs.length;i+=3){
        put("workTitle",`Đang nhập phụ đề ${i+1}–${Math.min(i+3,pairs.length)}/${pairs.length}`);
        const part=pairs.slice(i,i+3);
        const results=await Promise.allSettled(part.map(([f,id])=>upload("/api/srt/"+id,f)));
        results.forEach((r,j)=>{if(r.status==="fulfilled"){const p=queue.find(x=>x.id===part[j][1]);Object.assign(p,r.value);imported++;}else errors.push(part[j][0].name+": "+r.reason.message);});
      }
    }
  } finally {
    uploading=false;vis("working",false);vis("cancel",true);
    if(queue.length)await openProject(selected||queue[0].id);await refresh();
  }
  if(errors.length)throw Error(`Đã nhập ${added} phim, ${imported} phụ đề. Lỗi: `+errors.join(" / "));
  toast(`Đã nhập ${added} phim, ${imported} phụ đề.`);
}
function setBusy(id) {
  inFlight = id;
  vis("working", !!id);
  all(".run").forEach((b) => (b.disabled = !!id));
  $("cancel").disabled = id === "sending";
  for (let key of [
    "profile",
    "resumeJob",
    "resumeLatest",
    "resumeAutomaticReview",
    "switchLocal",
    "setupPiper",
    "loadBoard",
    "saveProject",
    "saveAll735",
    "deleteProject",
  ])
    $(key).disabled = !!id;
  vis("rescue", !id && !!cur?.recovery);
}
let subtitleRetry732=null, subtitleRequest732=null;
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
          const elapsedTxt = r.elapsed_sec != null
            ? "Đã chạy " + fmtDuration(r.elapsed_sec) : "";
          const active = r.ok == null && !j.done;
          const phase = active && r.eta_phase ? esc(r.eta_phase) : "";
          let etaTxt = "";
          if (active && r.wait_sec > 0) {
            etaTxt = "Đang chờ API · còn <strong>" + fmtDuration(r.wait_sec) + "</strong>";
          } else if (active && r.eta_state === "overdue") {
            etaTxt = "Lượt này lâu hơn dự kiến · " + fmtDuration(r.idle_sec) + " từ mốc gần nhất";
          } else if (active && r.eta_sec > 0) {
            etaTxt = (r.eta_state === "measured" ? "Còn khoảng " : "Dự trù ban đầu ") +
              "<strong>" + fmtDuration(r.eta_sec) + "</strong> · xong khoảng " + fmtClock(r.eta_sec);
          }
          const etaBar = elapsedTxt || etaTxt || phase
            ? '<div class="etaBar"><span>' + elapsedTxt + '</span><strong>' + phase +
              '</strong><span>' + etaTxt + '</span></div>' : "";
          return `<div class="jobTitle ${r.ok === false ? "bad" : ""}"><strong>${esc(r.name)}</strong><span>${esc(r.message)} · ${r.percent}%</span></div><progress max="100" value="${r.percent}"></progress>${etaBar}${logHtml}`;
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
      const keepSid = j.action === "regen_cut" ? cur?.cuts?.[idx]?.sentence_id : null;
      await refresh();
      queue = queue.map((p) => data.projects.find((q) => q.id === p.id) || p);
      const failed = j.rows.findIndex((r) => r.quota || r.recoverable);
      await openProject(j.ids[Math.max(0, failed)]);
      if (keepSid && cur?.cuts) {
        const found = cur.cuts.findIndex((c) => c.sentence_id === keepSid);
        if (found >= 0) renderCuts(found);
      } else if (cur?.review_pending && cur?.cuts) {
        const firstFlag = cur.cuts.findIndex((c) => needsReview(c));
        if (firstFlag >= 0) renderCuts(firstFlag);
      }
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
        if (cur.recovery?.stage !== "Tổng hợp" && $("strict").checked && cur.script_review_pending && reviewItems("script").length) openManualReviewModal("script",55);
        return;
      }
    }
    if (j.error) throw Error(j.error);
    if(["extract_srt","voice_srt"].includes(j.action)){
      const ok=j.rows.filter(r=>r.ok).length;
      $("subtitleBatchLinks").innerHTML=fileLinks(j.combined||[]);
      const missing=j.ids.filter((_,i)=>!j.rows[i].ok);
      subtitleRetry732=missing.length && subtitleRequest732 ? {...subtitleRequest732, ids:missing, subtitle_force:false}:null;
      vis("retrySubtitle732",!!subtitleRetry732);
      put("subtitleResult732",`Hoàn tất ${ok}/${j.rows.length} tập. `+j.rows.filter(r=>!r.ok).map(r=>r.name+": "+r.message).join(" / "));
      $("source72").scrollIntoView({block:"nearest"});
      toast(ok===j.rows.length?(j.message||row.message):`Đã lưu kết quả có được. Còn ${missing.length} tập chưa đủ nguồn.`);return;
    }
    if (j.rows.some((r) => !r.ok))
      throw Error(
        j.rows
          .filter((r) => !r.ok)
          .map((r) => r.name + " · " + r.message)
          .join(" / "),
      );
    if(j.action==="youtube") $("publish72").scrollIntoView({block:"nearest"});
    if(j.action==="voice_srt") $("source72").scrollIntoView({block:"nearest"});
    if (["season","full"].includes(j.series_mode)) {
      toast(j.message || row.message);
      if (j.action === "auto") $("outputs").scrollIntoView({block:"nearest"});
      else $("outputs").scrollIntoView({block:"nearest"});
      return;
    }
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
    if (j.action == "voice" || j.action == "revoice" || j.action == "regen_cut" || d.review_pending)
      $("timeline").scrollIntoView({ block: "start" });
    if (["script", "review_saved"].includes(j.action))
      $("written").scrollIntoView({ block: "nearest" });
    if (d.film) {
      movie(cur.files.find((x) => x.name === d.film).url, d.hint);
      $("outputs").scrollIntoView({ block: "nearest" });
    }
    if (d.script_review_pending || d.review_pending || ["auto", "script", "voice", "revoice", "cut"].includes(j.action)) {
      showDoneModal(j, row, d);
    }
  } finally {
    setBusy("");
  }
}
async function run(action, resuming = false, board = null) {
  if (["export", "auto", "cut", "preview"].includes(action)) {
    try {
      const scr = $("screen");
      if (scr) { scr.pause(); scr.removeAttribute("src"); scr.load(); }
      const cv = $("cutVideo");
      if (cv) { cv.pause(); cv.removeAttribute("src"); cv.load(); }
    } catch {}
  }
  const season72 = action === "season72";
  if(season72) {
    if(manual || queue.length<2) throw Error("Chọn AI viết lời và ít nhất 2 tập.");
    optionsChanged();
    const condensed = ["season","full"].includes(val("series"));
    if(!await askConfirm({title:"Viết kịch bản nhiều tập",confirmText:"Viết kịch bản",
      message:condensed ? "Chọn sự kiện chính xuyên suốt các tập, lưu một kịch bản tổng hợp riêng. Không thay kịch bản tập lẻ, chưa tạo giọng." : "Viết nối tiếp và thay kịch bản của các tập đã chọn. Không tạo giọng hoặc dựng video.",
      details:[["Số tập",String(queue.length)],["Thứ tự",val("series_order")==="queue" ? "Danh sách đã thêm" : "Tên tập"]]})) return;
    action = "script";
  }
  const reuse = action === "keepRecording";
  if(reuse) action = "export";
  if (!cur) throw Error("Chọn video nguồn trước.");
  if (inFlight || uploading) throw Error("Đang xử lý dự án.");
  if (dirty && action != "lines")
    throw Error("Bấm Lưu lời đã sửa trước khi chạy tiếp.");
  let s = payload();
  if(reuse) s.use_saved_timing = true;
  const compilation = (action === "auto" || season72 || resuming) && ["season","full"].includes(s.series_mode) && (queue.length > 1 || resuming);
  if(compilation && s.edit_profile !== "lucia_story_v1") throw Error("Tổng hợp mùa/trọn bộ cần preset Mẫu review anime TikTok.");
  if(compilation && action === "auto" && !resuming && !await askConfirm({title:"Tổng hợp một video nhiều tập",confirmText:"Chọn sự kiện & dựng",message:"Sẽ đọc dẫn chứng mọi tập, viết một mạch kể, tạo giọng và xuất bản nháp riêng. Không ghi đè lời/timeline tập lẻ. Dịch vụ AI/TTS có thể tính phí theo thiết lập.",details:[["Số tập",String(queue.length)],["Thứ tự",s.series_order==="queue"?"Danh sách đã thêm":"Tên tập"],["Thời lượng",s.duration?`${s.duration} phút (mục tiêu mềm cả bộ)`:"Auto"]]})) return;
  const subtitleJob=["extract_srt","voice_srt"].includes(action);
  if(subtitleJob){
    s.subtitle_force=$("subtitle_force").checked;
    if(action==="extract_srt"&&s.subtitle_force&&!await askConfirm({title:"Lấy lại phụ đề nguồn?",message:"Các SRT mới hợp lệ sẽ thay phụ đề nguồn của tập tương ứng. Kịch bản cũ cần đối chiếu lại.",confirmText:"Lấy lại"}))return;
  }
  if(subtitleJob) s.audio_track = Math.max(0,Number(val("audio_track"))-1);
  s.subtitle_audio_track = Math.max(0,Number(val("audio_track"))-1);
  s.yt_lookup = false;
  if(action==="youtube" && s.yt_ai) s.writer=val("writer");
  if (
    action == "auto" &&
    !resuming && !compilation &&
    queue.some((x) => x.draft?.length) &&
    !(await askConfirm({
      title: "Viết lại kịch bản & dựng mới",
      tag: "Xác nhận",
      confirmText: "Viết lại từ đầu",
      message:
        "Chạy tự động sẽ viết lại toàn bộ kịch bản mới. Nếu muốn giữ lời hiện có, hãy hủy và bấm Xuất MP4.",
      details: [
        ["Số phim", `${queue.length} phim`],
        ["Dự án", cur?.name || "—"],
      ],
    }))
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
      !(await askConfirm({
        title: "Bỏ mốc JSON hiện tại?",
        tag: "Lưu ý",
        confirmText: "Tiếp tục viết lại",
        message:
          "Viết lại từ lời nhập tay sẽ bỏ các mốc thời gian JSON đã nhập. Để giữ mốc, hãy hủy và chọn Tạo giọng và timeline.",
        details: [["Dự án", cur?.name || "—"]],
      }))
    )
      return;
  }
  if (action === "review_saved") {
    s.writer = val("writer");
    if (!s.writer_key && !data.writers[s.writer]?.configured) {
      location.hash = "ai";
      throw Error("Kết nối AI để duyệt bản đã lưu.");
    }
    if (
      !(await askConfirm({
        title: "Duyệt kịch bản đã lưu",
        confirmText: "Duyệt từng câu",
        message:
          "AI sẽ dùng dữ liệu cảnh đã có để rà và sửa lời. Bản cũ được sao lưu. Sau khi duyệt, cần tạo lại timeline. Dịch vụ có thể tính phí.",
        details: [
          ["Số đoạn", String(cur.lines?.length || 0)],
          ["Dịch vụ", data.writers[s.writer]?.name || s.writer],
        ],
      }))
    )
      return;
  }
  if (["lines"].includes(action))
    s.lines = all("#linesBox textarea").map((t) => t.value);
  if (["cut", "preview", "revoice", "regen_cut"].includes(action)) {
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
  s.ids = action == "auto" || season72 || (subtitleJob && val("subtitleScope")==="all") ? queue.map((p) => p.id) : [cur.id];
  if(!resuming && (!['auto','script'].includes(action) || s.ids.length===1)) {s.series_mode="independent";s.series=false;}
  if(season72) s.series = s.series_mode !== "independent";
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
    if(subtitleJob)subtitleRequest732={...s,action};
    let response = await request("/api/run/" + action, s);
    await watch(response.id);
  } finally {
    setBusy("");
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
async function setAudio(file, k) {
  const n = ++ticket[k];
  if (k === "ref") {
    ref = "";
    $("consent").checked = false;
    $("reference_text").value = "";
    listen("refPreview", "");
  }
  if (k === "music") music = "";
  if (k === "take") {
    wholeTake = "";
    listen("takePreview", "");
    ++ticket.take_srt;
    wholeSrt = "";
    $("take_srt").value = "";
    put("take_srtState", "");
  }
  if (k === "take_srt") wholeSrt = "";
  put(k + "State", file ? "Đang nạp…" : "");
  if (!file) return;
  let kind =
    k === "ref" && val("voice_provider") === "vieneu_clone" ? "clone" : k;
  let r;
  try {
    r = await upload("/api/audio?kind=" + kind, file);
  } catch (e) {
    if (ticket[k] === n) put(k + "State", e.message);
    throw e;
  }
  if (ticket[k] !== n) return;
  if (k === "ref") {
    ref = r.file;
    listen("refPreview", ref);
    $("reference_text").value = r.transcript || "";
  }
  if (k === "music") music = r.file;
  if (k === "take") {
    wholeTake = r.file;
    listen("takePreview", wholeTake);
  }
  if (k === "take_srt") wholeSrt = r.file;
  put(k + "State", r.message);
}
function describeProfile() {
  if (!data || !val("voice_provider")) return;
  updateReferenceUI(false);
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
        ? "Ưu tiên SRT cùng tập, OCR/Whisper cục bộ. Đọc hình lấy mẫu bằng Ollama trên PC."
        : "Đang dùng SRT hoặc Whisper. Bật đọc hình cục bộ trong Kết nối AI.",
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
      ? "Đọc hình/thoại cục bộ. Gemini chỉ viết lời, hạn mức theo dự án Google."
      : "Dùng SRT hoặc Whisper, không gửi khung hình. Duyệt lại các cảnh đề xuất.";
  else info = "Kiểm tra model, tài khoản và chi phí trước khi dựng cả bộ.";
  if (piper)
    info += data.piper
      ? " VAIS chạy trên PC."
      : " Tải VAIS một lần để dùng ngoại tuyến.";
  else if (v === "edge_tts") info += " Edge cần mạng.";
  else if (
    ![
      "local",
      "api",
      "vieneu_clone",
      "vieneu_tts",
      "external",
      "voicebox_tts",
      "vibevoice_tts",
    ].includes(v)
  )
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
  if (k === "offline" || k === "native") {
    if (k === "native") {
      $("writer").value = "gemini";
      writerChanged();
      $("model").value = "auto";
    }
    setmode(k === "offline");
    $("worker_count").value = "2";
    $("grounded").checked = true;
    $("vision").checked = k === "native";
    $("ai_audit").checked = k === "native";
    $("language").value = "vi";
    const prof =
      data.genre_voices[val("genre")] || data.genre_voices.movie_review;
    $("speed").value = $("tempo").value = prof.speed;
    $("pause").value = prof.pause_ms;
    $("voice_provider").value = "vieneu_tts";
    voiceChanged("VieNeu-TTS v3 Turbo", prof.cit_voice);
    optionsChanged();
    describeProfile();
    toast("Đã chọn giọng " + prof.cit_voice);
    return;
  }
  const local = k === "manual" || k === "ollama";
  const lean = local || k === "save";
  if (k !== "manual") {
    $("writer").value =
      k === "pro" ? "openai" : k === "ollama" ? "ollama" : "gemini";
    writerChanged();
    $("model").value = {
      speed: "auto",
      edge: "auto",
      save: "gemini-3.5-flash-lite",
      full: "auto",
      ollama: "qwen3:8b",
      pro: "auto",
    }[k];
    $("model_policy").value = ["save", "ollama"].includes(k) ? "manual" : "latest";
    syncModelPolicy();
  }
  setmode(k === "manual");
  $("worker_count").value = 2;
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
  else {
    $("voice_provider").value="vieneu_tts";
    voiceChanged("VieNeu-TTS v3 Turbo","Thiện Minh");
  }
  optionsChanged();
  describeProfile();
  toast("Đã áp dụng cấu hình cho lời dẫn tiếng Việt.");
}
function canResumeAutomaticReview(r) {
  return !!r && r.action === "auto" && val("edit_profile") === "lucia_story_v1"
    && ["Duyệt lời", "Duyệt hình"].includes(r.stage);
}
function resumeAutomaticReview() {
  if (!canResumeAutomaticReview(cur?.recovery)) throw Error("Chỉ dùng khi đang tạm dừng để duyệt lời hoặc hình.");
  // Only remove the manual gate. Do not approve any unverified item,
  // change the selected model/voice, or start a fresh script job.
  $("strict").checked = false;
  return run("auto", true);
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
  const needsApproval = !!($("strict").checked && (cur.script_review_pending || cur.review_pending));
  const autoReviewResume = canResumeAutomaticReview(r);
  const advice = r.stage === "Tổng hợp" ? "Tiếp tục bản tổng hợp riêng; dùng lại dẫn chứng, kế hoạch và WAV còn khớp. Không ghi đè dự án tập lẻ." : autoReviewResume ? "Chọn Tiếp tục xuất tự động (bản nháp) để bỏ chặn duyệt thủ công; giữ lời và WAV đã lưu nếu còn khớp. Cảnh chưa xác minh vẫn mang cảnh báo. Hoặc tiếp tục duyệt nếu bạn muốn." : r.stage === "Căn hình" ? "Chỉ sửa câu có mốc hình không đủ như thông báo trên. Không cần duyệt các cảnh khác." : needsApproval
    ? "Kiểm tra và xác nhận các câu hoặc cảnh cần duyệt trước khi tiếp tục. Không cần đổi giọng."
    : voice
    ? "Đã có kịch bản. Giữ nguyên giọng để dùng lại câu đã đọc, hoặc đổi sang Piper để đọc lại toàn bài."
    : val("writer")==="gemini"
      ? "Tiếp tục với Auto model giữ phần đã lưu nếu dữ liệu khớp và ưu tiên phiên bản Gemini mới nhất cho phần còn lại. Chi phí tùy model."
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
  vis("resumeAutomaticReview", autoReviewResume);
  vis("resumeLatest", r.stage !== "Tổng hợp" && !autoReviewResume && !voice && !manual && val("writer")==="gemini" && ["script","auto"].includes(r.action));
  vis("switchLocal", !needsApproval && voice && val("voice_provider") !== "piper_tts");
  const logBox = $("rescueLogBox");
  const logPre = $("rescueLogPre");
  const logCnt = $("rescueLogCount");
  const showLogs = (lines) => {
    const arr = Array.isArray(lines) ? lines : [];
    if (!arr.length) {
      logBox.hidden = true;
      return;
    }
    logBox.hidden = false;
    logCnt.textContent = String(arr.length);
    logPre.textContent = arr.join("\n");
    $("copyRescueLog").onclick = (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      navigator.clipboard?.writeText(arr.join("\n"));
      toast("Đã sao chép log trước khi tạm dừng.");
    };
  };
  const cachedLogs = (r.logs && r.logs.length ? r.logs : cur.last_logs) || [];
  if (cachedLogs.length) {
    showLogs(cachedLogs);
  } else {
    logBox.hidden = true;
    request(`/api/project/${cur.id}/logs?limit=150`)
      .then((res) => showLogs(res.logs || []))
      .catch(() => {});
  }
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
function updateReferenceUI(reset = false) {
  const active = val("edit_profile") === "lucia_story_v1";
  if (active && reset) {
    setRatio("16:9");
    $("fps").value = "30";
    $("pause").value = "120";
    $("grounded").checked = true;
    $("vision").checked = true;
    $("strict").checked = false;
    $("durMode").value = "auto";
    $("style").value = "storyteller";
    $("ai_audit").checked = false;
  }
  if (active) {
    for (const id of ["intro", "outro", "zoom"]) $(id).checked = false;
    for (const [id, value] of [["crop", "off"], ["cropfit", "fit"], ["color", "off"]]) $(id).value = value;
    $("grounded").checked = true;
  }
  for (const id of ["intro", "outro", "zoom", "crop", "cropfit", "color", "grounded"]) $(id).disabled = active;
  vis("referenceChips", active);
  vis("resetReference", active);
  const g = data?.reference_genres?.[val("genre")];
  const advice = g ? `Nhịp hình gợi ý ${g.target_shot_sec_advisory}s; ${g.editorial_rule_vi}` : "";
  $("referenceInfo").title=advice;
  put("referenceInfo", active
    ? "Kể theo sự kiện · thoại và tên có căn cứ · giọng liền đoạn. Thời lượng Auto, không ép 3:29."
    : "Giữ hành vi cũ của v7.17. Các tùy chọn hiệu ứng và nhịp nghỉ được mở lại.");
}
function bind() {
  $("genre").addEventListener("change", () => describeProfile());
  $("edit_profile").onchange = () => { updateReferenceUI(true); optionsChanged(); describeProfile(); toast("Đã đổi preset dựng"); };
  click("resetReference", () => { updateReferenceUI(true); optionsChanged(); describeProfile(); toast("Đã áp dụng Mẫu review anime TikTok"); });
  all("[data-voice-mode]").forEach(
    (b) =>
      (b.onclick = () => {
        $("voice_provider").value = b.dataset.voiceMode;
        $("voice_provider").onchange();
      }),
  );
  for (let [genre, p] of Object.entries(data.genre_voices)) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = (data.genres[genre] || genre) + " · " + p.cit_voice;
    b.onclick = () => {
      $("genre").value = genre;
      $("language").value = "vi";
      $("speed").value = $("tempo").value = p.speed;
      $("pause").value = p.pause_ms;
      $("voice_provider").value = "vieneu_tts";
      voiceChanged("VieNeu-TTS v3 Turbo", p.cit_voice);
      all("#voiceStyles button").forEach((el) =>
        el.setAttribute("aria-pressed", String(b === el)),
      );
      put("v7tone", p.tone + " · " + p.speed + "× · " + p.pause_ms + " ms");
      $("sample").value = data.genre_samples[genre];
      put(
        "genreName",
        "Mẫu " + (data.genres[genre] || genre) + " · " + p.cit_voice,
      );
      $("genreAudio").src = "/web/mau_" + genre + ".mp3";
    };
    $("voiceStyles").append(b);
  }
  click("clearTakeSrt", () => {
    $("take_srt").value = "";
    return setAudio(null, "take_srt");
  });
  click("fetchVoicebox", async () => {
    const b = $("fetchVoicebox");
    b.disabled = true;
    put("voiceboxStatus", "Đang khởi động bộ chạy cục bộ…");
    try {
      const r = await request("/api/voicebox/profiles", {});
      if (val("voice_provider") !== "voicebox_tts") return;
      if (!r.ok) { put("voiceboxStatus", r.error || r.detail || "Voicebox chưa sẵn sàng."); return; }
      const lang = val("language").split("-")[0];
      const rows = (r.voices || []).filter(v => v.language.split("-")[0] === lang);
      const old = val("voice_id");
      opts("speaker", [["", "Chọn giọng"], ...rows.map(v => [v.id, `${v.name} · ${v.language} · ${v.engine}`])], old);
      $("voice_id").value = val("speaker");
      voiceInfo();
      put("voiceboxStatus", rows.length ? `Offline · ${rows.length} giọng khớp ${lang}. Chọn giọng rồi nghe thử.` : `Không có giọng ${lang} trong catalog. Chọn ngôn ngữ khác hoặc dùng VieNeu/Piper cho tiếng Việt.`);
    } finally { b.disabled = false; }
  });
  $("source_audio").onchange = describeProfile;
  $("grounded").onchange = describeProfile;
  $("profile").onchange = applyProfile;
  click("setupPiper", () => downloadPiper("setupPiper"));
  click("resumeJob", () => cur?.recovery?.stage !== "Tổng hợp" && $("strict").checked && cur?.script_review_pending && reviewItems("script").length ? openManualReviewModal("script",55) : run(cur.recovery.action, true));
  click("resumeAutomaticReview", resumeAutomaticReview);
  click("resumeLatest", () => {
    $("model_policy").value = "latest";
    syncModelPolicy();
    put("testResult", "");
    return run(cur.recovery.action, true);
  });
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
  all("[data-editjump]").forEach(el=>el.onclick=()=>{const target=$(el.dataset.editjump);if(!target||target.hidden){toast("Mục này sẽ có sau khi nạp hoặc xử lý phim.");return;}target.scrollIntoView({block:"start",behavior:"smooth"});});
  click("help", () => $("guide").showModal());
  click("close", () => $("guide").close());
  click("add", () => $("file").click());
  click("addsub", () => $("srt").click());
  click("replaceSource738",()=>{
    if(!cur||inFlight||uploading)throw Error("Chọn tập và dừng tác vụ trước khi thay phim.");
    if(confirm("Thay phim của tập đang mở? Phim và thành phẩm cũ được lưu riêng, không dùng phụ đề/timeline cũ cho bản cắt mới.")) $("replaceSource738File").click();
  });
  $("replaceSource738File").onchange=attempt(async()=>{
    const f=$("replaceSource738File").files[0];$("replaceSource738File").value="";
    if(!f||!cur||inFlight||uploading)return;
    const id=cur.id;setBusy("sending");
    try {const r=await upload("/api/project/"+id+"/replace-source",f);await openProject(id,true);source();toast(r.message);}
    finally {setBusy("");}
  });
  click("mediaCheck733", async()=>{
    if(!cur)throw Error("Chọn tập cần kiểm tra trước.");
    const pid=cur.id;
    const button=$("mediaCheck733"); button.disabled=true;
    put("mediaCheckState733","Đang đọc thông tin tệp nguồn…");
    $("mediaCheckLinks733").replaceChildren();
    try{
      const r=await request("/api/project/"+encodeURIComponent(pid)+"/media-check");
      if(cur?.id!==pid)return;
      const m=r.media||{};
      const audio=(m.audio||[]).map(t=>`Rãnh ${t.track}: ${t.codec_name||"?"} · ${t.language||"und"}`).join("; ");
      const engines=m.ocr_installed||{};
      const status=m.probe_error||`Video: ${(m.video||[]).length} rãnh · Âm thanh: ${audio||"Không có"} · Sub nhúng: ${(m.subtitle||[]).length} rãnh.`;
      const failures=Object.entries(m.health738?.streams||{}).filter(([k,v])=>v.ok===false).map(([k,v])=>k+": "+v.error).join("; ");
      put("mediaCheckState733",status+(failures?" Nguồn lỗi đã lưu: "+failures+". ":"")+` OCR: ${engines.vse?"VSE đã cài":engines.tesseract?"Tesseract có sẵn":"Chưa cài VSE/Tesseract"}. Kiểm tra metadata, chưa giải mã toàn bộ.`);
      $("mediaCheckLinks733").innerHTML=fileLinks(r.files);
    }finally{button.disabled=false;}
  });
  click("retrySubtitle732", async()=>{
    if(inFlight||uploading||!subtitleRetry732)return;
    const {action,...s}=subtitleRetry732;
    setBusy("sending");
    try{subtitleRequest732={...s,action};const r=await request("/api/run/"+action,s);await watch(r.id);}
    finally{setBusy("");}
  });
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
  for (let k of ["music", "ref", "take", "take_srt"])
    $(k).onchange = attempt((e) => setAudio(e.target.files[0], k));
  click("saveProject", saveCurrentProject);
  click("saveAll735", saveAll735);
  click("localVisionCheck736", async()=>{
    put("localVisionStatus736","Đang kiểm tra model…");
    try{const r=await request("/api/check/local_vision",{local_vision_model:val("local_vision_model")});put("localVisionStatus736",r.message);}catch(e){put("localVisionStatus736",e.message);}
  });
  $("desktopLayout").onchange=desktopLayout735;
  const markSettings735=e=>{if(e.target.closest("main") && !e.target.closest("#working"))put("saveStatus","Có thay đổi · bấm Lưu");};
  document.addEventListener("change",markSettings735); document.addEventListener("input",markSettings735);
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
      !(await askConfirm({
        title: "Thay bằng bảng dựng JSON mới",
        tag: "Xác nhận",
        confirmText: "Thay thế bảng dựng",
        message:
          "Lời dẫn và mốc thời gian hiện tại của dự án sẽ được thay bằng dữ liệu từ tệp JSON vừa chọn.",
        details: [
          ["Dự án", cur?.name || "—"],
          ["Số cảnh mới", `${board.scenes.length} cảnh`],
        ],
      }))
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
      if (
        !(await askConfirm({
          title: "Xóa vĩnh viễn dự án",
          tag: "Cảnh báo",
          danger: true,
          confirmText: "Xóa vĩnh viễn",
          message: `Bạn có chắc muốn xóa dự án "${cur.name}" và toàn bộ tệp video, SRT, kịch bản đã tạo?`,
          details: [
            ["Dự án", cur.name],
            ["Trạng thái", cur.stage || "Đã lưu"],
          ],
        }))
      )
        return;
      await deleteProjectById(cur.id);
    }),
  );
  click("new", async () => {
    if (!(await leave())) return;
    music = "";
    $("music").value = "";
    put("musicState", "");
    queue = [];
    await openProject(null);
    $("characters").value = "";
    $("story_url").value = "";
    $("story_context").value = "";
    $("source_audio").value = "auto";
    $("search_names").checked = true;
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
    if (
      [
        "piper_tts",
        "edge_tts",
        "azure_tts",
        "vieneu_tts",
        "vieneu_clone",
      ].includes(val("voice_provider"))
    )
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
    if (["elevenlabs_tts", "vibevoice_tts", "voicebox_tts"].includes(val("voice_provider")))
      $("voice_id").value = val("speaker");
    voiceInfo();
  };
  $("voice_id").oninput = voiceInfo;
  document.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest("[data-preview]");
    if (btn) openTextPreview(btn.dataset.preview, btn.dataset.name);
  });
  if ($("textPreviewClose")) {
    $("textPreviewClose").onclick = () => $("textPreviewModal").close();
  }
  if ($("textPreviewCopy")) {
    $("textPreviewCopy").onclick = async () => {
      await navigator.clipboard.writeText(
        $("textPreviewBody").textContent || "",
      );
      toast("Đã chép nội dung.");
    };
  }
  if ($("viewSrtBtn")) {
    $("viewSrtBtn").onclick = () => {
      if (!cur) return toast("Hãy chọn dự án trước.");
      const allFiles = [...(cur.draft || []), ...(cur.extras || [])];
      const srtFile = allFiles.find(f=>f.name==="input.srt") || allFiles.find(f=>f.name==="source_accurate.srt") || allFiles.find(f=>f.name==="loi_thoai_goc.srt");
      if (srtFile) return openTextPreview(srtFile.url, srtFile.name);
      openTextPreview(`/media/${cur.id}/input.srt`, "input.srt");
    };
  }
  if ($("refreshDeps")) $("refreshDeps").onclick = () => refreshSysDeps();
  if ($("installMissingDeps"))
    $("installMissingDeps").onclick = () => runSysInstall("missing");
  if ($("updateAllDeps"))
    $("updateAllDeps").onclick = () => runSysInstall("all");
  if ($("bannerInstallMissing")) {
    $("bannerInstallMissing").onclick = () => {
      location.hash = "ai";
      setTimeout(() => {
        $("sysDepsCard")?.scrollIntoView({ block: "center" });
        runSysInstall("missing");
      }, 120);
    };
  }
  refreshSysDeps();
  if ($("approveAll")) {
    $("approveAll").onclick = async () => {
      if (!cur) return;
      try {
        const j = await request(
          `/api/project/${cur.id}/approve-all`,
          {},
          "POST",
        );
        await openProject(cur.id);
        toast(j.message || "Đã duyệt tất cả cảnh.");
      } catch (err) {
        toast(err.message || "Không duyệt được cảnh.");
      }
    };
  }
  if ($("jumpNextReview")) {
    $("jumpNextReview").onclick = () => {
      if (!cur?.cuts?.length) return;
      const next = cur.cuts.findIndex((x, p) => p > idx && needsReview(x));
      const first = next >= 0 ? next : cur.cuts.findIndex((x) => needsReview(x));
      if (first >= 0) renderCuts(first);
    };
  }
  if ($("approveOne")) {
    $("approveOne").onclick = async () => {
      if (!cur?.cuts?.[idx]) return;
      const wasPendingExport = !!cur.review_pending;
      try {
        const j = await request(
          `/api/project/${cur.id}/approve-cut`,
          {
            sid: cur.cuts[idx].sentence_id,
            cin: +val("cin"),
            cout: +val("cout"),
            clip_id: val("candidate") || null,
          },
          "POST",
        );
        await openProject(cur.id);
        toast(j.message || "Đã duyệt đoạn.");
        if (j.next_pending_sid && cur.cuts) {
          const np = cur.cuts.findIndex((x) => x.sentence_id === j.next_pending_sid);
          if (np >= 0) renderCuts(np);
        } else if (j.pending === 0 && wasPendingExport) {
          toast("Đã duyệt hết cảnh cần kiểm tra — đang tiếp tục xuất video...");
          run("export");
        }
      } catch (err) {
        toast(err.message || "Không duyệt được đoạn.");
      }
    };
  }
  if ($("regenOne")) {
    $("regenOne").onclick = () => {
      if (!cur?.cuts?.[idx]) return;
      run("regen_cut");
    };
  }
  if ($("regenAllFlagged")) {
    $("regenAllFlagged").onclick = () => run("regen_all_flagged");
  }
  if ($("regenAllFlagged2")) {
    $("regenAllFlagged2").onclick = () => run("regen_all_flagged");
  }
  const resumeExport = async () => {
    if (!cur) return;
    try {
      await request(`/api/project/${cur.id}/approve-all`, {}, "POST");
      await openProject(cur.id);
      toast("Đã duyệt xong — tiếp tục xuất video!");
      run("export");
    } catch (err) {
      toast(err.message || "Không tiếp tục xuất được.");
    }
  };
  if ($("approveAndContinue")) $("approveAndContinue").onclick = resumeExport;
  if ($("approveResume")) $("approveResume").onclick = resumeExport;
  if ($("uploadSegVoice") && $("segmentVoiceFile")) {
    $("uploadSegVoice").onclick = () => {
      if (!cur || !cur.cuts || !cur.cuts[idx]) {
        toast("Hãy mở dự án và chạy Timeline trước.");
        return;
      }
      $("segmentVoiceFile").click();
    };
    $("segmentVoiceFile").onchange = async (e) => {
      const f = e.target.files && e.target.files[0];
      e.target.value = "";
      if (!f || !cur || !cur.cuts || !cur.cuts[idx]) return;
      const sid = cur.cuts[idx].sentence_id;
      const fd = new FormData();
      fd.append("file", f);
      try {
        toast("Đang nạp & căn chỉnh tốc độ giọng...");
        const r = await fetch(
          `/api/project/${cur.id}/segment-voice?sid=${encodeURIComponent(sid)}`,
          {
            method: "POST",
            headers: { "x-studio": "4" },
            body: fd,
          },
        );
        const j = await r.json();
        if (!r.ok) throw Error(j.detail || "Lỗi tải file giọng.");
        await openProject(cur.id);
        toast(j.message || "Đã cập nhật giọng đoạn.");
      } catch (err) {
        toast(err.message || "Không tải được file giọng.");
      }
    };
  }
  all("[data-demo]").forEach(
    (b) =>
      (b.onclick = () => {
        $("voice_provider").value = b.dataset.demo;
        voiceChanged();
        toast("Đã chọn " + $("voiceName").textContent);
      }),
  );
  for (let k of ["durMode", "skip", "crop", "vision", "series", "series_order"])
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
  for (const id of ["speed","pause","language","tempo"])
    $(id).addEventListener("input", () => queueMicrotask(estimate));
  $("model_policy").onchange = () => { syncModelPolicy(); put("testResult", ""); };
  $("billing_mode").onchange = () => {
    $("free_project_confirmed").checked=false;syncSavedFree735(true);
    $("model_policy").value="latest"; syncModelPolicy(); renderBillingCatalog(); put("testResult", "");
  };
  $("catalogSearch").oninput = renderBillingCatalog;
  $("catalogModel").onchange = () => {
    const id=val("catalogModel"); $("model_policy").value=id==="auto"?"latest":"manual"; syncModelPolicy(); $("model").value=id; put("testResult", "");
  };
  $("catalogVision").onchange = () => {
    const id=val("catalogVision"); $("model_policy").value="manual"; syncModelPolicy(); $("vision_model").value=id; put("testResult", "");
  };
  $("writer_key").addEventListener("input", () => { liveModels=null; confirmedScope735=""; syncSavedFree735(true); renderBillingCatalog(); });
  $("free_project_confirmed").addEventListener("change",()=>{++confirmTicket735;clearTimeout(confirmTimer735);confirmedScope735=keyScope735();});
  $("backup_writer_key").addEventListener("input", () => { put("testResult", ""); });
  click("preferLatest", () => {
    $("model_policy").value = "latest";
    syncModelPolicy();
    $("model").dispatchEvent(new Event("change"));
    put("testResult", "Đã chọn Auto. Khi chạy, Studio kiểm tra model theo từng khóa.");
    toast("Đã ưu tiên model mới nhất");
  });
  click("fetchModels", () => {
    const stamp=modelStamp();
    return test("fetchModels", "models", r => {
      if (stamp !== modelStamp()) return;
      if (!r.models) { put("testResult", "Máy chủ chưa hỗ trợ bộ lọc mới. Tắt và mở lại Studio 7.26."); return; }
      liveModels=r; liveModelStamp=stamp; $("catalogSearch").value=""; $("manualAISettings").open=true;
      renderBillingCatalog(); put("testResult", r.message);
    });
  });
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
  click("transcribeRef", () =>
    test("transcribeRef", "transcribe_ref", (r) => {
      if (r.transcript) {
        $("reference_text").value = r.transcript;
        optionsChanged();
      }
    }),
  );
  click("saveDefaultVoice", async () => {
    const r = await request("/api/default-voice", {
      ref,
      voice_provider: val("voice_provider"),
      voice_model: val("voice_model"),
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
    click(el.id, () => run(el.id === "voiceRun" ? "voice" : el.id === "regenOne" ? "regen_cut" : el.id)),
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
  all("[data-demo=edge_tts]").forEach(b=>{b.hidden=true;});
  $("search_names").checked=false;$("yt_ai").checked=false;
  if (d.default_voice) applyDefaultVoice(d.default_voice);
  if (d.writer) $("writer").value = d.writer;
  writerChanged();
  if (d.model) $("model").value = d.model;
  if (d.vision_model) $("vision_model").value = d.vision_model;
  if (d.model_policy) $("model_policy").value = d.model_policy;
  if (d.billing_mode) $("billing_mode").value=d.billing_mode;
  syncModelPolicy(); renderBillingCatalog();
  if (d.voice_provider) $("voice_provider").value = d.voice_provider;
  voiceChanged(d.voice_model, d.voice);
  for (let k of ["ai_rpm", "tts_rpm", "retries"])
    if (d[k] !== undefined) $(k).value = d[k];
  describeProfile();
  bind();
  updateReferenceUI(true);
  if(data.preferences && Object.keys(data.preferences).length) loadSettings({...settings(),...data.preferences});
  $("desktopLayout").value=data.desktop_layout||"normal";desktopLayout735();
  syncSavedFree735();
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


// Review dialogs share one implementation. The script is loaded after the dialogs.
const reviewPanels = {
  manual: {dlg:"manualReviewModal", pills:"mrPills", reason:"mrReason", text:"mrText", feedback:"mrFeedback", evidence:"mrEvidence", evidenceBox:"mrEvidenceBox", one:"mrApproveOne", regen:"mrRegenOne", all:"mrApproveAllResume", close:["mrClose"], mode:"script", pct:55, sid:0, busy:false},
  done: {dlg:"doneModal", pills:"doneMrPills", reason:"doneMrReason", text:"doneMrText", feedback:"doneMrFeedback", evidence:"doneMrEvidence", evidenceBox:"doneMrEvidenceBox", one:"doneMrApproveOne", regen:"doneMrRegenOne", all:"doneMrApproveAll", close:["doneClose","doneCloseX"], mode:"script", pct:55, sid:0, busy:false}
};
function reviewItems(mode) {
  if (!cur) return [];
  if (mode === "script") return (cur.audit_rows || []).filter(x=>x.status === "Chờ duyệt").map(x=>{
    const line=(cur.review_lines || []).find(l=>+l.sid===+x.id);
    return {sid:+x.id,label:`Câu ${x.id}`,reason:x.reason || "Cần kiểm tra lại câu này",text:line?.text ?? (cur.lines || [])[+x.id-1] ?? "",evidence:line?.evidence || ""};
  });
  return (cur.cuts || []).map((c,pos)=>({c,pos})).filter(({c})=>needsReview(c)).map(({c,pos})=>({sid:+(c.sentence_id || c.sid || pos+1),label:`Đoạn ${pos+1} (${stamp(c.start)})`,reason:c.match || "Cần kiểm tra khớp hình",text:c.text || "",evidence:[c.observations,c.dialogue,c.proof].filter(Boolean).join("\n"),cut:c,pos}));
}
function reviewFeedback(panel, message="", error=false) {
  const el=$(panel.feedback); el.textContent=message; el.dataset.error=String(error); el.hidden=!message;
}
function reviewBusy(panel, active) {
  panel.busy=active;
  for(const id of [panel.one,panel.regen,panel.all,...panel.close]) $(id).disabled=active;
  all(`#${panel.pills} button`).forEach(b=>b.disabled=active);
  $(panel.text).readOnly=active || panel.mode!=="script";
  $(panel.dlg).setAttribute("aria-busy", String(active));
}
function drawReview(panel) {
  const items=reviewItems(panel.mode);
  const isDone=panel===reviewPanels.done;
  if (isDone) {
    $("doneReviewBox").hidden=!items.length;
    for(const id of [panel.one,panel.regen,panel.all]) $(id).hidden=!items.length;
  }
  if (!items.length) return false;
  if (!items.some(it=>it.sid===panel.sid)) panel.sid=items[0].sid;
  const active=items.find(it=>it.sid===panel.sid);
  const status=`Tạm dừng ở ${panel.pct}% · còn ${items.length} mục`;
  if (isDone) { put("doneTag",status); $("doneTag").classList.remove("ok"); }
  else { put("mrModalTitle",panel.mode==="script" ? "Duyệt lời bình trước khi tạo giọng" : "Duyệt đoạn timeline trước khi xuất"); put("mrProgressBadge",status); }
  $(panel.one).textContent=panel.mode==="script" ? "Duyệt câu này" : "Duyệt đoạn này";
  $(panel.all).textContent=panel.mode==="script" && !cur.recovery ? "Duyệt tất cả lời bình" : `Duyệt tất cả & Chạy tiếp từ ${panel.pct}%`;
  $(panel.pills).replaceChildren(...items.map(it=>{
    const b=document.createElement("button"); b.type="button"; b.className="reviewPill"+(it.sid===panel.sid?" on":""); b.textContent=it.label;
    b.onclick=()=>{if(panel.busy)return; if(panel.mode==="script" && $(panel.text).value.trim()!==active.text.trim() && !window.confirm("Bỏ chỉnh sửa chưa lưu của câu này?"))return; panel.sid=it.sid; reviewFeedback(panel); drawReview(panel);}; return b;
  }));
  put(panel.reason,active.reason); $(panel.text).value=active.text;
  $(panel.evidenceBox).hidden=!active.evidence; put(panel.evidence,active.evidence); $(panel.evidenceBox).open=false;
  if(isDone){ const vid=$("doneMrVideo"),hint=$("doneMrTimeHint"),cut=active.cut; vid.pause(); vid.hidden=hint.hidden=true;
    if(cut && cur.original && Number.isFinite(+cut.source_in)){const start=+cut.source_in,end=+cut.source_out; hint.textContent=`Giây gốc: ${start.toFixed(2)} – ${end.toFixed(2)}`; hint.hidden=vid.hidden=false; const src=`/media/${cur.id}/${encodeURIComponent(cur.original)}`; if(!vid.src.endsWith(src))vid.src=src; const seek=()=>{try{vid.currentTime=start;}catch{}}; if(vid.readyState>=1)seek();else vid.onloadedmetadata=seek; vid.ontimeupdate=()=>{if(vid.currentTime>=end){vid.pause();seek();}};}
  }
  reviewBusy(panel,panel.busy);
  return true;
}
function openManualReviewModal(mode="script",pct=55) {
  const panel=reviewPanels.manual,dlg=$(panel.dlg);
  if(panel.busy || !cur) return;
  panel.mode=mode; panel.pct=pct; panel.sid=0; reviewFeedback(panel);
  if(drawReview(panel)){if(!dlg.open)dlg.showModal();}else if(dlg.open)dlg.close();
}
function renderDoneReviewBox(j,d) {
  const panel=reviewPanels.done;
  if ((d.film && d.automatic_review) || (val("edit_profile") === "lucia_story_v1" && !$("strict").checked && !cur?.recovery)) {
    $("doneReviewBox").hidden=true;
    for(const id of [panel.one,panel.regen,panel.all]) $(id).hidden=true;
    return;
  }
  panel.mode=reviewItems("script").length ? "script" : "timeline";
  panel.pct=d?.progress || (panel.mode==="script"?55:72); panel.sid=0; reviewFeedback(panel); drawReview(panel);
}
async function performReview(panel, action) {
  if(panel.busy || !cur) return;
  const pid=cur.id, mode=panel.mode, sid=panel.sid, text=$(panel.text).value.trim();
  if(dirty){reviewFeedback(panel,"Bấm Lưu lời đã sửa ở trang chính trước khi duyệt.",true);return;}
  if(mode==="script" && !text){reviewFeedback(panel,"Lời dẫn không được để trống.",true);return;}
  if(action==="all" && !window.confirm("Xác nhận bạn đã đối chiếu tất cả mục còn chờ duyệt? Tool không tự xác minh các mục bạn duyệt thủ công."))return;
  reviewBusy(panel,true); reviewFeedback(panel,action==="regen"?"Đang yêu cầu AI viết lại câu...":"Đang lưu xác nhận...");
  let resume=null;
  try {
    if(mode==="timeline" && action==="regen"){
      const pos=(cur.cuts || []).findIndex(c=>+c.sentence_id===sid);
      if(pos<0)throw Error("Không tìm thấy đoạn timeline.");
      renderCuts(pos); $(panel.dlg).close(); await run("regen_cut"); return;
    }
    const path=`/api/project/${pid}/`;
    let r;
    if(mode==="script"){
      if(action==="regen"){
        const opts=payload();
        const writerOptions=Object.fromEntries(["writer","model_policy","billing_mode","free_project_confirmed","model","vision_model","backup_model","writer_key","backup_writer_key","ai_rpm","retries"].map(k=>[k,opts[k]]));
        r=await request(path+"regen-script-line",{sid,text,writer_options:writerOptions});
      }else r=await request(path+"approve-script-line",{sid,text,approve_all:action==="all"});
    }else r=await request(path+(action==="all"?"approve-all":"approve-cut"),action==="all"?{}:{sid});
    await openProject(pid);
    if(action==="regen"){
      drawReview(panel); reviewFeedback(panel,"Đã lưu câu mới. Các câu khác không thay đổi."); return;
    }
    if(reviewItems(mode).length){panel.sid=+r.next_pending_sid || 0;drawReview(panel);reviewFeedback(panel,r.message || "Đã duyệt.");return;}
    $(panel.dlg).close();
    if(mode==="timeline")resume=["export",false];
    else if(["auto","voice"].includes(cur.recovery?.action) && cur.recovery?.audio)resume=[cur.recovery.action,true];
    else toast("Đã duyệt hết lời bình. Bấm Tạo giọng & timeline để chạy tiếp.");
  }catch(e){
    const msg=e?.message || String(e); if($(panel.dlg).open)reviewFeedback(panel,msg,true);else fail(e);
  }finally{reviewBusy(panel,false);}
  if(resume){try{await run(...resume);}catch(e){fail(e);}}
}
for(const panel of Object.values(reviewPanels)){
  $(panel.one).onclick=()=>performReview(panel,"one");
  $(panel.regen).onclick=()=>performReview(panel,"regen");
  $(panel.all).onclick=()=>performReview(panel,"all");
  for(const id of panel.close)$(id).onclick=()=>{if(!panel.busy)$(panel.dlg).close();};
  $(panel.dlg).addEventListener("cancel",e=>{if(panel.busy)e.preventDefault();});
}

attempt(start)();
