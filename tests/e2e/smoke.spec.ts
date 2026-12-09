import { login as loginAsEnterpriseAdmin } from './helpers/login';
import { test, expect, Page } from '@playwright/test';

/**
 * smoke.spec.ts (Wave 6, prompt section 3)
 * E2E smoke gate: sign-in, desktop + 390px mobile nav, and the core solver
 * routes (/kinematics, /quarter-car, /lap-sim, /cae, /investigate) plus
 * /report PDF export. Runs in the existing e2e-playwright CI job.
 */

const SMOKE_ROUTES = [
  '/kinematics',
  '/quarter-car',
  '/lap-sim',
  '/cae',
  '/investigate',
] as const;



async function expectPageHealthy(page: Page, route: string) {
  const response = await page.goto(route);
  expect(response?.status(), `${route} should return 200`).toBe(200);
  // No Next.js error overlay / error boundary
  await expect(page.locator('#__next-build-watcher')).toHaveCount(0);
  await expect(page.getByText(/application error|something went wrong/i)).toHaveCount(0);
  // Page has meaningful content
  await expect(page.locator('main, [role="main"], body').first()).toBeVisible();
}

test.describe('E2E Smoke Gate', () => {
  test('sign-in flow authenticates and lands off the login page', async ({ page }) => {
    await loginAsEnterpriseAdmin(page);
  });

  test('desktop nav renders and core solver routes load', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await loginAsEnterpriseAdmin(page);
    // Desktop navbar is visible at this width
    const nav = page.locator('nav').first();
    await expect(nav).toBeVisible();
    for (const route of SMOKE_ROUTES) {
      await expectPageHealthy(page, route);
    }
  });

  test('mobile (390px) nav drawer opens and routes load', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loginAsEnterpriseAdmin(page);
    await page.goto('/');
    // Open the mobile drawer via the hamburger (Menu icon button)
    const menuButton = page.getByRole('button', { name: 'Open navigation menu' });
    await menuButton.click();
    // Drawer should expose at least one navigation link. Scoped to the drawer on purpose:
    // the desktop nav carries the same hrefs and is hidden at this width, and the drawer is
    // portalled to the body, so an unscoped first() match picks whichever one comes first in
    // the DOM rather than the one the drawer actually shows.
    const drawer = page.getByRole('dialog', { name: 'Navigation' });
    await expect(drawer).toBeVisible({ timeout: 5000 });
    const drawerLink = drawer.locator('a[href="/kinematics"]').first();
    await expect(drawerLink).toBeVisible({ timeout: 5000 });
    // Escape closes the drawer
    await page.keyboard.press('Escape');
    // Core route still loads at mobile width
    await expectPageHealthy(page, '/quarter-car');
  });

  test('/report produces a valid non-empty PDF export', async ({ page }) => {
    test.setTimeout(150000);
    await loginAsEnterpriseAdmin(page);

    // The decision report is only produced for a PERSISTED simulation run (wave 9 honesty hardening:
    // no run, no report). A fresh CI database has none, so create one through the API first.
    const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    const cookies = await page.context().cookies();
    const csrf = cookies.find((c) => c.name === 'csrf_token')?.value ?? '';
    const headers = { 'X-CSRF-Token': csrf, 'Content-Type': 'application/json' };

    const sim = await page.request.post(`${api}/api/v1/simulate`, {
      headers,
      data: { params: {}, profile: { profile_type: 'step' } },
    });
    expect(sim.ok(), `simulate failed: HTTP ${sim.status()} ${await sim.text()}`).toBeTruthy();
    const job = await sim.json();
    let status = job.status as string;
    expect(job.job_id, `simulate returned no job id: ${JSON.stringify(job).slice(0, 300)}`).toBeTruthy();
    for (let i = 0; i < 30 && status !== 'COMPLETED'; i++) {
      await page.waitForTimeout(1000);
      const poll = await page.request.get(`${api}/api/v1/jobs/${job.job_id}`);
      status = (await poll.json()).status;
    }
    expect(status, `simulation job must complete (last status ${status})`).toBe('COMPLETED');

    const run = await page.request.post(`${api}/api/v1/runs`, {
      headers,
      data: { job_id: job.job_id, title: 'E2E smoke run' },
    });
    expect(run.ok(), `run snapshot failed: HTTP ${run.status()} ${await run.text()}`).toBeTruthy();
    const label = (await run.json()).label as string;
    expect(label).toMatch(/^RUN-/);

    await page.goto(`/report?run_id=${label}`);
    const downloadButton = page.getByRole('button', { name: /export pdf report/i }).first();
    await expect(downloadButton).toBeVisible({ timeout: 30000 });
    // A run with no telemetry upload must not show a telemetry-correlation figure (the model-validity score used to leak here).
    await expect(page.getByText(/Empirical telemetry correlation \(uploaded dataset\)/i)).toHaveCount(0);

    const downloadPromise = page.waitForEvent('download', { timeout: 45000 }).then((d) => ({ d }));
    const errorPromise = page
      .getByRole('alert')
      .filter({ hasText: /export failed/i })
      .first()
      .waitFor({ timeout: 45000 })
      .then(async () => ({ err: await page.getByRole('alert').filter({ hasText: /export failed/i }).first().innerText() }));
    await downloadButton.click();
    const outcome = await Promise.race([downloadPromise, errorPromise]);
    if ('err' in outcome) {
      throw new Error(`PDF export reported an error in the UI: ${outcome.err}`);
    }
    const download = outcome.d;
    const path = await download.path();
    expect(path).toBeTruthy();
    const fs = await import('fs');
    const size = fs.statSync(path!).size;
    expect(size, 'exported PDF must be non-empty').toBeGreaterThan(0);
    // The export must be a real PDF: a .pdf name and the %PDF magic bytes.
    const name = download.suggestedFilename().toLowerCase();
    const head = fs.readFileSync(path!).subarray(0, 8).toString('latin1');
    expect(name.endsWith('.pdf'), `export file name ${name} must end in .pdf`).toBe(true);
    expect(head.startsWith('%PDF'), `${name} must start with %PDF`).toBe(true);
  });
});

