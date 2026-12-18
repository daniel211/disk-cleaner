"use strict";
// Giao diện Disk Cleaner. Mọi nội dung động đều chèn bằng textContent (không dùng innerHTML).

// Token phiên đến từ phần #fragment của URL do ứng dụng mở; lưu vào sessionStorage của tab
// rồi xoá khỏi thanh địa chỉ. Trang do server phục vụ không chứa token.
const TOKEN = (() => {
  const h = location.hash.slice(1);
  try {
    if (h) {
      sessionStorage.setItem("dc-token", h);
      history.replaceState(null, "", location.pathname);
    }
    return h || sessionStorage.getItem("dc-token") || "";
  } catch { return h; }
})();
const $ = (id) => document.getElementById(id);
let timer = null;

// ---------------------------------------------------------------------------
// Ngôn ngữ giao diện. Chuỗi do server sinh (tên nhóm, cách tạo lại…) được server dịch
// theo tham số ?lang=; phần dưới đây là các chuỗi của riêng giao diện.
// ---------------------------------------------------------------------------
const I18N = {
  vi: {
    tagline: "Tìm cache, thư mục build và tệp tạm có thể xóa — những thứ ứng dụng tự tạo lại được.",
    quit: "Thoát", quitTitle: "Tắt Disk Cleaner", diskAria: "Dung lượng ổ đĩa", barAria: "Tỉ lệ sử dụng ổ đĩa",
    free: "Còn trống", used: "Đã dùng", reclaimable: "Có thể thu hồi", reclaimSafe: "Trong đó an toàn",
    searchPh: "Lọc theo tên hoặc đường dẫn…", minSize: "Tối thiểu", showCaution: "Hiện mục “cân nhắc”",
    selSafe: "Chọn tất cả mục an toàn", selNone: "Bỏ chọn", deleteBtn: "Xóa vĩnh viễn…",
    confirmTitle: "Xóa vĩnh viễn các mục đã chọn?",
    confirmNote: "Các mục bị xóa hẳn, không vào Thùng rác và không hoàn tác được.",
    cancel: "Hủy", confirmOk: "Xóa",
    scan: "Quét", rescan: "Quét lại", scanning: "Đang quét…",
    emptyStart: "Bấm Quét để bắt đầu. Việc quét chỉ đọc, không xóa gì.",
    emptyNone: "Không tìm thấy mục nào đáng kể.", emptyFilter: "Không có mục nào khớp bộ lọc.",
    items: (n) => `${n} mục`, safe: "an toàn", caution: "cân nhắc",
    selectGroup: (c) => "Chọn cả nhóm " + c, selectItem: (l) => "Chọn " + l,
    regen: "Tạo lại: ", reveal: "Hiện trong Finder",
    today: "sửa hôm nay", daysAgo: (n) => `sửa ${n} ngày trước`,
    monthsAgo: (n) => `sửa ${n} tháng trước`, yearsAgo: (n) => `sửa ${n} năm trước`,
    selected: (n, s) => `Đã chọn ${n} mục — ${s}`, selectedNone: "Chưa chọn mục nào",
    resultTitle: "Kết quả dọn dẹp", freed: (s) => `Dung lượng trống tăng ${s}. `,
    deletedCount: (a, b) => `Đã xóa ${a}/${b} mục.`,
    notDeleted: "Các mục chưa xóa hết (thường do ứng dụng đang chạy hoặc macOS bảo vệ):",
    skipped: "bỏ qua", errors: (n) => `${n} lỗi`,
    confirmSummary: (n, s) => `${n} mục, tổng cộng ${s}.`, andMore: (n) => `… và ${n} mục khác`,
    confirmWarn: (n) => `Có ${n} mục loại “cân nhắc” (simulator, emulator, archive, Thùng rác…) — dữ liệu bên trong không tự tạo lại được.`,
    badSession: "Phiên không hợp lệ hoặc đã hết hạn. Hãy mở lại Disk Cleaner từ ứng dụng (hoặc chạy lại server.py).",
    stopped: "Disk Cleaner đã tắt — hãy mở lại ứng dụng.", quitDone: "Disk Cleaner đã tắt. Bạn có thể đóng tab này.",
  },
  en: {
    tagline: "Find caches, build folders and temporary files you can delete — things your apps recreate on their own.",
    quit: "Quit", quitTitle: "Shut down Disk Cleaner", diskAria: "Disk space", barAria: "Disk usage",
    free: "Free", used: "Used", reclaimable: "Reclaimable", reclaimSafe: "Of which safe",
    searchPh: "Filter by name or path…", minSize: "Minimum", showCaution: "Show “caution” items",
    selSafe: "Select all safe items", selNone: "Clear selection", deleteBtn: "Delete permanently…",
    confirmTitle: "Permanently delete the selected items?",
    confirmNote: "Items are removed for good. They do not go to the Trash and this cannot be undone.",
    cancel: "Cancel", confirmOk: "Delete",
    scan: "Scan", rescan: "Scan again", scanning: "Scanning…",
    emptyStart: "Click Scan to begin. Scanning is read-only and deletes nothing.",
    emptyNone: "Nothing significant was found.", emptyFilter: "No items match the filter.",
    items: (n) => (n === 1 ? "1 item" : `${n} items`), safe: "safe", caution: "caution",
    selectGroup: (c) => "Select the whole group " + c, selectItem: (l) => "Select " + l,
    regen: "To get it back: ", reveal: "Show in Finder",
    today: "modified today", daysAgo: (n) => (n === 1 ? "modified 1 day ago" : `modified ${n} days ago`),
    monthsAgo: (n) => (n === 1 ? "modified 1 month ago" : `modified ${n} months ago`),
    yearsAgo: (n) => (n === 1 ? "modified 1 year ago" : `modified ${n} years ago`),
    selected: (n, s) => `${n === 1 ? "1 item" : n + " items"} selected — ${s}`, selectedNone: "Nothing selected",
    resultTitle: "Cleanup result", freed: (s) => `Free space went up by ${s}. `,
    deletedCount: (a, b) => `Deleted ${a} of ${b} items.`,
    notDeleted: "Items not fully deleted (usually because the app is running or macOS protects them):",
    skipped: "skipped", errors: (n) => (n === 1 ? "1 error" : `${n} errors`),
    confirmSummary: (n, s) => `${n === 1 ? "1 item" : n + " items"}, ${s} in total.`,
    andMore: (n) => `… and ${n} more`,
    confirmWarn: (n) => `${n === 1 ? "1 item is" : n + " items are"} marked “caution” (simulators, emulators, archives, Trash…) — the data inside cannot be recreated.`,
    badSession: "This session is invalid or has expired. Open Disk Cleaner again from the app (or run server.py again).",
    stopped: "Disk Cleaner has stopped — open the app again.", quitDone: "Disk Cleaner has shut down. You can close this tab.",
  },
};

