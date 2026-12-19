const STATUS_KEYS = ["neu", "interessant", "unterlagen", "beworben", "antwort", "interview", "angebot", "absage", "archiv"];
const LABEL = (s) => t(`st.${s}`);
const SOURCE_KEYS = ["arbeitsagentur", "google", "adzuna", "jooble", "arbeitnow", "bund", "karriere_nrw", "interamt", "personio", "mail_alert", "manuell"];
const srcLabel = (j) => j.source === "google" && j.via ? `Google Jobs · ${j.via}`
  : j.source === "mail_alert" ? `${t("src.mail_alert")} · ${j.via || ""}` : t(`src.${j.source}`);
const catLabel = (c) => { const k = `cat.${c}`; const v = t(k); return v === k ? (status?.categories?.[c] || c) : v; };
const mailType = (typ) => t(`mt.${typ}`);
const BOARD = ["interessant", "unterlagen", "beworben", "antwort", "interview", "angebot", "absage"];
const FOLLOWUP_DAYS = 14;
let jobs = [], status = null, tab = "neu", wasRunning = false, pollTimer, openId = null;

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = (url, body) => fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}).then((r) => r.json());
const daysSince = (iso) => iso ? Math.floor((Date.now() - new Date(iso)) / 86400000) : null;
const scoreClass = (s) => s == null ? "" : s >= 65 ? "good" : s >= 40 ? "mid" : "bad";
const salary = (ai) => {
  if (!ai || (!ai.gehalt_min && !ai.gehalt_max)) return "";
  const f = (n) => n ? Math.round(n / 1000) + "k" : "?";
  return `${f(ai.gehalt_min)}–${f(ai.gehalt_max)} €`;
};

const CYR = /[а-яё]/i;
// В режиме DE подставляем сохранённые немецкие переводы текстов ИИ (если они уже есть)
function de(j) {
  if (LANG !== "de" || !j.ai_de) return j;
  const c = j.ai_de;
  const x = { ...j, ai: { ...(j.ai || {}), ...(c.ai || {}) } };
  const ca = c.ai || {};
  if (ca.anforderungen_texte && j.ai?.anforderungen) x.ai.anforderungen = j.ai.anforderungen.map((r, i) => ({ ...r, text_ru: ca.anforderungen_texte[i] || r.text_ru }));
  if (ca.score_parts_texte && j.ai?.score_parts) x.ai.score_parts = j.ai.score_parts.map((p, i) => [ca.score_parts_texte[i] || p[0], p[1]]);
  if (j.anschreiben) x.anschreiben = { ...j.anschreiben, ...(c.letter || {}) };
  if (j.mails) x.mails = j.mails.map((m) => ({ ...m, ...((c.mails || {})[m.msg_id] || {}) }));
  return x;
}
const _summaryAsked = new Set();
async function localizeVisibleSummaries(list) {
  if (LANG !== "de") return;
  const ids = list.filter((j) => CYR.test(j.ai?.zusammenfassung_ru || "") && !j.ai_de?.ai?.zusammenfassung_ru && !_summaryAsked.has(j.id))
    .slice(0, 40).map((j) => j.id);
  if (!ids.length) return;
  ids.forEach((id) => _summaryAsked.add(id));
  const r = await api("/api/localize-summaries", { ids });
  Object.entries(r.summaries || {}).forEach(([id, s]) => {
    const j = jobs.find((x) => x.id === +id);
    if (j) j.ai_de = { ...(j.ai_de || {}), ai: { ...((j.ai_de || {}).ai || {}), zusammenfassung_ru: s } };
  });
  if (Object.keys(r.summaries || {}).length) render();
}

function chips(j) {
  const a = j.ai || {}, out = [];
  if (j.priority) out.push(`<span class="chip green">${t("chip.priority", { n: j.priority })}</span>`);
  if (j.company_absage) out.push(`<span class="chip red">${t("chip.companyAbsage", { d: fmtDay(j.company_absage) })}</span>`);
  if (j.already_applied) out.push(`<span class="chip red" title="${esc(j.already_applied.title)}">${t("chip.alreadyApplied", { d: fmtDay(j.already_applied.d), t: j.already_applied.title.slice(0, 40) })}</span>`);
  else if (j.company_applied) out.push(`<span class="chip warn" title="${esc(j.company_applied.title)}">${t("chip.companyApplied", { d: fmtDay(j.company_applied.d), t: j.company_applied.title.slice(0, 40) })}</span>`);
  if (j.relevanz != null) out.push(`<span class="chip ${j.relevanz >= 7 ? "green" : j.relevanz < 4 ? "red" : ""}">${t("chip.profile", { n: j.relevanz })}</span>`);
  out.push(`<span class="chip${j.category === "planb" ? " planb" : ""}">${esc(catLabel(j.category))}</span>`);
  if (j.remote) out.push(`<span class="chip green">${t("chip.remote")}</span>`);
  if (j.zeitarbeit) out.push(`<span class="chip">Zeitarbeit</span>`);
  if (a.deutsch_gefordert && !/nicht angegeben/i.test(a.deutsch_gefordert)) out.push(`<span class="chip">${esc(t("chip.german", { v: a.deutsch_gefordert }))}</span>`);
  if (a.englisch === "erforderlich") out.push(`<span class="chip red">${t("chip.english")}</span>`);
  if (a.kundenkontakt === "viel") out.push(`<span class="chip">${t("chip.contact")}</span>`);
  if (a.quereinstieg_moeglich) out.push(`<span class="chip green">Quereinstieg</span>`);
  if (salary(a)) out.push(`<span class="chip">${salary(a)}</span>`);
  if (j._more) out.push(`<span class="chip">${esc(t("chip.more", { n: j._more }))}</span>`);
  if (j.deadline && !APPLIED.includes(j.status)) {
    const left = Math.ceil((Date.parse(j.deadline) - Date.now()) / 864e5);
    out.push(`<span class="chip ${left <= 3 ? "red" : ""}">${t("chip.deadline", { d: fmtDay(j.deadline), n: Math.max(0, left) })}</span>`);
  }
  if (j.needs_text) out.push(`<span class="chip warn">${t(j.title_only ? "chip.titleOnly" : "chip.shortText")}</span>`);
  if (j.ai_error && j.score == null) out.push(`<span class="chip red">${t("chip.error")}</span>`);
  return `<div class="chips">${out.join("")}</div>`;
}

function card(j0, actions) {
  const j = de(j0);
  return `<div class="card" data-id="${j.id}">
    <div class="score ${scoreClass(j.score)}${j.needs_text && j.score != null ? " approx" : ""}" ${j.needs_text && j.score != null ? `title="${esc(t("score.approx"))}"` : ""}>${j.needs_text && j.score != null ? "≈" : ""}${j.score ?? "–"}</div>
    <div>
      <div class="title">${esc(j.title)}</div>
      <div class="meta">${esc(j.company)} · ${esc(j.location)}${j.distance_km != null ? ` · ${j.distance_km} ${t("km")}` : ""} · ${esc(j.published || "")} · <i>${esc(srcLabel(j))}</i></div>
      ${j.ai?.zusammenfassung_ru ? `<div class="summary">${esc(j.ai.zusammenfassung_ru)}</div>` : ""}
      ${j.filter_reason ? `<div class="summary muted">${esc(t("filteredBy", { r: reasonLabel(j.filter_reason) }))}</div>` : ""}
      ${chips(j)}
    </div>
    <div class="card-actions">${actions}</div>
  </div>`;
}

function isToday(j) {
  const d = new Date(), p = (n) => String(n).padStart(2, "0");
  return (j.created_at || "").startsWith(`${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`);
}

