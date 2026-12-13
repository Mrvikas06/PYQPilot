const state = {
  subjects: [],
  defaultSubjects: [],
  subjectId: null,
  activeView: "home",
  predictData: null,
  activePattern: null,
  activeMockId: null,
  activeMock: null,
  activeQuiz: null,
  missedQuestions: [],
  reviewData: null,
};

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    throw new Error(typeof data === "object" && data.error ? data.error : `Request failed (${res.status})`);
  }
  return data;
}

function flash(elId, msg, kind = "ok") {
  const el = document.getElementById(elId);
  if (!el) return;
  const cls = kind === "error" ? "notice notice-error" : kind === "ok" ? "notice notice-ok" : "notice";
  el.innerHTML = msg ? `<div class="${cls}">${esc(msg)}</div>` : "";
}

function switchView(view) {
  state.activeView = view;
  document.querySelectorAll(".view").forEach((s) => s.classList.toggle("active", s.id === `view-${view}`));
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  if (view === "home") loadOverview();
  if (view === "upload") loadPapers();
  if (view === "review") loadReviewPapers();
  if (view === "predict") loadPredict();
  if (view === "mock") loadMockView();
  if (view === "learn") loadLearnView();
  if (view === "quiz") loadQuizView();
}

function syncSubjectSelects() {
  const globalSel = document.getElementById("global-subject");
  if (!state.subjects.length) {
    globalSel.innerHTML = `<option value="">No subjects yet</option>`;
  } else {
    if (!state.subjectId || !state.subjects.some((s) => s.id === state.subjectId)) {
      state.subjectId = state.subjects[0].id;
    }
    globalSel.innerHTML = state.subjects
      .map((s) => `<option value="${s.id}" ${s.id === state.subjectId ? "selected" : ""}>${esc(s.code)} — ${esc(s.name)} (${esc(s.university)} · ${s.semester})</option>`)
      .join("");
  }

  const upSel = document.getElementById("up-subject");
  const combined = [...state.subjects];
  if (!combined.length) {
    upSel.innerHTML = `<option value="MATH" data-name="Mathematics" data-univ="General" data-sem="1">Add a subject on Home first (or upload as MATH)</option>`;
  } else {
    upSel.innerHTML = combined
      .map((s) => `<option value="${esc(s.code)}" data-name="${esc(s.name)}" data-univ="${esc(s.university)}" data-sem="${s.semester}">${esc(s.code)} — ${esc(s.name)} (${esc(s.university)} · ${s.semester})</option>`)
      .join("");
    const first = combined.find((s) => s.id === state.subjectId) || combined[0];
    const upUniv = document.getElementById("up-univ");
    const upSem = document.getElementById("up-sem");
    if (upUniv && !upUniv.value) upUniv.value = first.university || "";
    if (upSem) upSem.value = first.semester || 1;
  }
}

async function loadOverview() {
  const data = await api("/api/overview");
  state.subjects = data.subjects;
  state.defaultSubjects = data.default_subjects;
  syncSubjectSelects();

  const dot = document.getElementById("ollama-dot");
  dot.classList.toggle("ok", !!data.ollama_ok);
  document.getElementById("ollama-status").textContent = data.ollama_message;
  document.getElementById("hero-eyebrow").textContent =
    "Every School · Every Class & Semester · Every Subject";

  const c = data.counts;
  const items = [
    ["Subjects", c.subjects],
    ["Papers", c.papers],
    ["Questions", c.questions],
    ["Notes", c.notes],
    ["Syllabus Topics", c.topics],
    ["Mock Papers", c.mocks],
    ["Quiz Attempts", c.attempts],
    ["Revision Tasks", c.tasks],
  ];
  document.getElementById("home-metrics").innerHTML = items
    .map(([label, val]) => `<div class="card-cream-soft"><div class="stat-num">${val}</div><div class="stat-label">${esc(label)}</div></div>`)
    .join("");
}

async function loadPapers() {
  const data = await api("/api/papers");
  const wrap = document.getElementById("papers-table");
  if (!data.papers.length) {
    wrap.innerHTML = `<div class="notice">No papers uploaded yet. Select a subject above and upload 3–5 past PDFs.</div>`;
    return;
  }
  wrap.innerHTML = `<table><thead><tr><th>ID</th><th>File</th><th>Year</th><th>Session</th><th>OCR</th><th>Status</th></tr></thead><tbody>${
    data.papers.map((p) => `<tr>
      <td>#${p.id}</td><td>${esc(p.file_name)}</td><td>${p.year || "—"}</td>
      <td>${esc(p.exam_session || "—")}</td>
      <td>${p.ocr_used ? '<span class="badge badge-cream">OCR</span>' : "PDF text"}</td>
      <td><span class="badge ${p.status === "reviewed" ? "badge-orange" : "badge-cream"}">${esc(p.status)}</span></td>
    </tr>`).join("")
  }</tbody></table>`;
}

