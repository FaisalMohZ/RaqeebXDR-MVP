
    const API_BASE = (() => {
      const params = new URLSearchParams(window.location.search);
      const override = params.get("api");
      if (override) return override.replace(/\/$/, "");
      return `${window.location.protocol}//${window.location.hostname}:8080`;
    })();

    const state = {
      lastDemoRunId: localStorage.getItem("rxdr.lastDemoRunId") || "",
      view: "demo",
      alerts: [],
      cases: [],
      responses: [],
      selectedAlertId: null,
      selectedCaseId: null,
      selectedResponseActionId: null
    };

    document.getElementById("api-base-label").textContent = API_BASE;

    function esc(value) {
      return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }

    function toast(message, type = "good") {
      const wrap = document.getElementById("toast-wrap");
      const el = document.createElement("div");
      el.className = `toast ${type}`;
      el.textContent = message;
      wrap.appendChild(el);
      setTimeout(() => el.remove(), 4200);
    }

    function setHtml(id, html) {
      const el = document.getElementById(id);
      if (el) el.innerHTML = html;
    }

    function setText(id, text) {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    }

    function kv(rows) {
      return `<table><tbody>${rows.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("")}</tbody></table>`;
    }

    function jsonBlock(value) {
      return `<pre>${esc(JSON.stringify(value, null, 2))}</pre>`;
    }

    function errorBox(label, error) {
      return `<div class="error"><strong>${esc(label)}</strong><br>${esc(error.message || error)}</div>`;
    }

    function emptyBox(text) {
      return `<div class="notice">${esc(text)}</div>`;
    }

    function table(items, columns, emptyText) {
      if (!Array.isArray(items) || items.length === 0) return emptyBox(emptyText || "No data returned.");
      return `<table><thead><tr>${columns.map(c => `<th>${esc(c.label)}</th>`).join("")}</tr></thead><tbody>${
        items.map(item => `<tr class="${cclass(item)}" data-row-id="${esc(rowId(item))}">${
          columns.map(c => `<td>${c.html ? c.html(item) : esc(c.value(item))}</td>`).join("")
        }</tr>`).join("")
      }</tbody></table>`;
    }

    function cclass(item) {
      return item && (item.display_id || item.case_id || item.action_id) ? "clickable" : "";
    }

    function rowId(item) {
      return item.display_id || item.case_id || item.action_id || item.id || "";
    }

    function badge(value, kind = "info") {
      return `<span class="badge ${kind}">${esc(value)}</span>`;
    }

    function buildUrl(path) {
      const url = new URL(`${API_BASE}${path}`);
      const scope = document.getElementById("data-scope").value;
      if (scope !== "all" && !url.searchParams.has("data_origin")) url.searchParams.set("data_origin", scope);
      return url.toString();
    }

    async function api(path, options = {}) {
      const url = String(path).startsWith("http") ? path : buildUrl(path);
      const response = await fetch(url, options);
      if (!response.ok) {
        const text = await response.text().catch(() => "");
        throw new Error(`${path} failed with HTTP ${response.status}${text ? ": " + text.slice(0, 180) : ""}`);
      }
      return await response.json();
    }

    async function get(path) {
      return await api(path);
    }

    async function post(path, body = {}) {
      return await api(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
    }

    function actor() {
      return document.getElementById("active-role").value;
    }

    async function safe(path, fallback) {
      try { return await get(path); }
      catch (error) { return { ...fallback, _error: error.message }; }
    }

    function setView(view) {
      state.view = view;
      document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
      document.getElementById(`view-${view}`).classList.add("active");

      document.querySelectorAll(".nav button").forEach(b => b.classList.toggle("active", b.dataset.view === view));
      const label = document.querySelector(`.nav button[data-view="${view}"]`)?.textContent || view;
      document.getElementById("current-view-title").textContent = label;

      loadView(view);
    }

    async function checkApi() {
      try {
        const health = await get("/health");
        document.getElementById("api-status").textContent = health.status || "healthy";
      } catch (error) {
        document.getElementById("api-status").textContent = "API unavailable";
      }
    }

    async function loadDemo() {
      try {
        const [status, pipeline] = await Promise.all([
          safe("/api/demo/status", {}),
          safe("/api/system/pipeline/status", {})
        ]);
        setHtml("demo-status", kv([
          ["Status", status.status || status.demo_status || status._error || "available"],
          ["demo_run_id", status.demo_run_id || status.current_demo_run_id || "not reported"],
          ["last_dashboard_demo_run_id", state.lastDemoRunId || localStorage.getItem("rxdr.lastDemoRunId") || "not captured yet"],
          ["Service", status.service || "dashboard-api"],
          ["Schema", status.schema_version || "not reported"]
        ]) + jsonBlock(status));
        setHtml("demo-pipeline", jsonBlock(pipeline));
      } catch (error) {
        setHtml("demo-status", errorBox("Demo Control", error));
      }
    }

    async function runDemoAction(label, path, body = {}) {
      setText("demo-output", `${label} running...`);
      try {
        const result = await post(path, body);

        const returnedRunId =
          result.demo_run_id ||
          result.current_demo_run_id ||
          result.run_id ||
          body.demo_run_id ||
          "";

        if (returnedRunId) {
          state.lastDemoRunId = returnedRunId;
          localStorage.setItem("rxdr.lastDemoRunId", returnedRunId);
        }

        setText("demo-output", JSON.stringify(result, null, 2));
        toast(`${label} completed`);

        await Promise.all([
          loadDemo(),
          loadExecutive(),
          loadSoc(),
          loadCases(),
          loadResponse(),
          loadThreat(),
          loadCompliance(),
          loadPlatform()
        ]);

        return result;
      } catch (error) {
        setText("demo-output", `${label} failed: ${error.message}`);
        toast(`${label} failed`, "bad");
        throw error;
      }
    }

    async function loadExecutive() {
      const [soc, cases, actions, compliance, lifecycle, connectors, tuning, suppressions] = await Promise.all([
        safe("/api/soc/workbench?limit=10", { count: null, alerts: [] }),
        safe("/api/cases?limit=10", { count: null, cases: [] }),
        safe("/api/response/actions?limit=25", { count: null, actions: [] }),
        safe("/api/compliance/summary?limit=5", { count: null, evaluations: [] }),
        safe("/api/lifecycle/indices", { count: null, indices: [] }),
        safe("/api/connectors/health", { checks: [] }),
        safe("/api/tuning/recommendations", { recommendations: [] }),
        safe("/api/suppressions/rules", { rules: [] })
      ]);

      const latestCompliance = compliance.evaluations?.[0] || {};
      const alerts = soc.alerts || [];
      const high = alerts.filter(a => String(a.severity).toLowerCase() === "high").length;
      const activeCases = (cases.cases || []).filter(c => !["closed", "resolved"].includes(String(c.status).toLowerCase())).length;
      const connectorCount = (connectors.checks || connectors.connectors || []).length;
      const tuningCount = (tuning.recommendations || tuning.items || []).length;
      const suppressionCount = (suppressions.rules || suppressions.suppressions || suppressions.items || []).length;

      const cards = [
        ["Open Alerts", soc.count ?? "Unavailable", `${high} high severity`, "bad"],
        ["Active Cases", cases.count ?? "Unavailable", `${activeCases} active`, "warn"],
        ["Governed Actions", actions.count ?? "Unavailable", "human-approved simulated response", "info"],
        ["Compliance Score", latestCompliance.score ?? "Unavailable", `${latestCompliance.passed_controls ?? 0} controls passed`, "good"],
        ["Lifecycle Indices", lifecycle.count ?? "Unavailable", `${lifecycle.total_docs ?? "?"} docs`, "info"],
        ["Storage Footprint", lifecycle.total_store_bytes ?? "Unavailable", "OpenSearch store bytes", "info"],
        ["Connectors", connectorCount || "Unavailable", "connector health records", "good"],
        ["Tuning/Suppressions", `${tuningCount}/${suppressionCount}`, "recommendations / rules", "warn"]
      ];

      setHtml("executive-cards", cards.map(([title, value, sub, kind]) => `
        <article class="card">
          <h3>${esc(title)}</h3>
          <div class="metric">${esc(value)}</div>
          <div class="muted">${esc(sub)}</div>
          <div style="margin-top:10px">${badge(kind, kind)}</div>
        </article>
      `).join(""));

      setHtml("executive-summary", kv([
        ["Alerts", soc.count ?? soc._error ?? "Unavailable"],
        ["Cases", cases.count ?? cases._error ?? "Unavailable"],
        ["Response actions", actions.count ?? actions._error ?? "Unavailable"],
        ["Compliance evaluations", compliance.count ?? compliance._error ?? "Unavailable"],
        ["Lifecycle indices", lifecycle.count ?? lifecycle._error ?? "Unavailable"],
        ["Tuning recommendations", tuningCount],
        ["Suppression rules", suppressionCount]
      ]));

      setHtml("executive-alerts", table(alerts.slice(0, 5), [
        { label: "Alert", value: a => a.display_id },
        { label: "Severity", html: a => badge(a.severity, a.severity === "high" ? "bad" : "info") },
        { label: "Rule", value: a => a.rule_name },
        { label: "Risk", value: a => a.risk_score ?? "" }
      ], "No alerts returned."));
    }

    async function loadSoc() {
      try {
        const data = await get("/api/soc/workbench?limit=25");
        state.alerts = data.alerts || [];
        setHtml("soc-table", table(state.alerts, [
          { label: "Alert", value: a => a.display_id },
          { label: "Severity", html: a => badge(a.severity, a.severity === "high" ? "bad" : "info") },
          { label: "Risk", value: a => a.risk_score ?? "" },
          { label: "Rule", value: a => a.rule_name },
          { label: "MITRE", value: a => a.mitre?.technique || "" },
          { label: "Workflow", value: a => a.workflow?.status || a.status || "" },
          { label: "Assigned", value: a => a.workflow?.assigned_to || "unassigned" }
        ], "No alerts returned."));

        document.querySelectorAll("#soc-table tr.clickable").forEach(row => {
          row.addEventListener("click", () => selectAlert(row.dataset.rowId));
        });
      } catch (error) {
        setHtml("soc-table", errorBox("SOC Workbench", error));
      }
    }

    async function selectAlert(displayId) {
      state.selectedAlertId = displayId;
      const alert = state.alerts.find(a => a.display_id === displayId) || {};
      setHtml("selected-alert-box", kv([
        ["Selected Alert", displayId],
        ["Rule", alert.rule_name || ""],
        ["Severity", alert.severity || ""],
        ["MITRE", alert.mitre?.technique || ""],
        ["Workflow", alert.workflow?.status || alert.status || ""],
        ["Assigned", alert.workflow?.assigned_to || "unassigned"]
      ]));
      toast(`Selected alert ${displayId}`);
      await loadInvestigation();
    }

    async function loadInvestigation() {
      const id = state.selectedAlertId;
      if (!id) {
        setHtml("investigation-context", emptyBox("Select an alert from SOC Analyst Queue first."));
        setText("investigation-raw", "No alert selected.");
        return;
      }

      const alert = state.alerts.find(a => a.display_id === id) || {};
      try {
        const workflow = await safe(`/api/workflow/alerts/${encodeURIComponent(id)}`, {});
        setHtml("investigation-context", kv([
          ["Alert", id],
          ["Rule", alert.rule_name || "not loaded"],
          ["Severity", alert.severity || "not loaded"],
          ["Risk", alert.risk_score ?? "not loaded"],
          ["MITRE", alert.mitre?.technique || "not loaded"],
          ["Workflow Status", workflow.status || workflow.workflow?.status || alert.workflow?.status || "not reported"],
          ["Assigned To", workflow.assigned_to || workflow.workflow?.assigned_to || alert.workflow?.assigned_to || "unassigned"]
        ]));
        setText("investigation-raw", JSON.stringify({ alert, workflow }, null, 2));
      } catch (error) {
        setHtml("investigation-context", errorBox("Investigation", error));
      }
    }

    async function workflowPost(action, body) {
      if (!state.selectedAlertId) return toast("Select an alert first", "bad");
      try {
        const result = await post(`/api/workflow/alerts/${encodeURIComponent(state.selectedAlertId)}/${action}`, body);
        toast(`Alert ${action} completed`);
        await loadSoc();
        await selectAlert(state.selectedAlertId);
        return result;
      } catch (error) {
        toast(`${action} failed`, "bad");
        setHtml("selected-alert-box", errorBox(`Alert ${action}`, error));
      }
    }

    async function loadCases() {
      try {
        const data = await get("/api/cases?limit=25");
        state.cases = data.cases || [];
        setHtml("cases-table", table(state.cases, [
          { label: "Case", value: c => c.case_id },
          { label: "Status", html: c => badge(c.status, c.status === "open" ? "warn" : "info") },
          { label: "Priority", value: c => c.priority || c.severity || "" },
          { label: "Title", value: c => c.title || "" },
          { label: "Alert", value: c => c.source_alert_id || "" },
          { label: "Evidence", value: c => c.evidence_count ?? 0 }
        ], "No cases returned."));

        document.querySelectorAll("#cases-table tr.clickable").forEach(row => {
          row.addEventListener("click", () => selectCase(row.dataset.rowId));
        });
      } catch (error) {
        setHtml("cases-table", errorBox("Cases", error));
      }
    }

    async function selectCase(caseId) {
      state.selectedCaseId = caseId;
      try {
        const data = await get(`/api/cases/${encodeURIComponent(caseId)}`);
        setHtml("selected-case-box", kv([
          ["Case", caseId],
          ["Status", data.status || data.case?.status || ""],
          ["Assigned", data.assigned_to || data.case?.assigned_to || ""],
          ["Severity", data.severity || data.case?.severity || ""],
          ["Title", data.title || data.case?.title || ""]
        ]) + jsonBlock(data));
        toast(`Selected case ${caseId}`);
      } catch (error) {
        setHtml("selected-case-box", errorBox("Case detail", error));
      }
    }

    async function loadResponse() {
      const [playbooks, actions] = await Promise.all([
        safe("/api/response/playbooks", { playbooks: [] }),
        safe("/api/response/actions?limit=25", { actions: [] })
      ]);

      const playbookList = playbooks.playbooks || playbooks.items || [];
      setHtml("playbooks-box", table(playbookList, [
        { label: "Playbook", value: p => p.playbook_id || p.id },
        { label: "Name", value: p => p.name || p.title || "" },
        { label: "Type", value: p => p.action_type || p.type || "" }
      ], "No playbooks returned."));

      state.responses = actions.actions || [];
      setHtml("response-actions-table", table(state.responses, [
        { label: "Action", value: a => a.action_id },
        { label: "Case", value: a => a.case_id },
        { label: "Playbook", value: a => a.playbook_id },
        { label: "Status", html: a => badge(a.status, a.status === "executed_simulated" ? "good" : "warn") },
        { label: "Approval", value: a => a.approval_status || "" }
      ], "No response actions returned."));

      document.querySelectorAll("#response-actions-table tr.clickable").forEach(row => {
        row.addEventListener("click", () => selectResponse(row.dataset.rowId));
      });
    }

    async function selectResponse(actionId) {
      state.selectedResponseActionId = actionId;
      try {
        const data = await get(`/api/response/actions/${encodeURIComponent(actionId)}`);
        setHtml("selected-response-box", kv([
          ["Action", actionId],
          ["Status", data.status || data.action?.status || ""],
          ["Approval", data.approval_status || data.action?.approval_status || ""],
          ["Case", data.case_id || data.action?.case_id || ""],
          ["Playbook", data.playbook_id || data.action?.playbook_id || ""]
        ]) + jsonBlock(data));
        toast(`Selected response ${actionId}`);
      } catch (error) {
        setHtml("selected-response-box", errorBox("Response detail", error));
      }
    }

/* RXDR Flight 1 workflow clarity patch */
function rxdrApiBase() {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get("api");
    if (fromQuery) return fromQuery.replace(/\/$/, "");
  } catch (e) {}
  if (typeof state !== "undefined" && state.apiBase) return String(state.apiBase).replace(/\/$/, "");
  if (typeof state !== "undefined" && state.api) return String(state.api).replace(/\/$/, "");
  return "http://localhost:8080";
}

