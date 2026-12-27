import assert from 'node:assert/strict';
import fs from 'node:fs';
import { chromium } from 'playwright-core';

const BASE_URL = process.env.E2E_FRONTEND_URL || 'http://127.0.0.1:4173';
const EXPECTED_CHROME_PATHS = [
  process.env.CHROME_PATH,
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean);

async function launchBrowser() {
  for (const executablePath of EXPECTED_CHROME_PATHS) {
    if (fs.existsSync(executablePath)) {
      console.log(`[e2e] Launching browser: ${executablePath}`);
      return chromium.launch({ executablePath, headless: true });
    }
  }
  console.log('[e2e] Launching Playwright default Chromium channel');
  return chromium.launch({ headless: true });
}

const results = [];
async function step(name, fn) {
  const start = Date.now();
  try {
    await fn();
    results.push({ name, status: 'PASS', ms: Date.now() - start });
    console.log(`  PASS  ${name} (${Date.now() - start}ms)`);
  } catch (err) {
    results.push({ name, status: 'FAIL', ms: Date.now() - start, error: err.message });
    console.error(`  FAIL  ${name}: ${err.message}`);
    throw err;
  }
}

const browser = await launchBrowser();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();

const pageErrors = [];
const consoleErrors = [];
const serverErrors = [];
let allowExpected401 = false;

page.on('pageerror', (err) => pageErrors.push(err.message));
page.on('console', (msg) => {
  if (msg.type() === 'error') {
    const txt = msg.text();
    if (allowExpected401 && txt.includes('401')) return;
    consoleErrors.push(txt);
  }
});
page.on('response', (res) => {
  if (res.status() >= 500) {
    serverErrors.push(`${res.status()} ${res.url()}`);
  }
});