async function loadReviewPapers() {
  const data = await api("/api/papers");
  const sel = document.getElementById("rev-paper");
  const area = document.getElementById("review-area");
  if (!data.papers.length) {
    sel.innerHTML = "";
    area.innerHTML = `<div class="notice">No papers found yet. Upload a PDF on the Upload tab first.</div>`;
    return;
  }
  sel.innerHTML = data.papers
    .map((p) => `<option value="${p.id}">#${p.id} — ${esc(p.file_name)} (${p.year || "Unknown"}) [${esc(p.status)}]</option>`)
    .join("");
  await loadReviewQuestions(Number(sel.value));
}

async function loadReviewQuestions(paperId) {
  const data = await api(`/api/papers/${paperId}/questions`);
  state.reviewData = data;
  const area = document.getElementById("review-area");
  if (!data.questions.length) {
    area.innerHTML = `<div class="notice">No questions extracted for this paper yet.</div>`;
    return;
  }
  const topicOpts = (selectedId) =>
    `<option value="">(Unmatched)</option>` +
    data.topics.map((t) => `<option value="${t.id}" ${t.id === selectedId ? "selected" : ""}>Unit ${t.unit_number}: ${esc(t.name)}</option>`).join("");

  area.innerHTML = `<div class="card table-wrap">
    <table><thead><tr><th>No.</th><th>Question</th><th>Marks</th><th>Year</th><th>Type</th><th>Topic</th></tr></thead>
    <tbody id="rev-tbody">${data.questions.map((q) => `<tr data-qid="${q.id}">
      <td style="width:72px;"><input class="input rev-num" value="${esc(q.question_number)}" style="height:36px;" /></td>
      <td><textarea class="textarea rev-text" style="min-height:56px;">${esc(q.question_text)}</textarea></td>
      <td style="width:88px;"><input type="number" class="input rev-marks" value="${q.marks}" style="height:36px;" /></td>
      <td style="width:92px;"><input type="number" class="input rev-year" value="${q.year || ""}" style="height:36px;" /></td>
      <td style="width:128px;"><select class="select rev-type" style="height:36px;">
        ${["short", "long", "mcq", "numerical", "unknown"].map((t) => `<option value="${t}" ${q.question_type === t ? "selected" : ""}>${t}</option>`).join("")}
      </select></td>
      <td style="width:200px;"><select class="select rev-topic" data-qid="${q.id}" style="height:36px;">${topicOpts(q.topic_id)}</select></td>
    </tr>`).join("")}</tbody></table>
    <div style="margin-top:16px;" class="btn-row">
      <button id="btn-save-reviewed" class="btn btn-primary">Save Reviewed Questions</button>
      <span id="rev-msg"></span>
    </div>
  </div>`;

  area.querySelectorAll(".rev-topic").forEach((sel) => {
    sel.addEventListener("change", async () => {
      await api(`/api/questions/${sel.dataset.qid}/topic`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic_id: sel.value || null }),
      });
    });
  });

  document.getElementById("btn-save-reviewed").addEventListener("click", async () => {
    const rows = Array.from(document.querySelectorAll("#rev-tbody tr")).map((tr) => ({
      question_number: tr.querySelector(".rev-num").value,
      question_text: tr.querySelector(".rev-text").value,
      marks: Number(tr.querySelector(".rev-marks").value || 0),
      year: tr.querySelector(".rev-year").value ? Number(tr.querySelector(".rev-year").value) : null,
      question_type: tr.querySelector(".rev-type").value,
    }));
    const res = await api(`/api/papers/${paperId}/questions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ questions: rows }),
    });
    document.getElementById("rev-msg").innerHTML = `<span class="badge badge-orange">Saved ${res.saved} reviewed questions</span>`;
  });
}

async function loadPredict() {
  if (!state.subjectId) {
    document.getElementById("ranked-table").innerHTML = `<div class="notice">No subject selected yet. Load sample CN data or upload a paper.</div>`;
    return;
  }
  const topK = Number(document.getElementById("pred-topk").value || 5);
  document.getElementById("pred-topk-val").textContent = topK;
  const data = await api(`/api/predict?subject_id=${state.subjectId}&top_k=${topK}`);
  state.predictData = data;

  document.getElementById("predict-warnings").innerHTML = data.warnings
    .map((w) => `<div class="notice">${esc(w)}</div>`).join("");

  const units = [...new Set(data.ranked.map((r) => r.unit_number))].sort((a, b) => a - b);
  const unitSel = document.getElementById("pred-unit");
  const prevUnit = unitSel.value;
  unitSel.innerHTML = `<option value="all">All Units</option>` + units.map((u) => `<option value="${u}">Unit ${u}</option>`).join("");
  if ([...unitSel.options].some((o) => o.value === prevUnit)) unitSel.value = prevUnit;

  const bt = data.backtest;
  const btBox = document.getElementById("backtest-box");
  if (!bt || bt.actual_count === 0) {
    btBox.innerHTML = `<div class="notice">Need at least 2 distinct exam years with matched topics to run backtest.</div>`;
  } else {
    btBox.innerHTML = `<div class="grid-3">
      <div class="card-cream-soft"><div class="stat-num">${bt.latest_year}</div><div class="stat-label">Hidden Latest Year</div></div>
      <div class="card-cream-soft"><div class="stat-num">${Math.round(bt.model_hit_rate * 100)}%</div><div class="stat-label">PYQPilot Hit Rate (${bt.model_hits}/${Math.min(topK, bt.actual_count)})</div></div>
      <div class="card"><div class="stat-num">${Math.round(bt.baseline_hit_rate * 100)}%</div><div class="stat-label">Frequency Baseline (${bt.baseline_hits}/${Math.min(topK, bt.actual_count)})</div></div>
    </div>`;
  }
  renderPredictTable();
}

function renderPredictTable() {
  const data = state.predictData;
  if (!data || !data.ranked.length) {
    document.getElementById("ranked-table").innerHTML = `<div class="notice">Load a syllabus above to see ranked topics.</div>`;
    document.getElementById("evidence-list").innerHTML = "";
    return;
  }
  const uFilter = document.getElementById("pred-unit").value;
  const rows = uFilter === "all" ? data.ranked : data.ranked.filter((r) => String(r.unit_number) === uFilter);
  document.getElementById("ranked-table").innerHTML = `<table>
    <thead><tr><th>Unit</th><th>Topic</th><th>Score</th><th>Hits</th><th>Recency</th><th>Marks</th><th>Gap</th><th>Syllabus</th></tr></thead>
    <tbody>${rows.map((r) => `<tr>
      <td>Unit ${r.unit_number}</td><td><strong>${esc(r.topic_name)}</strong></td>
      <td>${r.score.toFixed(2)}</td><td>${r.frequency}</td><td>${r.recency_score}</td>
      <td>${r.marks_score}</td><td>${r.gap_score}</td><td>${r.syllabus_score}</td>
    </tr>`).join("")}</tbody></table>`;

  const evHtml = rows.filter((r) => r.evidence && r.evidence.length).map((r) => `
    <details class="acc">
      <summary>Unit ${r.unit_number}: ${esc(r.topic_name)} (Score ${r.score.toFixed(2)}, ${r.frequency} hit(s))</summary>
      <ul style="margin-top:8px;">${r.evidence.map((q) => `<li><strong>${q.year || "Unknown"} · ${q.marks || 0}m · Q${esc(q.question_number)}:</strong> ${esc(q.question_text)}</li>`).join("")}</ul>
    </details>`).join("");
  document.getElementById("evidence-list").innerHTML = evHtml || `<div class="notice">No matched question evidence yet.</div>`;
}

async function loadMockView() {
  if (!state.subjectId) return;
  const patRes = await api(`/api/pattern?subject_id=${state.subjectId}`);
  state.activePattern = patRes.pattern;
  renderPatternEditor();
  const listRes = await api(`/api/mocks?subject_id=${state.subjectId}`);
  renderMocksList(listRes.mocks);
}

function renderPatternEditor() {
  const p = state.activePattern;
  if (!p) return;
  document.getElementById("pattern-editor").innerHTML = `
    <div class="grid-3">
      <div class="field"><label>Pattern Name</label><input id="pat-name" class="input" value="${esc(p.name)}" /></div>
      <div class="field"><label>Total Marks</label><input id="pat-total" type="number" class="input" value="${p.total_marks}" /></div>
      <div class="field"><label>Duration (mins)</label><input id="pat-dur" type="number" class="input" value="${p.duration_minutes}" /></div>
    </div>
    <div class="table-wrap"><table><thead><tr><th>Section</th><th>Type</th><th>Attempt</th><th>Pool</th><th>Marks Each</th><th>OR Choice</th></tr></thead>
    <tbody id="pat-sections">${p.sections.map((s) => `<tr>
      <td><input class="input p-name" value="${esc(s.name)}" style="height:34px;" /></td>
      <td><select class="select p-type" style="height:34px;">
        <option value="short" ${s.question_type === "short" ? "selected" : ""}>short</option>
        <option value="long" ${s.question_type === "long" ? "selected" : ""}>long</option>
      </select></td>
      <td><input type="number" class="input p-att" value="${s.attempt_count}" style="height:34px;width:72px;" /></td>
      <td><input type="number" class="input p-pool" value="${s.pool_count}" style="height:34px;width:72px;" /></td>
      <td><input type="number" class="input p-marks" value="${s.marks_each}" style="height:34px;width:82px;" /></td>
      <td style="text-align:center;"><input type="checkbox" class="p-choice" ${s.has_internal_choice ? "checked" : ""} /></td>
    </tr>`).join("")}</tbody></table></div>
    <div class="btn-row" style="margin-top:12px;">
      <button id="btn-save-pattern" class="btn btn-primary btn-sm">Save Pattern</button>
      <span id="pat-msg"></span>
    </div>`;

  document.getElementById("btn-save-pattern").addEventListener("click", async () => {
    const sections = Array.from(document.querySelectorAll("#pat-sections tr")).map((tr) => ({
      name: tr.querySelector(".p-name").value,
      question_type: tr.querySelector(".p-type").value,
      attempt_count: Number(tr.querySelector(".p-att").value),
      pool_count: Number(tr.querySelector(".p-pool").value),
      marks_each: Number(tr.querySelector(".p-marks").value),
      has_internal_choice: tr.querySelector(".p-choice").checked,
    }));
    const payload = {
      subject_id: state.subjectId,
      pattern: {
        name: document.getElementById("pat-name").value,
        total_marks: Number(document.getElementById("pat-total").value),
        duration_minutes: Number(document.getElementById("pat-dur").value),
        sections,
      },
    };
    try {
      await api("/api/pattern", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      flash("pat-msg", "Pattern saved.", "ok");
    } catch (e) {
      flash("pat-msg", e.message, "error");
    }
  });
}

function renderMockPreview() {
  const paper = state.activeMock;
  const wrap = document.getElementById("mock-preview");
  if (!paper) { wrap.innerHTML = ""; return; }
  let sec = "";
  const body = paper.questions.map((q) => {
    let hdr = "";
    if (q.section_name !== sec) {
      sec = q.section_name;
      hdr = `<h3 style="margin:20px 0 10px;">${esc(sec)}</h3>`;
    }
    const badge = q.choice_label ? `<span class="badge badge-cream">${esc(q.choice_label)}</span> ` : "";
    return `${hdr}<div class="card" style="padding:14px 18px;margin-bottom:8px;">
      <div style="display:flex;justify-content:space-between;gap:12px;">
        <div><strong>Q${esc(q.question_number)}.</strong> ${badge}${esc(q.question_text)}</div>
        <div style="white-space:nowrap;color:#6B6259;font-size:13px;">${q.marks} marks</div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;font-size:12px;color:#6B6259;">
        <span>Unit ${q.unit_number} · ${esc(q.topic_name)} (score ${Number(q.score || 0).toFixed(2)})</span>
        ${state.activeMockId ? `<button class="btn btn-secondary btn-sm btn-replace-q" data-q="${esc(q.question_number)}">Regenerate</button>` : ""}
      </div>
    </div>`;
  }).join("");

  wrap.innerHTML = `<div class="card-cream-soft">
    <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px;align-items:center;">
      <div>
        <div class="eyebrow">${esc(paper.pattern_name)} · ${paper.total_marks} marks · ${paper.duration_minutes} mins</div>
        <h2 style="margin:0;">${esc(paper.subject_name)}</h2>
      </div>
      ${state.activeMockId ? `<a class="btn btn-dark btn-sm" href="/api/mocks/${state.activeMockId}/export">Download (.md)</a>` : ""}
    </div>
    ${body}
  </div>`;

  wrap.querySelectorAll(".btn-replace-q").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      btn.textContent = "Generating...";
      const res = await api(`/api/mocks/${state.activeMockId}/replace`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_number: btn.dataset.q }),
      });
      state.activeMock = res.paper;
      renderMockPreview();
    });
  });
}

function renderMocksList(mocks) {
  const wrap = document.getElementById("mocks-list");
  if (!mocks.length) {
    wrap.innerHTML = `<div class="notice">No saved mock papers yet for this subject.</div>`;
    return;
  }
  wrap.innerHTML = mocks.map((m) => `<div class="card" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;padding:16px 20px;">
    <div><strong>#${m.id} — ${esc(m.title)}</strong><div style="font-size:13px;color:#6B6259;">${esc(m.pattern_name)} · ${m.total_marks} marks · ${esc(m.created_at)}</div></div>
    <div class="btn-row">
      <button class="btn btn-secondary btn-sm btn-load-mock" data-id="${m.id}">Open</button>
      <a class="btn btn-cream btn-sm" href="/api/mocks/${m.id}/export">Export</a>
      <button class="btn btn-danger btn-sm btn-del-mock" data-id="${m.id}">Delete</button>
    </div>
  </div>`).join("");

  wrap.querySelectorAll(".btn-load-mock").forEach((b) => b.addEventListener("click", async () => {
    const res = await api(`/api/mocks/${b.dataset.id}`);
    state.activeMockId = res.mock_id;
    state.activeMock = res.paper;
    renderMockPreview();
  }));
  wrap.querySelectorAll(".btn-del-mock").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/mocks/${b.dataset.id}`, { method: "DELETE" });
    loadMockView();
  }));
}

