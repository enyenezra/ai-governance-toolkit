import { releaseResult, renderReadinessResult, renderRiskResult, renderTable } from "./workspace-results.jsx";

export function initializeWorkspace() {
  const byId = (id) => document.getElementById(id);
  const pages = [...document.querySelectorAll(".page")];
  let secret = "";
  let credentialType = "api_key";
  let session;
  let inventory = [];

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function showNotice(message = "") {
    byId("notice").textContent = message;
  }

  function authHeaders() {
    if (!secret) return {};
    return credentialType === "oidc" ? { Authorization: "Bearer " + secret } : { "X-API-Key": secret };
  }

  // One renderer for every error shape the API returns: FastAPI validation lists,
  // export 422 objects ({message, missing|unknown}), plain strings and unknown payloads.
  function errorDetail(detail) {
    if (detail === undefined || detail === null) return "";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((entry) => {
        if (!entry || typeof entry !== "object") return String(entry);
        const location = Array.isArray(entry.loc) ? entry.loc.slice(1).join(".") : "";
        const message = entry.msg ?? JSON.stringify(entry);
        return location ? location + " · " + message : String(message);
      }).join("; ");
    }
    if (typeof detail === "object") {
      const parts = [];
      if (typeof detail.message === "string" && detail.message) parts.push(detail.message);
      for (const key of ["missing", "unknown"]) {
        const value = detail[key];
        if (Array.isArray(value) && value.length) parts.push(key + ": " + value.join(", "));
        else if (typeof value === "string" && value) parts.push(key + ": " + value);
      }
      if (parts.length) return parts.join(" ");
      const keys = Object.keys(detail);
      return keys.length ? JSON.stringify(detail) : "";
    }
    return String(detail);
  }

  function responseError(response, value) {
    const error = new Error(errorDetail(value?.detail) || "Request failed.");
    error.status = response.status;
    return error;
  }

  async function readJson(response) {
    try {
      return await response.json();
    } catch {
      return undefined;
    }
  }

  async function request(path, method = "GET", data) {
    const response = await fetch("/v1" + path, {
      method,
      cache: "no-store",
      headers: {
        ...authHeaders(),
        "Content-Type": "application/json",
      },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
    const value = await readJson(response);
    if (!response.ok) throw responseError(response, value);
    return value;
  }

  async function requestBlob(path, method = "GET", data) {
    const response = await fetch("/v1" + path, {
      method,
      cache: "no-store",
      headers: {
        ...authHeaders(),
        "Content-Type": "application/json",
      },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
    if (!response.ok) throw responseError(response, await readJson(response));
    return { blob: await response.blob(), response };
  }

  // RFC 5987 wins over the legacy filename parameter; path components and unsafe
  // separators never reach the download attribute.
  function attachmentFilename(response, fallback) {
    const header = response.headers.get("Content-Disposition") || "";
    const extended = /filename\*\s*=\s*([^;]+)/i.exec(header);
    const plain = /filename\s*=\s*("([^"]*)"|[^;]+)/i.exec(header);
    let raw = "";
    if (extended) {
      const value = extended[1].trim().replace(/^"(.*)"$/, "$1");
      const parts = /^[^']*'[^']*'(.*)$/.exec(value);
      const payload = parts ? parts[1] : value;
      try {
        raw = decodeURIComponent(payload);
      } catch {
        raw = payload;
      }
    } else if (plain) {
      raw = (plain[2] ?? plain[1]).trim();
    }
    const base = raw.trim().replace(/^"(.*)"$/, "$1").split(/[\\/]/).pop().trim();
    return base || fallback;
  }

  function onSubmit(id, action) {
    byId(id).addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector("button");
      button.disabled = true;
      showNotice();
      try {
        await action(Object.fromEntries(new FormData(form)), form);
      } catch (error) {
        showNotice(error.message);
      } finally {
        button.disabled = false;
      }
    });
  }

  function table(target, columns, rows, empty = "No records yet.") {
    renderTable(byId(target), columns, rows, empty);
  }

  function list(items) {
    const result = node("ul");
    for (const item of items) result.append(node("li", item));
    return result;
  }

  function renderAssessment(report) {
    renderRiskResult(byId("risk-result"), report);
  }

  function renderReadiness(result) {
    renderReadinessResult(byId("readiness-result"), result);
  }

  function renderDraft(target, draft, published = false) {
    byId(target).replaceChildren(
      node("h3", draft.title),
      node("p", `${published ? "Published" : "Draft"} · ${draft.organisation.name} · Owner: ${draft.owner}`),
      node("p", `Scope: ${draft.scope} · Review every ${draft.review_days} days`),
      list(draft.clauses.map((clause) => `${clause.text} [${clause.control_id}]`)),
      ...(!published ? [node("p", "Requires human review before use.")] : []),
    );
  }

  async function runPolicyAction(operation) {
    showNotice();
    try {
      await operation();
    } catch (error) {
      showNotice(error.message);
    }
  }

  async function openPolicy(draft, selectedVersion) {
    const base = `/policy-drafts/${draft.id}/revisions`;
    const versions = await request(base);
    const latest = versions[0]?.version;
    const selected = selectedVersion ?? latest;
    const current = selected ? await request(`${base}/${selected}`) : null;
    renderDraft("draft-detail", current?.body ?? draft);
    const target = byId("draft-detail");
    if (current) {
      const picker = node("select");
      for (const { version } of versions) picker.append(new Option(`Revision ${version}`, version));
      picker.value = selected;
      picker.addEventListener("change", () => runPolicyAction(() => openPolicy(draft, Number(picker.value))));
      const label = node("label", "Version history");
      label.append(picker);
      target.append(label, node("p", `Review status: ${current.status.replaceAll("_", " ")} · Author: ${current.author}`));
      const previous = versions.find((entry) => entry.version < selected);
      if (previous) {
        const compare = node("button", `Compare with revision ${previous.version}`, "secondary");
        const result = node("div");
        compare.addEventListener("click", () => runPolicyAction(async () => {
          const redline = await request(`/policy-drafts/${draft.id}/compare?from_version=${previous.version}&to_version=${selected}`);
          result.replaceChildren(...(redline.changes.length ? redline.changes.map((change) => {
            const line = node("p");
            line.append(node("strong", change.clause_id), document.createTextNode(" "),
              node("del", change.before), document.createTextNode(" "), node("ins", change.after));
            return line;
          }) : [node("p", "No clause text changed.")]));
        }));
        target.append(compare, result);
      }
      if (current.events.length) target.append(list(current.events.map((event) =>
        `${event.action.replaceAll("_", " ")} · ${event.actor}${event.note ? " · " + event.note : ""}`)));
    }
    if (selected !== latest) return;
    if (!session.member_id) {
      target.append(node("p", "Use a named editor or reviewer key for policy revisions and decisions."));
      return;
    }

    const owned = current?.author === session.member_id;
    const open = current?.status === "draft";
    const pending = current?.status === "submitted";
    if (session.role === "editor" && (!current || (!pending && (!open || owned)))) {
      const form = node("form");
      for (const clause of (current?.body ?? draft).clauses) {
        const label = node("label", clause.id);
        const field = node("textarea");
        field.name = clause.id;
        field.value = clause.text;
        field.required = true;
        field.maxLength = 4000;
        label.append(field);
        form.append(label);
      }
      const save = node("button", "Save new revision");
      form.append(save);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        save.disabled = true;
        runPolicyAction(async () => {
          try {
            const clauseTexts = Object.fromEntries(new FormData(form));
            await request(base, "POST", { expected_version: latest ?? 0, clause_texts: clauseTexts });
            await openPolicy(draft);
            showNotice("Revision saved.");
          } finally {
            save.disabled = false;
          }
        });
      });
      target.append(form);
    }
    if (session.role === "editor" && owned && open) {
      const submit = node("button", "Submit revision for review", "secondary");
      submit.addEventListener("click", () => runPolicyAction(async () => {
        submit.disabled = true;
        try {
          await request(`${base}/${selected}/submit`, "POST");
          await openPolicy(draft);
          showNotice("Revision submitted.");
        } finally {
          submit.disabled = false;
        }
      }));
      target.append(submit);
    }
    if (current?.published_at) target.append(node("p", "This revision has been published."));
    if (session.role === "publisher" && current?.status === "approved" && !current.published_at
        && !owned && draft.created_by !== session.member_id
        && !current.events.some((event) => event.action === "approved" && event.actor === session.member_id)) {
      const publish = node("button", "Publish approved revision", "secondary");
      publish.addEventListener("click", () => runPolicyAction(async () => {
        publish.disabled = true;
        try {
          await request("/policy-publications", "POST", { draft_id: draft.id, version: selected });
          await openPolicy(draft);
          showNotice("Policy published for this organisation.");
        } finally {
          publish.disabled = false;
        }
      }));
      target.append(publish);
    }

    if (session.role === "reviewer" && pending && !owned && draft.created_by !== session.member_id) {
      const form = node("form");
      const label = node("label", "Decision rationale");
      const note = node("textarea");
      note.required = true;
      note.maxLength = 4000;
      label.append(note);
      form.append(label);
      const actions = [["approved", "Approve revision"], ["changes_requested", "Request changes"]];
      for (const [action, title] of actions) {
        const button = node("button", title);
        button.name = "decision";
        button.value = action;
        form.append(button);
      }
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        const button = event.submitter;
        if (!button) return;
        for (const action of form.querySelectorAll("button")) action.disabled = true;
        runPolicyAction(async () => {
          try {
            await request("/policy-reviews", "POST", {
              draft_id: draft.id, version: selected, action: button.value, note: note.value,
            });
            await openPolicy(draft);
            showNotice("Review decision recorded.");
          } finally {
            for (const action of form.querySelectorAll("button")) action.disabled = false;
          }
        });
      });
      target.append(form);
    }
  }

  async function openPublishedPolicy(draftId, version) {
    const policy = await request(`/published-policies/${draftId}/${version}`);
    renderDraft("published-detail", policy.body, true);
    const target = byId("published-detail");
    target.append(node("p", `Revision ${policy.version} · Published by ${policy.publisher}`));
    const downloads = node("p");
    for (const format of ["md", "docx", "pdf"]) {
      const button = node("button", "Download " + (format === "md" ? "Markdown" : format.toUpperCase()), "secondary");
      button.addEventListener("click", () => runPolicyAction(async () => {
        const response = await fetch(`/v1/published-policies/${draftId}/${version}/export/${format}`, {
          cache: "no-store", headers: authHeaders(),
        });
        if (!response.ok) throw new Error("The policy could not be exported.");
        const address = URL.createObjectURL(await response.blob());
        const link = node("a");
        link.href = address;
        link.download = `policy-${draftId}-${version}.${format}`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(address), 1000);
      }));
      downloads.append(button, document.createTextNode(" "));
    }
    target.append(downloads);
    if (session.member_id && ["auditor", "publisher"].includes(session.role)) {
      const summary = await request(`/published-policies/${draftId}/${version}/acknowledgement-summary`);
      target.append(node("p", `Acknowledgements: ${summary.acknowledged} of ${summary.active_members} active members`));
    }
    if (policy.acknowledged_at) {
      target.append(node("p", "You acknowledged this version."));
    } else if (policy.current && session.member_id) {
      const button = node("button", "Acknowledge this version");
      button.addEventListener("click", () => runPolicyAction(async () => {
        button.disabled = true;
        try {
          await request("/policy-acknowledgements", "POST", { draft_id: draftId, version });
          await openPublishedPolicy(draftId, version);
        } finally {
          button.disabled = false;
        }
      }));
      target.append(button);
    }
  }

  function renderInventory() {
    const term = byId("search").value.toLowerCase().trim();
    const rows = inventory.filter((item) => [item.id, item.name, item.owner].some(
      (value) => value?.toLowerCase().includes(term),
    ));
    table("entries", ["Name", "Type", "ID", "Owner"], rows.map((item) => [
      item.name, item.kind === "tool" ? "Application" : "Agent", item.id, item.owner,
    ]), "No matching systems.");
  }

  const TIER_LABELS = {
    unacceptable: "Critical",
    high: "High",
    limited: "Limited",
    minimal: "Minimal",
  };

  const SENSITIVITY_LABELS = {
    pii_phi: "PII / PHI",
    confidential: "Confidential",
    internal: "Internal",
    public: "Public",
  };

  function sensitivityLabel(value) {
    return SENSITIVITY_LABELS[value] ?? "—";
  }

  function badge(tier) {
    const element = node("span", TIER_LABELS[tier] ?? tier, "badge tier-" + (tier || "minimal"));
    if (tier === "unacceptable") element.title = "EU AI Act unacceptable tier";
    return element;
  }

  function domTable(columns, rows) {
    const scroll = node("div", undefined, "table-scroll");
    const element = node("table");
    const head = node("thead");
    const headRow = node("tr");
    for (const column of columns) {
      const cell = node("th", column);
      cell.scope = "col";
      headRow.append(cell);
    }
    head.append(headRow);
    const body = node("tbody");
    for (const values of rows) {
      const row = node("tr");
      for (const value of values) {
        const cell = node("td");
        if (value instanceof Node) cell.append(value);
        else cell.textContent = String(value ?? "—");
        row.append(cell);
      }
      body.append(row);
    }
    element.append(head, body);
    scroll.append(element);
    return scroll;
  }

  function metricCard(label, value) {
    const card = node("section", undefined, "card metric");
    card.append(node("strong", String(value)), node("span", label));
    return card;
  }

  function tierSummary(tier, score, status) {
    const line = node("p");
    line.append(badge(tier), document.createTextNode(`  ${score}/100 · ${String(status).replaceAll("_", " ")}`));
    return line;
  }

  function factorTable(result) {
    return domTable(["Factor", "Level", "Points", "Note"], result.factor_breakdown.map((factor) => [
      factor.label, `${factor.level}/3`, factor.points, factor.note,
    ]));
  }

  function actionList(result) {
    return list(result.required_actions.map((action) =>
      `${action.title} — ${action.detail}${action.framework_ref ? ` [${action.framework_ref}]` : ""}`));
  }

  const SYSTEM_STATUS_OPTIONS = [
    ["approved", "Approved"],
    ["in_review", "In review"],
    ["action_required", "Action required"],
    ["blocked", "Blocked"],
  ];

  function statusForm(system, assessment) {
    const approvalUnavailable = system.status === "blocked" || system.risk_tier === "unacceptable";
    const form = node("form");
    form.id = "system-status-form";
    form.className = "status-form";
    form.dataset.baselineStatus = system.status;

    const statusLabel = node("label", "New status");
    const statusField = node("select");
    statusField.name = "status";
    statusField.id = "system-status";
    for (const [value, label] of SYSTEM_STATUS_OPTIONS) {
      if (approvalUnavailable && value === "approved") continue;
      statusField.append(new Option(label, value));
    }
    if (![...statusField.options].some((option) => option.value === system.status)) {
      statusField.append(new Option(String(system.status).replaceAll("_", " "), system.status));
    }
    statusField.value = system.status;
    statusLabel.append(statusField);

    const justificationLabel = node("label", "Justification");
    const justification = node("textarea");
    justification.name = "justification";
    justification.id = "system-status-justification";
    justification.required = true;
    justification.minLength = 5;
    justification.maxLength = 500;
    justificationLabel.append(justification);

    const expected = node("input");
    expected.type = "hidden";
    expected.name = "expected_updated_at";
    expected.value = system.updated_at ?? "";

    const submit = node("button", "Update status");
    form.append(statusLabel, justificationLabel, expected, submit);
    if (approvalUnavailable) {
      form.append(node("p",
        "Approval is not offered while this system is blocked or rated Critical (unacceptable). Reassess the use case before approving it.",
        "hint"));
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const { status, justification: note } = Object.fromEntries(new FormData(form));
      if (status === form.dataset.baselineStatus) {
        showNotice("Select a different status.");
        return;
      }
      submit.disabled = true;
      showNotice();
      try {
        const payload = { status, justification: note };
        if (expected.value) payload.expected_updated_at = expected.value;
        const updated = await request(`/systems/${encodeURIComponent(system.id)}`, "PATCH", payload);
        renderSystemDetail(updated, assessment);
        byId("system-status")?.focus();
        showNotice("System status updated.");
        try {
          await loadSystems();
        } catch {
          // The write succeeded; a metrics refresh failure must not hide that.
        }
      } catch (error) {
        if (error.status === 409) {
          try {
            await openSystem(system.id);
          } catch (refreshError) {
            showNotice(refreshError.message);
            return;
          }
          const refreshed = byId("system-status-justification");
          if (refreshed) refreshed.value = note;
          byId("system-status")?.focus();
        }
        showNotice(error.message);
      } finally {
        submit.disabled = false;
      }
    });
    return form;
  }

  function renderSystemDetail(system, assessment) {
    const result = assessment.result;
    byId("system-detail").replaceChildren(
      node("h3", system.name + (system.sample ? " · sample" : "")),
      tierSummary(system.risk_tier, system.risk_score, system.status),
      node("p", `${system.owner} · ${system.department} · ${system.kind.replaceAll("_", " ")} · data: ${sensitivityLabel(system.data_sensitivity)}`),
      ...(system.vendor_model ? [node("p", "Vendor / model: " + system.vendor_model)] : []),
      ...(system.description ? [node("p", system.description)] : []),
      ...(session.role === "editor" ? [statusForm(system, assessment)] : []),
      node("h4", "Assessment rationale"), list(result.rationale),
      node("h4", "Factor breakdown"), factorTable(result),
      node("h4", "Required actions"), actionList(result),
      ...(result.assumptions.length ? [node("h4", "Assumptions"), list(result.assumptions)] : []),
    );
  }

  async function openSystem(systemId) {
    const [system, assessment] = await Promise.all([
      request(`/systems/${encodeURIComponent(systemId)}`),
      request(`/systems/${encodeURIComponent(systemId)}/assessment`),
    ]);
    renderSystemDetail(system, assessment);
  }

  function renderAiResult(body) {
    const result = body.assessment.result;
    byId("ai-assessment-result").replaceChildren(
      node("h3", body.system.name),
      tierSummary(result.eu_ai_act_tier, result.score, result.recommended_status),
      node("p", `Ruleset ${body.assessment.ruleset_version} · impact ${result.impact}/5 · likelihood ${result.likelihood}/5`),
      ...(result.prohibited_practice ? [node("p", "Prohibited-practice indicators apply: stop and obtain legal review.")] : []),
      node("h4", "Rationale"), list(result.rationale),
      node("h4", "Score breakdown"), factorTable(result),
      node("h4", "Required actions"), actionList(result),
      ...(result.assumptions.length ? [node("h4", "Assumptions"), list(result.assumptions)] : []),
    );
  }

  async function loadFrameworks() {
    const data = new FormData(byId("framework-filter"));
    const params = new URLSearchParams([...data].filter(([, value]) => value));
    const body = await request("/framework-library?" + params);
    byId("framework-count").textContent = `${body.count} documents · library version ${body.library_version}`;
    const target = byId("framework-list");
    if (!body.documents.length) {
      target.replaceChildren(node("p", "No documents match these filters."));
      return;
    }
    target.replaceChildren(...body.documents.map((document) => {
      const item = node("article", undefined, "framework-item");
      const head = node("div", undefined, "section-head");
      const open = node("button", "Read", "secondary");
      open.type = "button";
      open.setAttribute("aria-label", "Read " + document.title);
      open.addEventListener("click", () => runPolicyAction(() => openFramework(document.slug)));
      head.append(node("h3", document.title), open);
      item.append(
        head,
        node("p", `${document.issuer} · ${document.jurisdiction.toUpperCase()} · ${document.doc_type.replaceAll("_", " ")} · ${document.version_label} · ${document.status}`),
        node("p", document.summary),
      );
      return item;
    }));
  }

  function sourceLine(url) {
    const line = node("p");
    line.append(document.createTextNode("Source: "));
    const link = node("a", url);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    line.append(link);
    return line;
  }

  async function openFramework(slug) {
    const body = await request(`/framework-library/${encodeURIComponent(slug)}`);
    const document = body.document;
    byId("framework-detail").replaceChildren(
      node("h3", document.title),
      node("p", `${document.issuer} · ${document.version_label} · ${document.status}`),
      node("h4", "Key requirements"),
      list(document.requirements.map((item) => `${item.text} (${item.ref})`)),
      node("h4", "Implementation checklist"),
      list(document.checklist.map((item) =>
        item.evidence_hint ? `${item.label} — ${item.evidence_hint}` : item.label)),
      ...(document.note ? [node("p", document.note)] : []),
      sourceLine(document.source_url),
      node("p", body.disclaimer),
    );
  }

  async function loadSystems() {
    const data = new FormData(byId("system-filter"));
    const params = new URLSearchParams([...data].filter(([, value]) => value));
    const [summary, body] = await Promise.all([
      request("/systems/summary"),
      request("/systems?" + params),
    ]);
    byId("system-metrics").replaceChildren(
      metricCard("Registered systems", summary.total),
      metricCard("Critical or high", summary.high_or_unacceptable),
      metricCard("Approved", summary.by_status.approved ?? 0),
      metricCard("Average score", summary.average_risk_score),
    );
    const target = byId("system-list");
    if (!body.systems.length) {
      target.replaceChildren(node("p", "No systems match these filters. Run a use-case assessment to add one."));
      return;
    }
    target.replaceChildren(domTable(
      ["System", "Department", "Vendor / model", "Sensitivity", "Tier", "Score", "Status", "Owner"],
      body.systems.map((system) => {
        const open = node("button", system.name + (system.sample ? " (sample)" : ""), "secondary");
        open.type = "button";
        open.addEventListener("click", () => runPolicyAction(() => openSystem(system.id)));
        return [
          open,
          system.department,
          system.vendor_model || "—",
          sensitivityLabel(system.data_sensitivity),
          badge(system.risk_tier),
          system.risk_score,
          system.status.replaceAll("_", " "),
          system.owner,
        ];
      }),
    ));
  }

  let documentTemplates = null;

  async function loadDocuments() {
    if (!documentTemplates) {
      const body = await request("/export-templates");
      documentTemplates = body.templates;
      byId("doc-template").replaceChildren(...documentTemplates.map((template) =>
        new Option(template.name, template.id)));
    }
    renderDocumentFields();
  }

  function documentFormat() {
    return byId("document-form").elements.namedItem("format")?.value === "pdf" ? "pdf" : "markdown";
  }

  function syncDocumentFormat() {
    byId("doc-generate").textContent = documentFormat() === "pdf" ? "Generate PDF" : "Generate Markdown";
  }

  function resetDocumentOutput() {
    const link = byId("doc-download");
    if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
    link.removeAttribute("href");
    link.removeAttribute("download");
    link.hidden = true;
    link.textContent = documentFormat() === "pdf" ? "Download PDF" : "Download Markdown";
    byId("doc-preview").textContent = "Choose a template to begin.";
  }

  function renderDocumentFields() {
    if (!documentTemplates) return;
    const template = documentTemplates.find((entry) => entry.id === byId("doc-template").value);
    if (!template) return;
    resetDocumentOutput();
    byId("doc-fields").replaceChildren(...template.fields.map((field) => {
      const label = node("label", field.label + (field.required ? " *" : ""));
      const input = field.multiline ? node("textarea") : node("input");
      input.name = field.key;
      input.maxLength = 4000;
      input.required = field.required;
      if (field.hint) label.append(node("small", field.hint, "hint"));
      label.append(input);
      return label;
    }));
  }

  const load = {
    async overview() {
      await loadTrend();
      const [profile, tools, agents, reports, adaptive, legacy] = await Promise.all([
        request("/organisation"), request("/inventory?kind=tool&limit=100"),
        request("/inventory?kind=agent&limit=100"), request("/reports?limit=10"),
        request("/readiness/adaptive/results?limit=1"), request("/readiness/assessments?limit=1"),
      ]);
      const readiness = adaptive.length ? adaptive : legacy;
      byId("scope").textContent = profile?.name || session.organisation_id || "Complete organisation setup to name this workspace.";
      const metric = (label, value) => {
        const card = node("section", undefined, "card metric");
        card.append(node("strong", value), node("span", label));
        return card;
      };
      const capped = (count) => count === 100 ? "100+" : count;
      byId("metrics").replaceChildren(
        metric("AI applications", capped(tools.length)),
        metric("AI agents", capped(agents.length)),
        metric("High risk in last 10 reports", reports.filter((report) => report.assessment.risk === "high").length),
        metric("Latest readiness", readiness.length ? `${readiness[0].score}%` : "—"),
      );
      table("recent", ["Agent", "Asset", "Action", "Risk", "Score"], reports.map((report) => [
        report.request.agent_id, report.request.asset_id, report.request.action,
        report.assessment.risk, report.risk_score,
      ]));
    },
    async organisation() {
      const form = byId("organisation-form");
      form.hidden = true;
      const profile = await request("/organisation");
      form.reset();
      if (profile) {
        for (const [key, value] of Object.entries(profile)) form.elements.namedItem(key).value = value;
      }
      form.hidden = session.role !== "editor";
      byId("profile-read").textContent = session.role !== "editor"
        ? profile ? `${profile.name} · ${profile.sector} · ${profile.jurisdiction} · ${profile.adoption_stage}`
          : "Organisation setup is incomplete."
        : "";
    },
    async inventory() {
      const [tools, agents] = await Promise.all([
        request("/inventory?kind=tool&limit=100"), request("/inventory?kind=agent&limit=100"),
      ]);
      inventory = [...tools, ...agents];
      renderInventory();
    },
    async readiness() {
      const params = "?handles_sensitive_data=" + byId("sensitive-readiness").checked;
      const [questionnaire, results] = await Promise.all([
        request("/readiness/adaptive" + params), request("/readiness/adaptive/results?limit=1"),
      ]);
      const questions = Object.entries(questionnaire.questions).map(([key, prompt]) => {
        const label = node("label", prompt);
        const select = node("select");
        select.name = key;
        select.required = true;
        select.append(new Option("Select status", ""), new Option("In place", "in_place"),
          new Option("Partially in place", "partial"), new Option("Missing", "missing"));
        label.append(select);
        return label;
      });
      byId("questions").replaceChildren(...questions);
      renderReadiness(results[0]);
    },
    async risk() {
      const reports = await request("/reports?limit=1");
      renderAssessment(reports[0]);
    },
    async generator() {
      const templates = await request("/policy-templates");
      byId("templates").replaceChildren(...templates.map((entry) => new Option(entry.title, entry.id)));
    },
    async library() {
      const drafts = await request("/policy-drafts");
      const buttons = drafts.map((draft) => {
        const button = node("button", draft.title, "secondary");
        button.type = "button";
        button.addEventListener("click", () => runPolicyAction(() => openPolicy(draft)));
        const entry = node("p");
        entry.append(button);
        return entry;
      });
      byId("drafts").replaceChildren(...(buttons.length ? buttons : [node("p", "No saved drafts yet.")]));
    },
    async published() {
      const [policies, schedule, reminders] = await Promise.all([
        request("/published-policies"), request("/policy-review-schedule"), request("/review-reminders"),
      ]);
      table("review-schedule", ["Policy", "Due date", "Status"], schedule.map((policy) => [
        policy.title, policy.due_date, policy.due ? "Due" : "Scheduled",
      ]), "No reviews scheduled.");
      table("policy-reminders", ["Policy", "Revision", "Due date"], reminders.map((item) => [item.title, item.version, item.due_date]), "No queued reminders.");
      const entries = policies.map((policy) => {
        const entry = node("p");
        const button = node("button", policy.title, "secondary");
        button.type = "button";
        button.addEventListener("click", () => runPolicyAction(() => openPublishedPolicy(policy.draft_id, policy.version)));
        entry.append(button);
        return entry;
      });
      byId("published-list").replaceChildren(...(entries.length ? entries : [node("p", "No published policies yet.")]));
    },
    async operations() {
      const panel = byId("control-effectiveness-panel");
      panel.hidden = !session.member_id || !["editor", "publisher", "auditor"].includes(session.role);
      if (!panel.hidden) await loadControlEffectiveness();
      const metrics = await request("/monitoring");
      const labels = { open_incidents: "Open incidents", high_residual_risks: "High residual risks",
        rotations_due: "Rotations due", failed_control_checks: "Failed control tests" };
      byId("monitoring-summary").replaceChildren(...Object.entries(labels).map(([key, label]) => {
        const card = node("section", undefined, "card metric");
        card.append(node("strong", metrics[key]), node("span", label));
        return card;
      }));
      const kind = byId("register-kind").value;
      const items = await request("/registers/" + encodeURIComponent(kind));
      table("register-list", ["ID", "Title", "Status", "Version"], items.map((item) => [
        item.id, item.title, item.status ?? item.result ?? "Recorded", item.version,
      ]));
    },
    async access() {
      byId("request-panel").hidden = !session.member_id;
      if (!session.member_id) {
        byId("access-queue").replaceChildren(node("p", "Sign in as a named member to use access requests."));
        return;
      }
      const requests = await request("/access-requests");
      byId("access-queue").replaceChildren(...(requests.length ? requests.map(renderAccessRequest)
        : [node("p", "No access requests yet.")]));
    },
    async notifications() {
      const rows = await request("/notifications");
      table("notification-list", ["Event", "Priority", "Channel", "Status", "Attempts", "Last error"], rows.map((item) => [
        item.action, item.priority, item.channel, item.state, item.attempts, item.last_error,
      ]), "No notifications yet.");
      const canConfigure = session.role === "editor" && Boolean(session.member_id);
      byId("notification-preferences").hidden = !canConfigure;
      if (!canConfigure) return;
      const settings = await request("/notifications/settings");
      const form = byId("notification-settings-form");
      byId("notification-destinations").textContent = settings.available_channels.length
        ? "Available channels: " + settings.available_channels.join(", ")
        : "Outbound delivery requires an operator-configured destination.";
      for (const option of form.querySelectorAll('input[name="channels"]')) {
        option.disabled = !settings.available_channels.includes(option.value);
        option.checked = settings.preferences.channels.includes(option.value) && !option.disabled;
      }
      form.elements.namedItem("minimum_priority").value = settings.preferences.minimum_priority;
      byId("notification-events").replaceChildren(...Object.entries(settings.event_priorities).map(([event, priority]) =>
        new Option(`${event} · ${priority}`, event, false, settings.preferences.events.includes(event))));
    },
    async security() {
      const [findings, restrictions] = await Promise.all([request("/security-findings"), request("/containment")]);
      byId("containment-publisher").hidden = !session.member_id || session.role !== "publisher";
      table("security-findings", ["Finding ID", "Rule", "Agent", "Severity", "Evidence IDs"], findings.map((item) => [
        item.id, item.rule.replaceAll("_", " "), item.agent_id, item.severity, item.evidence_ids.join(", "),
      ]));
      table("containment-list", ["Request ID", "Agent", "Status", "Expires"], restrictions.map((item) => [
        item.id, item.agent_id, item.status, item.expires_at || item.approval_expires_at,
      ]));
    },
    async providers() {
      const rows = await request("/providers");
      byId("provider-publish").hidden = !session.member_id || session.role !== "publisher";
      table("provider-coverage", ["Provider", "Status", "Controls supported at gateway", "Version", "Last verified"], rows.map((row) => [
        row.name, row.status.replaceAll("_", " "), Object.keys(row.capabilities).filter((key) => row.capabilities[key] === "gateway").join(", "),
        row.deployment?.version, row.verification ? new Date(row.verification.verified_at).toLocaleString() : "—",
      ]));
      const evidence = byId("provider-evidence");
      const previousResults = byId("provider-evidence-table");
      if (previousResults) releaseResult(previousResults);
      evidence.replaceChildren();
      if (session.member_id && ["auditor", "publisher"].includes(session.role) && rows.length) {
        const label = node("label", "Provider for check evidence");
        const select = node("select");
        select.append(new Option("Select provider", ""), ...rows.map((row) => new Option(row.name, row.id)));
        const results = node("div");
        results.id = "provider-evidence-table";
        label.append(select);
        evidence.append(label, results);
        select.addEventListener("change", () => runPolicyAction(async () => {
          const provider = select.value;
          if (!provider) { releaseResult(results); return; }
          const checks = await request("/provider-checks/" + encodeURIComponent(provider));
          if (!results.isConnected || select.value !== provider) return;
          renderTable(results, ["Check ID", "Revision", "Model", "Decision"], checks.map((check) => [
            check.id, check.version, check.model, check.decision,
          ]), "No records yet.");
        }));
      }
    },
    async guardrails() {
      const [states, rules, checks] = await Promise.all([
        request("/guardrails"), request("/guardrail-rules"), request("/guardrail-verifications"),
      ]);
      byId("gate-authoring").hidden = session.role !== "editor" || !session.member_id;
      byId("gate-publishing").hidden = session.role !== "publisher" || !session.member_id;
      byId("gate-rule").replaceChildren(new Option("No rule (suspend or resume)", ""),
        ...rules.map((rule) => new Option(`${rule.scope.agent_id} · ${rule.decision} · ${rule.id}`, rule.id)));
      table("gate-states", ["Agent", "State", "Rule", "Version"], states.map((state) => [
        state.agent_id, state.suspended ? "Suspended" : state.revision_id ? "Rule active" : "Default deny",
        state.revision_id, state.version,
      ]));
      table("gate-rules", ["Agent", "Decision", "Rule ID"], rules.map((rule) => [
        rule.scope.agent_id, rule.decision, rule.id,
      ]));
      table("gate-verifications", ["Agent", "Version", "Result"], checks.map((check) => [
        check.agent_id, check.deployment_version, check.matched ? "Matched" : "Mismatch",
      ]));
    },
    async directory() {
      const members = await request("/identity/members");
      table("managed-members", ["Member", "Role", "Status", "Groups", "Version"], members.map((member) => [
        member.member_id, member.role, member.state, member.groups.join(", "), member.version,
      ]));
    },
    async discovery() {
      const [connections, evidence] = await Promise.all([
        request("/workspace-discovery/connections"), request("/workspace-discovery/evidence"),
      ]);
      table("connected-evidence", ["Finding", "Source", "Evidence", "Collected", "Coverage"], evidence.map((item) => [
        item.name, item.source, item.interpretation, new Date(item.collected_at).toLocaleString(),
        item.partial ? "Partial" : "Complete within selected sources",
      ]), "No cloud evidence collected yet.");
      const names = { microsoft365: "Microsoft 365", "google-workspace": "Google Workspace" };
      byId("connected-providers").replaceChildren(...connections.map((connection) => {
        const card = node("section", undefined, "card");
        const admin = node("a", "Open administrator portal");
        admin.href = connection.admin_portal;
        admin.target = "_blank";
        admin.rel = "noopener noreferrer";
        card.append(node("h2", names[connection.provider]), admin, node("p",
          connection.configured ? (connection.disconnected ? "Disconnected" : connection.scheduled ? "Scheduled sync enabled" : "Configured for manual sync")
            : "Administrator authorisation and deployment configuration required."));
        if (connection.enabled_sources.length) card.append(node("p", "Configured sources: " + connection.enabled_sources.join(", ")));
        if (connection.last_attempt) {
          const attempt = connection.last_attempt;
          card.append(node("p", `Latest attempt ${new Date(attempt.at).toLocaleString()} · ${attempt.status}`));
        }
        if (connection.last_result) {
          const result = connection.last_result;
          card.append(node("p", `Last successful sync ${new Date(result.synced_at).toLocaleString()} · ${result.new_findings} new findings · ${result.devices_observed} devices${result.partial ? " · Partial coverage" : ""}`));
        }
        if (session.role !== "editor" || !session.member_id || !connection.configured) return card;
        const base = "/workspace-discovery/" + connection.provider;
        const action = (title, operation) => {
          const button = node("button", title, "secondary");
          button.addEventListener("click", () => runPolicyAction(async () => {
            button.disabled = true;
            try { await operation(); } finally { button.disabled = false; }
          }));
          card.append(button, document.createTextNode(" "));
        };
        action(connection.disconnected ? "Reconnect" : "Disconnect", async () => {
          await request(base + "/connection", "PUT", { enabled: connection.disconnected });
          await load.discovery();
        });
        if (connection.disconnected) return card;
        action("Preview", async () => {
          const result = await request(base + "/preview", "POST");
          byId("connected-preview").replaceChildren(
            node("p", `Sources: ${result.sources.join(", ")} · ${result.partial ? "Partial coverage" : "Provider page complete"}`),
            list([...result.applications.map((item) => `${item.name} · ${item.source}`),
              ...result.devices.map((item) => `${item.name} · ${item.source}`)]),
          );
        });
        action("Sync now", async () => {
          const result = await request(base + "/sync", "POST");
          await load.discovery();
          showNotice(`Discovered ${result.new_findings} new review items and observed ${result.devices_observed} devices.`);
        });
        action(connection.scheduled ? "Disable scheduled sync" : "Enable scheduled sync", async () => {
          await request(base + "/schedule", "PUT", { enabled: !connection.scheduled });
          await load.discovery();
        });
        return card;
      }));
    },
    devices: () => loadDevices(0),
    async executive() {
      if (!session.member_id || !["editor", "auditor", "publisher"].includes(session.role)) {
        throw new Error("Executive reports require a named governance role.");
      }
      const reports = await request("/board-reports");
      byId("board-list").replaceChildren(...reports.map((report) => {
        const card = node("section", undefined, "card");
        const { start, end, template } = report.scope;
        card.append(node("h2", `${template} · ${start} to ${end}`),
          node("p", `${report.metrics.assessments} assessments · ${report.metrics.high_risk_assessments} high risk`),
          list(report.recommended_actions));
        const details = node("details");
        details.append(node("summary", "Report metrics"), list(Object.entries(report.metrics).map(
          ([name, value]) => `${name.replaceAll("_", " ")} · ${value}`)));
        card.append(details);
        for (const format of ["json", "csv", "pdf", "docx"]) {
          const button = node("button", `Download ${format.toUpperCase()}`, "secondary");
          button.type = "button";
          button.addEventListener("click", async () => {
            try {
              const result = await fetch(`/v1/board-reports/${encodeURIComponent(report.id)}/export/${format}`,
                { headers: authHeaders(), cache: "no-store" });
              if (!result.ok) throw new Error("Report download failed.");
              const url = URL.createObjectURL(await result.blob());
              const link = node("a");
              link.href = url;
              link.download = `aigovkit-${report.id}.${format}`;
              link.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
            } catch (error) { showNotice(error.message); }
          });
          card.append(button);
        }
        return card;
      }));
      if (!reports.length) byId("board-list").append(node("p", "No executive reports yet."));
      if (session.role === "editor") {
        const schedule = await request("/board-reports/schedule");
        const fields = byId("board-schedule").elements;
        fields.namedItem("enabled").checked = schedule.enabled;
        fields.namedItem("days").value = schedule.days;
      }
      const canInspect = ["editor", "auditor"].includes(session.role);
      byId("export-history-panel").hidden = !canInspect;
      byId("reassessment-panel").hidden = !canInspect;
      if (canInspect) {
        const tasks = await request("/reassessments");
        table("reassessment-list", ["Record", "Owner", "Due"], tasks.map((task) => [
          task.title, task.owner, task.due,
        ]));
      }
      if (canInspect) {
        const history = await request("/audit-exporter/history");
        table("export-history", ["Batch", "State", "Attempts", "Last error"], history.map((row) => [
          row.batch_id, row.state, row.attempts, row.last_error,
        ]));
      }
    },
    async training() {
      byId("learning-assign-button").disabled = true;
      const courses = await request("/learning/courses");
      const drafts = byId("course-drafts");
      drafts.replaceChildren();
      byId("course-edit-panel").hidden = !session.member_id || session.role !== "editor";
      if (session.member_id && ["editor", "publisher"].includes(session.role)) {
        for (const draft of await request("/learning/course-drafts")) {
          const card = node("section", undefined, "card");
          card.append(node("h2", draft.title), node("p", `Revision ${draft.revision} · ${draft.published_id ? "Published" : "Draft"}`),
            node("p", draft.lesson), node("p", draft.question),
            list(draft.choices.map((choice, index) => index === draft.correct_choice ? choice + " (correct)" : choice)));
          const editor = session.role === "editor";
          if (editor || !draft.published_id) {
            const button = node("button", editor ? "Edit draft" : "Publish course", "secondary");
            button.type = "button";
            button.addEventListener("click", async () => {
              if (editor) {
                const fields = {
                  ...draft, first: draft.choices[0], second: draft.choices[1],
                };
                for (const field of byId("course-editor").elements) {
                  if (field.name in fields) field.value = fields[field.name];
                }
                byId("course-editor").elements.namedItem("title").focus();
                return;
              }
              try {
                await request(`/learning/course-drafts/${encodeURIComponent(draft.course_id)}/publish`,
                  "POST", { expected_revision: draft.revision });
                await load.training();
                showNotice("Course published.");
              } catch (error) { showNotice(error.message); }
            });
            card.append(button);
          }
          drafts.append(card);
        }
      }
      byId("learning-course-select").replaceChildren(...courses.map((course) => {
        const option = node("option", course.title);
        option.value = course.id;
        return option;
      }));
      const canManage = session.member_id && session.role === "editor";
      byId("enrolment-panel").hidden = !canManage;
      if (canManage) {
        byId("enrolment-course").replaceChildren(...byId("learning-course-select").cloneNode(true).children);
        const rules = await request("/learning/enrolment-rules");
        const names = new Map(courses.map((course) => [course.id, course.title]));
        table("enrolment-rules", ["Rule", "Course", "Role", "Group", "Active", "Refresher days"], rules.map(
          (rule) => [rule.id, names.get(rule.course_id) || rule.course_id, rule.role, rule.group,
            rule.enabled ? "Yes" : "No", rule.refresher_days]));
      }
      const assignments = session.member_id ? await request("/learning/assignments") : [];
      byId("learning-assignments").replaceChildren(...await Promise.all(assignments.map(async (assignment) => {
        const course = courses.find((entry) => entry.id === assignment.course_id) ||
          await request(`/learning/courses/${encodeURIComponent(assignment.course_id)}`);
        const card = node("section", undefined, "card");
        card.append(node("h2", course.title), node("p", `${assignment.learner} · Due ${assignment.due} · ${assignment.status}`));
        if (assignment.score !== null) card.append(node("p", `Score ${assignment.score}%`));
        if (assignment.learner === session.member_id && assignment.status === "assigned") {
          card.append(node("p", course.lesson), node("h3", course.question));
          course.choices.forEach((choice, index) => {
            const button = node("button", choice, "secondary");
            button.type = "button";
            button.addEventListener("click", async () => {
              try {
                const result = await request(`/learning/assignments/${assignment.id}/answer`, "POST", { choice: index });
                await load.training();
                showNotice(result.status === "completed" ? "Training completed." : "Review the lesson and try again.");
              } catch (error) { showNotice(error.message); }
            });
            card.append(button);
          });
        }
        return card;
      })));
      byId("learning-assign-button").disabled = false;
      byId("training-completion").hidden = !session.member_id;
      byId("course-list").replaceChildren(...courses.map((course) => {
        const section = node("section", undefined, "card");
        section.append(node("h2", course.title), node("p", course.lesson));
        return section;
      }));
    },
    audit: () => loadAudit(),
    async controls() {
      const controls = await request("/controls");
      table("control-list", ["Control", "Description", "Status"], controls.map((control) => [
        control.id, control.description, control.status,
      ]));
    },
    "assess-ai": () => {},
    systems: () => loadSystems(),
    "framework-library": () => loadFrameworks(),
    documents: () => loadDocuments(),
  };

  function renderAccessRequest(item) {
    const entry = node("section", undefined, "card");
    entry.append(node("h3", `${item.request.simulation.agent_id} · ${item.request.simulation.action}`),
      node("p", `${item.requester} · ${item.status}`), node("p", item.request.justification),
      list(item.assessment.reasons));
    const canReview = session.role === "reviewer" && item.requester !== session.member_id && item.status === "pending";
    const canRenew = item.requester === session.member_id && item.status === "approved";
    if (!canReview && !canRenew) return entry;
    const form = node("form");
    const label = node("label", canReview ? "Decision rationale" : "Recertification justification");
    const note = node("textarea");
    note.required = true;
    note.maxLength = 500;
    label.append(note);
    form.append(label);
    for (const [action, title] of (canReview ? [["approved", "Approve recommendation"], ["denied", "Deny"]]
      : [["renew", "Request recertification"]])) {
      if (action === "approved" && item.assessment.disposition === "deny") continue;
      const button = node("button", title);
      button.value = action;
      form.append(button);
    }
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const button = event.submitter;
      if (!button) return;
      button.disabled = true;
      runPolicyAction(async () => {
        try {
          if (canReview) await request("/access-decisions", "POST", {
            request_id: item.id, decision: button.value, rationale: note.value,
          });
          else await request("/access-recertifications", "POST", { request_id: item.id, justification: note.value });
          await load.access();
        } finally {
          button.disabled = false;
        }
      });
    });
    entry.append(form);
    return entry;
  }

  async function loadAudit(before) {
    const events = await request("/audit-events?limit=20" + (before ? "&before=" + before : ""));
    table("audit-events", ["Time", "Actor", "Credential", "Action", "Resource", "Revision"], events.map((event) => [
      new Date(event.occurred_at).toLocaleString(), event.actor_id ?? "Shared key", event.credential,
      event.action, `${event.resource_type} / ${event.resource_id}`, event.version,
    ]), "No more events.");
    byId("audit-more").hidden = events.length < 20;
    byId("audit-more").onclick = () => runPolicyAction(() => loadAudit(events.at(-1).event_id));
    byId("audit-newest").hidden = !before;
  }
  byId("audit-newest").addEventListener("click", () => runPolicyAction(() => loadAudit()));

  async function navigate() {
    if (!session) return;
    const hash = location.hash.slice(1);
    const active = Object.hasOwn(load, hash) ? hash : "overview";
    for (const page of pages) page.hidden = page.id !== active;
    for (const link of document.querySelectorAll("nav a")) {
      if (link.hash === "#" + active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    showNotice();
    try {
      await load[active]();
    } catch (error) {
      showNotice(error.message);
    }
  }

  byId("credential-type").addEventListener("change", (event) => {
    const oidc = event.target.value === "oidc";
    byId("credential-label").textContent = oidc ? "OIDC access token" : "Organisation API key";
    event.target.form.elements.namedItem("key").maxLength = oidc ? 8192 : 256;
  });
  onSubmit("login-form", async ({ key, credential }, form) => {
    secret = key.trim();
    credentialType = credential;
    form.elements.namedItem("key").value = "";
    try {
      session = await request("/session");
    } catch (error) {
      secret = "";
      throw error;
    }
    await enterWorkspace();
  });

  async function enterWorkspace() {
    for (const element of document.querySelectorAll("[data-write]")) element.hidden = session.role !== "editor";
    byId("executive-link").hidden = !session.member_id || !["editor", "auditor", "publisher"].includes(session.role);
    byId("audit-link").hidden = session.role !== "auditor";
    byId("directory-link").hidden = session.role !== "identity_admin";
    byId("login").hidden = true;
    byId("workspace").hidden = false;
    byId("signout").hidden = false;
    await navigate();
  }
  byId("signout").addEventListener("click", async () => {
    const result = await fetch("/v1/sso/logout", { method: "POST" });
    if (result.ok) location.reload();
    else showNotice("Sign-out could not finish. Try again.");
  });
  fetch("/v1/sso/status", { cache: "no-store" })
    .then((response) => response.json()).then((value) => { byId("sso-link").hidden = !value.available; })
    .catch(() => {});
  request("/session").then((value) => {
    session = value;
    return enterWorkspace();
  }).catch(() => {});
  window.addEventListener("hashchange", navigate);
  byId("search").addEventListener("input", renderInventory);

  function toggleField(control, container, visible) {
    const field = byId(container);
    const input = field.querySelector("input");
    const change = () => {
      field.hidden = !visible(control);
      input.disabled = field.hidden;
      input.required = !field.hidden;
    };
    control.addEventListener("change", change);
    change();
  }
  toggleField(byId("kind"), "parent", (control) => control.value === "agent");
  toggleField(byId("agent-scope"), "contact", (control) => control.checked);

  onSubmit("organisation-form", async (data) => {
    await request("/organisation", "PUT", data);
    showNotice("Organisation saved.");
  });
  onSubmit("inventory-form", async (data) => {
    for (const key of ["purposes", "capabilities"]) data[key] = data[key].split(",").map((value) => value.trim()).filter(Boolean);
    await request(`/inventory/${encodeURIComponent(data.kind)}/${encodeURIComponent(data.id)}`, "PUT", data);
    await load.inventory();
    showNotice("Inventory entry saved.");
  });
  onSubmit("readiness-form", async (answers) => {
    const params = "?handles_sensitive_data=" + byId("sensitive-readiness").checked;
    renderReadiness(await request("/readiness/adaptive" + params, "POST", { answers }));
    showNotice("Readiness assessment saved.");
  });
  onSubmit("risk-form", async (data) => {
    renderAssessment(await request("/reports", "POST", { ...data, policy_version: "1.1.0" }));
    showNotice("Risk report saved.");
  });
  onSubmit("draft-form", async (data) => {
    data.review_days = Number(data.review_days);
    data.applies_to_agents = Boolean(data.applies_to_agents);
    renderDraft("draft-preview", await request("/policy-drafts", "POST", data));
    showNotice("Policy draft saved.");
  });
  onSubmit("framework-filter", loadFrameworks);
  onSubmit("system-filter", loadSystems);
  onSubmit("document-form", async (data) => {
    const format = data.format === "pdf" ? "pdf" : "markdown";
    const values = Object.fromEntries(Object.entries(data).filter(
      ([key, value]) => key !== "template_id" && key !== "format" && String(value).trim() !== "",
    ));
    const path = `/exports/${encodeURIComponent(byId("doc-template").value)}`;
    const link = byId("doc-download");
    // Replace the previous download only once the new export succeeded.
    const releaseDownload = () => {
      if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
      link.removeAttribute("href");
      link.removeAttribute("download");
      link.hidden = true;
    };
    if (format === "pdf") {
      const { blob, response } = await requestBlob(path, "POST", { values, format });
      releaseDownload();
      link.href = URL.createObjectURL(blob);
      link.download = attachmentFilename(response, "governance-document.pdf");
      link.textContent = "Download PDF";
      link.hidden = false;
      byId("doc-preview").textContent = "PDF generated. Use the download link.";
      showNotice("PDF generated.");
      return;
    }
    const body = await request(path, "POST", { values, format });
    releaseDownload();
    byId("doc-preview").textContent = body.markdown;
    link.href = URL.createObjectURL(new Blob([body.markdown], { type: "text/markdown" }));
    link.download = body.filename;
    link.textContent = "Download Markdown";
    link.hidden = false;
    showNotice("Markdown generated.");
  });
  byId("doc-template").addEventListener("change", () => runPolicyAction(renderDocumentFields));
  byId("doc-format").addEventListener("change", () => {
    syncDocumentFormat();
    resetDocumentOutput();
  });

  const aiForm = byId("ai-assessment-form");
  const vendorToggle = aiForm.elements.namedItem("vendor_involved");
  const vendorRetention = aiForm.elements.namedItem("vendor_retention");
  const syncVendorRetention = () => {
    vendorRetention.disabled = !vendorToggle.checked;
  };
  vendorToggle.addEventListener("change", syncVendorRetention);
  syncVendorRetention();

  const dataTypeInputs = [...aiForm.querySelectorAll('input[name="data_types"]')];
  const noneDataType = dataTypeInputs.find((input) => input.value === "none");
  for (const input of dataTypeInputs) {
    input.addEventListener("change", () => {
      if (!input.checked) return;
      for (const other of dataTypeInputs) {
        if (other !== input && (input === noneDataType || other === noneDataType)) other.checked = false;
      }
    });
  }

  const aiSteps = [...aiForm.querySelectorAll("fieldset[data-step]")];
  const aiProgress = byId("ai-assessment-progress");
  const aiBack = byId("ai-assessment-back");
  const aiNext = byId("ai-assessment-next");
  const aiSubmit = byId("ai-assessment-submit");
  const lastAiStep = aiSteps.length - 1;
  let aiStep = 0;

  function showAiStep(index) {
    aiStep = Math.min(Math.max(index, 0), lastAiStep);
    aiSteps.forEach((step, position) => {
      step.hidden = position !== aiStep;
    });
    [...aiProgress.children].forEach((item, position) => {
      if (position === aiStep) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
    aiBack.hidden = aiStep === 0;
    aiNext.hidden = aiStep === lastAiStep;
    aiSubmit.hidden = aiStep !== lastAiStep;
    const [first] = [...aiSteps[aiStep].querySelectorAll("input, select, textarea")]
      .filter((control) => !control.disabled);
    first?.focus();
  }

  // Validate only the visible step; hidden steps keep the values accepted by Next.
  function aiStepIsValid() {
    const invalid = [...aiSteps[aiStep].querySelectorAll("[required]")]
      .find((control) => !control.disabled && !control.checkValidity());
    if (!invalid) return true;
    invalid.reportValidity();
    return false;
  }

  function advanceAiStep() {
    if (aiStepIsValid()) showAiStep(aiStep + 1);
  }

  aiNext.addEventListener("click", advanceAiStep);
  aiBack.addEventListener("click", () => showAiStep(aiStep - 1));
  aiForm.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || aiStep === lastAiStep) return;
    if (event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLButtonElement) return;
    event.preventDefault();
    advanceAiStep();
  });
  showAiStep(0);

  aiForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (aiStep !== lastAiStep) {
      advanceAiStep();
      return;
    }
    const form = event.currentTarget;
    aiSubmit.disabled = true;
    showNotice();
    try {
      const data = Object.fromEntries(new FormData(form));
      const checked = (name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((input) => input.value);
      const dataTypes = checked("data_types");
      const vendor = form.elements.vendor_involved.checked;
      const body = await request("/systems/assessments", "POST", {
        answers: {
          system_name: data.system_name,
          system_kind: data.system_kind,
          domain: data.domain,
          domain_detail: data.domain_detail,
          autonomy: data.autonomy,
          oversight: data.oversight,
          data_types: dataTypes.length ? dataTypes : ["none"],
          affected_persons: data.affected_persons,
          reach: data.reach,
          geography: data.geography,
          vendor_involved: vendor,
          vendor_retention: vendor ? data.vendor_retention : "no_vendor_data",
          prohibited_indicators: checked("prohibited"),
          interacts_with_people: form.elements.interacts_with_people.checked,
          generates_synthetic_content: form.elements.generates_synthetic_content.checked,
        },
        details: {
          owner: data.owner,
          department: data.department,
          description: data.description ?? "",
          vendor_model: data.vendor_model || null,
        },
      });
      renderAiResult(body);
      showNotice("Assessment saved to the AI system register.");
      form.reset();
      syncVendorRetention();
      showAiStep(0);
    } catch (error) {
      showNotice(error.message);
    } finally {
      aiSubmit.disabled = false;
    }
  });


  let controlReport;
  let controlReportRequest = 0;
  async function loadControlEffectiveness() {
    const generation = ++controlReportRequest;
    const button = byId("control-effectiveness-download");
    button.disabled = true;
    controlReport = undefined;
    const result = byId("control-effectiveness-results");
    result.replaceChildren();
    byId("control-effectiveness-summary").textContent = "Loading evidence…";
    const days = new FormData(byId("control-effectiveness-form")).get("freshness_days");
    try {
      const report = await request("/control-effectiveness?freshness_days=" + encodeURIComponent(days));
      if (generation !== controlReportRequest) return;
      const labels = {
        failure_observed: ["Failure observed", "tier-unacceptable", "Investigate failed checks and record remediation."],
        inconclusive: ["Inconclusive", "tier-high", "Obtain sufficient evidence and retest."],
        pass_observed: ["Pass observed", "tier-minimal", "Maintain periodic testing."],
        stale: ["Stale evidence", "tier-high", "Repeat the control check."],
        no_evidence: ["No evidence", "tier-high", "Confirm applicability and collect evidence."],
      };
      const grid = node("div", undefined, "table-scroll");
      const tableElement = node("table");
      const head = node("thead");
      const heading = node("tr");
      for (const name of ["Control", "Evidence status", "Pass / fail / inconclusive", "Observed pass rate", "Last checked (UTC)", "Recommended follow-up"]) {
        const th = node("th", name);
        th.scope = "col";
        heading.append(th);
      }
      head.append(heading);
      const body = node("tbody");
      for (const control of report.controls) {
        const [label, tier, action] = labels[control.status] || ["Unknown", "tier-high", "Review evidence."];
        const row = node("tr");
        const status = node("td");
        status.append(node("span", label, "badge " + tier));
        row.append(node("td", control.control_id + " · " + control.description), status,
          node("td", [control.passed, control.failed, control.inconclusive].join(" / ")),
          node("td", control.pass_rate_percent == null ? "Not measured" : control.pass_rate_percent + "%"),
          node("td", control.last_checked || "None"),
          node("td", action + (control.future_dated ? " Review future-dated records: " + control.future_dated + "." : "")));
        body.append(row);
      }
      tableElement.append(head, body);
      grid.append(tableElement);
      result.append(grid, node("p", report.limitations));
      const gate = report.gateway_verifications;
      if (gate) result.append(node("p", "Gateway verification: " + gate.matched + " matched, " + gate.mismatched + " mismatched distinct decisions. " + gate.limitations));
      byId("control-effectiveness-summary").textContent = report.controls_with_current_evidence + " of " + report.catalogue_controls + " catalogue controls have current evidence · " + report.window_start + " to " + report.as_of + " UTC.";
      controlReport = report;
      button.disabled = false;
    } catch (error) {
      if (generation === controlReportRequest) byId("control-effectiveness-summary").textContent = "Report unavailable: " + error.message;
    }
  }

  onSubmit("control-effectiveness-form", loadControlEffectiveness);
  byId("control-effectiveness-download").addEventListener("click", () => {
    if (!controlReport) return;
    const address = URL.createObjectURL(new Blob([JSON.stringify(controlReport, null, 2)], {type: "application/json"}));
    const link = node("a");
    link.href = address;
    link.download = "control-effectiveness-" + controlReport.as_of + ".json";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(address), 1000);
  });

  byId("register-kind").addEventListener("change", () => runPolicyAction(() => load.operations()));
  onSubmit("register-form", async (data) => {
    const kind = byId("register-kind").value;
    const body = JSON.parse(data.body);
    await request(`/registers/${kind}/${encodeURIComponent(data.id)}?expected_version=${Number(data.version)}`,
      "PUT", { ...body, kind });
    await load.operations();
    showNotice("Register entry saved.");
  });
  onSubmit("request-form", async ({ group, justification, ...simulation }) => {
    await request("/access-requests", "POST", {
      group, justification, simulation: { ...simulation, role: group, policy_version: "1.1.0" },
    });
    await load.access();
    showNotice("Access review requested.");
  });

  byId("sensitive-readiness").addEventListener("change", () => runPolicyAction(() => load.readiness()));
  onSubmit("rule-form", async ({ scope, decision }) => {
    await request("/guardrail-rules", "POST", { scope: JSON.parse(scope), decision });
    await load.guardrails();
    showNotice("Rule proposed.");
  });
  onSubmit("gate-form", async ({ agent_id, operation, revision_id, version }) => {
    await request("/guardrail-deployments", "POST", {
      agent_id, operation, revision_id: revision_id || null, expected_version: Number(version),
    });
    await load.guardrails();
    showNotice("Gate deployment updated.");
  });
  onSubmit("member-form", async ({ id, subject, role, state, groups, version }) => {
    await request("/identity/members/" + encodeURIComponent(id), "PUT", {
      subject, role, state, groups: groups.split(",").map((value) => value.trim()).filter(Boolean),
      expected_version: Number(version),
    });
    await load.directory();
    showNotice("Member saved.");
  });

  async function loadTrend() {
    const data = new FormData(byId("trend-form"));
    const filters = new URLSearchParams([...data].filter(([, value]) => value));
    const report = await request("/executive-report?" + filters);
    byId("trend-count").textContent = `${report.report_count} saved assessments match.`;
    table("trend-table", ["Day (UTC)", "Risk", "Reports"],
      report.trend.map((row) => [row.day, row.risk, row.total]), "No reports match these filters.");
  }
  onSubmit("trend-form", loadTrend);
  onSubmit("board-form", async ({ department, ...scope }) => {
    await request("/board-reports", "POST", { ...scope, department: department || null });
    await load.executive();
  });
  onSubmit("board-schedule", async ({ enabled, days }) => {
    await request("/board-reports/schedule", "PUT", { enabled: Boolean(enabled), days: Number(days) });
    await load.executive();
    showNotice("Report schedule saved.");
  });
  onSubmit("enrolment-rule", async ({ id, enabled, group, due_days, refresher_days, ...rule }) => {
    await request(`/learning/enrolment-rules/${encodeURIComponent(id)}`, "PUT", {
      ...rule, enabled: Boolean(enabled), group: group || null, due_days: Number(due_days),
      refresher_days: refresher_days ? Number(refresher_days) : null,
    });
    await load.training();
    showNotice("Enrolment rule saved.");
  });
  onSubmit("course-editor", async ({ course_id, revision, correct_choice, first, second, ...draft }, form) => {
    const saved = await request(`/learning/course-drafts/${encodeURIComponent(course_id)}`, "PUT", {
      ...draft, choices: [first, second], correct_choice: Number(correct_choice), expected_revision: Number(revision),
    });
    form.elements.namedItem("revision").value = saved.revision;
    await load.training();
    showNotice("Course draft saved.");
  });
  onSubmit("learning-assign", async (assignment) => {
    await request("/learning/assignments", "POST", assignment);
    await load.training();
  });
  onSubmit("training-form", async ({ id }) => {
    await request(`/training/assignments/${encodeURIComponent(id)}/complete`, "POST");
    showNotice("Course completion recorded.");
  });

  async function loadDevices(offset) {
    const devices = await request(`/devices?offset=${offset}&limit=50`);
    table("device-table", ["Device", "Status", "Sources", "Last seen", "Correlation"], devices.map((item) => [
      Object.values(item.sources).find((source) => source.name)?.name || item.id.slice(0, 12),
      item.managed ? (item.network_seen ? "Managed · seen on network" : "Managed source") : "Network only",
      Object.keys(item.sources).join(", "), new Date(item.last_seen).toLocaleString(),
      item.match === "exact_mac" ? "Exact MAC" : "Source only",
    ]), "No devices observed.");
    byId("device-newer").hidden = offset === 0;
    byId("device-older").hidden = devices.length < 50;
    byId("device-newer").onclick = () => runPolicyAction(() => loadDevices(Math.max(0, offset - 50)));
    byId("device-older").onclick = () => runPolicyAction(() => loadDevices(offset + 50));
  }

  const providerModels = (value) => value.split(",").map((item) => item.trim()).filter(Boolean);
  onSubmit("provider-form", async ({ id, models, gateway_member, account_id, ...fields }) => {
    await request("/providers/" + encodeURIComponent(id), "POST", {
      ...fields, gateway_member: gateway_member || null, account_id: account_id || null, available_models: providerModels(models),
    });
    await load.providers();
    showNotice("Provider registered.");
  });
  onSubmit("provider-deploy", async ({ id, expected_version, models, rollback_to }) => {
    await request("/provider-deployments/" + encodeURIComponent(id), "POST", {
      expected_version: Number(expected_version), allowed_models: providerModels(models),
      rollback_to: rollback_to ? Number(rollback_to) : null,
    });
    await load.providers();
    showNotice("Allowlist deployed at the gateway. Verification is pending.");
  });
  onSubmit("provider-verify", async ({ id, ...evidence }) => {
    await request("/provider-verifications/" + encodeURIComponent(id), "POST", evidence);
    await load.providers();
    showNotice("Gateway verification recorded.");
  });

  byId("detect-now").addEventListener("click", () => runPolicyAction(async () => {
    const result = await request("/security-detections/run", "POST");
    await load.security();
    showNotice(`${result.findings_created} new findings · ${result.incidents_created} new incidents.`);
  }));
  byId("containment-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const mode = event.submitter?.value;
    if (!mode) return;
    const {finding_id, minutes} = Object.fromEntries(new FormData(event.currentTarget));
    runPolicyAction(async () => {
      const result = await request("/containment", "POST", {finding_id, minutes: Number(minutes), dry_run: mode === "preview"});
      await load.security();
      showNotice(result.status === "preview" ? `Preview: suspend ${result.agent_id} at the gate for ${result.minutes} minutes.` : "Containment approval requested.");
    });
  });
  onSubmit("containment-transition", async ({id, action}) => {
    const result = await request("/containment/" + encodeURIComponent(id) + "/transition", "POST", {action});
    await load.security();
    showNotice("Containment status: " + result.status.replaceAll("_", " "));
  });

  onSubmit("notification-settings-form", async ({ minimum_priority }, form) => {
    const data = new FormData(form);
    await request("/notifications/settings", "PUT", {
      channels: data.getAll("channels"), events: data.getAll("events"), minimum_priority,
    });
    await load.notifications();
    showNotice("Notification preferences saved.");
  });
}