function renderNeu() {
  const src = $("#fSrc").value, cat = $("#fCat").value, min = +$("#fScore").value || 0, rem = $("#fRemote").checked, q = $("#fText").value.toLowerCase();
  const list = jobs.filter((j) => j.status === "neu" && j.source !== "initiativ" && (!src || j.source === src) && (!cat || (cat === "__main" ? j.category !== "planb" : j.category === cat)) && (j.score == null || j.score >= min || j.priority)
    && (!rem || j.remote) && (!q || (j.title + " " + j.company).toLowerCase().includes(q))
    && (!$("#fNeedText").checked || j.needs_text) && (!$("#fToday").checked || isToday(j)));
  const by = $("#fSort").value;
  const val = (j) => by === "best" ? (j.score ?? -1) * (j.relevanz ?? 5) + (j.score ?? 0) / 100
    : by === "relevanz" ? (j.relevanz ?? -1) * 1000 + (j.score ?? -1)
    : by === "neu" ? Date.parse(j.published || 0) : (j.score ?? -1) * 100 + (j.relevanz ?? -1);
  list.sort((a, b) => val(b) - val(a));
  // Не больше 2 вакансий одной фирмы — остальные скрыты, на карточке пометка «ещё N»
  if ($("#fCompany").checked) {
    const seen = {}, key = (j) => (j.company || "").toLowerCase().replace(/\b(gmbh|ag|se|kg|co|mbh|nl)\b|[^a-zäöüß]/g, "").slice(0, 18);
    list.forEach((j) => { seen[key(j)] = (seen[key(j)] || 0) + 1; });
    const shown = {}, kept = [];
    list.forEach((j) => {
      if (j.priority) { j._more = 0; kept.push(j); return; }  // рекомендованный работодатель — показываем все вакансии
      const k = key(j);
      shown[k] = (shown[k] || 0) + 1;
      j._more = shown[k] === 2 && seen[k] > 2 ? seen[k] - 2 : 0;  // пометка на второй показанной карточке
      if (shown[k] <= 2) kept.push(j);
    });
    list.length = 0; list.push(...kept);
  } else list.forEach((j) => (j._more = 0));
  $("#listNeu").innerHTML = list.length ? list.map((j) => card(j,
    `<button class="small" data-set="interessant">${t("act.interesting")}</button>
     <button class="small neutral" data-set="archiv">${t("act.notFit")}</button>`)).join("")
    : `<div class="empty">${t("empty.neu")}</div>`;
  localizeVisibleSummaries(list.slice(0, 60));
}

// Инициативные отклики: фирмы без вакансии. Карточка открывает обычное окно — там письмо, PDF и отправка.
function renderIni() {
  const ini = jobs.filter((j) => j.source === "initiativ");
  const groups = [["ini.todo", ["neu", "interessant", "unterlagen"]], ["ini.sent", APPLIED]];
  const icard = (j0) => {
    const j = de(j0), v = j.ai?.initiativ || {};
    return `<div class="card ini" data-id="${j.id}">
      <div class="score">${v.cv || "–"}</div>
      <div>
        <div class="title">${esc(j.company)}</div>
        <div class="meta">${esc(j.location || "")}${j.distance_km != null ? ` · ${j.distance_km} ${t("km")}` : ""} · ${esc(t(`ini.cv${v.cv || "A"}`))}</div>
        ${j.ai?.zusammenfassung_ru ? `<div class="summary">${esc(j.ai.zusammenfassung_ru)}</div>` : ""}
        <div class="chips"><span class="chip${j.status === "absage" ? " red" : ["antwort", "interview", "angebot"].includes(j.status) ? " good" : ""}">${LABEL(j.status)}</span>
          ${j.company_absage ? `<span class="chip red">${t("chip.companyAbsage", { d: fmtDay(j.company_absage) })}</span>` : ""}
          ${j.already_applied ? `<span class="chip warn">${t("chip.alreadyApplied", { d: fmtDay(j.already_applied.d), t: j.already_applied.title.slice(0, 40) })}</span>`
            : j.company_applied ? `<span class="chip warn">${t("chip.companyApplied", { d: fmtDay(j.company_applied.d), t: j.company_applied.title.slice(0, 40) })}</span>` : ""}
          ${v.weg ? `<span class="chip">${esc(v.weg)}</span>` : ""}
          ${j.applied_at ? `<span class="chip">${t("board.appliedAgo", { d: daysSince(j.applied_at) })}</span>` : ""}
          ${j.status === "beworben" && daysSince(j.applied_at) >= 90 ? `<span class="chip warn">${t("ini.again")}</span>`
            : j.status === "beworben" && daysSince(j.applied_at) >= FOLLOWUP_DAYS ? `<span class="chip warn">${t("ini.nachfrage")}</span>` : ""}</div>
      </div>
      <div class="card-actions">
        ${j.url ? `<a class="small" href="${esc(j.url)}" target="_blank" rel="noopener" data-stop>${t("ini.site")}</a>` : ""}
        ${["neu", "interessant", "unterlagen"].includes(j.status) ? `<button class="small neutral" data-set="archiv">${t("ini.skip")}</button>` : ""}
      </div>
    </div>`;
  };
  $("#listIni").innerHTML = ini.length ? groups.map(([k, sts]) => {
    const items = ini.filter((j) => sts.includes(j.status)).sort((a, b) => a.id - b.id);  // порядок, в котором Claude их расставил
    return items.length ? `<h3>${t(k)} <span class="muted">${items.length}</span></h3><div class="list">${items.map(icard).join("")}</div>` : "";
  }).join("") : `<div class="empty">${t("ini.empty")}</div>`;
}

function boardItems(s) {
  const q = ($("#bText")?.value || "").trim().toLowerCase(), sort = $("#bSort")?.value || "new", onlyOver = $("#bOverdue")?.checked;
  let items = jobs.filter((j) => j.status === s);
  if (q) items = items.filter((j) => `${j.company} ${j.title}`.toLowerCase().includes(q));
  if (onlyOver) items = items.filter(isOverdue);
  const at = (j) => j.applied_at || j.status_changed_at || "";
  if (sort === "company") items.sort((a, b) => (a.company || "").localeCompare(b.company || "", "de"));
  else items.sort((a, b) => sort === "old" ? at(a).localeCompare(at(b)) : at(b).localeCompare(at(a)));
  return items;
}

const isOverdue = (j) => j.status === "beworben" && !j.reminded_at && daysSince(j.applied_at) != null && daysSince(j.applied_at) >= FOLLOWUP_DAYS;

function renderBoard() {
  const cnt = (s) => jobs.filter((j) => j.status === s).length;
  const sent = APPLIED.reduce((a, s) => a + cnt(s), 0);
  $("#boardSum").innerHTML = t("board.sum", { sent, wait: cnt("beworben"), ans: cnt("antwort"), int: cnt("interview") + cnt("angebot"), abs: cnt("absage") });
  $("#board").style.gridTemplateColumns = BOARD.map((s) => boardItems(s).length ? "minmax(140px, 1fr)" : "95px").join(" ");
  $("#board").innerHTML = BOARD.map((s) => {
    const items = boardItems(s);
    return `<div class="col" data-status="${s}"><h4>${LABEL(s)} <span class="muted">${items.length}</span></h4>
      ${items.map((j) => {
        const d = daysSince(j.applied_at);
        const overdue = s === "beworben" && d != null && d >= FOLLOWUP_DAYS;
        return `<div class="mini" draggable="true" data-id="${j.id}">
          <div class="title" lang="de">${esc(j.title)}</div>
          <div class="meta">${esc(j.company)}${j.score != null ? ` · ${j.score}` : ""}${d != null ? ` · ${t("board.appliedAgo", { d })}` : ""}</div>
          ${j.company_absage ? `<div class="overdue">${t("chip.companyAbsage", { d: fmtDay(j.company_absage) })}</div>` : ""}
          ${j.already_applied ? `<div class="overdue">${t("chip.alreadyApplied", { d: fmtDay(j.already_applied.d), t: j.already_applied.title.slice(0, 40) })}</div>` : ""}
          ${j.reminded_at && s === "beworben" ? `<div class="muted">${t("board.reminded", { d: fmtDay(j.reminded_at) })}</div>` : overdue ? `<div class="overdue">${t("board.overdue", { d })}</div>` : ""}
        </div>`;
      }).join("")}</div>`;
  }).join("");
  document.querySelectorAll(".mini").forEach((el) => el.addEventListener("dragstart", (e) => e.dataTransfer.setData("id", el.dataset.id)));
  document.querySelectorAll(".col").forEach((col) => {
    col.addEventListener("dragover", (e) => { e.preventDefault(); col.classList.add("over"); });
    col.addEventListener("dragleave", () => col.classList.remove("over"));
    col.addEventListener("drop", (e) => { e.preventDefault(); col.classList.remove("over"); setStatus(+e.dataTransfer.getData("id"), col.dataset.status); });
  });
}