function rxdrToast(message, kind) {
  if (typeof toast === "function") {
    toast(message, kind || "info");
  } else {
    console.log("[RXDR]", message);
  }
}

async function rxdrPostJson(path, body) {
  const res = await fetch(rxdrApiBase() + path, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body || {})
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : {}; } catch (e) { data = {raw: text}; }
  if (!res.ok) {
    const msg = data && data.detail ? JSON.stringify(data.detail) : text;
    throw new Error(`${path} failed with HTTP ${res.status}: ${msg}`);
  }
  return data;
}

function rxdrCollectResponseActions() {
  if (typeof state === "undefined") return [];
  const candidates = [];
  const keys = [
    "responseActions",
    "actions",
    "responseActionList",
    "response_actions",
    "responseGovernanceActions"
  ];

  for (const key of keys) {
    const value = state[key];
    if (Array.isArray(value)) candidates.push(...value);
    if (value && Array.isArray(value.actions)) candidates.push(...value.actions);
  }

  if (state.response && Array.isArray(state.response.actions)) {
    candidates.push(...state.response.actions);
  }

  const seen = new Set();
  return candidates.filter((a) => {
    if (!a || !a.action_id) return false;
    if (seen.has(a.action_id)) return false;
    seen.add(a.action_id);
    return true;
  });
}

