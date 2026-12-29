"use strict";
// The browser only displays what the backend returns. Hiding a tab here is a convenience, not a security control.
const $ = (id) => document.getElementById(id);
const DEPARTMENTS = ["hr", "finance", "it", "operations", "legal"];
const TABS = {
  chat: ["Chat", ["Employee", "Manager", "Department Admin"]],
  documents: ["Documents", ["Employee", "Manager", "Department Admin"]],
  reviews: ["Reviews", ["Reviewer"]],
  monitoring: ["Monitoring", ["Auditor"]],
  audit: ["Audit log", ["Auditor"]],
};
const STATUS_CLASS = { "Answered": "answered", "Pending review": "pending", "Not in knowledge base": "missing", "Refused": "refused" };
let session = JSON.parse(sessionStorage.getItem("copilot") || "null");
let documents = [];
let updating = null;
const pending = new Map();

// Text is always inserted as text, never as HTML, so document content cannot run scripts.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

async function api(path, options = {}) {
  const headers = session ? { Authorization: `Bearer ${session.token}` } : {};
  if (options.json) { headers["Content-Type"] = "application/json"; options.body = JSON.stringify(options.json); }
  let res;
  try {
    res = await fetch(window.COPILOT_API + path, { method: options.method || "GET", headers, body: options.body });
  } catch {
    throw new Error("The server cannot be reached. Check that the backend is running.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && session) signOut();
    throw new Error(data.error ? data.error.message : `The request failed (${res.status}).`);
  }
  return data;
}

function table(target, heads, rows, empty) {
  const body = rows.length
    ? rows.map((r) => el("tr", {}, ...r.map((c) => el("td", {}, c instanceof Node ? c : String(c ?? "")))))
    : [el("tr", {}, el("td", { colSpan: heads.length, textContent: empty }))];
  $(target).replaceChildren(el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", { textContent: h })))), el("tbody", {}, ...body));
}

function openDialog(title, ...content) {
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren(...content);
  $("dialog").showModal();
}
$("dialog-close").onclick = () => $("dialog").close();

// ---------------------------------------------------------------- sign in
for (const [code, name] of [["ret", "Northwind Retail"], ["log", "Northwind Logistics"]]) {
  const group = el("optgroup", { label: name });
  for (const [role, label, deps] of [["employee", "Employee", DEPARTMENTS], ["manager", "Manager", DEPARTMENTS],
    ["admin", "Department Admin", DEPARTMENTS], ["reviewer", "Reviewer", ["hr", "legal", "finance"]], ["auditor", "Auditor", ["hr", "legal", "finance"]]]) {
    for (const d of deps) group.append(el("option", { value: `${code}.${d}.${role}`, textContent: `${code}.${d}.${role} (${label})` }));
  }
  $("demo-account").append(group);
}
$("demo-account").onchange = (e) => { $("user-id").value = e.target.value; $("password").focus(); };

$("login-form").onsubmit = async (e) => {
  e.preventDefault();
  $("login-error").textContent = "";
  try {
    const data = await api("/auth/login", { method: "POST", json: { user_id: $("user-id").value.trim(), password: $("password").value } });
    session = { token: data.access_token, user: data.user };
    sessionStorage.setItem("copilot", JSON.stringify(session));
    $("password").value = "";
    start();
  } catch (err) { $("login-error").textContent = err.message; }
};

function signOut() {
  session = null; updating = null; pending.clear();
  sessionStorage.removeItem("copilot");
  $("messages").replaceChildren();
  $("app-view").hidden = true; $("login-view").hidden = false;
}
$("sign-out").onclick = signOut;

function start() {
  const u = session.user;
  $("login-view").hidden = true; $("app-view").hidden = false;
  $("who").textContent = `${u.name}, ${u.role}, ${u.department}, ${u.company}`;
  const tabs = Object.entries(TABS).filter(([, [, roles]]) => roles.includes(u.role));
  $("tabs").replaceChildren(...tabs.map(([id, [label]]) => el("button", { id: `tab-${id}`, textContent: label, onclick: () => show(id) })));
  $("upload-form").hidden = u.role !== "Department Admin";
  resetUpload(); $("doc-message").textContent = ""; $("review-message").textContent = "";
  show(u.role === "Reviewer" ? "reviews" : u.role === "Auditor" ? "monitoring" : "chat");
}

function show(id) {
  for (const key of Object.keys(TABS)) {
    $(key).hidden = key !== id;
    const tab = $(`tab-${key}`);
    if (tab) { if (key === id) tab.setAttribute("aria-current", "page"); else tab.removeAttribute("aria-current"); }
  }
  ({ chat: loadHistory, documents: loadDocuments, reviews: loadReviews, monitoring: loadMonitoring, audit: loadAudit })[id]();
}

// ---------------------------------------------------------------- chat
function showCitation(c) {
  openDialog(c.title, el("p", {}, el("strong", { textContent: "Section: " }), c.section), el("p", {}, el("strong", { textContent: "Version: " }), c.version),
    el("p", {}, el("strong", { textContent: "Document ID: " }), c.doc_id), el("pre", { textContent: c.excerpt }));
}

function answerText(text, citations) {
  const p = el("p");
  for (const part of text.split(/(\[\d+\])/)) {
    const c = citations.find((x) => `[${x.number}]` === part);
    p.append(c ? el("button", { className: "cite", type: "button", textContent: c.number, title: `${c.title}, ${c.section}, version ${c.version}`, onclick: () => showCitation(c) }) : part);
  }
  return p;
}

function feedbackBar(item) {
  const bar = el("div", { className: "feedback" });
  const note = el("span");
  const comment = el("input", { placeholder: "Optional comment", maxLength: 1000, ariaLabel: "Feedback comment" });
  let rating = item.rating;
  const buttons = ["helpful", "not helpful"].map((value) => el("button", {
    type: "button", textContent: value === "helpful" ? "Helpful" : "Not helpful",
    onclick: () => { rating = value; mark(); note.textContent = ""; send.disabled = false; },
  }));
  const mark = () => buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(rating === ["helpful", "not helpful"][i])));
  const send = el("button", { type: "button", textContent: "Send feedback", disabled: !rating, onclick: async () => {
    send.disabled = true;
    try {
      const res = await api("/feedback", { method: "POST", json: { request_id: item.request_id, rating, comment: comment.value.trim() || null } });
      note.textContent = res.message;
    } catch (err) { note.textContent = err.message; send.disabled = false; }
  } });
  mark();
  if (item.rating) { note.textContent = "Feedback recorded."; }
  bar.append(...buttons, comment, send, note);
  return bar;
}