function renderRemind() {
  const todo = jobs.filter(isOverdue).sort((a, b) => daysSince(b.applied_at) - daysSince(a.applied_at));
  const waiting = jobs.filter((j) => j.status === "beworben" && j.reminded_at).sort((a, b) => (a.reminded_at).localeCompare(b.reminded_at));
  const row = (j, extra, btns) => `<div class="card" data-id="${j.id}">
    <div class="score ${scoreClass(j.score)}">${j.score ?? "–"}</div>
    <div class="body"><div class="title">${esc(j.title)}</div>
      <div class="meta">${esc(j.company)}${j.location ? ` · ${esc(j.location)}` : ""}${j.source === "initiativ" ? ` · ${t("src.initiativ")}` : ""}</div>
      <div class="chips">${extra}${j.company_absage ? `<span class="chip red">${t("chip.companyAbsage", { d: fmtDay(j.company_absage) })} — ${t("rem.absageHint")}</span>` : ""}</div></div>
    <div class="card-actions">${btns}</div></div>`;
  const todoHtml = todo.map((j) => row(j, `<span class="chip warn">${t("rem.days", { d: daysSince(j.applied_at) })}</span>`,
    `<button class="small">${t("rem.open")}</button><button class="small neutral" data-remmanual>${t("rem.manual")}</button>`)).join("");
  const waitHtml = waiting.map((j) => {
    const n = daysSince(j.reminded_at), late = n >= FOLLOWUP_DAYS;
    return row(j, `<span class="chip ${late ? "warn" : ""}">${t("rem.since", { d: fmtDay(j.reminded_at), n })}</span>`,
      late ? `${(j.notes || "").includes("🔔🔔") ? "" : `<button class="small">${t("rem.again")}</button>`}<button class="small neutral" data-noanswer>${t("rem.close")}</button>` : "");
  }).join("");
  $("#listRem").innerHTML = (todo.length ? `<h3>${t("rem.todo")} <span class="muted">${todo.length}</span></h3><div class="list">${todoHtml}</div>`
    : `<div class="empty">${t("rem.empty")}</div>`)
    + (waiting.length ? `<h3>${t("rem.waiting")} <span class="muted">${waiting.length}</span></h3><div class="list">${waitHtml}</div>` : "");
}

async function renderFiltered() {
  const list = await api("/api/jobs?view=filtered");
  $("#listFiltered").innerHTML = list.length ? list.map((j) => card(j, `<button class="small neutral" data-restore>${t("act.restore")}</button>`)).join("")
    : `<div class="empty">${t("empty.filtered")}</div>`;
}

async function renderAbsagen() {
  const d = await api("/api/absagen");
  const rows = d.rows || [];
  if (!rows.length) { $("#absagen").innerHTML = `<div class="empty">${t("abs.empty")}</div>`; return; }
  const days = rows.map((r) => r.applied_at && r.absage_at ? Math.max(0, Math.round((new Date(r.absage_at) - new Date(r.applied_at)) / 86400000)) : null);
  const known = days.filter((x) => x != null);
  const avg = known.length ? Math.round(known.reduce((a, b) => a + b, 0) / known.length) : "–";
  const ini = rows.filter((r) => r.source === "initiativ").length;
  const box = (label, v) => `<div class="stat"><b>${v}</b><span class="muted">${label}</span></div>`;
  const group = (key, label) => {
    const app = {}, abs = {};
    (d.applied || []).forEach((a) => { const k = a[key] || t("abs.noCard"); app[k] = (app[k] || 0) + a.n; });
    rows.forEach((r) => { const k = r[key] || t("abs.noCard"); abs[k] = (abs[k] || 0) + 1; });
    return Object.keys(app).concat(Object.keys(abs)).filter((k, i, a) => a.indexOf(k) === i)
      .sort((a, b) => (abs[b] || 0) - (abs[a] || 0) || (app[b] || 0) - (app[a] || 0))
      .map((k) => `<tr><td>${esc(label(k))}</td><td>${app[k] || 0}</td><td>${abs[k] || 0}</td><td>${app[k] ? Math.round((abs[k] || 0) / app[k] * 100) + "%" : "–"}</td></tr>`).join("");
  };
  const head = `<tr><th></th><th>${t("abs.applied")}</th><th>${t("abs.rejected")}</th><th>${t("abs.share")}</th></tr>`;
  $("#absagen").innerHTML = `<div class="stats">
      ${box(t("abs.total"), rows.length)}${box(t("abs.avgDays"), avg)}
      ${box(t("abs.normal"), rows.length - ini)}${box(t("abs.initiativ"), ini)}</div>
    <div class="abs-groups">
      <table class="abs"><caption>${t("abs.byCat")}</caption>${head}${group("category", (k) => k === t("abs.noCard") ? k : catLabel(k))}</table>
      <table class="abs"><caption>${t("abs.bySource")}</caption>${head}${group("source", (k) => k === t("abs.noCard") ? k : t(`src.${k}`))}</table>
    </div>
    <table class="abs abs-list"><tr><th>${t("abs.date")}</th><th>${t("abs.company")}</th><th>${t("abs.job")}</th><th>${t("abs.days")}</th><th>${t("abs.reason")}</th></tr>
      ${rows.map((r, i) => `<tr${r.job_id ? ` data-open="${r.job_id}" class="click"` : ""}>
        <td>${r.absage_at ? fmtDay(r.absage_at) : "–"}</td><td>${esc(r.company)}</td>
        <td lang="de">${esc(r.title || r.subject || "")}${r.score != null ? ` <span class="muted">· ${r.score}</span>` : ""}</td>
        <td>${days[i] ?? "–"}</td><td class="muted">${esc(r.summary_ru || "")}</td></tr>`).join("")}
    </table>`;
  $("#absagen").querySelectorAll("[data-open]").forEach((tr) => tr.addEventListener("click", () => openDetail(+tr.dataset.open)));
}

function renderStats() {
  renderAbsagen();
  const c = status?.counts || {}, n = (s) => c[s] || 0;
  const applied = ["beworben", "antwort", "interview", "angebot", "absage"].reduce((a, s) => a + n(s), 0);
  const answered = ["antwort", "interview", "angebot", "absage"].reduce((a, s) => a + n(s), 0);
  const box = (label, v) => `<div class="stat"><b>${v}</b><span class="muted">${label}</span></div>`;
  const src = status?.sources || {};
  $("#sources").innerHTML = SOURCE_KEYS.map((k) => box(t(`src.${k}`), src[k] || 0)).join("");
  $("#spend").innerHTML = `${box(t("stats.spendToday"), "$" + (status?.spent_today ?? 0).toFixed(2))}
    ${box(t("stats.spendMonth"), "$" + (status?.spent_month ?? 0).toFixed(2))}
    ${box(t("stats.budget"), "$" + (status?.daily_budget ?? 0).toFixed(2))}`;
  $("#mailState").textContent = status?.has_mail
    ? t("mailbox.on", { a: status.mail_address, t: (status.mail_last || t("mailbox.never")).replace("T", " ").slice(0, 16) })
    : t("mailbox.off");
  $("#serpState").textContent = status?.has_serp ? t("serp.on", { u: status.serp_used, l: status.serp_limit }) : t("serp.off");
  $("#joobleState").textContent = status?.has_jooble ? t("jooble.on", { u: status.jooble_today, l: status.jooble_limit, total: status.jooble_total }) : t("jooble.off");
  $("#adzunaState").textContent = status?.has_adzuna ? t("adzuna.on", { u: status.adzuna_today, l: status.adzuna_limit }) : t("adzuna.off");
  $("#stats").innerHTML = `<div class="stats">
    ${box(t("stats.new"), n("neu"))}${box(t("stats.interesting"), n("interessant") + n("unterlagen"))}
    ${box(t("stats.applied"), applied)}${box(t("stats.answers"), answered)}
    ${box(t("stats.interviews"), n("interview") + n("angebot"))}${box(t("stats.rejections"), n("absage"))}
    ${box(t("stats.rate"), applied ? Math.round(answered / applied * 100) + "%" : "–")}
    ${box(t("stats.stale"), jobs.filter((x) => x.archiv_grund === "nicht_aktuell").length)}</div>`;
  $("#log").textContent = (status?.progress.log || []).join("\n") || t("stats.empty");
}

