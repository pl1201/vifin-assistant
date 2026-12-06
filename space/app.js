// Loads Pyodide, writes the repository modules into its filesystem, then calls space/demo.py.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const vnd = (n) => n.toLocaleString("vi-VN") + " ₫";
const REASONS = {
  no_coverage: "Kho chưa có văn bản áp dụng vào ngày này.",
  low_support: "Không đoạn nào đủ khớp với câu hỏi.",
};
let demo;

async function boot() {
  const manifest = await (await fetch("manifest.json")).json();
  const pyodide = await loadPyodide();
  await pyodide.loadPackage(["sqlalchemy", "pydantic", "tzdata"]);
  for (const path of [...manifest.files, "corpus.json", "transactions.json"]) {
    const bytes = new Uint8Array(await (await fetch(path)).arrayBuffer());
    const dir = path.split("/").slice(0, -1).join("/");
    if (dir) pyodide.FS.mkdirTree(dir);
    pyodide.FS.writeFile(path, bytes);
  }
  pyodide.runPython("import sys; sys.path.insert(0, 'py'); sys.path.insert(0, '.')");
  demo = pyodide.pyimport("demo");
  const info = JSON.parse(demo.init());
  $("status").textContent = `Sẵn sàng: ${info.chunks} đoạn văn bản, phiên bản kho ${info.release_id}.`;
  $("status").classList.add("ready");
  $("provenance").innerHTML = `Bản dựng ${esc(manifest.built_at_utc)} từ commit <a href="${esc(manifest.repository)}/tree/${esc(manifest.git_commit)}" target="_blank" rel="noopener">${esc((manifest.git_commit || "").slice(0, 7))}</a>; phiên bản kho qua ${manifest.audit.passed} kiểm tra audit; Pyodide ${esc(manifest.pyodide)}.`;
  document.querySelectorAll("form > button").forEach((b) => (b.disabled = false));
  searchRegulations();
}

function renderRegulations(r) {
  if (r.error) return `<div class="answer refused">${esc(r.error)}</div>`;
  const ok = r.status === "answered";
  const inForce = r.in_force.map((d) => d.key).join(", ") || "không có";
  let html = `<div class="answer ${ok ? "" : "refused"}"><span class="badge ${ok ? "" : "warn"}">${ok ? "Có căn cứ" : "Từ chối"}</span>` +
    `<b>Ngày áp dụng ${esc(r.as_of_label)}</b> · văn bản có hiệu lực: ${esc(inForce)}<br>${esc(r.answer)} ${esc(REASONS[r.reason] || "")}` +
    (r.suggestions?.length ? ` Văn bản nên đọc: ${r.suggestions.map(esc).join(", ")}.` : "") + "</div>";
  for (const h of r.hits) {
    const labels = h.citations.map((c) => esc(c.label)).join(" ");
    const kind = h.companion ? "Kèm sửa đổi" : `Điểm ${h.score.toFixed(1)} · khớp ${Math.round(h.support * 100)}%`;
    html += `<article class="hit"><header><b>${labels}</b><span>${kind}</span></header><blockquote>${esc(h.quote)}</blockquote>` +
      h.amends.map((a) => `<div class="note">${esc(a)}</div>`).join("") +
      h.notes.map((n) => `<div class="note">${esc(n.text)}</div>`).join("") +
      `<div class="meta">${esc(h.doc_title)} · hiệu lực ${esc(h.valid_from)} → ${esc(h.valid_to || "nay")} · ` +
      `<a href="${esc(h.page_url)}" target="_blank" rel="noopener">Công báo</a></div></article>`;
  }
  if (r.citation_check) {
    html += `<p class="disclaimer">Kiểm tra trích dẫn: ${r.citation_check.ok ? "mọi trích dẫn nằm trong tập đã truy xuất" : "có trích dẫn ngoài tập truy xuất"}.</p>`;
  }
  return html + `<p class="disclaimer">${esc(r.disclaimer || "")}</p>`;
}

function searchRegulations() {
  if (!demo) return;
  const r = JSON.parse(demo.search_json($("reg-query").value, $("reg-date").value));
  $("reg-result").innerHTML = renderRegulations(r);
}

function askSpending() {
  if (!demo) return;
  const r = JSON.parse(demo.spending_json($("spend-profile").value, $("spend-query").value));
  if (r.error) {
    $("spend-result").innerHTML = `<div class="answer refused">${esc(r.error)}</div>`;
    return;
  }
  const rows = r.rows.map((t) => `<tr><td>${esc(t.spent_on.split("-").reverse().join("/"))}</td><td>${esc(t.merchant)}</td>` +
    `<td>${esc(t.category_label)}</td><td class="num">${vnd(t.amount_vnd)}</td></tr>`).join("");
  $("spend-result").innerHTML = `<div class="answer">${esc(r.title)} · ${esc(r.category)}<div class="total">${vnd(r.total_vnd)}</div>` +
    `${r.count} giao dịch, ${esc(r.range)}</div>` +
    (rows ? `<table><thead><tr><th>Ngày</th><th>Nơi chi</th><th>Danh mục</th><th class="num">Số tiền</th></tr></thead><tbody>${rows}</tbody></table>` : "");
}

$("reg-form").addEventListener("submit", (e) => { e.preventDefault(); searchRegulations(); });
$("spend-form").addEventListener("submit", (e) => { e.preventDefault(); askSpending(); });
document.querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", () => {
  $("reg-query").value = b.dataset.q; $("reg-date").value = b.dataset.d; searchRegulations();
}));
document.querySelectorAll("[data-s]").forEach((b) => b.addEventListener("click", () => {
  $("spend-query").value = b.dataset.s; askSpending();
}));
document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("[data-tab]").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
  $("tab-reg").hidden = b.dataset.tab !== "reg";
  $("tab-spend").hidden = b.dataset.tab !== "spend";
  if (b.dataset.tab === "spend" && !$("spend-result").innerHTML) askSpending();
}));

boot().catch((error) => {
  $("status").textContent = "Không tải được bản demo: " + error;
  console.error(error);
});