function fillAnswer(box, item) {
  const parts = [el("div", { className: "speaker" }, "Copilot", el("span", { className: `status ${STATUS_CLASS[item.status]}`, textContent: item.status })),
    answerText(item.answer, item.citations)];
  if (item.citations.length) {
    parts.push(el("div", { className: "sources" }, ...item.citations.map((c) => el("button", { type: "button",
      textContent: `[${c.number}] ${c.title}, ${c.section}, version ${c.version}`, onclick: () => showCitation(c) }))));
  }
  if (item.status === "Pending review") pending.set(item.request_id, box);
  else { pending.delete(item.request_id); parts.push(feedbackBar(item)); }
  parts.push(el("div", { className: "request-id", textContent: `Request ID ${item.request_id}` }));
  box.replaceChildren(...parts);
}

function addUserMessage(text) { $("messages").append(el("div", { className: "message user" }, el("p", { textContent: text }))); }
function addAssistantBox() { const box = el("div", { className: "message assistant" }); $("messages").append(box); return box; }
function toEnd() { window.scrollTo({ top: document.body.scrollHeight }); }

async function loadHistory() {
  try {
    const data = await api("/chat");
    $("messages").replaceChildren(); pending.clear();
    if (!data.items.length) $("messages").append(el("p", { className: "muted", textContent: "Ask your first question below. Every answer names its document, section and version." }));
    for (const item of data.items) { addUserMessage(item.question); fillAnswer(addAssistantBox(), item); }
    toEnd();
  } catch (err) { $("messages").replaceChildren(el("p", { className: "error", textContent: err.message })); }
}

$("chat-form").onsubmit = async (e) => {
  e.preventDefault();
  const question = $("question").value.trim();
  if (question.length < 3) return;
  const button = e.submitter || $("chat-form").querySelector("button");
  $("messages").querySelector(":scope > .muted")?.remove();
  addUserMessage(question);
  const box = addAssistantBox();
  box.append(el("p", { textContent: "Searching your documents and checking the answer..." }));
  $("question").value = ""; button.disabled = true; toEnd();
  try { fillAnswer(box, await api("/chat", { method: "POST", json: { question } })); }
  catch (err) {
    box.replaceChildren(el("div", { className: "speaker" }, "Copilot", el("span", { className: "status failed", textContent: "Error" })), el("p", { className: "error", textContent: err.message }));
  } finally { button.disabled = false; toEnd(); }
};
$("question").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!$("chat-form").querySelector("button").disabled) $("chat-form").requestSubmit(); } };