function rxdrSelectedCaseId() {
  if (typeof state === "undefined") return "";
  return (
    state.selectedCaseId ||
    state.selectedCase?.case_id ||
    state.activeCaseId ||
    state.caseId ||
    ""
  );
}

function rxdrSelectedAlertId() {
  if (typeof state === "undefined") return "";
  return (
    state.selectedAlert?.display_id ||
    state.selectedAlert?.alert_id ||
    state.selectedAlertId ||
    ""
  );
}

function rxdrResolveResponseAction() {
  if (typeof state === "undefined") return null;

  const actions = rxdrCollectResponseActions();
  const selectedCaseId = rxdrSelectedCaseId();

  const explicit =
    state.selectedResponseAction ||
    state.selectedAction ||
    state.activeResponseAction ||
    null;

  if (explicit && explicit.action_id && String(explicit.action_id).startsWith("ACT-")) {
    return explicit;
  }

  const explicitId =
    state.selectedResponseActionId ||
    state.selectedActionId ||
    state.activeResponseActionId ||
    "";

  if (explicitId && String(explicitId).startsWith("ACT-")) {
    const found = actions.find((a) => a.action_id === explicitId);
    return found || {action_id: explicitId};
  }

  if (selectedCaseId) {
    const pendingForCase = actions.find((a) =>
      a.case_id === selectedCaseId &&
      (a.status === "pending_approval" || a.approval_status === "pending")
    );
    if (pendingForCase) return pendingForCase;

    const anyForCase = actions.find((a) => a.case_id === selectedCaseId);
    if (anyForCase) return anyForCase;
  }

  return actions.find((a) => a.status === "pending_approval" || a.approval_status === "pending") ||
         actions[0] ||
         null;
}