function render() {
  $("#c-neu").textContent = jobs.filter((j) => j.status === "neu" && j.source !== "initiativ").length || "";
  $("#c-ini").textContent = jobs.filter((j) => j.source === "initiativ" && ["neu", "interessant", "unterlagen"].includes(j.status)).length || "";
  $("#c-rem").textContent = jobs.filter(isOverdue).length || "";
  $("#c-today").textContent = jobs.filter((j) => j.status === "neu" && j.source !== "initiativ" && isToday(j)).length || "0";
  $("#c-needtext").textContent = jobs.filter((j) => j.status === "neu" && j.needs_text).length || "";
  if (tab === "neu") renderNeu();
  if (tab === "initiativ") renderIni();
  if (tab === "board") renderBoard();
  if (tab === "remind") renderRemind();
  if (tab === "filtered") renderFiltered();
  if (tab === "stats") renderStats();
}

let lastLoad = 0;
async function load() { lastLoad = Date.now(); jobs = await api("/api/jobs"); render(); }

const APPLIED = ["beworben", "antwort", "interview", "angebot", "absage"];

const VIA_LIST = ["LinkedIn", "Indeed", "StepStone", "XING", "Arbeitsagentur", "Jooble", "Karriere.NRW", "Interamt", "service.bund.de",
  "Glassdoor", "Monster", "Kununu", "Get in IT", "Jobware", "meinestadt.de", "Google Jobs", "Сайт фирмы", "Знакомые / рекомендация"];
const VIA_DOMAINS = [[/linkedin\./i, "LinkedIn"], [/indeed\./i, "Indeed"], [/stepstone\./i, "StepStone"], [/xing\./i, "XING"],
  [/arbeitsagentur\.de/i, "Arbeitsagentur"], [/jooble\./i, "Jooble"], [/karriere\.nrw/i, "Karriere.NRW"], [/interamt\./i, "Interamt"],
  [/service\.bund\.de/i, "service.bund.de"], [/glassdoor\./i, "Glassdoor"], [/monster\./i, "Monster"], [/kununu\./i, "Kununu"],
  [/get-in-it\./i, "Get in IT"], [/jobware\./i, "Jobware"], [/meinestadt\./i, "meinestadt.de"], [/google\./i, "Google Jobs"]];
function toast(msg, ms = 3500) {
  const el = document.createElement("div");
  el.className = "toast"; el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), ms);
}

async function setStatus(id, s) {
  await api(`/api/jobs/${id}`, { status: s });
  const j = jobs.find((x) => x.id === id);
  if (j) { j.status = s; if (s === "beworben" && !j.applied_at) j.applied_at = new Date().toISOString(); }
  render();
}

async function openDetail(id, cached) {
  openId = id;
  const raw = cached || await api(`/api/jobs/${id}`);
  const j = de(raw), a = j.ai || {};
  // В режиме DE: если остались русские тексты ИИ — переводим их один раз (сохраняется) и перерисовываем
  const needs = LANG === "de" && !cached && CYR.test(JSON.stringify([j.ai?.zusammenfassung_ru, j.ai?.passt_ru,
    j.ai?.hindernisse_ru, j.ai?.wunsch_fehlt_ru, j.ai?.anschreiben_tipps_ru, j.ai?.aufgaben_ru, j.ai?.fehlt_ru, j.ai?.anforderungen, j.ai?.score_parts,
    j.anschreiben?.zusammenfassung_ru, j.anschreiben?.pruefen_ru, (j.mails || []).map((m) => [m.summary_ru, m.handlung_ru])]));
  if (needs) api(`/api/jobs/${id}/localize`, {}).then((r) => {
    if (r.de && openId === id) { raw.ai_de = r.de; openDetail(id, raw); }
  });
  const list = (arr) => arr?.length ? `<ul>${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<span class="muted">—</span>`;
  const grp = a.gruppe || (j.score == null ? "" : j.score >= 60 ? "gruen" : j.score >= 40 ? "gelb" : "grau");
  const reqs = (a.anforderungen || []).filter((r) => r && r.text_ru);
  const ICON = { ja: "✅", teilweise: "🟡", nein: "❌", unklar: "❔" };
  const reqRow = (r) => `<tr class="req ${esc(r.erfuellt)}"><td>${ICON[r.erfuellt] || "❔"}</td><td>${esc(r.text_ru)}</td>
    <td class="muted">${r.art === "muss" ? t("d.req.muss") + (r.hart && r.erfuellt === "nein" ? " · " + t("d.req.hard") : "") : t("d.req.wunsch")}</td></tr>`;
  const reqTable = reqs.length ? `<table class="reqs">${reqs.filter((r) => r.art === "muss").map(reqRow).join("")}${reqs.filter((r) => r.art !== "muss").map(reqRow).join("")}</table>` : "";
  const parts = (a.score_parts || []).map((p) => `<li><span>${esc(p[0])}</span><b>${typeof p[1] === "number" && p[1] > 0 && !/профильн|Profil|область|Bereich/i.test(p[0]) ? "+" : ""}${esc(String(p[1]))}</b></li>`).join("");
  const isApplied = APPLIED.includes(j.status);
  $("#detail").innerHTML = `
    <h2>${esc(j.title)}</h2>
    <div class="meta">${esc(j.company)} · ${esc(j.location)}${j.distance_km != null ? ` · ${j.distance_km} ${t("km")}` : ""} · ${esc(t("d.published", { d: j.published || "?" }))}</div>
    ${chips(j)}
    <div class="verdict ${grp}">
      <div class="score ${scoreClass(j.score)}">${j.score ?? "–"}</div>
      <div><div class="vlabel">${j.source === "initiativ" ? t("ini.verdict") : grp ? t(`d.grp.${grp}`) : esc(j.ai_error || t("d.notScored"))}</div>
        ${a.zusammenfassung_ru ? `<div class="muted">${esc(a.zusammenfassung_ru)}</div>` : ""}</div>
    </div>
    <div class="row">
      <label>${t("d.status")} <select id="dStatus">${status.statuses.map((s) => `<option value="${s}" ${s === j.status ? "selected" : ""}>${LABEL(s)}</option>`).join("")}</select></label>
      ${j.url && j.source !== "initiativ" ? `<a href="${esc(j.url)}" target="_blank" rel="noopener">${esc(t("d.openIn", { s: srcLabel(j) }))}</a>` : ""}
      ${j.external_url ? `<a href="${esc(j.external_url)}" target="_blank" rel="noopener">${t("d.employer")}</a>` : ""}
    </div>
    ${!isApplied && j.status !== "archiv" ? `<div class="row"><button class="small neutral" id="btnStale">${t("d.stale")}</button></div>` : ""}
    ${j.archiv_grund === "nicht_aktuell" ? `<div class="muted">🚫 ${t("d.staleDone")}</div>` : ""}
    ${j.source === "initiativ" ? "" : reqTable ? `<h3>${t("d.reqs")}</h3>${reqTable}` : `
      <h3>${t("d.match")}</h3>${list(a.passt_ru)}
      ${a.hindernisse_ru !== undefined ? `<h3>${t("d.obstacles")}</h3>${a.hindernisse_ru.length ? list(a.hindernisse_ru) : `<span class="muted">${t("d.noObstacles")}</span>`}
      <h3>${t("d.wish")}</h3>${list(a.wunsch_fehlt_ru)}` : `<h3>${t("d.risks")}</h3>${list(a.fehlt_ru)}`}`}
    ${parts ? `<details class="parts"><summary>${t("d.how")}</summary><ul>${parts}</ul></details>` : ""}
    ${a.aufgaben_ru?.length ? `<h3>${t("d.tasks")}</h3>${list(a.aufgaben_ru)}` : ""}
    ${j.mails?.length ? `<h3>${t("d.mails")}</h3>${j.mails.map((m) => `<div class="mailitem">
      <span class="badge ${esc(m.typ)}">${esc(mailType(m.typ))}</span> <span class="muted">${esc((m.received_at || "").slice(0, 10))}</span>
      <div>${esc(m.summary_ru || m.subject)}</div>${m.termin ? `<div><b>📅 ${esc(m.termin)}</b></div>` : ""}
      ${gmailLink(m) ? `<a href="${esc(gmailLink(m))}" target="_blank" rel="noopener">${t("inbox.gmail")}</a>` : ""}
      ${m.handlung_ru ? `<div class="muted">${esc(t("inbox.todo", { t: m.handlung_ru }))}</div>` : ""}</div>`).join("")}` : ""}
    <div id="remind">${remindHtml(j)}</div>
    <div id="apply" class="apply"></div>
    ${j.applied_at ? `<div class="muted">${esc(t("d.appliedOn", { d: j.applied_at.slice(0, 10), n: daysSince(j.applied_at) }))}</div>` : ""}
    ${a.anschreiben_tipps_ru?.length ? `<h3>${t("d.tips")}</h3>${list(a.anschreiben_tipps_ru)}` : ""}
    <h3>${t("d.notes")}</h3><textarea id="dNotes" placeholder="${esc(t("d.notesPh"))}">${esc(j.notes)}</textarea>
    <div class="muted" id="notesSaved"></div>
    <details class="meta"${j.company === "Фирма не указана" || j.title === "Без названия" ? " open" : ""}><summary>${t("d.meta")}</summary>
      <label class="lbl">${t("m.jobTitle")}<input id="eTitle" value="${esc(j.title)}"></label>
      <label class="lbl">${t("m.company")}<input id="eCompany" value="${esc(j.company)}"></label>
      <label class="lbl">${t("m.city")}<input id="eLoc" value="${esc(j.location || "")}"></label>
      <label class="lbl">${t("m.url")}<input id="eUrl" value="${esc(j.url || "")}" placeholder="https://..."></label>
      <label class="lbl">${t("m.via")}<input id="eVia" list="viaList" value="${esc(j.via || "")}"></label>
      <datalist id="viaList">${VIA_LIST.map(v => `<option value="${esc(v)}">`).join("")}</datalist>
      <div class="row"><button class="small" id="btnMeta">${t("d.metaSave")}</button><span class="muted" id="metaMsg"></span></div>
    </details>
    ${a.stichworte_fuer_lebenslauf?.length ? `<details><summary>${t("d.keywords")}</summary><div class="chips">${a.stichworte_fuer_lebenslauf.map((w) => `<span class="chip">${esc(w)}</span>`).join("")}</div></details>` : ""}
    ${a.uebersetzung_ru ? `<h3>${t("d.shortTr")}</h3>
      <div class="tr"><b>${t("d.trTasks")}</b>${list(a.uebersetzung_ru.aufgaben)}<b>${t("d.trMust")}</b>${list(a.uebersetzung_ru.muss)}
      <b>${t("d.trWish")}</b>${list(a.uebersetzung_ru.wunsch)}<b>${t("d.trOffer")}</b>${list(a.uebersetzung_ru.angebot)}</div>` : ""}
    <h3>${t("d.desc")}</h3>
    ${j.description && LANG === "ru" ? `<div class="row"><button class="small ghost" id="btnTr">${j.translation_ru ? t("d.trShow") : t("d.trDo")}</button><span class="muted" id="trMsg"></span></div>
      <div class="desc" id="trText" hidden></div>` : ""}
    <div class="desc">${esc(j.description || t("d.noDesc"))}</div>
    ${j.history?.length ? `<h3>${t("d.history")}</h3><ul>${j.history.map((h) => `<li>${esc(h.at.replace("T", " "))} — ${LABEL(h.status)}</li>`).join("")}</ul>` : ""}`;
  const stale = $("#btnStale");
  if (stale) stale.onclick = async () => {
    stale.disabled = true;
    await api(`/api/jobs/${j.id}`, { status: "archiv", archiv_grund: "nicht_aktuell" });
    $("#drawer").hidden = true; openId = null;
    toast(t("d.staleToast")); load();
  };
  $("#dStatus").onchange = (e) => setStatus(j.id, e.target.value);
  renderApply(j);
  bindRemind(j);
  const btnTr = $("#btnTr");
  if (btnTr) btnTr.onclick = async () => {
    btnTr.disabled = true; $("#trMsg").textContent = t("d.trWait");
    const r = await api(`/api/jobs/${j.id}/translate`, {});
    btnTr.disabled = false; $("#trMsg").textContent = r.ok ? "" : r.error;
    if (r.ok) { $("#trText").textContent = r.text; $("#trText").hidden = false; btnTr.hidden = true; }
  };
  $("#btnMeta").onclick = async () => {
    const r = await api(`/api/jobs/${j.id}`, { edit_meta: true, title: $("#eTitle").value, company: $("#eCompany").value,
      location: $("#eLoc").value, url: $("#eUrl").value, via: $("#eVia").value });
    if (r.ok) { toast(t("d.metaDone")); await load(); openDetail(j.id); }
  };
  let tm; $("#dNotes").oninput = (e) => { clearTimeout(tm); tm = setTimeout(async () => { await api(`/api/jobs/${j.id}`, { notes: e.target.value }); $("#notesSaved").textContent = t("d.saved"); }, 600); };
  $("#drawer").hidden = false;
}

