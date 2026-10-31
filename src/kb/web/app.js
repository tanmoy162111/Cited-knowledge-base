"use strict";
// All server text is inserted with textContent / text nodes, never parsed as HTML.
const $ = (id) => document.getElementById(id);
const form = $("ask-form"), box = $("question"), btn = $("ask-btn");
const thread = $("thread"), statusEl = $("status"), statusText = $("status-text");
let maxChars = 500, askCount = 0;

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else n.setAttribute(k, v);
  }
  for (const kid of kids) if (kid) n.append(kid);
  return n;
}

async function loadCollection() {
  const target = $("collection");
  try {
    const r = await fetch("/api/collection");
    const c = await r.json();
    maxChars = c.max_question_chars || 500;
    box.maxLength = maxChars;
    updateCount();
    const doc = c.documents[0];
    const meta = el("ul", { class: "coll-meta" });
    if (c.chunks) meta.append(el("li", { class: "pill", text: `${c.chunks} searchable passages` }));
    if (doc) meta.append(el("li", { class: "pill", text: doc.publisher }));
    if (doc) meta.append(el("li", { class: "pill", text: `Retrieved ${doc.retrieved}` }));
    if (c.model) {
      meta.append(el("li", { class: c.model.test_mode ? "pill test" : "pill",
        text: c.model.test_mode ? "TEST MODE — not a real language model" : `Model: ${c.model.name} (${c.model.provider})` }));
    }
    target.replaceChildren(
      el("h3", { text: c.name }),
      el("p", { class: "muted", text: c.description }),
      meta,
      doc ? el("details", {}, el("summary", { text: "Source and licence" }),
        el("p", { text: doc.title + ". " + doc.licence }),
        el("a", { href: doc.source_url, target: "_blank", rel: "noopener noreferrer", text: "Official publication page" })) : null,
    );
    $("foot-source").textContent = doc ? `Source: ${doc.title}, ${doc.publisher}.` : "";
    const ex = $("examples");
    ex.replaceChildren(...c.examples.map((q) => {
      const b = el("button", { type: "button", class: "chip", text: q });
      b.addEventListener("click", () => { box.value = q; updateCount(); box.focus(); });
      return el("li", {}, b);
    }));
    if (c.setup_problem) showBanner(c.setup_problem);
  } catch (e) {
    target.replaceChildren(el("p", { class: "muted", text: "Could not load collection details. Is the server running?" }));
  }
}

function showBanner(msg) { const b = $("setup-banner"); b.textContent = "Setup needed: " + msg; b.hidden = false; }
function updateCount() { $("q-count").textContent = `${box.value.length} / ${maxChars}`; }
box.addEventListener("input", updateCount);
box.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
});

function renderAnswerText(text, uid) {
  const p = el("p", { class: "answer" });
  const parts = text.split(/(\[\d+\])/g);
  for (const part of parts) {
    const m = /^\[(\d+)\]$/.exec(part);
    if (m) {
      const a = el("a", { class: "cite-ref", href: `#src-${uid}-${m[1]}`, "aria-label": `Source ${m[1]}`, text: m[1] });
      a.addEventListener("click", (ev) => { ev.preventDefault(); focusSource(`src-${uid}-${m[1]}`); });
      p.append(a);
    } else if (part) p.append(document.createTextNode(part));
  }
  return p;
}

function focusSource(id) {
  const s = document.getElementById(id);
  if (!s) return;
  s.scrollIntoView({ behavior: "smooth", block: "center" });
  s.classList.add("flash"); s.setAttribute("tabindex", "-1"); s.focus({ preventScroll: true });
  setTimeout(() => s.classList.remove("flash"), 1800);
}

function highlight(passage, quote) {
  const frag = document.createDocumentFragment();
  const i = passage.toLowerCase().indexOf(quote.toLowerCase());
  if (i < 0) { frag.append(document.createTextNode(passage)); return frag; }
  frag.append(document.createTextNode(passage.slice(0, i)), el("mark", { text: passage.slice(i, i + quote.length) }), document.createTextNode(passage.slice(i + quote.length)));
  return frag;
}