/**
 * Wave 67 (Next 15 / React 19 / r3f 9): the 3D scenes must actually render. A <canvas> with a real size has to
 * mount, and no uncaught page error or WebGL/React console error may occur while it does.
 */
const FATAL_CONSOLE = /webgl|react|hydrat|three|minified|uncaught|context lost|cannot read|is not a function/i;

function watchForRuntimeErrors(page: Page) {
  const problems: string[] = [];
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error' && FATAL_CONSOLE.test(msg.text())) problems.push(`console.error: ${msg.text().slice(0, 300)}`);
  });
  return problems;
}

async function expectRenderedCanvas(page: Page, scope: string) {
  const canvas = page.locator(`${scope} canvas`).first();
  await expect(canvas, `a <canvas> should mount inside ${scope}`).toBeVisible({ timeout: 60000 });
  const box = await canvas.boundingBox();
  expect(box && box.width, 'canvas width').toBeGreaterThan(0);
  expect(box && box.height, 'canvas height').toBeGreaterThan(0);
  const size = await canvas.evaluate((c: HTMLCanvasElement) => ({ w: c.width, h: c.height }));
  expect(size.w, 'canvas drawing-buffer width').toBeGreaterThan(0);
  expect(size.h, 'canvas drawing-buffer height').toBeGreaterThan(0);
}