function contactHtml(j) {
  if (j.contact_email) return `<div class="contact">📇 <b>${t("c.contact")}</b> ${esc(j.contact_email)}${j.contact_anrede ? ` · ${esc(j.contact_anrede)}` : ""}
      <button class="small neutral" id="btnContactEdit">${t("c.edit")}</button></div>
    <div id="contactForm" hidden>${contactForm()}</div>`;
  return `<div class="contact">📇 <b>${t("c.where")}</b> ${t("c.whereText")}</div>
    <div id="contactForm">${contactForm()}</div>`;
}
const contactForm = () => `<textarea id="contactText" rows="5" placeholder="Kontaktadresse … Frau … E-Mail: …"></textarea>
  <div class="row"><button class="small" id="btnContact">${t("c.parse")}</button><span class="muted" id="contactMsg"></span></div>`;

function bindContact(j) {
  const ed = $("#btnContactEdit");
  if (ed) ed.onclick = () => { $("#contactForm").hidden = false; };
  const b = $("#btnContact");
  if (b) b.onclick = async () => {
    b.disabled = true; $("#contactMsg").textContent = t("c.parsing");
    const r = await api(`/api/jobs/${j.id}/contact`, { text: $("#contactText").value });
    if (!r.ok) { $("#contactMsg").textContent = r.error; b.disabled = false; return; }
    openDetail(j.id);
  };
}