let lang = (() => {
  let saved = null;
  try { saved = localStorage.getItem("dc-lang"); } catch { /* không có storage thì dùng mặc định */ }
  return saved === "en" ? "en" : "vi";   // mặc định tiếng Việt; chọn English ở góc trên
})();

function t(key, ...args) {
  const v = I18N[lang][key];
  return typeof v === "function" ? v(...args) : v;
}

function applyStaticText() {
  document.documentElement.lang = lang;
  $("lang").value = lang;
  for (const n of document.querySelectorAll("[data-i18n]")) n.textContent = t(n.dataset.i18n);
  for (const n of document.querySelectorAll("[data-i18n-ph]")) n.placeholder = t(n.dataset.i18nPh);
  for (const n of document.querySelectorAll("[data-i18n-aria]")) n.setAttribute("aria-label", t(n.dataset.i18nAria));
  for (const n of document.querySelectorAll("[data-i18n-title]")) n.title = t(n.dataset.i18nTitle);
}

const st = {
  items: [], state: "idle", home: "", disk: null, lastDeleteAt: 0,
  selected: new Set(), collapsed: new Set(), scannedAt: 0,
};

function el(tag, props, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n[k] = v;
  }
  for (const c of kids) if (c) n.append(c);
  return n;
}

function fmt(bytes) {
  if (bytes == null || bytes < 0) return "–";
  const gb = bytes / 1073741824;
  if (gb >= 1) return gb.toFixed(gb >= 100 ? 0 : 1) + " GB";
  const mb = bytes / 1048576;
  return (mb >= 10 ? mb.toFixed(0) : mb.toFixed(1)) + " MB";
}

function ago(ts) {
  if (!ts) return "";
  const d = Math.floor((Date.now() / 1000 - ts) / 86400);
  if (d < 1) return t("today");
  if (d < 60) return t("daysAgo", d);
  if (d < 730) return t("monthsAgo", Math.floor(d / 30));
  return t("yearsAgo", Math.floor(d / 365));
}

const short = (p) => (st.home && p.startsWith(st.home) ? "~" + p.slice(st.home.length) : p);

