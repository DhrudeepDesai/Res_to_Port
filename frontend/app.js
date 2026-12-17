// Folio frontend: upload a PDF, call the API, show the generated portfolio.
(() => {
  "use strict";
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  const state = { file: null, maxMb: 5, busy: false, stepTimer: null };

  const el = {
    form: $("#upload-form"), input: $("#file-input"), drop: $("#drop"), fileRow: $("#file-row"),
    fileName: $("#file-name"), fileSize: $("#file-size"), clear: $("#clear-file"), submit: $("#submit"),
    error: $("#error"), steps: $("#steps"), uploadView: $("#upload-view"), resultView: $("#result-view"),
  };

  // ------------------------------------------------------------ server status
  fetch("/api/health").then((r) => r.json()).then((h) => {
    state.maxMb = h.max_upload_mb || 5;
    $("#max-mb").textContent = state.maxMb;
    const label = h.parser.startsWith("llm:") ? `AI parser · ${h.parser.slice(4)}` : "Built-in parser";
    $("#engine-label").textContent = label;
    $("#engine").classList.add("ok");
  }).catch(() => {
    $("#engine-label").textContent = "Server offline";
    $("#engine").classList.add("down");
  });

  // ------------------------------------------------------------ file selection
  function formatSize(bytes) {
    return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
  }

  function validate(file) {
    if (!file) return "Please choose a file.";
    const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
    if (!isPdf) return `"${file.name}" isn't a PDF. Please upload your resume as a .pdf file.`;
    if (file.size === 0) return "That file is empty.";
    if (file.size > state.maxMb * 1048576) return `That file is ${formatSize(file.size)}; the limit is ${state.maxMb} MB.`;
    return null;
  }

  function setFile(file) {
    hideError();
    resetSteps();
    const problem = validate(file);
    if (problem) {
      state.file = null;
      el.fileRow.hidden = true;
      el.submit.disabled = true;
      showError(problem);
      return;
    }
    state.file = file;
    el.fileName.textContent = file.name;
    el.fileSize.textContent = formatSize(file.size);
    el.fileRow.hidden = false;
    el.submit.disabled = false;
  }

  el.input.addEventListener("change", () => setFile(el.input.files[0]));
  el.clear.addEventListener("click", () => {
    state.file = null; el.input.value = ""; el.fileRow.hidden = true; el.submit.disabled = true; hideError(); resetSteps();
  });

  ["dragenter", "dragover"].forEach((ev) => el.drop.addEventListener(ev, (e) => {
    e.preventDefault(); el.drop.classList.add("over");
  }));
  ["dragleave", "drop"].forEach((ev) => el.drop.addEventListener(ev, (e) => {
    e.preventDefault(); el.drop.classList.remove("over");
  }));
  el.drop.addEventListener("drop", (e) => {
    const files = e.dataTransfer.files;
    if (files.length > 1) return showError("Please drop a single PDF file.");
    setFile(files[0]);
  });
  // Stop the browser from opening a PDF dropped outside the drop zone.
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());

  // Sample resumes, for reviewers without a PDF to hand.
  $$("[data-sample]").forEach((btn) => btn.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      const res = await fetch(`/samples/${btn.dataset.sample}`);
      if (!res.ok) throw new Error();
      const blob = await res.blob();
      setFile(new File([blob], btn.dataset.sample, { type: "application/pdf" }));
      if (state.file) upload();
    } catch {
      showError("Couldn't load the sample resume.");
    } finally {
      btn.disabled = false;
    }
  }));

  // ------------------------------------------------------------ progress steps
  const STEPS = ["upload", "extract", "structure", "generate"];
  function setStep(name, status) {
    const li = el.steps.querySelector(`[data-step="${name}"]`);
    li.classList.remove("active", "done", "failed");
    if (status) li.classList.add(status);
  }
  function resetSteps() {
    clearInterval(state.stepTimer);
    STEPS.forEach((s) => setStep(s, null));
  }
  function advanceWhileProcessing() {
    // The server does extract -> structure -> generate in one request; show it moving.
    let i = 1;
    setStep("upload", "done");
    setStep(STEPS[i], "active");
    state.stepTimer = setInterval(() => {
      if (i >= STEPS.length - 1) return clearInterval(state.stepTimer);
      setStep(STEPS[i], "done");
      i += 1;
      setStep(STEPS[i], "active");
    }, 550);
  }

  // ------------------------------------------------------------ upload
  el.form.addEventListener("submit", (e) => { e.preventDefault(); upload(); });

  function upload() {
    if (!state.file || state.busy) return;
    state.busy = true;
    hideError();
    resetSteps();
    setStep("upload", "active");
    el.submit.disabled = true;
    el.submit.classList.add("loading");
    el.submit.querySelector(".btn-label").textContent = "Uploading…";

    const body = new FormData();
    body.append("resume", state.file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/portfolios");
    xhr.timeout = 120000;
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && e.loaded === e.total) {
        el.submit.querySelector(".btn-label").textContent = "Building your portfolio…";
        advanceWhileProcessing();
      }
    };
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch { /* non-JSON error page */ }
      if (xhr.status >= 200 && xhr.status < 300 && data) {
        clearInterval(state.stepTimer);
        STEPS.forEach((s) => setStep(s, "done"));
        setTimeout(() => showResult(data), 350);
      } else {
        fail(data?.error?.message || `The server returned an error (${xhr.status}).`);
      }
    };
    xhr.onerror = () => fail("Couldn't reach the server. Check that it is running and try again.");
    xhr.ontimeout = () => fail("Processing took too long. Please try again.");
    xhr.send(body);
  }

  function fail(message) {
    clearInterval(state.stepTimer);
    const active = el.steps.querySelector(".active") || el.steps.querySelector('[data-step="upload"]');
    active.classList.remove("active");
    active.classList.add("failed");
    showError(message);
    finish();
  }

  function finish() {
    state.busy = false;
    el.submit.disabled = !state.file;
    el.submit.classList.remove("loading");
    el.submit.querySelector(".btn-label").textContent = "Generate my portfolio";
  }

  function showError(msg) { el.error.textContent = msg; el.error.hidden = false; }
  function hideError() { el.error.hidden = true; el.error.textContent = ""; }

  // ------------------------------------------------------------ result
  const SECTION_LABELS = {
    summary: "About", experience: "Experience", projects: "Projects", skills: "Skills",
    education: "Education", certifications: "Certifications", achievements: "Achievements", contact: "Contact",
  };

  function showResult(data) {
    finish();
    const p = data.profile;
    $("#result-name").textContent = p.name ? `${p.name}'s portfolio` : "Your portfolio";
    const found = Object.entries(data.sections).filter(([, n]) => n > 0).length;
    const engine = data.parser.startsWith("llm:") ? `AI (${data.parser.slice(4)})` : "built-in parser";
    const ms = Object.values(data.timings_ms || {}).reduce((a, b) => a + b, 0);
    $("#result-meta").textContent = `${found} sections found · parsed with ${engine} · ${ms} ms`;

    const url = new URL(data.portfolio_url, location.origin).href;
    $("#open-site").href = data.portfolio_url;
    $("#download-site").href = data.download_url;
    $("#frame-url").textContent = url;
    $("#preview").src = data.portfolio_url;

    const warn = $("#warnings");
    if (data.warnings?.length) {
      warn.innerHTML = "";
      const ul = document.createElement("ul");
      data.warnings.forEach((w) => { const li = document.createElement("li"); li.textContent = w; ul.appendChild(li); });
      warn.appendChild(ul);
      warn.hidden = false;
    } else {
      warn.hidden = true;
    }

    const list = $("#section-list");
    list.innerHTML = "";
    Object.entries(SECTION_LABELS).forEach(([key, label]) => {
      const n = data.sections[key] || 0;
      const row = document.createElement("div");
      row.className = "sec-item" + (n ? "" : " missing");
      row.innerHTML = `<span></span><b></b>`;
      row.firstChild.textContent = label;
      row.lastChild.textContent = n ? (key === "summary" || key === "contact" ? "found" : n) : "not in resume";
      list.appendChild(row);
    });
    $("#json").innerHTML = highlightJson(JSON.stringify(p, null, 2));
    state.lastJson = JSON.stringify(p, null, 2);

    el.uploadView.hidden = true;
    el.resultView.hidden = false;
    selectTab("preview");
    history.replaceState(null, "", `#/portfolio/${data.id}`);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function highlightJson(json) {
    const esc = json.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    return esc.replace(/("(?:\\.|[^"\\])*")(\s*:)?|\b(-?\d+(?:\.\d+)?)\b|\b(null|true|false)\b/g, (m, str, colon, num, lit) => {
      if (str) return colon ? `<span class="k">${str}</span>${colon}` : `<span class="s">${str}</span>`;
      if (num) return `<span class="n">${num}</span>`;
      return `<span class="z">${lit}</span>`;
    });
  }

  $("#copy-json").addEventListener("click", async (e) => {
    try { await navigator.clipboard.writeText(state.lastJson || ""); e.target.textContent = "Copied"; }
    catch { e.target.textContent = "Copy failed"; }
    setTimeout(() => { e.target.textContent = "Copy"; }, 1500);
  });

  function selectTab(name) {
    $$(".tab").forEach((t) => {
      const on = t.dataset.tab === name;
      t.classList.toggle("active", on);
      t.setAttribute("aria-selected", String(on));
    });
    $("#panel-preview").hidden = name !== "preview";
    $("#panel-data").hidden = name !== "data";
    $("#device-toggle").style.visibility = name === "preview" ? "visible" : "hidden";
  }
  $$(".tab").forEach((t) => t.addEventListener("click", () => selectTab(t.dataset.tab)));

  $$("#device-toggle button").forEach((b) => b.addEventListener("click", () => {
    $$("#device-toggle button").forEach((x) => x.classList.toggle("active", x === b));
    $("#frame-shell").classList.toggle("mobile", b.dataset.device === "mobile");
  }));

  $("#again").addEventListener("click", () => {
    el.resultView.hidden = true;
    el.uploadView.hidden = false;
    $("#preview").src = "about:blank";
    el.clear.click();
    history.replaceState(null, "", "/");
  });

  // Re-open a previous result: /#/portfolio/<id>
  const m = location.hash.match(/^#\/portfolio\/([a-f0-9]{12})$/);
  if (m) {
    fetch(`/api/portfolios/${m[1]}`).then((r) => (r.ok ? r.json() : Promise.reject())).then((d) => {
      const counts = {
        summary: d.profile.summary ? 1 : 0, experience: d.profile.experience.length, projects: d.profile.projects.length,
        skills: d.profile.skills.reduce((a, g) => a + g.items.length, 0), education: d.profile.education.length,
        certifications: d.profile.certifications.length, achievements: d.profile.achievements.length,
        contact: Object.values(d.profile.contact).some((v) => v && (!Array.isArray(v) || v.length)) ? 1 : 0,
      };
      showResult({ ...d, sections: counts, parser: "saved", warnings: [], timings_ms: {},
        download_url: `/api/portfolios/${d.id}/download` });
      $("#result-meta").textContent = `${Object.values(counts).filter(Boolean).length} sections found`;
    }).catch(() => history.replaceState(null, "", "/"));
  }
})();