function fmtDay(iso) { return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.`; }

function remindHtml(j) {
  if (j.status !== "beworben" || !j.applied_at) return "";
  const twice = (j.notes || "").includes("🔔🔔");
  const closeBtn = `<div class="row" data-id="${j.id}"><button class="small neutral" data-noanswer>${t("rem.close")}</button></div>`;
  if (j.reminded_at) {
    const n = daysSince(j.reminded_at);
    const done = `<div class="contact">🔔 ${t(twice ? "r.done2" : "r.done", { d: fmtDay(j.reminded_at) })}</div>`;
    if (n < FOLLOWUP_DAYS) return done;
    if (twice) return done + `<div class="warnbox">${t("r.closeHint2", { n })}</div>` + closeBtn;
  }
  const days = daysSince(j.reminded_at || j.applied_at), d = j.reminder_draft || {};
  if (days == null || days < FOLLOWUP_DAYS) return "";
  return `<div class="remindbox"><h3>${j.reminded_at ? t("r.title2", { d: days }) : t("r.title", { d: days })}</h3>
    ${j.reminded_at ? `<div class="muted">${t("r.againHint")}</div>${closeBtn}` : ""}
    ${d.to ? "" : `<div class="warnbox">${t("r.noAddr")}${j.via || /studysmarter|stepstone|indeed|linkedin|xing/i.test(j.external_url || j.url || "") ? `<br>${t("r.viaPlatform", { p: esc(j.via || "") })}` : ""}</div>`}
    <div class="row docrow">
      ${j.external_url || (j.url && !/google\.com\/search/.test(j.url)) ? `<a class="btnlink small" href="${esc(j.external_url || j.url)}" target="_blank" rel="noopener">${t("r.openJob")}</a>` : ""}
      ${j.bewerbung_dir ? `<button id="btnRemFolder" class="small neutral">${t("r.folder")}</button>` : ""}
      ${j.anschreiben ? `<button id="btnRemDocs" class="small neutral">${t("r.refreshDocs")}</button>` : ""}
      <span class="muted" id="docsMsg"></span>
    </div>
    <label class="lbl">${t("s.to")}<input id="rTo" type="email" value="${esc(d.to)}"></label>
    <label class="lbl">${t("s.subject")}<input id="rSubj" value="${esc(d.subject)}"></label>
    <label class="lbl">${t("s.body")}<textarea id="rBody" rows="10">${esc(d.body)}</textarea></label>
    ${(j.reminder_files || []).length ? `<label class="lbl"><input id="rAttach" type="checkbox"> ${t("r.attach")}</label>
      <div class="muted" id="rFiles" hidden>${esc((j.reminder_files || []).join(", "))}</div>` : ""}
    <div class="row">
      <button id="btnRemSend" class="small">${t("r.send")}</button>
      <button id="btnRemCopy" class="small neutral">${t("r.copy")}</button>
      <button id="btnRemManual" class="small neutral">${t("r.manual")}</button>
      <span class="muted" id="remMsg"></span>
    </div></div>`;
}

function bindRemind(j) {
  const send = $("#btnRemSend");
  if (!send) return;
  if ($("#btnRemFolder")) $("#btnRemFolder").onclick = async () => {
    const r = await api(`/api/jobs/${j.id}/open-folder`, {});
    if (!r.ok) $("#docsMsg").textContent = r.error;
  };
  if ($("#btnRemDocs")) $("#btnRemDocs").onclick = async () => {
    $("#btnRemDocs").disabled = true; $("#docsMsg").textContent = t("r.docsWorking");
    const r = await api(`/api/jobs/${j.id}/refresh-docs`, {});
    $("#docsMsg").textContent = r.ok ? t("r.docsDone", { f: r.files.join(", ") }) : r.error;
    $("#btnRemDocs").disabled = false;
  };
  const done = () => { openDetail(j.id); load(); };
  const att = $("#rAttach"), LINE = t("r.attachLine");
  if (att) att.onchange = () => {
    $("#rFiles").hidden = !att.checked;
    const b = $("#rBody");
    if (att.checked && !b.value.includes(LINE)) b.value = b.value.replace(/\n\n(Über eine|Vielen Dank)/, `\n\n${LINE}\n\n$1`);
    if (!att.checked) b.value = b.value.replace(`\n\n${LINE}`, "");
  };
  send.onclick = async () => {
    const to = $("#rTo").value.trim();
    if (!to) { $("#remMsg").textContent = t("r.needAddr"); $("#rTo").focus(); return; }
    const files = att?.checked ? (j.reminder_files || []).join(", ") : "";
    if (!confirm(t("r.confirm", { to, s: $("#rSubj").value }) + `\n\n${files ? t("r.attachConfirm", { f: files }) : t("r.noAttach")}`)) return;
    send.disabled = true; $("#remMsg").textContent = t("s.sending");
    const r = await api(`/api/jobs/${j.id}/remind`, { to, subject: $("#rSubj").value, body: $("#rBody").value, attach: !!att?.checked });
    if (!r.ok) { $("#remMsg").textContent = r.error; send.disabled = false; return; }
    done();
  };
  $("#btnRemCopy").onclick = async () => {
    await navigator.clipboard.writeText(`${$("#rSubj").value}\n\n${$("#rBody").value}`);
    $("#remMsg").textContent = t("r.copied");
  };
  $("#btnRemManual").onclick = async () => {
    const r = await api(`/api/jobs/${j.id}/remind`, { manual: true });
    if (!r.ok) { $("#remMsg").textContent = r.error; return; }
    done();
  };
}

function sendHtml(j) {
  const d = j.email_draft || {};
  if (!j.anschreiben || !j.contact_email || ["beworben", "antwort", "interview", "angebot", "absage"].includes(j.status)) return "";
  return `<h3>${t("s.title")}</h3>
    <label class="lbl">${t("s.to")}<input id="mTo" value="${esc(d.to)}"></label>
    <label class="lbl">${t("s.subject")}<input id="mSubj" value="${esc(d.subject)}"></label>
    <label class="lbl">${t("s.body")}<textarea id="mBody" rows="9">${esc(d.body)}</textarea></label>
    <div class="muted">${esc(t("s.attachments", { f: (j.files || []).map((f) => f.name).join(", ") }))}</div>
    <div class="row"><button id="btnSendMail">${t("s.send")}</button><span class="muted" id="sendMsg"></span></div>`;
}

function bindSend(j) {
  const b = $("#btnSendMail");
  if (!b) return;
  b.onclick = async () => {
    const to = $("#mTo").value.trim();
    if (!confirm(t("s.confirm", { to, s: $("#mSubj").value, f: (j.files || []).map((f) => f.name).join(", ") }))) return;
    b.disabled = true; $("#sendMsg").textContent = t("s.sending");
    const r = await api(`/api/jobs/${j.id}/send-email`, { to, subject: $("#mSubj").value, body: $("#mBody").value });
    if (!r.ok) { $("#sendMsg").textContent = r.error; b.disabled = false; return; }
    $("#sendMsg").textContent = t("s.sent");
    setTimeout(() => { openDetail(j.id); load(); }, 800);
  };
}

function renderApply(j) {
  const L = j.anschreiben, box = $("#apply");
  if (!L && (j.description || "").length < 700 && j.source !== "mail" && j.source !== "initiativ") {
    box.innerHTML = `<div class="warnbox"><b>${t("a.needText")}</b> ${t("a.needTextHint")}</div>
      <label class="lbl">${t("a.fullText")}<textarea id="fullDesc" rows="10"></textarea></label>
      <button id="btnDesc">${t("a.saveText")}</button> <span class="muted" id="genMsg"></span>`;
    $("#btnDesc").onclick = async () => {
      if ($("#fullDesc").value.trim().length < 300) { $("#genMsg").textContent = t("a.tooShort"); return; }
      $("#btnDesc").disabled = true; $("#genMsg").textContent = t("a.savingText");
      await api(`/api/jobs/${j.id}`, { description: $("#fullDesc").value });
      openDetail(j.id); load();
    };
    return;
  }
  if (!L) {
    const weg = j.ai?.initiativ?.weg || "", byMail = /@|e-mail|mail/i.test(weg);
    const way = j.source === "initiativ" ? `<div class="remindbox"><h3>${t("ini.howTitle")}</h3>
        <div>${esc(weg || t("ini.howUnknown"))}</div>
        <div class="row">${j.url ? `<a class="btnlink" href="${esc(j.url)}" target="_blank" rel="noopener">${t("ini.openPage")}</a>` : ""}</div>
        <div class="muted">${t(byMail ? "ini.howMail" : "ini.howPortal")}</div></div>` : "";
    const contact = j.source === "initiativ" && !byMail && !j.contact_email
      ? `<details class="addcontact"><summary>${t("ini.addContact")}</summary>${contactHtml(j)}</details>` : contactHtml(j);
    box.innerHTML = way + contact + `<label class="lbl">${t("a.salary")}
        <input id="gehalt" placeholder="${esc(t("a.salaryPh"))}"></label>
      ${noteHtml(j, "")}
      <button id="btnGen">${t("a.gen")}</button>
      <span class="muted" id="genMsg">${t("a.genHint")}</span>`;
    $("#btnGen").onclick = () => {
      const body = {};
      if ($("#gehalt").value.trim()) body.gehalt = $("#gehalt").value.trim();
      if ($("#noteRu").value.trim()) body.notiz = $("#noteRu").value.trim();
      genLetter(j, body);
    };
    bindContact(j);
    return;
  }
  const warn = [...(L.pruefen_ru || [])];
  if (L.gehalt_gefragt) warn.unshift(t("a.salaryWarn"));
  box.innerHTML = contactHtml(j) + `<h3>${t("a.title")}</h3>
    <div class="summary">${esc(L.zusammenfassung_ru || "")}</div>
    ${warn.length ? `<div class="warnbox"><b>${t("a.check")}</b><ul>${warn.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>` : ""}
    <label class="lbl">${t("a.subject")}<input id="lBetreff" value="${esc(L.betreff)}"></label>
    <label class="lbl">${t("a.anrede")}<input id="lAnrede" value="${esc(L.anrede)}"></label>
    <label class="lbl">${t("a.text")}<textarea id="lText" rows="14">${esc(L.text)}</textarea></label>
    <div class="row">
      <button id="btnSaveL" class="small">${t("a.save")}</button>
      <button id="btnRegen" class="small neutral">${t("a.regen")}</button>
      <button id="btnFolder" class="small neutral">${t("a.folder")}</button>
      <span class="muted" id="genMsg"></span>
    </div>
    <details class="notebox"${L.notiz ? " open" : ""}><summary>${t("a.note")}</summary>${noteHtml(j, L.notiz || "", true)}
      <button id="btnRegenNote" class="small neutral">${t("a.regenNote")}</button></details>
    <div class="row">${(j.files || []).map((f) => `<a href="${f.url}" target="_blank">📄 ${esc(f.name)}</a>`).join(" ")}</div>
    ${APPLIED.includes(j.status) ? `<div class="muted">✅ ${esc(t("a.sentDone"))}</div>` : `<div class="muted">${t("a.next")}</div>
    <div class="row"><button id="btnSent" class="small">${t("a.sentBtn")}</button></div>`}` + sendHtml(j);
  bindContact(j); bindSend(j);
  $("#btnSaveL").onclick = () => genLetter(j, { betreff: $("#lBetreff").value, anrede: $("#lAnrede").value, text: $("#lText").value });
  $("#btnRegen").onclick = () => { if (confirm(t("a.regenConfirm"))) genLetter(j, L.notiz ? { notiz: L.notiz } : {}); };
  $("#btnRegenNote").onclick = () => {
    const n = $("#noteRu").value.trim();
    if (confirm(t("a.regenConfirm"))) genLetter(j, n ? { notiz: n } : {});
  };
  $("#btnFolder").onclick = async () => { const r = await api(`/api/jobs/${j.id}/open-folder`, {}); if (!r.ok) toast(r.error); };
  if ($("#btnSent")) $("#btnSent").onclick = async () => {
    $("#btnSent").disabled = true;
    await setStatus(j.id, "beworben");
    $("#drawer").hidden = true; openId = null;  // карточка закрывается, вакансия переезжает в «Отправил»
    toast(t("a.sentToast", { c: j.company || j.title }));
    load();
  };
}

// Личная заметка кандидата «почему именно сюда»: из неё ИИ пишет первый абзац письма
function noteHtml(j, value, bare) {
  const top = (j.score || 0) >= 75;
  const field = `<textarea id="noteRu" rows="4" placeholder="${esc(t("a.notePh"))}">${esc(value)}</textarea>
    <div class="muted">${t("a.noteHint")}</div>`;
  if (bare) return field;
  return `<label class="lbl${top ? " notetop" : ""}">${top ? `<b>${t("a.noteTop")}</b><br>` : ""}${t("a.note")}${field}</label>`;
}

async function genLetter(j, body) {
  document.querySelectorAll("#apply button").forEach((b) => (b.disabled = true));
  $("#genMsg").textContent = body.text ? t("a.saving") : t("a.writing");
  const r = await api(`/api/jobs/${j.id}/anschreiben`, body);
  if (!r.ok) {
    $("#genMsg").textContent = r.error;
    document.querySelectorAll("#apply button").forEach((b) => (b.disabled = false));
    return;
  }
  openDetail(j.id);
  load();
}

// Ссылка на само письмо в Gmail: поиск по заголовку Message-ID в нужном аккаунте (authuser = подключённый адрес)
function gmailLink(m) {
  const id = (m.msg_id || "").trim();
  if (!/^<.+@.+>$/.test(id)) return "";
  const user = status?.mail_address ? `?authuser=${encodeURIComponent(status.mail_address)}` : "";
  return `https://mail.google.com/mail/${user}#search/${encodeURIComponent("rfc822msgid:" + id.slice(1, -1))}`;
}