setInterval(async () => {
  if (!session || $("chat").hidden) return;
  for (const [id, box] of [...pending]) {
    try { const item = await api(`/chat/${id}`); if (item.status !== "Pending review") fillAnswer(box, item); } catch { /* tried again next time */ }
  }
}, 5000);

// ---------------------------------------------------------------- documents
function resetUpload() {
  updating = null; $("upload-form").reset(); $("upload-heading").textContent = "Upload a document";
  $("upload-button").textContent = "Upload"; $("cancel-update").hidden = true;
}
$("cancel-update").onclick = resetUpload;

async function loadDocuments() {
  try { documents = (await api("/documents")).items; renderDocuments(); } catch (err) { $("doc-message").textContent = err.message; }
}
$("doc-search").oninput = renderDocuments;

function renderDocuments() {
  const admin = session.user.role === "Department Admin", find = $("doc-search").value.toLowerCase();
  const rows = documents.filter((d) => d.title.toLowerCase().includes(find)).sort((a, b) => b.can_manage - a.can_manage);
  table("doc-table", ["Title", "Department", "Access level", "Version", "Effective from", "Format", "Document ID", ...(admin ? ["Actions"] : [])],
    rows.map((d) => [d.title, d.department, d.access_level, d.version, d.effective_from, d.format, d.doc_id,
      ...(admin ? [d.can_manage ? el("span", {}, el("button", { textContent: "Update", onclick: () => beginUpdate(d) }),
        el("button", { className: "danger", textContent: "Delete", onclick: () => removeDocument(d) })) : ""] : [])]), "No documents found.");
}

function beginUpdate(d) {
  resetUpload(); updating = d;
  $("upload-heading").textContent = `Update ${d.title} (${d.doc_id}, now version ${d.version})`;
  $("doc-title").value = d.title; $("doc-access").value = d.access_level;
  $("upload-button").textContent = "Save new version"; $("cancel-update").hidden = false; window.scrollTo({ top: 0 });
}

async function removeDocument(d) {
  if (!confirm(`Delete "${d.title}" and all of its content from the copilot?`)) return;
  try {
    const r = await api(`/documents/${d.doc_id}`, { method: "DELETE" });
    $("doc-message").textContent = `Deleted ${r.title}. ${r.chunks} chunks were removed from the vector store.`;
  } catch (err) { $("doc-message").textContent = err.message; }
  loadDocuments();
}

$("upload-form").onsubmit = async (e) => {
  e.preventDefault();
  const form = new FormData();
  form.append("file", $("doc-file").files[0]); form.append("title", $("doc-title").value); form.append("access_level", $("doc-access").value);
  if ($("doc-date").value) form.append("effective_from", $("doc-date").value);
  if (!updating) form.append("department", session.user.department);
  $("upload-button").disabled = true; $("doc-message").textContent = "Reading, chunking and embedding the document...";
  try {
    const r = await api(updating ? `/documents/${updating.doc_id}` : "/documents", { method: updating ? "PUT" : "POST", body: form });
    const label = { created: "Uploaded", updated: "Updated", unchanged: "No change in" }[r.result];
    $("doc-message").textContent = `${label} ${r.title}, version ${r.version}. ${r.chunks} chunks, ${r.embeddings_created} new embeddings.`;
    resetUpload(); await loadDocuments();
  } catch (err) { $("doc-message").textContent = err.message; } finally { $("upload-button").disabled = false; }
};

// ---------------------------------------------------------------- reviews
async function loadReviews() {
  try {
    const { items } = await api("/reviews");
    $("review-list").replaceChildren(...(items.length ? items.map(reviewCard) : [el("p", { textContent: "The review queue is empty." })]));
  } catch (err) { $("review-message").textContent = err.message; }
}

