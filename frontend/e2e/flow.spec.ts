/**
 * The whole product, nothing faked: real road photos, the real model, the real API, database, sign-in,
 * storage and live line, in a real browser. Only the phone is played by this script.
 */
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const API = 'http://localhost:8000';
const PHOTOS = '../ml/evaluation/eval_data/potholes';
const CLEAN = '../ml/evaluation/eval_data/clean';
const PASSWORD = 'correct-horse-battery';
const PLACE = { latitude: 13.0067, longitude: 80.2574 };
const shot = (page: Page, name: string) => page.screenshot({ path: `e2e-shots/${name}.png` });

function sql(statement: string) {
  execFileSync('psql', [process.env.PSQL_URL!, '-v', 'ON_ERROR_STOP=1', '-c', statement]);
}

async function person(request: APIRequestContext, role: string) {
  const email = `${role}-${randomUUID()}@example.com`;
  const answer = await request.post(`${API}/api/auth/register`, { data: { email, password: PASSWORD, name: role } });
  expect(answer.status()).toBe(201);
  if (role !== 'monitoring_user') sql(`update users set role = '${role}' where email = '${email}'`);
  return { email, headers: { Authorization: `Bearer ${(await answer.json()).session.access_token}` } };
}

/** Drive past one pothole: the same photo twice, one second apart. */
async function drivePast(request: APIRequestContext, headers: Record<string, string>, file: string, metresNorth = 0) {
  const session_id = randomUUID();
  const begin = Date.now() - 60_000;
  await request.post(`${API}/api/sessions/start`, {
    headers,
    data: { id: session_id, source_type: 'vehicle', device_identifier: 'e2e', started_at: new Date(begin).toISOString() },
  });
  let result;
  for (const second of [1, 2]) {
    const at = new Date(begin + second * 1000).toISOString();
    const frame = {
      client_frame_id: randomUUID(), captured_at: at, gps_fixed_at: at, gps_accuracy: 6,
      latitude: PLACE.latitude + metresNorth / 111_195, longitude: PLACE.longitude,
    };
    const answer = await request.post(`${API}/api/detections/analyze`, {
      headers,
      multipart: { session_id, frame: JSON.stringify(frame), image: { name: 'f.jpg', mimeType: 'image/jpeg', buffer: readFileSync(file) } },
    });
    expect(answer.status(), await answer.text()).toBe(200);
    result = await answer.json();
    if (result.status === 'no_pothole') return null; // the model missed this photo
  }
  return result.status === 'reported' ? result.reports[0] : null;
}