async function renderInbox() {
  const box = $("#inbox");
  if (!status?.mails_unseen) { box.hidden = true; return; }
  const mails = await api("/api/mails");
  box.hidden = !mails.length;
  box.innerHTML = `<h3>${t("inbox.title", { n: mails.length })}
      <button class="small neutral" id="btnSeenAll" style="float:right">${t("inbox.allRead")}</button></h3>
    ${mails.map((m) => `<div class="mailitem">
      <span class="badge ${esc(m.typ)}">${esc(mailType(m.typ))}</span>
      <span class="t">${esc(m.company || m.sender)}</span>${m.title ? ` — ${esc(m.title)}` : t("inbox.unlinked")}
      <div>${esc(m.summary_ru || m.subject)}</div>
      ${m.termin ? `<div><b>${esc(t("inbox.termin", { t: m.termin }))}</b></div>` : ""}
      ${m.handlung_ru ? `<div class="muted">${esc(t("inbox.todo", { t: m.handlung_ru }))}</div>` : ""}
      <div class="row">${gmailLink(m) ? `<a class="btnlink" href="${esc(gmailLink(m))}" target="_blank" rel="noopener">${t("inbox.gmail")}</a>` : ""}
        ${m.job_id ? `<button class="small" data-openjob="${m.job_id}">${t("inbox.open")}</button>` : ""}
        <button class="small neutral" data-seen="${esc(m.msg_id)}">${t("inbox.ok")}</button>
        <span class="muted">${esc((m.received_at || "").slice(0, 16).replace("T", " "))}${m.folder && /spam|junk/i.test(m.folder) ? t("inbox.spam") : ""}</span></div>
    </div>`).join("")}`;
  $("#btnSeenAll").onclick = async () => { await api("/api/mails/seen", { all: true }); poll(); };
}

function fillCategories() {
  const cat = $("#fCat"), cur = cat.value;
  while (cat.options.length > 2) cat.remove(2);  // 0 — все, 1 — основной поиск без плана Б
  Object.keys(status?.categories || {}).forEach((k) => cat.add(new Option(catLabel(k), k)));
  cat.value = cur;
}

let wizardShown = false;
async function poll() {
  status = await api("/api/status");
  const p = status.progress;
  $("#keyWarn").hidden = true;  // ключ ИИ вводится в мастере настройки (static/setup.js)
  if (typeof openSetup === "function" && (!status.setup_done || !status.has_key) && !wizardShown) { wizardShown = true; openSetup(status.setup_done ? 1 : undefined); }
  $("#btnCollect").disabled = p.running;
  $("#btnScore").hidden = !status.unscored || !status.has_key || p.running;
  $("#btnScore").textContent = t("btn.score", { n: status.unscored });
  $("#progress").hidden = !p.running;
  if (p.running) {
    $("#barFill").style.width = p.total ? `${Math.round(p.done / p.total * 100)}%` : "0";
    $("#progText").textContent = `${p.stage}: ${p.done}/${p.total} — ${p.detail}`;
  }
  renderInbox();
  const lr = status.last_run;
  $("#lastRun").textContent = lr?.finished_at ? t("updated", { t: lr.finished_at.replace("T", " ").slice(0, 16) }) : "";
  if ($("#fCat").options.length === 1) fillCategories();
  if (p.running && Date.now() - lastLoad > 20000 && $("#drawer").hidden) load();  // новые вакансии по мере появления, но не дёргаем список постоянно
  else if (wasRunning) { load(); if (tab === "stats") renderStats(); }
  wasRunning = p.running;
  schedulePoll(p.running ? 2500 : 15000);
}
function schedulePoll(ms) { clearTimeout(pollTimer); pollTimer = setTimeout(poll, ms); }

async function setLang(lang) {
  LANG = lang;
  try { localStorage.setItem("lang", lang); } catch (e) { /* не страшно — просто не запомнится */ }
  applyStatic();
  fillCategories();
  await api("/api/settings", { ui_lang: lang });  // новые оценки ИИ будут на этом языке
  render();
  if (status) { poll(); }
  if (!$("#drawer").hidden && openId) openDetail(openId);
}

