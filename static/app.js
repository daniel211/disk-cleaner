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
  if (d < 1) return "sửa hôm nay";
  if (d < 60) return `sửa ${d} ngày trước`;
  if (d < 730) return `sửa ${Math.floor(d / 30)} tháng trước`;
  return `sửa ${Math.floor(d / 365)} năm trước`;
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
      text: "Phiên không hợp lệ hoặc đã hết hạn. Hãy mở lại Disk Cleaner từ ứng dụng (hoặc chạy lại server.py)." }));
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
  const all = st.items.reduce((s, i) => s + i.size, 0);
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
      ? "Đang quét…" : st.scannedAt ? "Không tìm thấy mục nào đáng kể." : "Bấm Quét để bắt đầu. Việc quét chỉ đọc, không xóa gì." }));
    return;
  }
  if (!items.length) {
    root.replaceChildren(el("p", { class: "empty", text: "Không có mục nào khớp bộ lọc." }));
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
      ariaLabel: "Chọn cả nhóm " + cat,
      onclick: (e) => e.stopPropagation(),
      onchange: (e) => { for (const i of list) e.target.checked ? st.selected.add(i.id) : st.selected.delete(i.id); render(); } });
    gcb.indeterminate = someSel && !allSel;
    const det = el("details", { class: "group", open: !st.collapsed.has(cat),
      ontoggle: (e) => { e.target.open ? st.collapsed.delete(cat) : st.collapsed.add(cat); } },
      el("summary", null, gcb, el("span", { text: cat }),
        el("span", { class: "count", text: `${list.length} mục` }),
        el("span", { class: "gsize", text: fmt(total) })));
    for (const i of list) det.append(row(i, busy));
    return det;
  });
  root.replaceChildren(...nodes);
}

function row(i, busy) {
  const cb = el("input", { type: "checkbox", checked: st.selected.has(i.id), disabled: busy,
    ariaLabel: "Chọn " + i.label,
    onchange: (e) => { e.target.checked ? st.selected.add(i.id) : st.selected.delete(i.id); render(); } });
  const hint = "Tạo lại: " + i.regen + (i.note ? " · " + i.note : "");
  return el("div", { class: "row" }, cb,
    el("div", null,
      el("div", { class: "name" }, el("span", { text: i.label }),
        el("span", { class: "badge " + i.level, text: i.level === "safe" ? "an toàn" : "cân nhắc" })),
      el("div", { class: "path" }, el("span", { text: short(i.path) + "  " }),
        el("button", { class: "btn link", type: "button", text: "Hiện trong Finder",
          onclick: () => api("/api/reveal", { id: i.id }) })),
      el("div", { class: "hint", text: hint })),
    el("div", { class: "size" }, el("span", { text: fmt(i.size) }),
      el("span", { class: "when", text: ago(i.mtime) })));
}

function selection() {
  const list = st.items.filter((i) => st.selected.has(i.id));
  return { list, size: list.reduce((s, i) => s + i.size, 0) };
}

function renderBar() {
  const { list, size } = selection();
  $("selInfo").textContent = list.length ? `Đã chọn ${list.length} mục — ${fmt(size)}` : "Chưa chọn mục nào";
  $("delBtn").disabled = !list.length || st.state !== "idle";
  $("scanBtn").disabled = st.state !== "idle";
  $("scanBtn").textContent = st.state === "scanning" ? "Đang quét…" : st.scannedAt ? "Quét lại" : "Quét";
}

function renderResult(ld) {
  const box = $("result");
  if (!ld) { box.hidden = true; return; }
  const ok = ld.results.filter((r) => r.status === "ok");
  const bad = ld.results.filter((r) => r.status !== "ok");
  const kids = [
    el("h2", { text: "Kết quả dọn dẹp" }),
    el("p", null, el("span", { class: "freed", text: `Dung lượng trống tăng ${fmt(ld.freed)}. ` }),
      el("span", { text: `Đã xóa ${ok.length}/${ld.results.length} mục.` })),
  ];
  if (bad.length) {
    kids.push(el("p", { class: "muted", text: "Các mục chưa xóa hết (thường do ứng dụng đang chạy hoặc macOS bảo vệ):" }));
    kids.push(el("ul", null, ...bad.slice(0, 20).map((r) =>
      el("li", { text: `${short(r.path)} — ${r.status === "skipped" ? "bỏ qua" : r.errorCount + " lỗi"}${r.errors[0] ? ": " + r.errors[0] : ""}` }))));
  }
  box.replaceChildren(...kids);
  box.hidden = false;
}

function render() { renderDisk(); renderGroups(); renderBar(); }

async function poll() {
  clearTimeout(timer);
  let s;
  try { s = await api("/api/status"); } catch (e) {
    if (e.message !== "forbidden") $("progress").textContent = "Disk Cleaner đã tắt — hãy mở lại ứng dụng.";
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
  $("confirmSummary").textContent = `${list.length} mục, tổng cộng ${fmt(size)}.`;
  const top = [...list].sort((a, b) => b.size - a.size);
  const lis = top.slice(0, 12).map((i) => el("li", { text: `${fmt(i.size)} — ${short(i.path)}` }));
  if (top.length > 12) lis.push(el("li", { text: `… và ${top.length - 12} mục khác` }));
  $("confirmList").replaceChildren(...lis);
  const nc = list.filter((i) => i.level === "caution").length;
  $("confirmWarn").hidden = !nc;
  $("confirmWarn").textContent = nc ? `Có ${nc} mục loại “cân nhắc” (simulator, emulator, archive, Thùng rác…) — dữ liệu bên trong không tự tạo lại được.` : "";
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
  document.body.replaceChildren(el("p", { class: "empty", text: "Disk Cleaner đã tắt. Bạn có thể đóng tab này." }));
});

poll();