function rxdrEnsureContextBar() {
  let bar = document.getElementById("rxdr-active-context");
  if (bar) return bar;

  bar = document.createElement("div");
  bar.id = "rxdr-active-context";
  bar.style.cssText = [
    "position: sticky",
    "top: 0",
    "z-index: 50",
    "margin: 0 0 14px 0",
    "padding: 10px 12px",
    "border: 1px solid #2d5f9a",
    "border-radius: 10px",
    "background: rgba(12, 31, 55, 0.96)",
    "color: #dbeafe",
    "font-size: 13px",
    "line-height: 1.5",
    "box-shadow: 0 6px 18px rgba(0,0,0,0.25)"
  ].join(";");

  const main = document.querySelector("main") || document.querySelector(".main") || document.body;
  main.prepend(bar);
  return bar;
}

function rxdrRenderActiveContext() {
  if (typeof state === "undefined") return;

  const bar = rxdrEnsureContextBar();
  const action = rxdrResolveResponseAction();
  const alertId = rxdrSelectedAlertId() || "none";
  const caseId = rxdrSelectedCaseId() || "none";
  const actionId = action?.action_id || "none";

  const workflow =
    state.selectedAlert?.workflow?.status ||
    state.selectedAlert?.workflow_status ||
    state.selectedAlert?.status ||
    "unknown";

  const assigned =
    state.selectedAlert?.workflow?.assigned_to ||
    state.selectedAlert?.assigned_to ||
    "unassigned";

  bar.innerHTML = `
    <b>Active Investigation Context</b>
    &nbsp; | &nbsp; Alert: <b>${alertId}</b>
    &nbsp; | &nbsp; Case: <b>${caseId}</b>
    &nbsp; | &nbsp; Response Action: <b>${actionId}</b>
    &nbsp; | &nbsp; Workflow: <b>${workflow}</b>
    &nbsp; | &nbsp; Assigned: <b>${assigned}</b>
    <div style="margin-top:4px;color:#93c5fd">
      Correct chain: selected alert -> selected case -> selected response action. Approve/Reject/Execute must use ACT-* action ID.
    </div>
  `;

  rxdrHighlightSelectedRows();
}