try {
  // 1. Command Centre (clean slate or populated)
  await step('Command Centre (/) loads KPIs, charts, app health & system status', async () => {
    await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: 'OpsNexa Era' }).waitFor();
    await page.getByText('Total Incidents').waitFor();
    await page.getByText('Application Health').waitFor();
    await page.getByText('Yield Analytics').waitFor();
    await page.getByText('System Status').waitFor();
  });

  // 2. RBAC Sign in modal (negative invalid password + valid Admin + sign out)
  await step('RBAC Sign in modal rejects bad password and authenticates Administrator', async () => {
    await page.getByRole('button', { name: /Sign in \(RBAC\)/i }).click();
    await page.getByRole('heading', { name: /Sign in to OpsNexa Era/i }).waitFor();

    allowExpected401 = true;
    await page.getByPlaceholder('Password').fill('WrongPass!');
    await page.getByRole('button', { name: /^Sign in$/i }).click();
    await page.getByText(/Invalid email or password/i).waitFor();
    allowExpected401 = false;

    await page.getByRole('button', { name: 'Administrator' }).click();
    await page.getByRole('button', { name: /^Sign in$/i }).click();
    await page.getByText('Elena Vance').waitFor();
    await page.getByText('Administrator').waitFor();
  });

  // 3. Submit Incident via NewIncidentModal (business payload sample) -> Workspace
  let createdIncidentUrl = '';
  await step('New Incident modal submits Yield Analytics HTTP 500 and opens workspace', async () => {
    await page.getByRole('button', { name: /Submit Incident/i }).click();
    await page.getByRole('button', { name: /Load Yield Analytics HTTP 500 Sample/i }).click();
    await page.getByRole('button', { name: /Ingest & Investigate/i }).click();
    await page.waitForURL(/\/incidents\/.+/, { timeout: 30000 });
    createdIncidentUrl = page.url();
    await page.getByText(/Yield Analytics dashboard returning HTTP 500/i).waitFor();
  });

  // 4. Investigation Workspace: all 4 tabs + SHA-256 chain verification
  await step('Investigation Workspace tabs (Overview, Agents, Blackboard, Timeline) & Verify Hash Chain', async () => {
    await page.getByRole('button', { name: /Verify Hash Chain/i }).click();
    await page.getByText(/SHA-256 Chain Verification/i).waitFor();
    await page.getByText(/Blackboard VALID/i).waitFor();

    await page.getByRole('button', { name: /9-Agent Trace/i }).click();
    await page.getByText('intake_intelligence').waitFor();
    await page.getByText('followup_intelligence').waitFor();

    await page.getByRole('button', { name: /IRYS Blackboard/i }).click();
    await page.getByText('SEQ #1', { exact: true }).waitFor();

    await page.getByRole('button', { name: /Audit Timeline/i }).click();
    await page.getByText(/actor:/i).first().waitFor();
  });

  // 5. Incidents page: search & filters
  await step('Incidents page (/incidents) renders table, search & severity filter', async () => {
    await page.goto(`${BASE_URL}/incidents`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Production Signals & Investigations/i }).waitFor();
    await page.getByPlaceholder(/Search ID, title, error signature/i).fill('Yield Analytics');
    await page.getByRole('button', { name: /^Apply$/i }).click();
    await page.waitForTimeout(400);
    const bodyText = await page.locator('table tbody').innerText();
    assert.ok(bodyText.includes('Yield Analytics'), 'Filtered table should show Yield Analytics incident');
  });

  // 6. Scenarios & Eval Lab: Scenario D (human approval gate), GitLab OSS ingest, 60-case benchmark
  await step('Scenarios & Eval Lab (/lab) runs Scenario D and navigates to human approval gate', async () => {
    await page.goto(`${BASE_URL}/lab`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Demonstration Scenarios & 60-Case Benchmark/i }).waitFor();
    await page.getByRole('button', { name: /Execute Scenario D/i }).click();
    await page.getByText(/Last Execution Result/i).waitFor({ timeout: 30000 });
    await page.getByRole('button', { name: /Open Workspace/i }).click();
    await page.waitForURL(/\/incidents\/.+/);
    await page.getByText(/Human Approval Gate Active/i).waitFor();
    await page.getByPlaceholder(/Review notes/i).fill('Verified by Playwright E2E test');
    await page.getByRole('button', { name: /Approve & Create Ticket/i }).click();
    await page.getByText(/Decision 'approve' recorded/i).waitFor({ timeout: 30000 });
  });

  await step('Scenarios & Eval Lab (/lab) ingests GitLab OSS issue & runs 60-case benchmark', async () => {
    await page.goto(`${BASE_URL}/lab`, { waitUntil: 'networkidle' });
    await page.getByText(/Real-World Open-Source GitLab Issues/i).waitFor();
    await page.getByRole('button', { name: /^Import & Triage$/i }).first().click();
    await page.getByText(/Processed 1 real GitLab OSS issue/i).waitFor({ timeout: 30000 });

    await page.getByRole('button', { name: /Run 60-Case Benchmark Now/i }).click();
    await page.getByText(/Run executed 60 cases/i).waitFor({ timeout: 60000 });
    await page.getByText('Classification Acc').waitFor();
  });

  // 7. Agent Control Centre
  await step('Agent Control (/agents) displays 9 agents & execution history', async () => {
    await page.goto(`${BASE_URL}/agents`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /9-Agent Stateful LangGraph Orchestrator/i }).waitFor();
    await page.getByText('AGENT 1').waitFor();
    await page.getByText('AGENT 9').waitFor();
    await page.getByText('Recent Agent Executions').waitFor();
  });

  // 8. Ownership Intelligence
  await step('Ownership Intel (/ownership) switches across all 5 applications & shows CODEOWNERS', async () => {
    await page.goto(`${BASE_URL}/ownership`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Applications, Repositories & CODEOWNERS/i }).waitFor();
    for (const appName of ['Yield Analytics', 'Data Pipeline Monitor', 'Customer Portal', 'API Gateway', 'Cloud Deployment Manager']) {
      await page.getByRole('button', { name: appName }).click();
      await page.getByRole('heading', { name: appName }).waitFor();
    }
    await page.getByText('CODEOWNERS File').waitFor();
    await page.getByText(/Engineering Resolver Teams \(6\)/i).waitFor();
  });

  // 9. Tickets & SLA
  await step('Tickets (/tickets) updates ticket status and persists change across reload', async () => {
    await page.goto(`${BASE_URL}/tickets`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Actionable Tickets, SLA & Escalations/i }).waitFor();
    const firstSelect = page.locator('table tbody select').first();
    await firstSelect.waitFor();
    await firstSelect.selectOption('Escalated');
    await page.waitForTimeout(500);
    await page.reload({ waitUntil: 'networkidle' });
    const valAfterReload = await page.locator('table tbody select').first().inputValue();
    assert.equal(valAfterReload, 'Escalated', 'Ticket status change should persist after reload');
  });

  // 10. IRYS State Explorer
  await step('IRYS State Explorer (/irys) shows transparent mode and verifies hash chain', async () => {
    await page.goto(`${BASE_URL}/irys`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Stateful Blackboard, Checkpoints & Provenance/i }).waitFor();
    await page.getByText('Adapter Transparency Status').waitFor();
    await page.getByRole('button', { name: /Verify Chain/i }).first().click();
    await page.getByText(/Verified chain for incident:/i).waitFor();
    await page.getByText(/VALID/i).first().waitFor();
  });

  // 11. Knowledge Centre
  await step('Knowledge Centre (/knowledge) lists runbooks & executes TF-IDF semantic search', async () => {
    await page.goto(`${BASE_URL}/knowledge`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Historical Incidents, Runbooks & Semantic Search/i }).waitFor();
    await page.getByText(/Operational Runbooks/i).waitFor();
    await page.getByRole('button', { name: /Semantic Search/i }).click();
    await page.getByText(/tfidf_cosine_similarity/i).waitFor();
    await page.getByText('HIST-1042').first().waitFor();
  });

  // 12. Integrations & Settings + Sign out
  await step('Integrations (/settings) shows adapters, SLA table, audit log & sign out works', async () => {
    await page.goto(`${BASE_URL}/settings`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Connected Providers, SLA Policies & Audit Trail/i }).waitFor();
    await page.getByRole('heading', { name: 'SLA Policies', exact: true }).waitFor();
    await page.getByText('Security Audit Log').waitFor();

    await page.getByRole('button', { name: /Sign out/i }).click();
    await page.getByRole('button', { name: /Sign in \(RBAC\)/i }).waitFor();
  });

  assert.equal(pageErrors.length, 0, `Uncaught page errors: ${pageErrors.join(' | ')}`);
  assert.equal(consoleErrors.length, 0, `Console errors: ${consoleErrors.join(' | ')}`);
  assert.equal(serverErrors.length, 0, `HTTP 5xx responses: ${serverErrors.join(' | ')}`);

  console.log(`\nALL ${results.length} FRONTEND E2E CHECKS PASSED (last incident: ${createdIncidentUrl}).`);
} finally {
  await browser.close();
}