async function loadLearnView() {
  if (!state.subjectId) return;
  const notesRes = await api(`/api/notes?subject_id=${state.subjectId}`);
  const nl = document.getElementById("notes-list");
  nl.innerHTML = notesRes.notes.length
    ? notesRes.notes.map((n) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #E8E2D8;">
        <span><strong>${esc(n.file_name)}</strong> — ${n.chunk_count} chunks</span>
        <button class="btn btn-danger btn-sm btn-del-note" data-id="${n.id}">Delete</button>
      </div>`).join("")
    : `<div style="font-size:13px;color:#6B6259;">No notes indexed yet.</div>`;
  nl.querySelectorAll(".btn-del-note").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/notes/${b.dataset.id}`, { method: "DELETE" });
    loadLearnView();
  }));

  const chatRes = await api(`/api/chat?subject_id=${state.subjectId}`);
  document.getElementById("top-topic-chips").innerHTML = chatRes.top_topics
    .map((t) => `<button class="btn btn-cream btn-sm chip-topic" data-name="${esc(t.topic_name)}">${esc(t.topic_name)}</button>`)
    .join("");
  document.querySelectorAll(".chip-topic").forEach((b) => b.addEventListener("click", () => {
    document.getElementById("chat-input").value = `Explain ${b.dataset.name} for my exam.`;
    sendChat();
  }));
  renderChatMessages(chatRes.messages);
}