function rxdrHighlightSelectedRows() {
  const action = rxdrResolveResponseAction();
  const actionId = action?.action_id || "";
  const caseId = rxdrSelectedCaseId();

  document.querySelectorAll("tr").forEach((row) => {
    const txt = row.innerText || "";
    row.style.outline = "";
    row.style.backgroundColor = "";

    if (actionId && txt.includes(actionId)) {
      row.style.outline = "2px solid #f59e0b";
      row.style.backgroundColor = "rgba(245, 158, 11, 0.08)";
    } else if (caseId && txt.includes(caseId)) {
      row.style.outline = "1px solid #2563eb";
      row.style.backgroundColor = "rgba(37, 99, 235, 0.06)";
    }
  });
}

function rxdrBindWorkflowClicks() {
  if (window.__rxdrWorkflowClickBindingDone) return;
  window.__rxdrWorkflowClickBindingDone = true;

  document.addEventListener("click", (event) => {
    if (typeof state === "undefined") return;

    const row = event.target.closest("tr");
    if (!row) return;

    const text = row.innerText || "";

    const actionMatch = text.match(/ACT-[A-Za-z0-9-]+/);
    if (actionMatch) {
      const actionId = actionMatch[0];
      const action = rxdrCollectResponseActions().find((a) => a.action_id === actionId) || {action_id: actionId};
      state.selectedResponseAction = action;
      state.selectedResponseActionId = actionId;
      rxdrToast(`Selected response action ${actionId}`, "good");
      rxdrRenderActiveContext();
      return;
    }

    const caseMatch = text.match(/CASE-[A-Za-z0-9-]+/);
    if (caseMatch) {
      const caseId = caseMatch[0];
      state.selectedCaseId = caseId;
      if (!state.selectedCase || state.selectedCase.case_id !== caseId) {
        state.selectedCase = Object.assign({}, state.selectedCase || {}, {case_id: caseId});
      }
      rxdrToast(`Selected case ${caseId}`, "good");
      rxdrRenderActiveContext();
      return;
    }

    const alertMatch = text.match(/RXDR-ALERT-[A-Za-z0-9-]+/);
    if (alertMatch) {
      state.selectedAlertId = alertMatch[0];
      rxdrRenderActiveContext();
    }
  }, true);
}

async function rxdrRefreshResponseGovernance() {
  const refreshFns = [
    "loadResponseGovernance",
    "loadResponseActions",
    "loadCases",
    "loadSocWorkbench",
    "refreshAll",
    "loadAll"
  ];

  for (const fnName of refreshFns) {
    try {
      if (typeof window[fnName] === "function") {
        await window[fnName]();
      }
    } catch (e) {
      console.warn("[RXDR] refresh function failed", fnName, e);
    }
  }

  setTimeout(rxdrRenderActiveContext, 500);
}

function rxdrStartContextRenderer() {
  rxdrBindWorkflowClicks();
  rxdrRenderActiveContext();
  if (!window.__rxdrContextInterval) {
    window.__rxdrContextInterval = setInterval(rxdrRenderActiveContext, 1500);
  }
}