test.describe('E2E Smoke Gate: 3D scenes render', () => {
  test('/kinematics 3D rig mounts a sized canvas with no runtime errors', async ({ page }) => {
    test.setTimeout(120000);
    const problems = watchForRuntimeErrors(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await loginAsEnterpriseAdmin(page);
    await page.goto('/kinematics');
    await page.getByTestId('view-3d').click();
    await expectRenderedCanvas(page, 'main');
    await page.waitForTimeout(1500); // let a few frames run so a render-loop error would surface
    expect(problems, problems.join('\n')).toEqual([]);
  });

  test('/lap-sim terrain 3D mounts a sized canvas with no runtime errors', async ({ page }) => {
    test.setTimeout(180000);
    const problems = watchForRuntimeErrors(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await loginAsEnterpriseAdmin(page);
    await page.goto('/lap-sim');
    // Spa with Include Elevation is the default; the terrain view only exists once a lap has run.
    await page.getByRole('button', { name: /run lap simulation/i }).first().click();
    // The compact cockpit keeps panels behind their chips; bring the terrain panel into view.
    await page.getByTestId('panel-chip-lapsim.panel.terrain').click();
    await expectRenderedCanvas(page, '[data-testid="terrain-3d"]');
    await page.waitForTimeout(1500);
    expect(problems, problems.join('\n')).toEqual([]);
  });
  test('/lap-sim does not spend a lap on arrival, a circuit change or a tab switch', async ({ page }) => {
    test.setTimeout(180000);
    await loginAsEnterpriseAdmin(page);

    // The lap is metered the same way a solve is: opening the page, pointing it at another
    // circuit and switching the track-input tab all change what would be run, not the answer.
    const solves: string[] = [];
    page.on('request', (req) => {
      if (req.method() === 'POST' && new URL(req.url()).pathname.endsWith('/api/v1/lap-sim/simulate')) {
        solves.push(req.url());
      }
    });

    await page.goto('/lap-sim');
    await expect(page.locator('main, [role="main"], body').first()).toBeVisible();
    await page.waitForTimeout(6000);
    expect(solves, 'opening /lap-sim must not spend a lap').toEqual([]);

    // A different circuit changes which car this page is set up for; it must not spend a lap.
    const circuitButtons = page.getByRole('button', { name: /^\(\d[\d,]*m\)$|^.+ \(\d[\d,]*m\)$/ });
    expect(await circuitButtons.count(), 'the circuit list should offer more than one circuit').toBeGreaterThan(1);
    await circuitButtons.nth(1).click();
    await page.waitForTimeout(6000);
    expect(solves, 'changing the circuit must not spend a lap').toEqual([]);

    // Switching the track-input tab changes the inputs, not the answer.
    await page.getByRole('button', { name: /custom track architect/i }).first().click();
    await page.waitForTimeout(6000);
    expect(solves, 'switching the track-input tab must not spend a lap').toEqual([]);

    // The user's own action is what spends a lap, exactly one.
    await page.getByRole('button', { name: /run lap simulation/i }).first().click();
    await expect.poll(() => solves.length, { timeout: 90000 }).toBe(1);
  });

});

/**
 * /half-car runs its own axle defaults. The quarter-car preset library used to sit on this page,
 * and picking "Compact Hatchback" put a 280 kg per-corner sprung mass into a solver whose m_s is
 * the whole car's, on a 2.6 m wheelbase, with the preset's spring rate silently dropped because
 * this solver has k_sf/k_sr and no motion ratio. So the assertions are on the request body the
 * page actually posts, not on the component's state.
 */
test.describe('E2E Smoke Gate: half-car inputs', () => {
  test('/half-car sends the whole-car mass it shows and offers no quarter-car preset library', async ({ page }) => {
    test.setTimeout(120000);
    await loginAsEnterpriseAdmin(page);
    await page.goto('/half-car');

    const bodies: Array<{ params?: Record<string, number> }> = [];
    page.on('request', (req) => {
      if (req.method() === 'POST' && new URL(req.url()).pathname.endsWith('/api/v1/simulate/half-car')) {
        bodies.push(JSON.parse(req.postData() || '{}'));
      }
    });

    await page.getByRole('button', { name: /run solver/i }).first().click();
    await expect.poll(() => bodies.length, { timeout: 60000 }).toBeGreaterThan(0);

    // Open the input panel and compare the posted mass with the mass the page shows.
    await page.getByRole('button', { name: /^all inputs$/i }).first().click();
    const shownMass = Number(await page.locator('#hc-m-s').inputValue());
    expect(shownMass).toBeGreaterThan(0);
    expect(
      bodies[0].params?.m_s,
      'half-car must send the whole-car sprung mass, never a per-corner one',
    ).toBe(shownMass);

    // No preset library on this page: its presets are per corner with a motion ratio.
    await expect(page.getByRole('button', { name: /vehicle library/i })).toHaveCount(0);
  });

  test('/investigate does not spend a solve just by being opened', async ({ page }) => {
    test.setTimeout(120000);
    await loginAsEnterpriseAdmin(page);

    // The run is metered: opening a page to read it must not enqueue one. This page used to
    // POST /api/v1/simulate on mount and again whenever the workspace vehicle changed.
    const solves: string[] = [];
    page.on('request', (req) => {
      if (req.method() === 'POST' && new URL(req.url()).pathname.endsWith('/api/v1/simulate')) {
        solves.push(req.url());
      }
    });

    await page.goto('/investigate');
    await expect(page.locator('main, [role="main"], body').first()).toBeVisible();
    // The "Not run" status lives on the question cockpit, which only renders once a question is
    // open; the smoke environment has none. The claim under test is the request, so settle the
    // page and then look at what it sent.
    await page.waitForTimeout(4000);

    expect(solves, 'opening /investigate must not enqueue a solver run').toEqual([]);
  });

  test('/correlation does not solve on arrival, a model change or a telemetry change', async ({ page }) => {
    test.setTimeout(180000);
    await loginAsEnterpriseAdmin(page);

    const solves: string[] = [];
    // Every call the browser makes to a server, so the "no solve" assertions below can prove they
    // were observed rather than merely unopposed. A listener pointed at a path the page never
    // calls passes every negative assertion for free; this is what makes that impossible to miss.
    // Match on the request kind and the endpoint, never on a path prefix: in CI the app calls the
    // API on its own origin (http://localhost:8000/auth/me), while the local harness proxies the
    // same calls through /api/v1. A prefix is right in one environment and silently wrong in the
    // other, which is how this guard passed for a while by catching a refresh call by luck.
    const apiCalls: string[] = [];
    page.on('request', (req) => {
      if (req.resourceType() !== 'fetch' && req.resourceType() !== 'xhr') return;
      apiCalls.push(req.url());
      if (req.method() === 'POST' && /\/compare-model$/.test(new URL(req.url()).pathname)) {
        solves.push(req.url());
      }
    });

    await page.goto('/correlation');
    await expect(page.locator('main, [role="main"], body').first()).toBeVisible();
    await page.waitForTimeout(6000);
    // Wait for the first API call rather than sampling a fixed window: on a cold Next start
    // /auth/me can land after six seconds, and a listener that has not seen anything yet is
    // indistinguishable from a listener aimed at the wrong path.
    await expect
      .poll(() => apiCalls.length, {
        message:
          'the page made no server call at all: the listener below proves nothing about what it did not send',
        timeout: 30000,
      })
      .toBeGreaterThan(0);
    expect(solves, 'opening /correlation must not run a model comparison').toEqual([]);
    // Nothing has run, and the page has to say so rather than look broken.
    await expect(page.getByText(/no data/i).first()).toBeVisible();

    // Choosing a different model is reading, not running. The model list sits in a studio panel
    // that is collapsed in the default view, so this step runs when it is on screen.
    const modelBtn = page.getByRole('button', { name: /half car \(4-dof pitch\)/i }).first();
    if (await modelBtn.isVisible().catch(() => false)) {
      await modelBtn.click();
      await page.waitForTimeout(5000);
      expect(solves, 'selecting a model must not run a comparison').toEqual([]);
    }

    // Loading a dataset changes the telemetry; it must not run one either.
    const loadSample = page.getByRole('button', { name: /^load /i }).first();
    if (await loadSample.isVisible().catch(() => false)) {
      await loadSample.click();
      await page.waitForTimeout(6000);
      expect(solves, 'loading telemetry must not run a comparison').toEqual([]);
    }

    // The user's own press is what runs it, exactly once.
    await page.getByRole('button', { name: /recalculate models/i }).first().click();
    await expect.poll(() => solves.length, { timeout: 90000 }).toBe(1);
  });
});
