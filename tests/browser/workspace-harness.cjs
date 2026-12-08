/*
 * Headless stub-API harness for the workspace bundle.
 *
 * Serves the built workspace bundle and a deterministic in-memory /v1 API, then
 * drives the real UI in Chromium. It covers the three UI gaps: the multi-step
 * intake wizard, the system register table/filters, and PDF document exports.
 * It never touches the database or the Python API.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const axe = require("axe-core");
const { chromium } = require("playwright-core");

const ROOT = path.resolve(__dirname, "../..");
const WEB = path.join(ROOT, "web");
const API_KEY = "harness-editor";

const SYSTEMS = [
  {
    id: "sys-critical",
    name: "CV screening assistant",
    kind: "use_case",
    description: "Ranks job applicants.",
    owner: "Ana Owner",
    department: "People",
    vendor_model: null,
    data_sensitivity: null,
    risk_tier: "unacceptable",
    risk_score: 92,
    status: "action_required",
    assessment_id: "assessment-critical",
    sample: true,
    created_at: "2027-01-01T00:00:00Z",
    updated_at: "2027-01-01T00:00:00Z",
  },
  {
    id: "sys-high",
    name: "Support copilot",
    kind: "internal_model",
    description: "Drafts support replies.",
    owner: "Ben Owner",
    department: "Support",
    vendor_model: "GPT-4o",
    data_sensitivity: "pii_phi",
    risk_tier: "high",
    risk_score: 71,
    status: "in_review",
    assessment_id: "assessment-high",
    created_at: "2027-01-02T00:00:00Z",
    updated_at: "2027-01-02T00:00:00Z",
  },
  {
    id: "sys-limited",
    name: "Marketing image tool",
    kind: "third_party_saas",
    description: "Generates campaign imagery.",
    owner: "Cara Owner",
    department: "Marketing",
    vendor_model: "DALL-E",
    data_sensitivity: "internal",
    risk_tier: "limited",
    risk_score: 34,
    status: "approved",
    assessment_id: "assessment-limited",
    created_at: "2027-01-03T00:00:00Z",
    updated_at: "2027-01-03T00:00:00Z",
  },
];

const EXPORT_TEMPLATE = {
  id: "acceptable-use-policy",
  name: "Generative AI acceptable use policy",
  description: "Harness template.",
  fields: [
    { key: "organisation", label: "Organisation name", hint: "", multiline: false, required: true },
  ],
};

const assessmentRequests = [];
const exportRequests = [];
const systemQueries = [];
const EXPORT_ERROR_STATUS = 422;
// Both filename params are present so the client has to prefer RFC 5987.
let pdfDisposition = 'attachment; filename="fallback.pdf"; filename*=UTF-8\'\'governance%20document%20r%C3%A9sum%C3%A9.pdf';
// "array" = FastAPI validation list, "object" = export 422 body, "html" = non-JSON gateway error.
let nextPdfFailure = null;
let nextMarkdownFailure = false;

const CRITICAL_ASSESSMENT = {
  system_id: "sys-critical",
  result: {
    eu_ai_act_tier: "unacceptable",
    score: 92,
    recommended_status: "action_required",
    prohibited_practice: true,
    rationale: ["Prohibited social scoring practice."],
    factor_breakdown: [{ label: "Prohibited practice", level: 3, points: 40, note: "Disallowed use." }],
    required_actions: [{ title: "Stop the deployment", detail: "Suspend the use case.", framework_ref: "EU AI Act" }],
    assumptions: [],
  },
};

function send(response, status, body, headers = {}) {
  response.writeHead(status, {
    "Cache-Control": "no-store",
    "Content-Type": "application/json",
    ...headers,
  });
  response.end(body);
}

function sendJson(response, status, value) {
  send(response, status, JSON.stringify(value));
}

function sendFile(response, filePath) {
  if (!filePath.startsWith(WEB) || !fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) {
    sendJson(response, 404, { detail: "Not found." });
    return;
  }
  const extension = path.extname(filePath);
  const types = { ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8" };
  send(response, 200, fs.readFileSync(filePath), { "Content-Type": types[extension] || "application/octet-stream" });
}

function readBody(request) {
  return new Promise((resolve) => {
    let data = "";
    request.setEncoding("utf8");
    request.on("data", (chunk) => { data += chunk; });
    request.on("end", () => resolve(data ? JSON.parse(data) : null));
  });
}

const server = http.createServer(async (request, response) => {
  const url = new URL(request.url, "http://127.0.0.1");

  if (url.pathname === "/workspace") return sendFile(response, path.join(WEB, "workspace.html"));
  if (url.pathname.startsWith("/assets/")) {
    return sendFile(response, path.join(WEB, url.pathname.slice("/assets/".length)));
  }
  if (url.pathname === "/v1/sso/status") return sendJson(response, 200, { available: false });
  if (url.pathname === "/v1/session") {
    if (request.headers["x-api-key"] !== API_KEY) {
      return sendJson(response, 401, { detail: "Invalid credentials." });
    }
    return sendJson(response, 200, { organisation_id: "harness", role: "editor", member_id: API_KEY });
  }
  if (url.pathname === "/v1/monitoring") return sendJson(response, 200, {
    open_incidents: 0, high_residual_risks: 0, rotations_due: 0, failed_control_checks: 1,
  });
  if (url.pathname.startsWith("/v1/registers/")) return sendJson(response, 200, []);
  if (url.pathname === "/v1/control-effectiveness") return sendJson(response, 200, {
    as_of: "2026-12-06", window_start: "2026-11-07", freshness_days: Number(url.searchParams.get("freshness_days")),
    catalogue_controls: 2, controls_with_current_evidence: 1,
    limitations: "Submitted evidence only.",
    gateway_verifications: { matched: 1, mismatched: 2, limitations: "Gateway only." },
    controls: [
      {control_id: "CTRL-ACCESS", description: "Access", status: "failure_observed", passed: 1, failed: 1, inconclusive: 0, pass_rate_percent: 50, last_checked: "2026-12-06", future_dated: 0},
      {control_id: "CTRL-DATA", description: "Data", status: "no_evidence", passed: 0, failed: 0, inconclusive: 0, pass_rate_percent: null, last_checked: null, future_dated: 0},
    ],
  });
  if (url.pathname === "/v1/systems/summary" && request.method === "GET") {
    const tiers = { unacceptable: 0, high: 0, limited: 0, minimal: 0 };
    const statuses = { approved: 0, in_review: 0, action_required: 0, blocked: 0 };
    for (const system of SYSTEMS) {
      tiers[system.risk_tier] += 1;
      statuses[system.status] += 1;
    }
    return sendJson(response, 200, {
      total: SYSTEMS.length,
      by_risk_tier: tiers,
      by_status: statuses,
      average_risk_score: Math.round(SYSTEMS.reduce((sum, item) => sum + item.risk_score, 0) / SYSTEMS.length),
      high_or_unacceptable: tiers.unacceptable + tiers.high,
    });
  }
  if (url.pathname === "/v1/systems/sys-critical" && request.method === "GET") {
    return sendJson(response, 200, SYSTEMS.find((system) => system.id === "sys-critical"));
  }
  if (url.pathname === "/v1/systems/sys-critical/assessment" && request.method === "GET") {
    return sendJson(response, 200, CRITICAL_ASSESSMENT);
  }
  if (url.pathname === "/v1/systems" && request.method === "GET") {
    systemQueries.push(url.search);
    const kind = url.searchParams.get("kind");
    const items = kind ? SYSTEMS.filter((system) => system.kind === kind) : SYSTEMS;
    return sendJson(response, 200, { count: items.length, offset: 0, limit: 50, systems: items });
  }
  if (url.pathname === "/v1/systems/assessments" && request.method === "POST") {
    const body = await readBody(request);
    assessmentRequests.push(body);
    return sendJson(response, 201, {
      system: { id: "generated-system", name: body.answers.system_name, risk_tier: "minimal", risk_score: 12, status: "approved" },
      assessment: {
        id: "generated-assessment",
        ruleset_version: "1.0.0",
        result: {
          eu_ai_act_tier: "minimal",
          score: 12,
          recommended_status: "approved",
          impact: 2,
          likelihood: 2,
          prohibited_practice: false,
          rationale: ["Advisory support tool with full human review."],
          factor_breakdown: [{ label: "Human oversight", level: 1, points: 1, note: "Full review." }],
          required_actions: [{ title: "Acknowledge policy", detail: "Accept the acceptable use policy.", framework_ref: null }],
          assumptions: [],
        },
      },
    });
  }
  if (url.pathname === "/v1/export-templates" && request.method === "GET") {
    return sendJson(response, 200, { count: 1, templates: [EXPORT_TEMPLATE] });
  }
  if (url.pathname.startsWith("/v1/exports/") && request.method === "POST") {
    const body = await readBody(request);
    exportRequests.push(body);
    if (body.format === "pdf") {
      const failure = nextPdfFailure;
      nextPdfFailure = null;
      if (failure === "array") {
        return sendJson(response, EXPORT_ERROR_STATUS, {
          detail: [{ loc: ["body", "values"], msg: "Field required", type: "value_error" }],
        });
      }
      if (failure === "object") {
        return sendJson(response, EXPORT_ERROR_STATUS, {
          detail: { message: "Required fields are missing.", missing: ["values.organisation"] },
        });
      }
      if (failure === "html") {
        return send(response, 502, "<html><body>Bad gateway</body></html>", {
          "Content-Type": "text/html; charset=utf-8",
        });
      }
      const pdf = Buffer.from("%PDF-1.4\n% harness stub\n");
      return send(response, 200, pdf, {
        "Content-Type": "application/pdf",
        "Content-Disposition": pdfDisposition,
      });
    }
    if (nextMarkdownFailure) {
      nextMarkdownFailure = false;
      return sendJson(response, EXPORT_ERROR_STATUS, {
        detail: { message: "Unknown fields.", unknown: ["values.bad_column"] },
      });
    }
    return sendJson(response, 200, {
      template_id: "acceptable-use-policy",
      format: "markdown",
      filename: "generated-test.md",
      markdown: "# Harness policy\n\nGenerated.",
    });
  }
  if (url.pathname === "/v1/framework-library") {
    return sendJson(response, 200, { count: 0, library_version: "1.0.0", documents: [] });
  }
  if (request.method === "GET") return sendJson(response, 200, []);
  return sendJson(response, 200, {});
});

const checks = [];
let passed = 0;
let failed = 0;

async function check(name, action) {
  checks.push(name);
  try {
    await action();
    passed += 1;
    console.log(`ok ${passed} - ${name}`);
  } catch (error) {
    failed += 1;
    console.log(`not ok - ${name}`);
    console.log("  " + String(error.message).split("\n").join("\n  "));
  }
}

async function visibleStep(page) {
  return page.evaluate(() => [...document.querySelectorAll("#ai-assessment-form fieldset[data-step]")]
    .filter((step) => !step.hidden).map((step) => Number(step.dataset.step)));
}

async function activeStep(page) {
  return page.evaluate(() => {
    const items = [...document.querySelectorAll("#ai-assessment-progress li")];
    return items.findIndex((item) => item.getAttribute("aria-current") === "step") + 1;
  });
}

async function waitForSubmitEnabled(page, selector) {
  await page.waitForFunction((value) => {
    const button = document.querySelector(value);
    return button && !button.disabled;
  }, selector);
}

async function assertAccessible(page) {
  await page.evaluate(axe.source);
  const result = await page.evaluate(() => window.axe.run({
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
  }));
  assert.deepEqual(
    result.violations.map((item) => ({ rule: item.id, targets: item.nodes.map((node) => node.target) })),
    [],
  );
}

async function main() {
  const bundle = path.join(WEB, "generated", "workspace.js");
  if (!fs.existsSync(bundle)) {
    throw new Error(`${path.relative(ROOT, bundle)} is missing - run npm run build in frontend`);
  }
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({
    executablePath: process.env.AIGOVKIT_CHROMIUM,
    headless: true,
  });
  const pageErrors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 960 } });
    page.setDefaultTimeout(10000);
    page.on("pageerror", (error) => pageErrors.push(error.message));
    await page.goto(base + "/workspace");
    await page.locator("#login-form").getByLabel("Organisation API key").fill(API_KEY);
    await page.locator("#login-form").getByRole("button", { name: "Open workspace" }).click();
    await page.getByRole("button", { name: "Sign out" }).waitFor();

    // ---------- 1. Multi-step intake wizard ----------
    await page.getByRole("link", { name: "AI use-case classifier" }).click();
    await page.getByRole("heading", { name: "AI use-case risk classifier" }).waitFor();
    const form = page.locator("#ai-assessment-form");

    await check("wizard renders a 3-item progress list with labels", async () => {
      const labels = await page.locator("#ai-assessment-progress li").allInnerTexts();
      assert.deepEqual(labels, ["1. Use case", "2. Data and exposure", "3. Register"]);
    });

    await check("wizard renders three data-step fieldsets and only step 1 is visible", async () => {
      assert.equal(await page.locator("#ai-assessment-form fieldset[data-step]").count(), 3);
      assert.deepEqual(await visibleStep(page), [1]);
      assert.equal(await activeStep(page), 1);
    });

    await check("navigation buttons are typed correctly and Submit is hidden before step 3", async () => {
      await page.locator("#ai-assessment-back").waitFor({ state: "hidden" });
      assert.equal(await page.locator("#ai-assessment-back").getAttribute("type"), "button");
      assert.equal(await page.locator("#ai-assessment-next").getAttribute("type"), "button");
      assert.equal(await page.locator("#ai-assessment-submit").getAttribute("type"), "submit");
      assert.equal(await page.locator("#ai-assessment-submit").isHidden(), true);
      assert.equal(await page.locator("#ai-assessment-next").isVisible(), true);
    });

    await check("Next blocks an empty required control in the current step", async () => {
      await page.locator("#ai-assessment-next").click();
      assert.deepEqual(await visibleStep(page), [1]);
      assert.equal(await activeStep(page), 1);
      assert.equal(await page.evaluate(() => document.querySelector(
        '#ai-assessment-form input[name="system_name"]').validity.valueMissing), true);
    });

    await check("Next advances once the step is valid and does not validate hidden steps", async () => {
      await form.locator('input[name="system_name"]').fill("Harness classifier");
      await page.locator("#ai-assessment-next").click();
      assert.deepEqual(await visibleStep(page), [2]);
      assert.equal(await activeStep(page), 2);
      assert.equal(await page.evaluate(() => document.querySelector(
        '#ai-assessment-form input[name="owner"]').validity.valueMissing), true);
    });

    await check("advancing focuses the first enabled control of the new step", async () => {
      assert.equal(await page.evaluate(() => document.activeElement?.name), "data_types");
    });

    await check("vendor retention stays disabled until a vendor is involved", async () => {
      const retention = form.locator('select[name="vendor_retention"]');
      assert.equal(await retention.isDisabled(), true);
      await form.locator('input[name="vendor_involved"]').check();
      assert.equal(await retention.isEnabled(), true);
      await form.locator('input[name="vendor_involved"]').uncheck();
      assert.equal(await retention.isDisabled(), true);
    });

    await check("none-data checkbox stays exclusive with the other data types", async () => {
      const personal = form.locator('input[name="data_types"][value="pii"]');
      const none = form.locator('input[name="data_types"][value="none"]');
      await personal.check();
      await none.check();
      assert.equal(await personal.isChecked(), false);
      assert.equal(await none.isChecked(), true);
    });

    await check("Enter on step 1 advances instead of submitting", async () => {
      await page.locator("#ai-assessment-back").click();
      assert.deepEqual(await visibleStep(page), [1]);
      assert.equal(await page.evaluate(() => document.activeElement?.name), "system_name");
      await form.locator('input[name="system_name"]').press("Enter");
      // Settle the async flush, then assert the rendered step and notice rather than
      // a synchronous array length.
      await page.waitForTimeout(200);
      assert.deepEqual(await visibleStep(page), [2]);
      assert.equal(await activeStep(page), 2);
      assert.equal(await page.locator("#notice").innerText(), "");
      assert.equal(assessmentRequests.length, 0);
    });

    await check("Back never validates: step 3 returns to step 2 with required fields empty", async () => {
      await page.locator("#ai-assessment-next").click();
      assert.deepEqual(await visibleStep(page), [3]);
      assert.equal(await activeStep(page), 3);
      assert.equal(await page.locator("#ai-assessment-submit").isVisible(), true);
      assert.equal(await page.locator("#ai-assessment-next").isHidden(), true);
      await page.locator("#ai-assessment-back").click();
      assert.deepEqual(await visibleStep(page), [2]);
      assert.equal(await activeStep(page), 2);
      assert.equal(await page.evaluate(() => document.querySelector(
        '#ai-assessment-form input[name="owner"]').validity.valueMissing), true);
    });

    await check("Submit posts the unchanged assessment payload on step 3", async () => {
      await page.locator("#ai-assessment-next").click();
      await form.locator('input[name="owner"]').fill("Harness owner");
      await form.locator('input[name="department"]').fill("Harness department");
      await waitForSubmitEnabled(page, "#ai-assessment-submit");
      await page.locator("#ai-assessment-submit").click();
      await page.getByText("Assessment saved to the AI system register.").waitFor();
      assert.equal(assessmentRequests.length, 1);
      assert.deepEqual(assessmentRequests[0], {
        answers: {
          system_name: "Harness classifier",
          system_kind: "use_case",
          domain: "hr",
          domain_detail: "",
          autonomy: "advisory",
          oversight: "full_review",
          data_types: ["none"],
          affected_persons: "employees",
          reach: "pilot",
          geography: "eu",
          vendor_involved: false,
          vendor_retention: "no_vendor_data",
          prohibited_indicators: [],
          interacts_with_people: false,
          generates_synthetic_content: false,
        },
        details: {
          owner: "Harness owner",
          department: "Harness department",
          description: "",
          vendor_model: null,
        },
      });
    });

    await check("successful submit resets the form and returns to step 1", async () => {
      assert.deepEqual(await visibleStep(page), [1]);
      assert.equal(await activeStep(page), 1);
      assert.equal(await form.locator('input[name="system_name"]').inputValue(), "");
      assert.equal(await form.locator('select[name="vendor_retention"]').isDisabled(), true);
      await page.locator("#ai-assessment-result").getByRole("heading", { name: "Harness classifier" }).waitFor();
    });

    await check("classifier wizard passes WCAG A/AA checks", async () => {
      await assertAccessible(page);
    });

    // ---------- 2. System register table, kind filter and Critical labels ----------
    await page.getByRole("link", { name: "AI system register" }).click();
    await page.getByRole("heading", { name: "AI system register" }).waitFor();
    await page.locator("#system-list table").waitFor();

    await check("kind filter offers All kinds and the three system kinds", async () => {
      const labels = await page.locator('#system-filter select[name="kind"] option').allInnerTexts();
      assert.deepEqual(labels, ["All kinds", "Use case", "Internal model", "Third-party SaaS"]);
      assert.equal(await page.locator('#system-filter select[name="kind"]').inputValue(), "");
    });

    await check("table renders eight columns after Department including Vendor / model and Sensitivity", async () => {
      const headers = await page.locator("#system-list thead th").allInnerTexts();
      assert.deepEqual(headers, ["System", "Department", "Vendor / model", "Sensitivity", "Tier", "Score", "Status", "Owner"]);
      const overflow = await page.locator("#system-list .table-scroll").evaluate(
        (element) => getComputedStyle(element).overflowX,
      );
      assert.equal(overflow, "auto");
    });

    await check("missing vendor and sensitivity render as em dashes", async () => {
      const cells = page.locator("#system-list tbody tr").filter({ hasText: "CV screening assistant" }).locator("td");
      assert.equal(await cells.nth(2).innerText(), "—");
      assert.equal(await cells.nth(3).innerText(), "—");
    });

    await check("sensitivity map renders PII / PHI and Internal", async () => {
      const support = page.locator("#system-list tbody tr").filter({ hasText: "Support copilot" }).locator("td");
      assert.equal(await support.nth(2).innerText(), "GPT-4o");
      assert.equal(await support.nth(3).innerText(), "PII / PHI");
      const marketing = page.locator("#system-list tbody tr").filter({ hasText: "Marketing image tool" }).locator("td");
      assert.equal(await marketing.nth(3).innerText(), "Internal");
    });

    await check("unacceptable tier displays as Critical with the EU AI Act description", async () => {
      const badge = page.locator("#system-list tbody tr").filter({ hasText: "CV screening assistant" }).locator(".badge");
      assert.equal(await badge.innerText(), "Critical");
      assert.equal(await badge.getAttribute("title"), "EU AI Act unacceptable tier");
      assert.match(await badge.getAttribute("class"), /tier-unacceptable/);
    });

    await check("risk tier filter labels Critical (unacceptable) and keeps the unacceptable value", async () => {
      const option = page.locator('#system-filter select[name="risk_tier"] option[value="unacceptable"]');
      assert.equal(await option.innerText(), "Critical (unacceptable)");
    });

    await check("systems metric reads Critical or high", async () => {
      const labels = await page.locator("#system-metrics .metric span").allInnerTexts();
      assert.ok(labels.includes("Critical or high"), labels.join(", "));
    });

    await check("sample system is marked (sample) in the register table button", async () => {
      const button = page.locator("#system-list tbody tr").filter({ hasText: "CV screening assistant" })
        .getByRole("button");
      assert.equal(await button.innerText(), "CV screening assistant (sample)");
    });

    await check("opening a sample system labels the detail heading with · sample", async () => {
      await page.locator("#system-list tbody tr").filter({ hasText: "CV screening assistant" })
        .getByRole("button").click();
      const detail = page.locator("#system-detail");
      await detail.getByRole("heading", { name: "CV screening assistant · sample" }).waitFor();
    });

    await check("kind filter forwards the kind parameter and narrows the table", async () => {
      await page.locator('#system-filter select[name="kind"]').selectOption("internal_model");
      await page.locator("#system-filter").getByRole("button", { name: "Apply filters" }).click();
      await page.waitForFunction(() => document.querySelectorAll("#system-list tbody tr").length === 1);
      assert.match(systemQueries.at(-1), /kind=internal_model/);
      assert.equal(await page.locator("#system-list tbody tr").filter({ hasText: "Support copilot" }).count(), 1);
    });

    await check("system register passes WCAG A/AA checks", async () => {
      await assertAccessible(page);
    });

    // ---------- 3. Framework library label ----------
    await page.getByRole("link", { name: "Framework library" }).click();
    await page.getByRole("heading", { name: "AI governance framework library" }).waitFor();
    await check("framework risk category filter also reads Critical (unacceptable)", async () => {
      const option = page.locator('#framework-filter select[name="risk_category"] option[value="unacceptable"]');
      assert.equal(await option.innerText(), "Critical (unacceptable)");
    });

    // ---------- 4. Document exports (PDF, Markdown, error paths) ----------
    await page.getByRole("link", { name: "Document generator" }).click();
    await page.getByRole("heading", { name: "Governance document generator" }).waitFor();
    await page.locator('#doc-template option[value="acceptable-use-policy"]').waitFor({ state: "attached" });

    await check("format select defaults to markdown with a PDF option", async () => {
      const format = page.locator('#document-form select[name="format"]');
      assert.equal(await format.inputValue(), "markdown");
      const values = await page.locator('#document-form select[name="format"] option').evaluateAll(
        (options) => options.map((option) => option.value),
      );
      assert.deepEqual(values, ["markdown", "pdf"]);
    });

    await page.locator("#doc-template").selectOption("acceptable-use-policy");
    await page.locator("#doc-fields").getByLabel("Organisation name").fill("Harness organisation");

    await check("selecting PDF resets the output and relabels the download link", async () => {
      await page.locator('#document-form select[name="format"]').selectOption("pdf");
      assert.equal(await page.locator("#doc-download").isHidden(), true);
      assert.equal(await page.locator("#doc-download").innerText(), "Download PDF");
      assert.equal(await page.locator("#doc-generate").innerText(), "Generate PDF");
      assert.equal(await page.locator("#doc-preview").innerText(), "Choose a template to begin.");
    });

    await check("PDF submit requests format=pdf and prefers the UTF-8 filename", async () => {
      await waitForSubmitEnabled(page, "#doc-generate");
      await page.locator("#doc-generate").click();
      await page.locator("#notice").getByText("PDF generated.").waitFor();
      assert.deepEqual(exportRequests.at(-1), { values: { organisation: "Harness organisation" }, format: "pdf" });
      const link = page.locator("#doc-download");
      await link.waitFor({ state: "visible" });
      assert.match(await link.getAttribute("href"), /^blob:/);
      assert.equal(await link.getAttribute("download"), "governance document résumé.pdf");
      assert.notEqual(await link.getAttribute("download"), "fallback.pdf");
      assert.equal(await link.innerText(), "Download PDF");
      assert.equal(await page.locator("#doc-preview").innerText(), "PDF generated. Use the download link.");
      assert.doesNotMatch(await page.locator("#doc-preview").innerText(), /%PDF/);
    });

    await check("attachment filename drops path components from an encoded filename*", async () => {
      const previous = pdfDisposition;
      pdfDisposition = 'attachment; filename="fallback.pdf"; filename*=UTF-8\'\'..%2F..%2Fsecret.pdf';
      try {
        await waitForSubmitEnabled(page, "#doc-generate");
        await page.locator("#doc-generate").click();
        await page.waitForFunction(() => document.querySelector("#doc-download").getAttribute("download") === "secret.pdf");
        const download = await page.locator("#doc-download").getAttribute("download");
        assert.equal(download, "secret.pdf");
        assert.doesNotMatch(download, /[\\/]/);
      } finally {
        pdfDisposition = previous;
      }
    });

    await check("failed PDF export surfaces the error and the HTTP status but keeps the download", async () => {
      nextPdfFailure = "array";
      await page.evaluate(() => {
        window.__harnessErrors = [];
        window.__harnessNativeError = window.Error;
        window.Error = class extends window.__harnessNativeError {
          constructor(...args) {
            super(...args);
            window.__harnessErrors.push(this);
          }
        };
      });
      try {
        const link = page.locator("#doc-download");
        const before = { href: await link.getAttribute("href"), download: await link.getAttribute("download") };
        await waitForSubmitEnabled(page, "#doc-generate");
        await page.locator("#doc-generate").click();
        await page.getByText("values · Field required").waitFor();
        const thrownStatuses = await page.evaluate(() => window.__harnessErrors
          .map((error) => error.status)
          .filter((status) => status !== undefined));
        assert.deepEqual(thrownStatuses, [EXPORT_ERROR_STATUS]);
        assert.equal(await link.isHidden(), false);
        assert.equal(await link.getAttribute("href"), before.href);
        assert.equal(await link.getAttribute("download"), before.download);
      } finally {
        await page.evaluate(() => { window.Error = window.__harnessNativeError; });
      }
    });

    await check("export 422 object detail renders message and missing keys, not [object Object]", async () => {
      nextPdfFailure = "object";
      await waitForSubmitEnabled(page, "#doc-generate");
      await page.locator("#doc-generate").click();
      await page.waitForFunction(() => document.querySelector("#notice").textContent.includes("Required fields are missing."));
      const notice = await page.locator("#notice").innerText();
      assert.match(notice, /Required fields are missing\./);
      assert.match(notice, /missing: values\.organisation/);
      assert.doesNotMatch(notice, /\[object Object\]/);
      assert.equal(await page.locator("#doc-download").isHidden(), false);
    });

    await check("non-JSON error response falls back to Request failed. and keeps the download", async () => {
      nextPdfFailure = "html";
      await waitForSubmitEnabled(page, "#doc-generate");
      await page.locator("#doc-generate").click();
      await page.waitForFunction(() => document.querySelector("#notice").textContent === "Request failed.");
      assert.equal(await page.locator("#notice").innerText(), "Request failed.");
      const link = page.locator("#doc-download");
      assert.equal(await link.isHidden(), false);
      assert.match(await link.getAttribute("href"), /^blob:/);
    });

    await check("markdown submit still sends format and keeps the JSON preview and blob download", async () => {
      await page.locator('#document-form select[name="format"]').selectOption("markdown");
      await waitForSubmitEnabled(page, "#doc-generate");
      await page.locator("#doc-generate").click();
      await page.getByText("Markdown generated.").waitFor();
      assert.deepEqual(exportRequests.at(-1), { values: { organisation: "Harness organisation" }, format: "markdown" });
      assert.equal(await page.locator("#doc-preview").innerText(), "# Harness policy\n\nGenerated.");
      const link = page.locator("#doc-download");
      await link.waitFor({ state: "visible" });
      assert.match(await link.getAttribute("href"), /^blob:/);
      assert.equal(await link.getAttribute("download"), "generated-test.md");
      assert.equal(await link.innerText(), "Download Markdown");
    });

    await check("failed markdown export keeps the previous markdown download", async () => {
      nextMarkdownFailure = true;
      const link = page.locator("#doc-download");
      const before = { href: await link.getAttribute("href"), download: await link.getAttribute("download") };
      await waitForSubmitEnabled(page, "#doc-generate");
      await page.locator("#doc-generate").click();
      await page.waitForFunction(() => document.querySelector("#notice").textContent.includes("Unknown fields."));
      assert.match(await page.locator("#notice").innerText(), /unknown: values\.bad_column/);
      assert.equal(await link.isHidden(), false);
      assert.equal(await link.getAttribute("href"), before.href);
      assert.equal(await link.getAttribute("download"), before.download);
      assert.equal(await page.locator("#doc-preview").innerText(), "# Harness policy\n\nGenerated.");
    });

    await check("document generator passes WCAG A/AA checks", async () => {
      await assertAccessible(page);
    });

    await check("control effectiveness shows evidence gaps and downloads the selected report", async () => {
      let releaseReport;
      const reportReady = new Promise((resolve) => { releaseReport = resolve; });
      await page.route("**/v1/control-effectiveness?*", async (route) => {
        await reportReady;
        await route.continue();
      }, { times: 1 });
      await page.evaluate(() => { location.hash = "operations"; });
      const panel = page.locator("#control-effectiveness-panel");
      try {
        await panel.getByText("Loading evidence…").waitFor();
        await page.locator("#monitoring-summary").getByText("Open incidents").waitFor();
      } finally {
        releaseReport();
      }
      await panel.getByText("Failure observed", {exact: true}).waitFor();
      assert.match(await panel.innerText(), /50%/);
      assert.match(await panel.innerText(), /Not measured/);
      assert.match(await panel.innerText(), /1 matched, 2 mismatched/);
      await panel.locator("select").selectOption("30");
      await panel.getByRole("button", {name: "Refresh report"}).click();
      await page.waitForFunction(() => !document.querySelector("#control-effectiveness-download").disabled);
      const pending = page.waitForEvent("download");
      await panel.getByRole("button", {name: "Download JSON report"}).click();
      const download = await pending;
      assert.equal(download.suggestedFilename(), "control-effectiveness-2026-12-06.json");
      const report = JSON.parse(fs.readFileSync(await download.path(), "utf8"));
      assert.equal(report.freshness_days, 30);
      assert.equal(report.controls[1].pass_rate_percent, null);
    });

    await check("no uncaught page errors were raised", async () => {
      assert.deepEqual(pageErrors, []);
    });

    console.log(`Harness: ${passed}/${checks.length} checks passed`);
    process.exitCode = failed === 0 ? 0 : 1;
  } finally {
    await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