setTimeout(rxdrStartContextRenderer, 1000);
/* End RXDR Flight 1 workflow clarity patch */



    
async function responsePost(actionOrId, maybeAction) {
  let action = maybeAction || actionOrId;

  if (maybeAction && String(actionOrId || "").startsWith("ACT-")) {
    if (typeof state !== "undefined") {
      state.selectedResponseActionId = String(actionOrId);
      const found = rxdrCollectResponseActions().find((a) => a.action_id === state.selectedResponseActionId);
      state.selectedResponseAction = found || {action_id: state.selectedResponseActionId};
    }
  }

  const responseAction = rxdrResolveResponseAction();
  const actionId = responseAction?.action_id || "";

  if (!actionId || !String(actionId).startsWith("ACT-")) {
    rxdrToast("Select a response action row first. Approval/execution requires an ACT-* action ID, not a CASE-* ID.", "bad");
    rxdrRenderActiveContext();
    return;
  }

  const normalizedAction = String(action || "").trim();

  const payload =
    normalizedAction === "approve"
      ? {approved_by: "soc-lead-01", comment: `Approved from dashboard for ${actionId}`}
      : normalizedAction === "reject"
        ? {rejected_by: "soc-lead-01", reason: `Rejected from dashboard for ${actionId}`}
        : {executed_by: "soc-lead-01", mode: "simulated", comment: `Executed simulated response for ${actionId}`};

  try {
    const result = await rxdrPostJson(`/api/response/actions/${actionId}/${normalizedAction}`, payload);

    rxdrToast(`Response ${normalizedAction} completed for ${actionId}`, "good");

    if (typeof state !== "undefined") {
      state.selectedResponseActionId = actionId;
      state.selectedResponseAction = Object.assign({}, responseAction, result.action || result.response_action || {});
    }

    await rxdrRefreshResponseGovernance();
    rxdrRenderActiveContext();
    return result;
  } catch (err) {
    rxdrToast(`Response ${normalizedAction} failed: ${err.message}`, "bad");
    rxdrRenderActiveContext();
    console.error(err);
  }
}


    async function loadThreat() {
      const [model, lifecycle, tuning, suppressions] = await Promise.all([
        safe("/api/ml/model-card", {}),
        safe("/api/lifecycle/indices", { indices: [] }),
        safe("/api/tuning/recommendations", { recommendations: [] }),
        safe("/api/suppressions/rules", { rules: [] })
      ]);

      const indices = lifecycle.indices || [];
      const byName = name => indices.find(i => i.index === name) || {};
      setHtml("threat-signal-counts", kv([
        ["TI matches", byName("sec-ti-matches-000001").docs_count ?? "not reported"],
        ["ML findings", byName("sec-ml-000001").docs_count ?? "not reported"],
        ["XAI explanations", byName("sec-xai-000001").docs_count ?? "not reported"],
        ["NLP findings", byName("sec-nlp-000001").docs_count ?? "not reported"]
      ]));

      setHtml("model-card-box", model._error ? errorBox("Model card", model._error) : jsonBlock(model));

      const recs = tuning.recommendations || tuning.items || [];
      setHtml("tuning-box", table(recs, [
        { label: "Rule", value: r => r.rule_id || r.id || "n/a" },
        { label: "Reason", value: r => r.reason || r.summary || r.description || "n/a" },
        { label: "Status", value: r => r.status || r.state || "candidate" }
      ], "No tuning recommendations returned."));

      const rules = suppressions.rules || suppressions.suppressions || suppressions.items || [];
      setHtml("suppression-box", table(rules, [
        { label: "Suppression", value: r => r.suppression_id || r.id || "n/a" },
        { label: "Rule", value: r => r.rule_id || r.rule || "n/a" },
        { label: "Active", value: r => r.active ?? r.status ?? "n/a" },
        { label: "Hits", value: r => r.hit_count ?? 0 }
      ], "No suppression rules returned."));
    }

    async function loadCompliance() {
      const [summary, controls, lifecycle, indices] = await Promise.all([
        safe("/api/compliance/summary?limit=5", { evaluations: [] }),
        safe("/api/compliance/controls", { controls: [] }),
        safe("/api/lifecycle/summary?limit=5", {}),
        safe("/api/lifecycle/indices", { indices: [] })
      ]);

      const latest = summary.evaluations?.[0] || {};
      setHtml("compliance-summary-box", kv([
        ["Evaluations", summary.count ?? "Unavailable"],
        ["Latest Score", latest.score ?? "not evaluated"],
        ["Status", latest.status ?? "not reported"],
        ["Framework", latest.framework ?? "not reported"],
        ["Passed Controls", latest.passed_controls ?? "not reported"],
        ["Failed Controls", latest.failed_controls ?? "not reported"]
      ]));

      const controlRows = controls.controls || controls.results || latest.results || [];
      setHtml("compliance-controls-box", table(controlRows, [
        { label: "Control", value: c => c.control_id || c.id || "" },
        { label: "Name", value: c => c.name || c.domain || "" },
        { label: "Status", html: c => badge(c.status || "unknown", c.status === "passed" ? "good" : "warn") },
        { label: "Frameworks", value: c => Array.isArray(c.mapped_frameworks) ? c.mapped_frameworks.join(", ") : "" }
      ], "No controls returned."));

      setHtml("lifecycle-summary-box", jsonBlock(lifecycle));
      setHtml("indices-box", kv([
        ["Index Count", indices.count ?? indices.indices?.length ?? 0],
        ["Total Docs", indices.total_docs ?? "not reported"],
        ["Total Store Bytes", indices.total_store_bytes ?? "not reported"]
      ]) + table((indices.indices || []).slice(0, 25), [
        { label: "Index", value: i => i.index },
        { label: "Health", value: i => i.health },
        { label: "Docs", value: i => i.docs_count },
        { label: "Bytes", value: i => i.store_bytes },
        { label: "Tier", value: i => i.tier || "hot" }
      ], "No index inventory returned."));
    }

    async function loadPlatform() {
      const [health, pipeline, catalog, connHealth, source, gitops, tuning, suppressions] = await Promise.all([
        safe("/api/health/services", {}),
        safe("/api/system/pipeline/status", {}),
        safe("/api/connectors/catalog", {}),
        safe("/api/connectors/health", {}),
        safe("/api/source-health/summary", {}),
        safe("/api/gitops/status", {}),
        safe("/api/tuning/recommendations", { recommendations: [] }),
        safe("/api/suppressions/rules", { rules: [] })
      ]);

      setHtml("health-box", jsonBlock(health));
      setHtml("pipeline-box", jsonBlock(pipeline));
      setHtml("source-health-box", jsonBlock(source));
      setHtml("gitops-box", jsonBlock(gitops));

      const catalogItems = catalog.connectors || catalog.catalog || catalog.items || [];
      setHtml("connector-catalog-box", table(catalogItems, [
        { label: "Connector", value: c => c.name || c.connector_id || c.id || "" },
        { label: "Mode", value: c => c.mode || c.type || "" },
        { label: "Status", value: c => c.status || c.health || "" }
      ], catalog._error ? `Connector catalog unavailable: ${catalog._error}` : "No connector catalog records returned."));

      const healthItems = connHealth.checks || connHealth.connectors || connHealth.items || [];
      setHtml("connector-health-box", table(healthItems, [
        { label: "Connector", value: c => c.name || c.connector_id || c.id || "" },
        { label: "Status", html: c => badge(c.status || c.health || "unknown", String(c.status || c.health).includes("healthy") ? "good" : "warn") },
        { label: "Detail", value: c => c.message || c.detail || c.mode || "" }
      ], connHealth._error ? `Connector health unavailable: ${connHealth._error}` : "No connector health records returned."));

      const recs = tuning.recommendations || tuning.items || [];
      setHtml("platform-tuning-box", table(recs, [
        { label: "Rule", value: r => r.rule_id || r.id || "n/a" },
        { label: "Reason", value: r => r.reason || r.summary || r.description || "n/a" },
        { label: "Status", value: r => r.status || r.state || "candidate" }
      ], "No tuning recommendations returned."));

      const rules = suppressions.rules || suppressions.suppressions || suppressions.items || [];
      setHtml("platform-suppressions-box", table(rules, [
        { label: "Suppression", value: r => r.suppression_id || r.id || "n/a" },
        { label: "Rule", value: r => r.rule_id || r.rule || "n/a" },
        { label: "Active", value: r => r.active ?? r.status ?? "n/a" },
        { label: "Hits", value: r => r.hit_count ?? 0 }
      ], "No suppression rules returned."));
    }

    async function loadView(view) {
      if (view === "demo") return loadDemo();
      if (view === "executive") return loadExecutive();
      if (view === "soc") return loadSoc();
      if (view === "investigation") return loadInvestigation();
      if (view === "cases") return loadCases();
      if (view === "response") return loadResponse();
      if (view === "threat") return loadThreat();
      if (view === "compliance") return loadCompliance();
      if (view === "platform") return loadPlatform();
    }

    function wireEvents() {
      document.querySelectorAll(".nav button").forEach(btn => {
        btn.addEventListener("click", () => setView(btn.dataset.view));
      });

      document.getElementById("refresh-current").addEventListener("click", () => loadView(state.view));
      document.getElementById("data-scope").addEventListener("change", () => loadView(state.view));

      document.getElementById("demo-refresh").addEventListener("click", loadDemo);
      document.getElementById("demo-reset").addEventListener("click", () => {
        const rememberedRunId = state.lastDemoRunId || localStorage.getItem("rxdr.lastDemoRunId") || "";
        const demoRunId = prompt(
          "Enter demo_run_id to reset. This resets only that demo run, not all data.",
          rememberedRunId
        );

        if (!demoRunId || !demoRunId.trim()) {
          toast("Demo reset cancelled: demo_run_id is required", "bad");
          return;
        }

        const cleanRunId = demoRunId.trim();
        if (confirm(`Reset only demo_run_id ${cleanRunId}?`)) {
          runDemoAction("Reset demo data", "/api/demo/reset", { demo_run_id: cleanRunId });
        }
      });
      document.getElementById("demo-run-full").addEventListener("click", () => runDemoAction("Run full demo", "/api/demo/run-full", {}));
      document.getElementById("demo-bruteforce").addEventListener("click", () => runDemoAction("Run brute force scenario", "/api/demo/run-scenario", {
        scenario_id: "brute_force_success",
        scenario: "brute_force_success"
      }));
      document.getElementById("demo-staging").addEventListener("click", () => runDemoAction("Run data staging scenario", "/api/demo/run-scenario", {
        scenario_id: "data_staging",
        scenario: "data_staging"
      }));

      document.getElementById("assign-alert").addEventListener("click", () => workflowPost("assign", {
        assigned_to: actor(),
        actor: actor(),
        actor_role: actor()
      }));
      document.getElementById("set-investigating").addEventListener("click", () => workflowPost("status", {
        status: "investigating",
        actor: actor(),
        actor_role: actor()
      }));
      document.getElementById("set-alert-status").addEventListener("click", () => workflowPost("status", {
        status: document.getElementById("alert-status").value,
        actor: actor(),
        actor_role: actor()
      }));
      document.getElementById("add-alert-note").addEventListener("click", () => workflowPost("notes", {
        note: document.getElementById("alert-note").value,
        author: actor(),
        actor: actor(),
        actor_role: actor()
      }));

      document.getElementById("create-case-from-alert").addEventListener("click", async () => {
        if (!state.selectedAlertId) return toast("Select an alert first", "bad");
        try {
          const result = await post(`/api/cases/from-alert/${encodeURIComponent(state.selectedAlertId)}`, {
            title: `Investigation for ${state.selectedAlertId}`,
            priority: "high",
            severity: "high",
            assigned_to: actor(),
            actor: actor()
          });
          toast("Case created");
          await loadCases();
          if (result.case_id) await selectCase(result.case_id);
        } catch (error) {
          toast("Case creation failed", "bad");
          setHtml("selected-case-box", errorBox("Create case", error));
        }
      });

      document.getElementById("set-case-status").addEventListener("click", async () => {
        if (!state.selectedCaseId) return toast("Select a case first", "bad");
        try {
          await post(`/api/cases/${encodeURIComponent(state.selectedCaseId)}/status`, {
            status: document.getElementById("case-status").value,
            actor: actor()
          });
          toast("Case status updated");
          await loadCases();
          await selectCase(state.selectedCaseId);
        } catch (error) {
          setHtml("selected-case-box", errorBox("Case status", error));
        }
      });

      document.getElementById("add-case-note").addEventListener("click", async () => {
        if (!state.selectedCaseId) return toast("Select a case first", "bad");
        try {
          await post(`/api/cases/${encodeURIComponent(state.selectedCaseId)}/notes`, {
            note: document.getElementById("case-note").value,
            author: actor(),
            actor: actor()
          });
          toast("Case note added");
          await selectCase(state.selectedCaseId);
        } catch (error) {
          setHtml("selected-case-box", errorBox("Case note", error));
        }
      });

      document.getElementById("add-evidence").addEventListener("click", async () => {
        if (!state.selectedCaseId) return toast("Select a case first", "bad");
        try {
          await post(`/api/cases/${encodeURIComponent(state.selectedCaseId)}/evidence`, {
            title: document.getElementById("evidence-title").value || "Dashboard evidence metadata",
            description: document.getElementById("evidence-description").value || "Evidence metadata added from dashboard",
            evidence_type: "dashboard_note",
            source_uri: `dashboard://case/${state.selectedCaseId}`,
            actor: actor()
          });
          toast("Evidence metadata added");
          await loadCases();
          await selectCase(state.selectedCaseId);
        } catch (error) {
          setHtml("selected-case-box", errorBox("Add evidence", error));
        }
      });

      document.getElementById("create-response-action").addEventListener("click", async () => {
        if (!state.selectedCaseId) return toast("Select a case first", "bad");
        try {
          const playbook = document.getElementById("response-playbook").value;
          const result = await post(`/api/cases/${encodeURIComponent(state.selectedCaseId)}/response-actions`, {
            playbook_id: playbook,
            action_type: "simulated_response",
            title: document.getElementById("response-title").value,
            description: document.getElementById("response-description").value,
            requested_by: actor(),
            actor: actor()
          });
          toast("Response action created");
          await loadResponse();
          if (result.action_id) await selectResponse(result.action_id);
        } catch (error) {
          setHtml("selected-response-box", errorBox("Create response action", error));
        }
      });

      document.getElementById("approve-response").addEventListener("click", () => responsePost("approve"));
      document.getElementById("reject-response").addEventListener("click", () => responsePost("reject"));
      document.getElementById("execute-response").addEventListener("click", () => responsePost("execute"));

      document.getElementById("run-compliance").addEventListener("click", async () => {
        try {
          setHtml("compliance-summary-box", "Compliance evaluation running...");
          await post("/api/compliance/evaluate", { actor: actor() });
          toast("Compliance evaluation completed");
          await loadCompliance();
        } catch (error) {
          setHtml("compliance-summary-box", errorBox("Compliance evaluation", error));
        }
      });

      document.getElementById("run-lifecycle").addEventListener("click", async () => {
        try {
          setHtml("lifecycle-summary-box", "Lifecycle snapshot running...");
          await post("/api/lifecycle/snapshot", { actor: actor() });
          toast("Lifecycle snapshot completed");
          await loadCompliance();
        } catch (error) {
          setHtml("lifecycle-summary-box", errorBox("Lifecycle snapshot", error));
        }
      });
    }

    async function boot() {
      wireEvents();
      await checkApi();
      await Promise.all([
        loadDemo(),
        loadExecutive(),
        loadSoc(),
        loadCases(),
        loadResponse(),
        loadThreat(),
        loadCompliance(),
        loadPlatform()
      ]);
    }

    boot();
  