function reviewCard(r) {
  const text = el("textarea", { rows: 4, value: r.draft_answer });
  const decide = async (decision) => {
    try {
      const res = await api(`/reviews/${r.review_id}`, { method: "POST", json: { decision, final_answer: decision === "edit" ? text.value : null } });
      $("review-message").textContent = `${res.decision}. The person who asked can now see the result.`;
      loadReviews();
    } catch (err) { $("review-message").textContent = err.message; }
  };
  const facts = [["Question", r.question], ["Asked by", r.asked_by], ["Reason", r.reason],
    ["Sources", r.citations.map((c) => `[${c.number}] ${c.title}, ${c.section}, version ${c.version}`).join("; ") || "None"]];
  return el("article", { className: "card review" },
    el("dl", {}, ...facts.flatMap(([k, v]) => [el("dt", { textContent: k }), el("dd", { textContent: v })])),
    el("label", {}, "Draft answer (change the text here before Edit and approve)", text),
    el("div", { className: "actions" }, el("button", { className: "primary", textContent: "Approve", onclick: () => decide("approve") }),
      el("button", { textContent: "Edit and approve", onclick: () => decide("edit") }),
      el("button", { className: "danger", textContent: "Reject", onclick: () => decide("reject") })));
}

// ---------------------------------------------------------------- monitoring and audit
const show2 = (v, f) => (v === null || v === undefined ? "No data" : f(v));

async function loadMonitoring() {
  try {
    const d = await api("/monitoring"), m = d.metrics;
    $("monitoring-title").textContent = `Monitoring: ${d.company}`;
    const s = m.status_counts;
    const tiles = [
      ["Request volume", m.request_volume, `${s["Answered"]} answered, ${s["Refused"]} refused`],
      ["95th-percentile latency", show2(m.p95_latency_ms, (v) => `${(v / 1000).toFixed(1)} s`), "Question to stored answer"],
      ["Cost per answer", show2(m.cost_per_answer_usd, (v) => `$${v.toFixed(5)}`), "Estimate at hosted-model prices"],
      ["Error rate", show2(m.error_rate, (v) => `${(v * 100).toFixed(1)}%`), `${s["Error"]} failed requests`],
      ["Low-confidence retrievals", m.low_confidence_retrievals, "Best match below the threshold"],
      ["Review queue size", m.review_queue_size, "Waiting for a decision"],
      ["Feedback ratio", show2(m.feedback_ratio, (v) => `${Math.round(v * 100)}% helpful`), `${m.feedback_helpful} helpful, ${m.feedback_not_helpful} not helpful`],
      ["Blocked attacks", m.blocked_attacks, "Injection, role and company attempts"]];
    $("metrics").replaceChildren(...tiles.map(([k, v, note]) => el("dl", { className: "metric", style: "margin:0" }, el("dt", { textContent: k }), el("dd", { textContent: v }), el("small", { textContent: note }))));
    table("negative-table", ["Time (IST)", "User", "Question", "Comment", "Request ID"], d.negative_feedback.map((f) => [time(f.created_at), f.user_id, f.question, f.comment, traceButton(f.request_id)]), "No negative feedback with a comment.");
    table("security-table", ["Time (IST)", "User", "Type", "Detail"], d.security_events.map((x) => [time(x.timestamp), x.user_id, x.kind.replaceAll("_", " "), x.detail]), "No attacks recorded.");
    table("request-table", ["Request ID", "Time (IST)", "User", "Role", "Question", "Category", "Status", "Top score", "Tokens", "Latency", "Validation"],
      d.recent_requests.map((r) => [traceButton(r.request_id), time(r.created_at), r.user_id, r.role, r.question, (r.category || "").replaceAll("_", " "), r.status,
        r.scores.length ? Math.max(...r.scores).toFixed(2) : "", (r.tokens_in || 0) + (r.tokens_out || 0), `${(r.latency_ms / 1000).toFixed(1)} s`, r.validation]), "No requests yet.");
  } catch (err) { $("metrics").replaceChildren(el("p", { className: "error", textContent: err.message })); }
}
$("refresh-monitoring").onclick = loadMonitoring;
const time = (t) => t.slice(0, 19).replace("T", " ");
const traceButton = (id) => el("button", { textContent: id, onclick: async () => {
  try { openDialog(`Trace of ${id}`, el("pre", { textContent: JSON.stringify((await api(`/monitoring/requests/${id}`)).trace, null, 2) })); } catch (err) { alert(err.message); }
} });

async function loadAudit() {
  try {
    const { items } = await api("/audit?limit=200");
    table("audit-table", ["Time (IST)", "User", "Role", "Action", "Target", "Before", "After", "Reason", "Request ID"],
      items.map((a) => [time(a.timestamp), a.user_id, a.role, a.action, a.target, a.before, a.after, a.reason, a.request_id]), "The audit log is empty.");
  } catch (err) { table("audit-table", ["Audit log"], [], err.message); }
}

if (session) start();