(() => {
  const state = {
    org: null,
    questions: null,      // { domains, options }
    domainIndex: 0,
    answers: {},           // question_id -> int
    radarChart: null,
    historyChart: null,
    currentResult: null,
  };

  const $ = (id) => document.getElementById(id);

  const views = {
    setup: $("view-setup"),
    dashboard: $("view-dashboard"),
    wizard: $("view-wizard"),
    results: $("view-results"),
  };

  function showView(name) {
    Object.values(views).forEach((v) => (v.hidden = true));
    views[name].hidden = false;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function setOrgPill() {
    const pill = $("orgPill");
    if (state.org) {
      pill.hidden = false;
      $("orgPillName").textContent = state.org.name;
    } else {
      pill.hidden = true;
    }
  }

  // ---------------------------------------------------------------------
  // Bootstrapping
  // ---------------------------------------------------------------------

  async function init() {
    const res = await fetch("/api/questions");
    state.questions = await res.json();

    const savedOrgId = localStorage.getItem("aegis_org_id");
    if (savedOrgId) {
      try {
        const r = await fetch(`/api/organizations/${savedOrgId}`);
        if (r.ok) {
          state.org = await r.json();
          setOrgPill();
          await openDashboard();
          return;
        }
      } catch (e) { /* fall through to setup */ }
    }
    showView("setup");
  }

  // ---------------------------------------------------------------------
  // Org setup
  // ---------------------------------------------------------------------

  $("orgForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("orgName").value.trim();
    const sector = $("orgSector").value;
    const size = $("orgSize").value;
    if (!name) return;

    const res = await fetch("/api/organizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, sector, size }),
    });
    state.org = await res.json();
    localStorage.setItem("aegis_org_id", state.org.id);
    setOrgPill();
    await openDashboard();
  });

  $("switchOrgBtn").addEventListener("click", () => {
    localStorage.removeItem("aegis_org_id");
    state.org = null;
    setOrgPill();
    $("orgForm").reset();
    showView("setup");
  });

  // ---------------------------------------------------------------------
  // Dashboard
  // ---------------------------------------------------------------------

  async function openDashboard() {
    $("dashOrgName").textContent = state.org.name;
    showView("dashboard");
    await loadHistory();
  }

  async function loadHistory() {
    const res = await fetch(`/api/organizations/${state.org.id}/assessments`);
    const rows = await res.json();

    const tbody = $("historyTable").querySelector("tbody");
    tbody.innerHTML = "";
    rows.forEach((r) => {
      const tr = document.createElement("tr");
      const date = new Date(r.created_at).toLocaleDateString();
      tr.innerHTML = `
        <td>${date}</td>
        <td>${r.overall_score}</td>
        <td>L${r.maturity_level} &middot; ${r.maturity_label}</td>
        <td><span class="row-link" data-id="${r.id}">view &rarr;</span></td>`;
      tbody.appendChild(tr);
    });
    tbody.querySelectorAll(".row-link").forEach((el) => {
      el.addEventListener("click", () => loadAssessment(el.dataset.id));
    });

    if (rows.length === 0) {
      $("historyEmpty").hidden = false;
      $("historyChart").hidden = true;
    } else {
      $("historyEmpty").hidden = true;
      $("historyChart").hidden = false;
      renderHistoryChart(rows);
    }
  }

  function renderHistoryChart(rows) {
    const ctx = $("historyChart").getContext("2d");
    const labels = rows.map((r) => new Date(r.created_at).toLocaleDateString());
    const data = rows.map((r) => r.overall_score);

    if (state.historyChart) state.historyChart.destroy();
    state.historyChart = new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [{
          label: "Overall score",
          data,
          borderColor: "#2dd4bf",
          backgroundColor: "rgba(45,212,191,0.12)",
          fill: true,
          tension: 0.35,
          pointBackgroundColor: "#2dd4bf",
        }],
      },
      options: {
        plugins: { legend: { display: false } },
        scales: {
          y: { min: 0, max: 100, ticks: { color: "#8c99b3" }, grid: { color: "#1a2438" } },
          x: { ticks: { color: "#8c99b3" }, grid: { display: false } },
        },
      },
    });
  }

  async function loadAssessment(id) {
    const res = await fetch(`/api/assessments/${id}`);
    const result = await res.json();
    state.currentResult = result;
    renderResults(result);
    showView("results");
  }

  // ---------------------------------------------------------------------
  // Wizard
  // ---------------------------------------------------------------------

  $("newAssessmentBtn").addEventListener("click", startWizard);
  $("viewHistoryBtn").addEventListener("click", openDashboard);

  function startWizard() {
    state.domainIndex = 0;
    state.answers = {};
    renderWizardStep();
    showView("wizard");
  }

  function renderWizardStep() {
    const domains = state.questions.domains;
    const domain = domains[state.domainIndex];
    const options = state.questions.options;

    $("wizardDomainEyebrow").textContent = `Domain ${state.domainIndex + 1} of ${domains.length} \u00b7 ${domain.framework_ref}`;
    $("wizardDomainName").textContent = domain.name;
    $("wizardDomainDesc").textContent = domain.description;
    $("progressFill").style.width = `${(state.domainIndex / domains.length) * 100}%`;

    const card = $("questionsCard");
    card.innerHTML = "";
    domain.questions.forEach((q) => {
      const block = document.createElement("div");
      block.className = "question-block";
      const optionsHtml = options.map((opt) => `
        <label>
          <input type="radio" name="${q.id}" value="${opt.value}" ${state.answers[q.id] === opt.value ? "checked" : ""}>
          <span>${opt.label}</span>
        </label>`).join("");
      block.innerHTML = `<p class="question-text">${q.text}</p><div class="likert">${optionsHtml}</div>`;
      card.appendChild(block);
    });

    card.querySelectorAll("input[type=radio]").forEach((input) => {
      input.addEventListener("change", (e) => {
        state.answers[e.target.name] = parseInt(e.target.value, 10);
      });
    });

    $("wizardBackBtn").style.visibility = state.domainIndex === 0 ? "hidden" : "visible";
    $("wizardNextBtn").textContent = state.domainIndex === domains.length - 1 ? "Submit assessment \u2192" : "Next \u2192";
  }

  $("wizardBackBtn").addEventListener("click", () => {
    if (state.domainIndex > 0) {
      state.domainIndex -= 1;
      renderWizardStep();
    }
  });

  $("wizardNextBtn").addEventListener("click", async () => {
    const domain = state.questions.domains[state.domainIndex];
    const unanswered = domain.questions.filter((q) => state.answers[q.id] === undefined);
    if (unanswered.length > 0) {
      alert("Please answer all questions in this domain before continuing.");
      return;
    }

    if (state.domainIndex < state.questions.domains.length - 1) {
      state.domainIndex += 1;
      renderWizardStep();
    } else {
      await submitAssessment();
    }
  });

  async function submitAssessment() {
    $("wizardNextBtn").textContent = "Scoring\u2026";
    $("wizardNextBtn").disabled = true;

    const res = await fetch("/api/assessments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ org_id: state.org.id, answers: state.answers }),
    });
    const result = await res.json();

    $("wizardNextBtn").disabled = false;
    state.currentResult = result;
    renderResults(result);
    showView("results");
  }

  // ---------------------------------------------------------------------
  // Results rendering
  // ---------------------------------------------------------------------

  const DOMAIN_COLORS = {
    identify: "#2dd4bf",
    protect: "#5eead4",
    detect: "#f2a93b",
    respond: "#e5848a",
    recover: "#9d8df1",
    govern: "#34d399",
  };

  function barColor(score) {
    if (score < 40) return "#e5484d";
    if (score < 70) return "#f2a93b";
    return "#34d399";
  }

  function renderResults(result) {
    $("overallScore").textContent = result.overall_score;
    $("levelBadge").textContent = `Level ${result.maturity.level} \u00b7 ${result.maturity.label}`;
    $("levelDesc").textContent = result.maturity.description || "";

    // Domain bars
    const domains = state.questions.domains;
    const barsEl = $("domainBars");
    barsEl.innerHTML = "";
    domains.forEach((d) => {
      const score = result.domain_scores[d.id] ?? 0;
      const row = document.createElement("div");
      row.className = "domain-bar-row";
      row.innerHTML = `
        <span class="domain-bar-label">${d.name}</span>
        <span class="domain-bar-track"><span class="domain-bar-fill" style="width:${score}%;background:${barColor(score)}"></span></span>
        <span class="domain-bar-value">${score}</span>`;
      barsEl.appendChild(row);
    });

    // Radar chart (signature visualization)
    const ctx = $("radarChart").getContext("2d");
    const labels = domains.map((d) => d.name);
    const data = domains.map((d) => result.domain_scores[d.id] ?? 0);
    if (state.radarChart) state.radarChart.destroy();
    state.radarChart = new Chart(ctx, {
      type: "radar",
      data: {
        labels,
        datasets: [{
          label: "Resilience score",
          data,
          backgroundColor: "rgba(45,212,191,0.18)",
          borderColor: "#2dd4bf",
          pointBackgroundColor: "#2dd4bf",
          borderWidth: 2,
        }],
      },
      options: {
        plugins: { legend: { display: false } },
        scales: {
          r: {
            min: 0, max: 100,
            angleLines: { color: "#1a2438" },
            grid: { color: "#1a2438" },
            pointLabels: { color: "#8c99b3", font: { family: "Inter", size: 12 } },
            ticks: { color: "#5b6679", backdropColor: "transparent", stepSize: 25 },
          },
        },
      },
    });

    // Recommendations
    const recEl = $("recommendationsList");
    recEl.innerHTML = "";
    result.recommendations.forEach((r) => {
      const card = document.createElement("div");
      card.className = `rec-card pr-${r.priority}`;
      card.innerHTML = `
        <div class="rec-top">
          <span class="rec-priority">${r.priority}</span>
          <span class="rec-domain">${r.domain}</span>
        </div>
        <p class="rec-title">${r.title}</p>
        <p class="rec-desc">${r.description}</p>`;
      recEl.appendChild(card);
    });

    // Compliance table
    const compBody = $("complianceTable").querySelector("tbody");
    compBody.innerHTML = "";
    result.compliance.forEach((c) => {
      const statusClass = "status-" + c.status.toLowerCase().replace(/\s+/g, "-").replace(/-/g, "-");
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${c.domain}</td>
        <td>${c.control_family}</td>
        <td>${c.score}</td>
        <td><span class="status-tag status-${c.status.toLowerCase().replace(/\s+/g, "-")}">${c.status}</span></td>`;
      compBody.appendChild(tr);
    });

    $("exportReportBtn").onclick = () => {
      window.open(`/api/assessments/${result.assessment_id}/report.html`, "_blank");
    };
  }

  init();
})();