function renderChatMessages(msgs) {
  const box = document.getElementById("chat-box");
  if (!msgs.length) {
    box.innerHTML = `<div class="notice">Ask a question about your uploaded notes to begin.</div>`;
    return;
  }
  box.innerHTML = msgs.map((m) => `<div class="msg ${m.role === "user" ? "msg-user" : "msg-assistant"}">
    ${m.notice ? `<div class="notice" style="padding:6px 10px;font-size:12px;margin-bottom:8px;">${esc(m.notice)}</div>` : ""}
    <div>${esc(m.content)}</div>
    ${m.citations && m.citations.length ? `<div class="msg-meta">Sources: ${m.citations.map(esc).join(", ")}</div>` : ""}
  </div>`).join("");
  box.scrollTop = box.scrollHeight;
}

async function sendChat() {
  const input = document.getElementById("chat-input");
  const prompt = input.value.trim();
  if (!prompt || !state.subjectId) return;
  input.value = "";
  const btn = document.getElementById("btn-send-chat");
  btn.disabled = true;
  btn.textContent = "Thinking...";
  try {
    const res = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        subject_id: state.subjectId,
        prompt,
        depth: document.getElementById("chat-depth").value,
      }),
    });
    const rel = document.getElementById("chat-related");
    rel.innerHTML = res.related_questions && res.related_questions.length
      ? `<details class="acc"><summary>Related Past Paper Questions</summary><ul>${res.related_questions.map((q) => `<li><strong>${q.year || "Unknown"} (${q.marks || 0}m):</strong> ${esc(q.question_text)}</li>`).join("")}</ul></details>`
      : "";
    await loadLearnView();
  } catch (e) {
    document.getElementById("chat-related").innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Ask";
  }
}