document.addEventListener("click", async (e) => {
  const lb = e.target.closest(".lang button");
  if (lb) return setLang(lb.dataset.lang);
  const tb = e.target.closest(".tabs button");
  if (tb) {
    tab = tb.dataset.tab;
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === tb));
    document.querySelectorAll("main > section").forEach((s) => (s.hidden = s.id !== `tab-${tab}`));
    return render();
  }
  if (e.target.closest("[data-close]")) { $("#drawer").hidden = true; openId = null; return load(); }
  const oj = e.target.closest("[data-openjob]");
  if (oj) return openDetail(+oj.dataset.openjob);
  const sn = e.target.closest("[data-seen]");
  if (sn) { await api("/api/mails/seen", { msg_id: sn.dataset.seen }); return poll(); }
  const set = e.target.closest("[data-set]");
  if (set) { e.stopPropagation(); return setStatus(+set.closest("[data-id]").dataset.id, set.dataset.set); }
  const na = e.target.closest("[data-noanswer]");
  if (na) {
    e.stopPropagation();
    if (!confirm(t("rem.closeConfirm"))) return;
    const id = +na.closest("[data-id]").dataset.id;
    await api(`/api/jobs/${id}`, { status: "archiv", archiv_grund: "keine_antwort" });
    if (openId === id) { $("#drawer").hidden = true; openId = null; }
    return load();
  }
  const rm = e.target.closest("[data-remmanual]");
  if (rm) {
    e.stopPropagation();
    const r = await api(`/api/jobs/${rm.closest("[data-id]").dataset.id}/remind`, { manual: true });
    if (!r.ok) return toast(r.error);
    return load();
  }
  const rs = e.target.closest("[data-restore]");
  if (rs) { await api(`/api/jobs/${rs.closest("[data-id]").dataset.id}`, { restore: true }); await load(); return renderFiltered(); }
  if (e.target.closest("[data-stop]")) return;
  const c = e.target.closest(".card, .mini");
  if (c) openDetail(+c.dataset.id);
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { $("#drawer").hidden = true; openId = null; } });
["#fSrc", "#fCat", "#fScore", "#fRemote", "#fText", "#fSort", "#fCompany", "#fNeedText", "#fToday"].forEach((s) => $(s).addEventListener("input", renderNeu));
["#bText", "#bSort", "#bOverdue"].forEach((s) => $(s).addEventListener("input", renderBoard));
$("#btnSetup").onclick = () => openSetup();
$("#btnAlerts").onclick = () => openSetup(9, true);
$("#btnCollect").onclick = async () => { await api("/api/collect", {}); schedulePoll(300); };
$("#btnKey").onclick = async () => {
  const r = await api("/api/settings", { openai_key: $("#keyInput").value });
  $("#keyMsg").textContent = r.ok ? t("key.saved") : r.error;
  if (r.ok) { $("#keyInput").value = ""; schedulePoll(300); }
};
$("#btnMail").onclick = async () => {
  $("#mailMsg").textContent = t("mailbox.checking");
  const r = await api("/api/settings", { mail_address: $("#mailAddr").value, mail_password: $("#mailPwd").value });
  $("#mailMsg").textContent = r.ok ? t("mailbox.connected") : r.error;
  $("#mailMsg").style.color = r.ok ? "" : "var(--bad)";
  if (r.ok) { $("#mailPwd").value = ""; schedulePoll(3000); }
};
$("#btnMailCheck").onclick = async () => {
  const r = await api("/api/mail/check", {});
  $("#mailMsg").style.color = "";
  $("#mailMsg").textContent = r.started ? t("mailbox.started") : t("mailbox.busy");
  schedulePoll(20000);
};
$("#btnAdd").onclick = () => {
  openId = null;
  $("#detail").innerHTML = `<h2>${t("m.title")}</h2>
    <p class="muted">${t("m.hint")}</p>
    <label class="lbl">${t("m.jobTitle")}<input id="mTitle" placeholder="AI Product Engineer (m/w/d)"></label>
    <label class="lbl">${t("m.company")}<input id="mCompany" placeholder="BAYARD GmbH"></label>
    <label class="lbl">${t("m.city")}<input id="mLoc" placeholder="50678 Köln"></label>
    <label class="lbl">${t("m.url")}<input id="mUrl" placeholder="https://..."></label>
    <label class="lbl">${t("m.via")}<select id="mViaSel"><option value="">${t("m.viaPick")}</option>${VIA_LIST.map(v => `<option>${esc(v)}</option>`).join("")}<option value="__other">${t("m.viaOther")}</option></select></label>
    <label class="lbl" id="mViaOtherBox" hidden>${t("m.viaOtherLbl")}<input id="mVia" placeholder="${esc(t("m.viaPh"))}"></label>
    <label class="lbl">${t("m.desc")}<textarea id="mDesc" rows="14"></textarea></label>
    <label class="lbl">${t("m.scale")}<select id="mScale"><option value="it">${t("m.scaleIt")}</option><option value="planb">${t("m.scalePlanb")}</option><option value="auto">${t("m.scaleAuto")}</option></select></label>
    <div class="row"><button id="btnAddSave">${t("m.save")}</button><span class="muted" id="addMsg"></span></div>`;
  $("#drawer").hidden = false;
  $("#mViaSel").onchange = () => { $("#mViaOtherBox").hidden = $("#mViaSel").value !== "__other"; };
  $("#mUrl").oninput = () => {  // по ссылке сами выбираем платформу, если ещё не выбрана
    const hit = VIA_DOMAINS.find(([re]) => re.test($("#mUrl").value));
    if (hit && !$("#mViaSel").value) $("#mViaSel").value = hit[1];
  };
  $("#btnAddSave").onclick = async () => {
    const sel = $("#mViaSel").value, via = sel === "__other" ? $("#mVia").value : sel;
    $("#btnAddSave").disabled = true; $("#addMsg").textContent = t("m.saving");
    const r = await api("/api/jobs/manual", { title: $("#mTitle").value, company: $("#mCompany").value, location: $("#mLoc").value,
      url: $("#mUrl").value, via, description: $("#mDesc").value, scale: $("#mScale").value });
    if (!r.ok) { $("#addMsg").textContent = r.error; $("#btnAddSave").disabled = false; return; }
    await load(); openDetail(r.id); toast(r.existing ? t("m.existsToast", { score: r.score ?? "—" }) : t("m.savedToast"), 8000);
  };
};
$("#btnSerp").onclick = async () => {
  const r = await api("/api/settings", { serpapi_key: $("#serpInput").value });
  $("#serpMsg").textContent = r.ok ? t("serp.saved") : r.error;
  $("#serpMsg").style.color = r.ok ? "" : "var(--bad)";
  if (r.ok) { $("#serpInput").value = ""; schedulePoll(300); }
};
$("#btnJooble").onclick = async () => {
  $("#joobleMsg").style.color = ""; $("#joobleMsg").textContent = t("adzuna.checking");
  const r = await api("/api/settings", { jooble_key: $("#joobleKey").value });
  $("#joobleMsg").textContent = r.ok ? t("jooble.saved", { n: r.found }) : r.error;
  $("#joobleMsg").style.color = r.ok ? "" : "var(--bad)";
  if (r.ok) { $("#joobleKey").value = ""; schedulePoll(300); }
};
$("#btnAdzuna").onclick = async () => {
  $("#adzunaMsg").style.color = ""; $("#adzunaMsg").textContent = t("adzuna.checking");
  const r = await api("/api/settings", { adzuna_id: $("#adzunaId").value, adzuna_key: $("#adzunaKey").value });
  $("#adzunaMsg").textContent = r.ok ? t("adzuna.saved", { n: r.found }) : r.error;
  $("#adzunaMsg").style.color = r.ok ? "" : "var(--bad)";
  if (r.ok) { $("#adzunaId").value = ""; $("#adzunaKey").value = ""; schedulePoll(300); }
};
$("#btnScore").onclick = async () => { await api("/api/score", {}); schedulePoll(300); };

applyStatic();
poll().then(() => { fillCategories(); load(); api("/api/settings", { ui_lang: LANG }); });
