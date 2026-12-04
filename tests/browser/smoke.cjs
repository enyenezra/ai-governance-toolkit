const assert = require("node:assert/strict");
const axe = require("axe-core");
const { chromium } = require("playwright-core");

async function assertAccessible(page) {
  await page.evaluate(axe.source);
  const result = await page.evaluate(() => window.axe.run({
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
  }));
  assert.deepEqual(result.violations.map((item) => ({ rule: item.id, targets: item.nodes.map((node) => node.target) })), []);
}

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.AIGOVKIT_CHROMIUM,
    headless: true,
  });
  try {
    const base = process.env.AIGOVKIT_BROWSER_URL;
    const apiKey = process.env.AIGOVKIT_BROWSER_EDITOR;
    const readerKey = process.env.AIGOVKIT_BROWSER_READER;
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const pageErrors = [];
    page.on("pageerror", (error) => pageErrors.push(error.message));
    await page.goto(base);
    await page.getByRole("heading", { name: "Risk assessment", exact: true }).waitFor();
    await assertAccessible(page);
    await page.getByLabel("Likelihood").selectOption("4");
    await page.getByLabel("Impact").selectOption("5");
    await page.getByLabel("Uses personal data").check();
    await page.route("**/assessments", (route) => route.fulfill({ status: 503 }), { times: 1 });
    await page.getByRole("button", { name: "Assess risk" }).click();
    await page.getByRole("alert").waitFor();
    await page.getByRole("button", { name: "Assess risk" }).click();
    await page.getByText("20 / 25 · high risk").waitFor();
    await page.getByText("Human review required").waitFor();
    await assertAccessible(page);
    await page.getByRole("link", { name: "Governance workspace" }).click();
    await page.getByRole("heading", { name: "Sign in to AIGovKit" }).waitFor();
    const pageIds = await page.locator("#workspace-root .page").evaluateAll(
      (sections) => sections.map((section) => section.id).sort(),
    );
    const navigationIds = await page.locator("#workspace-root nav a").evaluateAll(
      (links) => links.map((link) => link.hash.slice(1)).sort(),
    );
    assert.deepEqual(pageIds, navigationIds);
    assert.equal(pageIds.length, navigationIds.length);
    assert.ok(pageIds.length > 0, "workspace should render at least one page");
    for (const id of ["assess-ai", "systems", "framework-library", "documents"]) {
      assert.ok(pageIds.includes(id), `workspace should render #${id}`);
    }
    await assertAccessible(page);

    async function login(key) {
      const loginForm = page.locator("#login-form");
      await loginForm.getByLabel("Organisation API key").fill(key);
      await loginForm.getByRole("button", { name: "Open workspace" }).click();
      await page.getByRole("button", { name: "Sign out" }).waitFor();
    }

    await login(apiKey);
    await page.getByRole("link", { name: "Organisation setup" }).click();
    const organisationForm = page.locator("#organisation-form");
    await organisationForm.getByLabel("Organisation name").fill("Browser smoke tenant");
    await organisationForm.getByLabel("Sector").fill("Technology");
    await organisationForm.getByLabel("Jurisdiction").fill("UK");
    await organisationForm.getByRole("button", { name: "Save organisation" }).click();
    await page.getByText("Organisation saved.").waitFor();

    const today = new Date().toISOString().slice(0, 10);
    await page.getByRole("link", { name: "Executive reports" }).click();
    const boardForm = page.locator("#board-form");
    await boardForm.getByLabel("Period start").fill(today);
    await boardForm.getByLabel("Period end").fill(today);
    await boardForm.getByRole("button", { name: "Generate report" }).click();
    await page.getByText("0 assessments · 0 high risk").waitFor();
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download PDF" }).click();
    assert.match((await download).suggestedFilename(), /^aigovkit-.*\.pdf$/);
    await assertAccessible(page);

    await page.getByRole("link", { name: "Framework library" }).click();
    await page.getByRole("heading", { name: "AI governance framework library" }).waitFor();
    const frameworkList = page.locator("#framework-list");
    await frameworkList.locator(".framework-item").first().waitFor();
    assert.ok(await frameworkList.locator(".framework-item").count() > 0, "framework library should list documents");
    assert.match(await page.locator("#framework-count").innerText(), /^\d+ documents · library version \d+\.\d+\.\d+$/);
    const firstFramework = frameworkList.locator(".framework-item").first();
    const frameworkTitle = await firstFramework.locator("h3").innerText();
    await firstFramework.getByRole("button", { name: "Read " + frameworkTitle }).click();
    const frameworkDetail = page.locator("#framework-detail");
    await frameworkDetail.getByRole("heading", { name: frameworkTitle }).waitFor();
    await frameworkDetail.getByRole("heading", { name: "Key requirements" }).waitFor();
    await frameworkDetail.getByRole("heading", { name: "Implementation checklist" }).waitFor();
    assert.ok(await frameworkDetail.locator("li").count() > 0, "framework detail should list requirements and checklist items");
    assert.equal(await page.locator("#notice").innerText(), "");
    await assertAccessible(page);

    const systemName = "Browser smoke classifier " + Date.now();
    await page.getByRole("link", { name: "AI use-case classifier" }).click();
    await page.getByRole("heading", { name: "AI use-case risk classifier" }).waitFor();
    const aiForm = page.locator("#ai-assessment-form");
    // Step 1: use case
    await aiForm.getByLabel("System name").fill(systemName);
    await aiForm.getByLabel("System kind").selectOption("use_case");
    await aiForm.getByLabel("Domain").selectOption("customer_support");
    await aiForm.getByLabel("What the system does").fill("Drafts support replies for a human agent to approve.");
    await aiForm.getByLabel("Decision autonomy").selectOption("advisory");
    await aiForm.getByLabel("Human oversight").selectOption("full_review");
    await page.locator("#ai-assessment-next").click();
    // Step 2: data and exposure
    await aiForm.getByLabel("None of these").waitFor();
    await aiForm.getByLabel("None of these").check();
    await aiForm.getByLabel("Affected people").selectOption("consumers");
    await aiForm.getByLabel("Reach").selectOption("pilot");
    await aiForm.getByLabel("Jurisdiction").selectOption("uk");
    await page.locator("#ai-assessment-next").click();
    // Step 3: register
    await aiForm.getByLabel("Owner").fill("Browser smoke owner");
    await aiForm.getByLabel("Department", { exact: true }).fill("Browser smoke department");
    await aiForm.getByLabel("Description").fill("Low-risk assistant that drafts support replies.");
    await aiForm.getByRole("button", { name: "Submit", exact: true }).click();
    await page.getByText("Assessment saved to the AI system register.").waitFor();
    const aiResult = page.locator("#ai-assessment-result");
    await aiResult.getByRole("heading", { name: systemName }).waitFor();
    const tier = await aiResult.locator(".badge").innerText();
    assert.ok(["Minimal", "Limited"].includes(tier), `expected a permitted low-risk tier, received ${tier}`);
    await aiResult.getByRole("heading", { name: "Required actions" }).waitFor();
    for (const action of ["Acknowledge the acceptable use policy", "Enable activity logging", "Register an incident channel"]) {
      await aiResult.getByText(action).waitFor();
    }
    await assertAccessible(page);

    await page.getByRole("link", { name: "AI system register" }).click();
    await page.getByRole("heading", { name: "AI system register" }).waitFor();
    const systemMetrics = page.locator("#system-metrics .metric");
    await systemMetrics.first().waitFor();
    assert.equal(await systemMetrics.count(), 4);
    const systemList = page.locator("#system-list");
    await systemList.locator("table").waitFor();
    assert.equal(await systemList.getByRole("button", { name: systemName }).count(), 1);
    assert.equal(await page.locator("#notice").innerText(), "");
    await assertAccessible(page);

    await page.getByRole("link", { name: "Document generator" }).click();
    await page.getByRole("heading", { name: "Governance document generator" }).waitFor();
    const documentForm = page.locator("#document-form");
    const documentFields = page.locator("#doc-fields");
    await page.locator("#doc-template").selectOption("acceptable-use-policy");
    await documentFields.getByLabel("Organisation name").waitFor();
    assert.ok(await documentFields.locator("label").count() > 0, "template selection should render fields");
    await documentFields.getByLabel("Organisation name").fill("Browser smoke tenant");
    await documentFields.getByLabel("Effective date").fill("1 March 2027");
    await documentFields.getByLabel("Policy owner").fill("Head of AI governance");
    await documentFields.getByLabel("Approved tools").fill("AIGovKit assistant");
    await documentFields.getByLabel("Prohibited uses").fill("Entering customer records into unapproved tools");
    await documentFields.getByLabel("Data handling rules").fill("Use approved tools only.");
    await documentForm.getByRole("button", { name: "Generate Markdown" }).click();
    await page.getByText("Markdown generated.").waitFor();
    assert.match(await page.locator("#doc-preview").innerText(), /# Generative AI Acceptable Use Policy/);
    const documentDownload = page.locator("#doc-download");
    await documentDownload.waitFor({ state: "visible" });
    assert.match(await documentDownload.getAttribute("href"), /^blob:/);
    assert.equal(await documentDownload.getAttribute("download"), "generative-ai-acceptable-use-policy.md");
    await assertAccessible(page);

    await page.getByRole("link", { name: "Training courses" }).click();
    await page.locator("#learning-course-select").selectOption("responsible-use-v1");
    const learningAssign = page.locator("#learning-assign");
    await learningAssign.getByLabel("Learner member ID").fill("reader");
    await learningAssign.getByLabel("Due date").fill(today);
    await learningAssign.getByRole("button", { name: "Assign training" }).click();
    await page.getByText(/reader · Due .* · assigned/).waitFor();
    const courseDraft = page.locator("#course-editor");
    await courseDraft.getByLabel("Course ID").fill("browser-course");
    await courseDraft.getByLabel("Course title").fill("Browser authored course");
    await courseDraft.getByLabel("Lesson text").fill("Use approved tools.");
    await courseDraft.getByLabel("Quiz question").fill("Which tools are approved?");
    await courseDraft.getByLabel("First choice").fill("Approved tools");
    await courseDraft.getByLabel("Second choice").fill("Any tool");
    await courseDraft.getByRole("button", { name: "Save course draft" }).click();
    await page.getByText("Course draft saved.").waitFor();
    await assertAccessible(page);

    await page.getByRole("link", { name: "Provider enforcement" }).click();
    await page.getByRole("heading", { name: "Register a provider" }).waitFor();
    const providerForm = page.locator("#provider-form");
    await providerForm.getByLabel("Provider ID", {exact: true}).fill("browser-provider");
    await providerForm.getByLabel("Name", {exact: true}).fill("Browser fixture provider");
    await providerForm.getByLabel("HTTPS endpoint").fill("https://provider.example.invalid");
    await page.getByRole("button", { name: "Register provider" }).click();
    await page.getByText("Provider registered.").waitFor();
    await page.getByRole("cell", { name: "Browser fixture provider" }).waitFor();
    await assertAccessible(page);

    await page.getByRole("link", { name: "Notifications", exact: true }).click();
    await page.getByText("Outbound delivery requires an operator-configured destination.").waitFor();
    await page.getByRole("button", { name: "Save notification preferences" }).click();
    await page.getByText("Notification preferences saved.").waitFor();
    await assertAccessible(page);

    await page.getByRole("link", { name: "Security findings" }).click();
    await page.getByRole("button", { name: "Run detections" }).click();
    await page.getByText("0 new findings · 0 new incidents.").waitFor();
    await assertAccessible(page);

    await page.getByRole("link", { name: "Connected discovery" }).click();
    await page.getByRole("heading", { name: "Google Workspace" }).waitFor();
    await assertAccessible(page);
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("heading", { name: "Sign in to AIGovKit" }).waitFor();

    await login(process.env.AIGOVKIT_BROWSER_PUBLISHER);
    await page.getByRole("link", { name: "Training courses" }).click();
    await page.getByRole("button", { name: "Publish course" }).click();
    await page.getByText("Course published.").waitFor();
    await assertAccessible(page);
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("heading", { name: "Sign in to AIGovKit" }).waitFor();

    await login(readerKey);
    assert.equal(await page.getByRole("link", { name: "Executive reports" }).isVisible(), false);
    await page.getByRole("link", { name: "Training courses" }).click();
    await page.getByRole("button", { name: "Verify the output against a trusted source" }).click();
    await page.getByText("Score 100%").waitFor();
    await assertAccessible(page);
    await page.getByRole("link", { name: "Organisation setup" }).click();
    await page.getByText(/Browser smoke tenant/).waitFor();
    assert.equal(await page.getByRole("button", { name: "Save organisation" }).isVisible(), false);
    const rejected = await page.request.put(base + "/v1/organisation", {
      headers: { "X-API-Key": readerKey },
      data: { name: "Unauthorised", sector: "Technology", jurisdiction: "UK", adoption_stage: "piloting" },
    });
    assert.equal(rejected.status(), 403);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("link", { name: "Devices", exact: true }).click();
    await page.getByText("No devices observed.").waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    await assertAccessible(page);
    assert.deepEqual(pageErrors, []);
    console.log("Browser accessibility and role checks passed.");
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