async function loadQuizView() {
  if (!state.subjectId) return;
  const data = await api(`/api/revision?subject_id=${state.subjectId}`);
  state.missedQuestions = data.missed_questions || [];

  document.getElementById("quiz-stats").innerHTML = `
    <div class="card-cream-soft"><div class="stat-num">${data.streak}</div><div class="stat-label">Day Streak</div></div>
    <div class="card-cream-soft"><div class="stat-num">${data.attempts_count}</div><div class="stat-label">Quiz Attempts</div></div>
    <div class="card"><div class="stat-num">${data.weak_topics.length}</div><div class="stat-label">Weak Topics</div></div>`;

  const topicSel = document.getElementById("quiz-topic");
  topicSel.innerHTML = data.topics.map((t) => `<option value="${t.id}" data-name="${esc(t.name)}">Unit ${t.unit_number}: ${esc(t.name)}</option>`).join("");

  document.getElementById("weak-topics-box").innerHTML = data.weak_topics.length
    ? data.weak_topics.map((w) => `<div class="notice" style="padding:8px 12px;">Unit ${w.unit_number}: <strong>${esc(w.topic_name)}</strong> — ${Math.round(w.mastery * 100)}%</div>`).join("")
    : `<div style="font-size:13px;color:#6B6259;">No weak topics flagged yet.</div>`;

  const retryBtn = document.getElementById("btn-retry-missed");
  retryBtn.style.display = state.missedQuestions.length ? "inline-flex" : "none";
  retryBtn.textContent = `Retry Missed Questions (${state.missedQuestions.length})`;

  document.getElementById("mastery-bars").innerHTML = data.mastery.length
    ? data.mastery.map((m) => `<div class="bar-row"><div class="bar-head"><span>${esc(m.topic)}</span><strong>${m.mastery}%</strong></div><div class="bar-track"><div class="bar-fill" style="width:${m.mastery}%"></div></div></div>`).join("")
    : `<div style="font-size:13px;color:#6B6259;">Take a quiz to track mastery.</div>`;

  document.getElementById("exam-date").value = data.exam_date;
  flash("plan-warning", data.is_past_date ? "Exam date is in the past — urgent review scheduled for today." : "", "warn");

  const tasksEl = document.getElementById("tasks-list");
  tasksEl.innerHTML = data.tasks.length
    ? data.tasks.map((t) => `<label style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #E8E2D8;cursor:pointer;">
        <input type="checkbox" class="task-cb" data-id="${t.id}" ${t.done ? "checked" : ""} />
        <span><strong>${esc(t.task_date)}</strong> — ${esc(t.topic_name)}</span>
      </label>`).join("")
    : `<div style="font-size:13px;color:#6B6259;">Click "Build / Update Plan" to schedule daily topics.</div>`;
  tasksEl.querySelectorAll(".task-cb").forEach((cb) => cb.addEventListener("change", async () => {
    await api(`/api/revision/${cb.dataset.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ done: cb.checked }),
    });
  }));
}

function renderActiveQuiz() {
  const area = document.getElementById("quiz-area");
  if (!state.activeQuiz || !state.activeQuiz.length) { area.innerHTML = ""; return; }
  area.innerHTML = `<div class="card">
    ${state.activeQuiz.map((q, i) => `<div class="field" data-idx="${i}">
      <label><strong>Q${i + 1}.</strong> ${esc(q.question_text)}</label>
      ${q.question_type === "mcq" && q.options.length
        ? q.options.map((opt, j) => `<label style="font-weight:400;display:flex;align-items:center;gap:8px;margin-bottom:4px;">
            <input type="radio" name="q_${i}" value="${esc(opt)}" ${j === 0 ? "checked" : ""} /> ${esc(opt)}
          </label>`).join("")
        : `<textarea class="textarea q-written" data-idx="${i}" placeholder="Write your answer..."></textarea>`}
    </div>`).join("")}
    <button id="btn-submit-quiz" class="btn btn-primary">Submit Answers</button>
  </div>`;

  document.getElementById("btn-submit-quiz").addEventListener("click", async () => {
    const answers = state.activeQuiz.map((q, i) => {
      if (q.question_type === "mcq" && q.options.length) {
        const checked = area.querySelector(`input[name="q_${i}"]:checked`);
        return checked ? checked.value : "";
      }
      return area.querySelector(`.q-written[data-idx="${i}"]`).value;
    });
    const sel = document.getElementById("quiz-topic");
    const res = await api("/api/quiz/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        subject_id: state.subjectId,
        topic_id: sel.value ? Number(sel.value) : null,
        questions: state.activeQuiz,
        answers,
      }),
    });
    document.getElementById("quiz-results").innerHTML = `<div class="card">${
      res.results.map((r, i) => `<div class="notice ${r.is_correct ? "notice-ok" : ""}" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
        <div><strong>Q${i + 1}: ${r.is_correct ? "Correct" : "Needs review"} (${Math.round(r.score * 100)}%)</strong> — ${esc(r.feedback)}</div>
        ${!r.is_correct ? `<button class="btn btn-secondary btn-sm btn-ovr" data-id="${r.attempt_id}">Mark Correct</button>` : ""}
      </div>`).join("")
    }</div>`;
    document.querySelectorAll(".btn-ovr").forEach((b) => b.addEventListener("click", async () => {
      await api(`/api/attempts/${b.dataset.id}/override`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_correct: true }),
      });
      b.textContent = "Overridden";
      b.disabled = true;
      loadQuizView();
    }));
    loadQuizView();
  });
}

// Event bindings
document.querySelectorAll(".nav-tab, .brand").forEach((el) => {
  el.addEventListener("click", () => switchView(el.dataset.view));
});
document.getElementById("global-subject").addEventListener("change", (e) => {
  state.subjectId = e.target.value ? Number(e.target.value) : null;
  switchView(state.activeView);
});
document.getElementById("btn-add-subject").addEventListener("click", async () => {
  const payload = {
    university: document.getElementById("new-univ").value.trim() || "General",
    semester: Number(document.getElementById("new-sem").value || 1),
    code: document.getElementById("new-code").value.trim(),
    name: document.getElementById("new-name").value.trim(),
  };
  try {
    const res = await api("/api/subjects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.subjectId = res.subject.id;
    document.getElementById("new-code").value = "";
    document.getElementById("new-name").value = "";
    flash("add-subject-msg", `Added ${res.subject.code} — ${res.subject.name}`, "ok");
    await loadOverview();
  } catch (e) {
    flash("add-subject-msg", e.message, "error");
  }
});
document.getElementById("btn-seed-sample").addEventListener("click", async () => {
  const res = await api("/api/sample", { method: "POST" });
  state.subjectId = res.subject_id;
  flash("home-flash", "Loaded demo subject with sample syllabus, 3 papers (2022–2024), and quick notes.", "ok");
  await loadOverview();
});
document.getElementById("up-subject").addEventListener("change", (e) => {
  const opt = e.target.options[e.target.selectedIndex];
  if (opt) {
    document.getElementById("up-univ").value = opt.dataset.univ || "";
    document.getElementById("up-sem").value = opt.dataset.sem || 1;
  }
});
document.getElementById("btn-upload-papers").addEventListener("click", async () => {
  const files = document.getElementById("up-files").files;
  if (!files.length) return flash("upload-results", "Choose at least one PDF file.", "error");
  const sel = document.getElementById("up-subject");
  const opt = sel.options[sel.selectedIndex];
  const fd = new FormData();
  fd.append("subject_code", sel.value);
  fd.append("subject_name", (opt && opt.dataset.name) || sel.value);
  fd.append("university", document.getElementById("up-univ").value.trim() || (opt && opt.dataset.univ) || "General");
  fd.append("semester", document.getElementById("up-sem").value || (opt && opt.dataset.sem) || "1");
  fd.append("year", document.getElementById("up-year").value);
  fd.append("exam_session", document.getElementById("up-session").value);
  for (const f of files) fd.append("files", f);
  const btn = document.getElementById("btn-upload-papers");
  btn.disabled = true; btn.textContent = "Processing...";
  try {
    const res = await api("/api/papers/upload", { method: "POST", body: fd });
    state.subjectId = res.subject_id;
    document.getElementById("upload-results").innerHTML = res.results
      .map((r) => `<div class="notice ${r.ok ? "notice-ok" : "notice-error"}"><strong>${esc(r.file)}:</strong> ${esc(r.message)}</div>`).join("");
    await loadOverview();
    await loadPapers();
  } finally {
    btn.disabled = false; btn.textContent = "Process Uploaded Papers";
  }
});
document.getElementById("rev-paper").addEventListener("change", (e) => loadReviewQuestions(Number(e.target.value)));
document.getElementById("btn-save-syllabus").addEventListener("click", async () => {
  if (!state.subjectId) return flash("syl-msg", "Upload a paper or load sample data first.", "error");
  const fd = new FormData();
  fd.append("subject_id", String(state.subjectId));
  fd.append("text", document.getElementById("syl-text").value);
  const f = document.getElementById("syl-file").files[0];
  if (f) fd.append("file", f);
  try {
    const res = await api("/api/syllabus", { method: "POST", body: fd });
    flash("syl-msg", `Saved ${res.saved_topics} topics and matched ${res.matched} questions.`, "ok");
    await loadPredict();
  } catch (e) {
    flash("syl-msg", e.message, "error");
  }
});
document.getElementById("pred-unit").addEventListener("change", renderPredictTable);
document.getElementById("pred-topk").addEventListener("change", loadPredict);
document.getElementById("btn-gen-mock").addEventListener("click", async () => {
  if (!state.subjectId) return;
  const btn = document.getElementById("btn-gen-mock");
  btn.disabled = true; btn.textContent = "Generating...";
  try {
    const res = await api("/api/mocks/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        subject_id: state.subjectId,
        title: document.getElementById("mock-title").value || "Practice Paper",
      }),
    });
    state.activeMockId = res.mock_id;
    state.activeMock = res.paper;
    renderMockPreview();
    await loadMockView();
  } finally {
    btn.disabled = false; btn.textContent = "Generate Mock Paper";
  }
});
document.getElementById("btn-upload-notes").addEventListener("click", async () => {
  const files = document.getElementById("note-files").files;
  if (!files.length || !state.subjectId) return;
  const fd = new FormData();
  fd.append("subject_id", String(state.subjectId));
  for (const f of files) fd.append("files", f);
  const res = await api("/api/notes/upload", { method: "POST", body: fd });
  document.getElementById("notes-msg").innerHTML = res.results
    .map((r) => `<div class="notice ${r.ok ? "notice-ok" : "notice-error"}"><strong>${esc(r.file)}:</strong> ${esc(r.message)}</div>`).join("");
  loadLearnView();
});
document.getElementById("btn-send-chat").addEventListener("click", sendChat);
document.getElementById("chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter") sendChat(); });
document.getElementById("btn-clear-chat").addEventListener("click", async () => {
  if (!state.subjectId) return;
  await api(`/api/chat?subject_id=${state.subjectId}`, { method: "DELETE" });
  loadLearnView();
});
document.getElementById("quiz-count").addEventListener("input", (e) => {
  document.getElementById("quiz-count-val").textContent = e.target.value;
});
document.getElementById("btn-gen-quiz").addEventListener("click", async () => {
  const sel = document.getElementById("quiz-topic");
  if (!sel.value) return;
  const topicName = sel.options[sel.selectedIndex].dataset.name;
  const btn = document.getElementById("btn-gen-quiz");
  btn.disabled = true; btn.textContent = "Generating...";
  try {
    const res = await api("/api/quiz/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic_name: topicName, count: Number(document.getElementById("quiz-count").value) }),
    });
    state.activeQuiz = res.questions;
    renderActiveQuiz();
  } catch (e) {
    document.getElementById("quiz-area").innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  } finally {
    btn.disabled = false; btn.textContent = "Generate Quiz";
  }
});
document.getElementById("btn-retry-missed").addEventListener("click", () => {
  state.activeQuiz = state.missedQuestions;
  renderActiveQuiz();
});
document.getElementById("btn-build-plan").addEventListener("click", async () => {
  if (!state.subjectId) return;
  await api("/api/revision/build", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subject_id: state.subjectId, exam_date: document.getElementById("exam-date").value }),
  });
  loadQuizView();
});
document.getElementById("btn-reschedule").addEventListener("click", async () => {
  if (!state.subjectId) return;
  await api("/api/revision/reschedule", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subject_id: state.subjectId }),
  });
  loadQuizView();
});
document.getElementById("confirm-reset-cb").addEventListener("change", (e) => {
  document.getElementById("btn-reset-progress").disabled = !e.target.checked;
});
document.getElementById("btn-reset-progress").addEventListener("click", async () => {
  if (!state.subjectId) return;
  await api("/api/revision/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subject_id: state.subjectId }),
  });
  document.getElementById("confirm-reset-cb").checked = false;
  document.getElementById("btn-reset-progress").disabled = true;
  loadQuizView();
});

loadOverview();