test('from a road photo to a verified repair', async ({ page, request }) => {
  const driver = await person(request, 'monitoring_user');
  const admin = await person(request, 'super_admin');
  const photos = readdirSync(PHOTOS).filter((f) => f.endsWith('.jpg')).sort().map((f) => join(PHOTOS, f));

  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() !== 'error') return;
    console.log('browser:', m.text());
    errors.push(m.text());
  });
  await page.goto('/');
  await shot(page, '01-sign-in');
  await page.getByLabel('E-mail').fill(admin.email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  await expect(page.getByText('Live', { exact: true })).toBeVisible(); // so what follows cannot be polling
  await expect(page.getByText(/No complaints yet/)).toBeVisible();

  // Detection, GPS, complaint, and the dashboard shows it without a reload
  let first = null;
  let used = '';
  for (used of photos) if ((first = await drivePast(request, driver.headers, used))) break;
  expect(first, 'the model found no pothole in any photo').toBeTruthy();
  await expect(page.getByText(first.complaint_number).first()).toBeVisible({ timeout: 8_000 });

  // The same pothole again does not make a second complaint
  const again = await drivePast(request, driver.headers, used);
  expect([again.complaint_id, again.is_new]).toEqual([first.complaint_id, false]);

  // A few more, so that map and charts have something to show
  let metres = 70;
  for (const photo of photos.slice(photos.indexOf(used) + 1, photos.indexOf(used) + 9)) {
    await drivePast(request, driver.headers, photo, metres);
    metres += 70;
  }
  await page.waitForTimeout(1500);
  await shot(page, '02-overview');

  await page.getByRole('link', { name: 'People' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Road Works');
  await page.getByRole('button', { name: 'Add department' }).click();
  await expect(page.getByText('Road Works').first()).toBeVisible();
  await shot(page, '03-people');

  // Map: the marker opens the details
  await page.getByRole('link', { name: 'Map' }).click();
  await page.waitForTimeout(1500);
  await shot(page, '04-map');
  await page.goto(`/map`);
  const marker = page.getByRole('button', { name: new RegExp(first.complaint_number) });
  await marker.click();
  const card = page.getByLabel('Selected complaint');
  await expect(card.getByText(first.complaint_number)).toBeVisible();
  await expect(card.getByText(/13\.0067/)).toBeVisible();
  await expect(card.locator('img')).toHaveJSProperty('complete', true);
  expect(await card.locator('img').evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(0);
  await page.getByLabel('Heatmap').check();
  await page.waitForTimeout(1000);
  await shot(page, '05-map-card-heat');
  await card.getByRole('link', { name: 'Open complaint' }).click();

  // Pending, assigned, in progress, resolved
  await page.getByLabel('Manage').getByLabel('Department').selectOption({ label: 'Road Works' });
  await expect(page.getByText('Assigned to Road Works')).toBeVisible();
  for (const status of ['Assigned', 'In progress', 'Resolved']) {
    await page.getByLabel('Manage').getByRole('button', { name: status, exact: true }).click();
    await page.getByRole('button', { name: `Change to ${status}` }).click();
    await expect(page.getByRole('banner').or(page.locator('header')).getByText(status, { exact: true })).toBeVisible();
  }
  await page.reload();
  await expect(page.getByLabel('Timeline').getByText('In progress to Resolved')).toBeVisible();

  // After-repair photo: judged by the model, decided by a person
  const repaired = readFileSync(join(CLEAN, readdirSync(CLEAN).filter((f) => f.endsWith('.jpg')).sort()[0]!));
  // Padded to 6 MB, more than the server accepts: the page must shrink it first
  await page.getByLabel('Photo after the repair').setInputFiles({
    name: 'after.jpg', mimeType: 'image/jpeg', buffer: Buffer.concat([repaired, Buffer.alloc(6_000_000 - repaired.length)]),
  });
  await expect(page.getByText(/A person must|still visible/).first()).toBeVisible();
  await page.screenshot({ path: 'e2e-shots/06-complaint.png', fullPage: true });
  await page.getByRole('button', { name: 'Not repaired, reopen' }).click();
  await expect(page.getByLabel('Timeline').getByText('Resolved to Reopened')).toBeVisible();

  await page.getByRole('link', { name: 'Complaints', exact: true }).click();
  await expect(page.getByRole('table')).toBeVisible();
  await shot(page, '07-complaints');
  await page.getByRole('link', { name: 'Analytics' }).click();
  await expect(page.getByLabel('Departments').getByText('Road Works')).toBeVisible();
  await page.waitForTimeout(1500);
  await page.screenshot({ path: 'e2e-shots/08-analytics.png', fullPage: true });

  // Phone width: nothing may be wider than the screen
  await page.setViewportSize({ width: 390, height: 800 });
  for (const [path, name] of [['/', '09-phone-overview'], ['/map', '10-phone-map'], ['/complaints', '11-phone-complaints'], ['/analytics', '13-phone-analytics'], ['/report', '17-phone-report'], ['/admin', '14-phone-people'], [`/complaints/${first.complaint_id}`, '12-phone-complaint']]) {
    await page.goto(path!);
    await page.waitForTimeout(1500);
    await shot(page, name!);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${path} scrolls sideways`).toBeLessThanOrEqual(390);
  }
  expect(errors.filter((e) => /content security policy/i.test(e)), 'the security headers block something we need').toEqual([]);
});

test('someone who signs up on the web is kept out of the dashboard', async ({ page }) => {
  const email = `web-${randomUUID()}@example.com`;
  await page.goto('/complaints');
  await page.getByRole('link', { name: 'Create an account' }).click();
  await page.getByLabel('Name').fill('Web Person');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await shot(page, '15-sign-up');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Report a pothole' })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
  await page.goto('/complaints');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Report a pothole' })).toBeVisible();
});

test('a photo and a video from the website become a complaint', async ({ page, context, request }) => {
  const { email } = await person(request, 'monitoring_user');
  await context.grantPermissions(['geolocation']);
  await context.setGeolocation({ latitude: 12.9, longitude: 80.1, accuracy: 9 });
  const refused: string[] = [];
  page.on('console', (m) => /content security policy|permissions policy/i.test(m.text()) && refused.push(m.text()));
  await page.goto('/');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();

  const photos = readdirSync(PHOTOS).filter((f) => f.endsWith('.jpg')).sort().map((f) => join(PHOTOS, f));
  let used = '';
  for (used of photos) {
    await page.getByLabel('Choose a file').setInputFiles({ name: 'p.jpg', mimeType: 'image/jpeg', buffer: readFileSync(used) });
    await page.getByRole('button', { name: 'Send report' }).click();
    const reported = page.getByText(/Reported as PTH-/);
    await expect(reported.or(page.getByText('No pothole was recognised'))).toBeVisible();
    if (await reported.isVisible()) break;
    await page.getByRole('button', { name: 'Delete', exact: true }).click();
    await page.getByRole('button', { name: 'Delete report' }).click();
  }
  await expect(page.getByText(/Reported as PTH-/)).toBeVisible();
  await shot(page, '16-report');

  // A real video of the same photo, recorded by the browser itself
  const video = await page.evaluate(async (jpeg) => {
    const picture = new Image();
    picture.src = `data:image/jpeg;base64,${jpeg}`;
    await picture.decode();
    const canvas = Object.assign(document.createElement('canvas'), { width: picture.width, height: picture.height });
    const recorder = new MediaRecorder(canvas.captureStream(10), { videoBitsPerSecond: 8_000_000 });
    const parts: Blob[] = [];
    recorder.ondataavailable = (e) => parts.push(e.data);
    const drawing = setInterval(() => canvas.getContext('2d')!.drawImage(picture, 0, 0), 50);
    recorder.start();
    await new Promise((done) => setTimeout(done, 2500));
    await new Promise((done) => ((recorder.onstop = done), recorder.stop()));
    clearInterval(drawing);
    return [...new Uint8Array(await new Blob(parts).arrayBuffer())];
  }, readFileSync(used).toString('base64'));
  await page.getByLabel('Choose a file').setInputFiles({ name: 'v.webm', mimeType: 'video/webm', buffer: Buffer.from(video) });
  await expect(page.getByText('6 pictures from the video will be checked.')).toBeVisible();
  await expect(page.getByText(/Location saved/)).toBeVisible();
  await shot(page, '18-report-waiting');

  // Sent later, after closing the page and from 100 km away: it still belongs to the place where it was taken
  await context.setGeolocation({ latitude: 13.8, longitude: 80.1, accuracy: 9 });
  await page.reload();
  await expect(page.getByText('6 pictures from the video will be checked.')).toBeVisible();
  await page.getByRole('button', { name: 'Send report' }).click();
  await expect(page.getByText(/Already known. Your picture was added to PTH-/)).toBeVisible();
  expect(refused).toEqual([]);
});