function sourceCard(c, uid) {
  const card = el("div", { class: "source", id: `src-${uid}-${c.n}` });
  card.append(
    el("div", { class: "source-head" },
      el("span", { class: "source-num", text: String(c.n) }),
      el("span", { class: "source-doc", text: c.doc_title }),
      el("span", { class: "source-page", text: `page ${c.page_label}` }),
      el("span", { class: "source-section", text: c.section })),
    el("blockquote", { class: "quote", text: `“${c.quote}”` }),
  );
  const d = el("details", {}, el("summary", { text: "Show full passage" }), el("p", { class: "passage" }, highlight(c.passage, c.quote)));
  card.append(d);
  if (c.link) card.append(el("a", { class: "open", href: c.link, target: "_blank", rel: "noopener noreferrer", text: `Open the original PDF (PDF page ${c.pdf_page}; large file) ↗` }));
  return card;
}

function relatedBlock(items) {
  if (!items || !items.length) return null;
  const ul = el("ul");
  for (const r of items) ul.append(el("li", { text: `${r.doc_title}, page ${r.page_label} (${r.section}): “${r.snippet}…”` }));
  return el("details", { class: "related" }, el("summary", { text: "Closest passages searched (not used as an answer)" }), ul);
}

function metaLine(r) {
  const bits = [];
  if (r.model) bits.push(r.test_mode ? "test mode" : `${r.model}`);
  if (r.latency_s) bits.push(`${r.latency_s.toFixed(1)} s`);
  return bits.length ? el("p", { class: "meta", text: bits.join(" · ") }) : null;
}

function renderResult(question, r) {
  const uid = ++askCount;
  const card = el("article", { class: "card " + (r.status === "answered" ? "answered" : r.status === "refused" ? "refused" : "error") });
  card.append(el("p", { class: "q", text: question }));
  if (r.status === "answered") {
    card.append(el("div", { class: "verdict ok", text: "✓ Answer found in the documents" }), renderAnswerText(r.answer, uid));
    card.append(el("p", { class: "sources-h", text: `Sources (${r.citations.length})` }));
    for (const c of r.citations) card.append(sourceCard(c, uid));
    card.append(el("p", { class: "verify", text: "Quoted text was matched against the source passage automatically. Please confirm important details in the original document." }));
  } else if (r.status === "refused") {
    card.append(el("div", { class: "verdict no", text: "Not found in these documents" }), el("p", { class: "reason", text: r.message }));
    card.append(el("p", { class: "verify", text: "Sourcebook declines rather than guess. Try rewording, or ask about a topic covered by the indexed chapters." }));
    const rel = relatedBlock(r.related); if (rel) card.append(rel);
  } else {
    card.setAttribute("role", "alert");
    card.append(el("div", { class: "verdict bad", text: "Something went wrong" }), el("p", { class: "reason", text: r.message || "The request failed." }));
  }
  const m = metaLine(r); if (m) card.append(m);
  const again = el("button", { type: "button", class: "btn-link", text: "Ask a follow-up question" });
  again.addEventListener("click", () => { box.focus(); box.select(); window.scrollTo({ top: 0, behavior: "smooth" }); });
  card.append(el("div", { class: "followup" }, again));
  thread.prepend(card);
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = box.value.trim();
  const err = $("form-error");
  if (q.length < 3) { err.textContent = "Please enter a question (at least 3 characters)."; err.hidden = false; box.focus(); return; }
  err.hidden = true;
  btn.disabled = true; btn.setAttribute("aria-busy", "true");
  statusText.textContent = "Searching the documents and checking the sources… this can take up to a minute with a local model.";
  statusEl.hidden = false;
  try {
    const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }) });
    let data;
    try { data = await r.json(); } catch { data = { status: "error", message: "The server sent an unreadable reply." }; }
    if (r.status === 400) { err.textContent = data.message; err.hidden = false; box.focus(); return; }
    renderResult(q, data);
    if (data.status !== "error") { box.value = ""; updateCount(); }
  } catch {
    renderResult(q, { status: "error", message: "Could not reach the server. Check your connection and try again." });
  } finally {
    btn.disabled = false; btn.removeAttribute("aria-busy"); statusEl.hidden = true;
  }
});

loadCollection();