async function api(path, body) {
  const opt = { headers: { "X-CSRF-Token": TOKEN } };
  if (body !== undefined) {
    opt.method = "POST";
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(path, opt);
  if (r.status === 403) {
    clearTimeout(timer);
    document.body.replaceChildren(el("p", { class: "empty",
      text: t("badSession") }));
    throw new Error("forbidden");
  }
  return r.json();
}

function visibleItems() {
  const q = $("search").value.trim().toLowerCase();
  const min = Number($("minSize").value) * 1048576;
  const caution = $("showCaution").checked;
  return st.items.filter((i) =>
    i.size >= min && (caution || i.level === "safe") &&
    (!q || i.label.toLowerCase().includes(q) || i.path.toLowerCase().includes(q)));
}

function renderDisk() {
  const d = st.disk;
  if (!d) return;
  // mục con (cache trong simulator) đã nằm trong dung lượng của mục cha -> không cộng lần nữa
  const ids = new Set(st.items.map((i) => i.id));
  const all = st.items.reduce((s, i) => s + (i.within && ids.has(i.within) ? 0 : i.size), 0);
  const safe = st.items.reduce((s, i) => s + (i.level === "safe" ? i.size : 0), 0);
  $("diskFree").textContent = fmt(d.free);
  $("diskUsed").textContent = `${fmt(d.used)} / ${fmt(d.total)}`;
  $("reclaimAll").textContent = st.scannedAt || st.items.length ? fmt(all) : "–";
  $("reclaimSafe").textContent = st.scannedAt || st.items.length ? fmt(safe) : "–";
  const rec = Math.min(all, d.used);
  $("barUsed").style.width = ((d.used - rec) / d.total * 100).toFixed(2) + "%";
  $("barReclaim").style.width = (rec / d.total * 100).toFixed(2) + "%";
}

function renderGroups() {
  const root = $("groups");
  const items = visibleItems();
  if (!st.items.length) {
    root.replaceChildren(el("p", { class: "empty", text: st.state === "scanning"
      ? t("scanning") : st.scannedAt ? t("emptyNone") : t("emptyStart") }));
    return;
  }
  if (!items.length) {
    root.replaceChildren(el("p", { class: "empty", text: t("emptyFilter") }));
    return;
  }
  const groups = new Map();
  for (const i of items) {
    if (!groups.has(i.category)) groups.set(i.category, []);
    groups.get(i.category).push(i);
  }
  const sorted = [...groups.entries()]
    .map(([cat, list]) => [cat, list.sort((a, b) => b.size - a.size), list.reduce((s, i) => s + i.size, 0)])
    .sort((a, b) => b[2] - a[2]);

  const busy = st.state !== "idle";
  const nodes = sorted.map(([cat, list, total]) => {
    const allSel = list.every((i) => st.selected.has(i.id));
    const someSel = list.some((i) => st.selected.has(i.id));
    const gcb = el("input", { type: "checkbox", checked: allSel, disabled: busy,
      ariaLabel: t("selectGroup", cat),
      onclick: (e) => e.stopPropagation(),
      onchange: (e) => { for (const i of list) e.target.checked ? st.selected.add(i.id) : st.selected.delete(i.id); render(); } });
    gcb.indeterminate = someSel && !allSel;
    const det = el("details", { class: "group", open: !st.collapsed.has(cat),
      ontoggle: (e) => { e.target.open ? st.collapsed.delete(cat) : st.collapsed.add(cat); } },
      el("summary", null, gcb, el("span", { text: cat }),
        el("span", { class: "count", text: t("items", list.length) }),
        el("span", { class: "gsize", text: fmt(total) })));
    for (const i of list) det.append(row(i, busy));
    return det;
  });
  root.replaceChildren(...nodes);
}

function row(i, busy) {
  const cb = el("input", { type: "checkbox", checked: st.selected.has(i.id), disabled: busy,
    ariaLabel: t("selectItem", i.label),
    onchange: (e) => { e.target.checked ? st.selected.add(i.id) : st.selected.delete(i.id); render(); } });
  const hint = t("regen") + i.regen + (i.note ? " · " + i.note : "");
  return el("div", { class: "row" }, cb,
    el("div", null,
      el("div", { class: "name" }, el("span", { text: i.label }),
        el("span", { class: "badge " + i.level, text: t(i.level === "safe" ? "safe" : "caution") })),
      el("div", { class: "path" }, el("span", { text: short(i.path) + "  " }),
        el("button", { class: "btn link", type: "button", text: t("reveal"),
          onclick: () => api("/api/reveal", { id: i.id }) })),
      el("div", { class: "hint", text: hint })),
    el("div", { class: "size" }, el("span", { text: fmt(i.size) }),
      el("span", { class: "when", text: ago(i.mtime) })));
}

function selection() {
  const list = st.items.filter((i) => st.selected.has(i.id));
  // nếu đã chọn cả simulator thì phần cache bên trong không được cộng thêm
  return { list, size: list.reduce((s, i) => s + (i.within && st.selected.has(i.within) ? 0 : i.size), 0) };
}

function renderBar() {
  const { list, size } = selection();
  $("selInfo").textContent = list.length ? t("selected", list.length, fmt(size)) : t("selectedNone");
  $("delBtn").disabled = !list.length || st.state !== "idle";
  $("scanBtn").disabled = st.state !== "idle";
  $("scanBtn").textContent = t(st.state === "scanning" ? "scanning" : st.scannedAt ? "rescan" : "scan");
}

function renderResult(ld) {
  const box = $("result");
  if (!ld) { box.hidden = true; return; }
  const ok = ld.results.filter((r) => r.status === "ok");
  const bad = ld.results.filter((r) => r.status !== "ok");
  const kids = [
    el("h2", { text: t("resultTitle") }),
    el("p", null, el("span", { class: "freed", text: t("freed", fmt(ld.freed)) }),
      el("span", { text: t("deletedCount", ok.length, ld.results.length) })),
  ];
  if (bad.length) {
    kids.push(el("p", { class: "muted", text: t("notDeleted") }));
    kids.push(el("ul", null, ...bad.slice(0, 20).map((r) =>
      el("li", { text: `${short(r.path)} — ${r.status === "skipped" ? t("skipped") : t("errors", r.errorCount)}${r.errors[0] ? ": " + r.errors[0] : ""}` }))));
  }
  box.replaceChildren(...kids);
  box.hidden = false;
}

function render() { renderDisk(); renderGroups(); renderBar(); }

async function poll() {
  clearTimeout(timer);
  let s;
  try { s = await api("/api/status?lang=" + lang); } catch (e) {
    if (e.message !== "forbidden") $("progress").textContent = t("stopped");
    return;
  }
  const ids = new Set(s.items.map((i) => i.id));
  for (const id of [...st.selected]) if (!ids.has(id) && s.state !== "scanning") st.selected.delete(id);
  Object.assign(st, { items: s.items, state: s.state, home: s.home, disk: s.disk, scannedAt: s.scannedAt });
  $("progress").textContent = s.progress || "";
  renderResult(s.lastDelete);
  render();
  $("quitBtn").disabled = s.state !== "idle";
  // khi rảnh vẫn gửi heartbeat mỗi 60 giây để server biết tab còn mở
  timer = setTimeout(poll, s.state !== "idle" ? 800 : 60000);
}

$("scanBtn").addEventListener("click", async () => {
  st.selected.clear();
  await api("/api/scan", {});
  poll();
});
for (const id of ["search", "minSize", "showCaution"]) $(id).addEventListener("input", render);
$("selSafe").addEventListener("click", () => {
  for (const i of visibleItems()) if (i.level === "safe") st.selected.add(i.id);
  render();
});
$("selNone").addEventListener("click", () => { st.selected.clear(); render(); });

$("delBtn").addEventListener("click", () => {
  const { list, size } = selection();
  if (!list.length) return;
  $("confirmSummary").textContent = t("confirmSummary", list.length, fmt(size));
  const top = [...list].sort((a, b) => b.size - a.size);
  const lis = top.slice(0, 12).map((i) => el("li", { text: `${fmt(i.size)} — ${short(i.path)}` }));
  if (top.length > 12) lis.push(el("li", { text: t("andMore", top.length - 12) }));
  $("confirmList").replaceChildren(...lis);
  const nc = list.filter((i) => i.level === "caution").length;
  $("confirmWarn").hidden = !nc;
  $("confirmWarn").textContent = nc ? t("confirmWarn", nc) : "";
  $("confirm").showModal();
});
$("confirmCancel").addEventListener("click", () => $("confirm").close());
$("confirmOk").addEventListener("click", async () => {
  $("confirm").close();
  await api("/api/delete", { ids: [...st.selected] });
  poll();
});

$("quitBtn").addEventListener("click", async () => {
  const r = await api("/api/quit", {});
  if (!r.ok) return;
  clearTimeout(timer);
  document.body.replaceChildren(el("p", { class: "empty", text: t("quitDone") }));
});

$("lang").addEventListener("change", (e) => {
  lang = e.target.value === "en" ? "en" : "vi";
  try { localStorage.setItem("dc-lang", lang); } catch { /* bỏ qua */ }
  st.collapsed.clear();   // tên nhóm đổi theo ngôn ngữ
  applyStaticText();
  poll();
});

applyStaticText();
poll();
