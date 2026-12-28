import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { Toasts } from './components/ui';
import ComplaintPage from './pages/ComplaintPage';
import Complaints from './pages/Complaints';
import Login from './pages/Login';
import Overview from './pages/Overview';
import Report from './pages/Report';
import { supabase } from './services/api';
import { ago, dayEnd, dayStart, markerStyle, place } from './services/format';
import type { Complaint, ComplaintDetail, Me } from './types';

vi.mock('./maps/RoadMap', () => ({ default: () => <div>map</div> }));

const complaint: Complaint = {
  id: 'c1', complaint_number: 'PTH-2026-000001', latitude: 13, longitude: 80, severity: 'high', status: 'pending', gps_accuracy: 5,
  address: null, road_name: null, landmark: null, area: null, city: null, geocode_status: 'failed', severity_reasons: ['Covers 9%'],
  severity_source: 'estimated', confidence: 0.81, doubt: null, image_url: 'http://x/a.jpg', annotated_image_url: 'http://x/b.jpg', source_type: 'vehicle',
  assigned_department_id: null, department_name: null, detection_count: 2, reopen_count: 0, first_detected_at: '2026-12-27T05:00:00Z',
  last_detected_at: '2026-12-27T05:00:00Z', created_at: '2026-12-27T05:00:00Z', updated_at: '2026-12-27T05:00:01.123456Z',
  resolution_image_url: null, resolved_at: null,
};
const detail: ComplaintDetail = { ...complaint, allowed_statuses: ['verified', 'rejected', 'assigned'], detections: [], verifications: [] };
const authority: Me = { id: 'u', name: 'A', email: null, role: 'municipal_authority', department_id: null };

let answers: Record<string, (request: { url: URL; method: string; body: unknown }) => { status?: number; json: unknown }>;
let calls: { url: URL; method: string; body: unknown }[];

beforeEach(() => {
  calls = [];
  answers = {
    '/api/departments': () => ({ json: { items: [{ id: 'd1', department_name: 'Roads', area: null, contact_information: null }] } }),
    '/api/analytics/areas': () => ({ json: { areas: [{ area: 'Adyar', city: 'Chennai' }], roads: [], departments: [] } }),
    '/api/complaints': () => ({ json: { items: [complaint], total: 60 } }),
    '/api/complaints/map': () => ({ json: { items: [complaint], truncated: false } }),
    '/api/complaints/c1': () => ({ json: detail }),
    '/api/complaints/c1/history': () => ({ json: { items: [] } }),
  };
  vi.spyOn(supabase.auth, 'getSession').mockResolvedValue({ data: { session: { access_token: 'token' } }, error: null } as never);
  vi.stubGlobal('fetch', async (input: URL, init: RequestInit) => {
    const request = { url: input, method: init.method ?? 'GET', body: init.body ? JSON.parse(String(init.body)) : undefined };
    calls.push(request);
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer token');
    const { status = 200, json } = answers[input.pathname]!(request);
    return new Response(JSON.stringify(json), { status });
  });
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true; };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false; };
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function show(page: React.ReactNode, at = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[at]}>
        <Toasts>{page}</Toasts>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}
const lastList = () => calls.filter((c) => c.url.pathname === '/api/complaints').at(-1)!.url.searchParams;

test('sign-up sends the name, then asks to confirm the e-mail', async () => {
  answers['/api/auth/register'] = () => ({ status: 201, json: { session: null, needs_email_confirmation: true } });
  show(<Login />);
  await userEvent.click(screen.getByRole('link', { name: 'Create an account' }));
  await userEvent.type(screen.getByLabelText('Name'), ' Asha ');
  await userEvent.type(screen.getByLabelText('E-mail'), 'asha@example.com');
  await userEvent.type(screen.getByLabelText('Password'), 'short');
  await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
  expect((await screen.findByRole('alert')).textContent).toContain('at least 10');
  expect(calls).toEqual([]);
  await userEvent.type(screen.getByLabelText('Password'), '-but-now-long');
  await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
  expect((await screen.findByRole('status')).textContent).toContain('Open the link');
  expect(calls[0]!.body).toEqual({ name: 'Asha', email: 'asha@example.com', password: 'short-but-now-long', captcha_token: null });
  expect(screen.getByRole('button', { name: 'Sign in' })).toBeTruthy();
});

test('a refused sign-up says why and stays on the form', async () => {
  answers['/api/auth/register'] = () => ({ status: 400, json: { detail: 'Could not create this account.' } });
  show(<Login />, '/signup');
  await userEvent.type(screen.getByLabelText('Name'), 'Asha');
  await userEvent.type(screen.getByLabelText('E-mail'), 'asha@example.com');
  await userEvent.type(screen.getByLabelText('Password'), 'long-enough-password');
  await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
  expect((await screen.findByRole('alert')).textContent).toBe('Could not create this account.');
  expect(screen.getByLabelText<HTMLInputElement>('E-mail').value).toBe('asha@example.com');
});

test('filters come from the address and reach the server', async () => {
  show(<Complaints />, '/?severity=high&page=2&from=2026-12-01');
  await screen.findByText('PTH-2026-000001');
  expect([lastList().get('severity'), lastList().get('offset')]).toEqual(['high', '25']);
  expect(new Date(lastList().get('from_date')!).getTime()).toBe(new Date('2026-12-01T00:00:00').getTime());

  await userEvent.selectOptions(screen.getByLabelText('Status'), 'resolved');
  await waitFor(() => expect(lastList().get('status')).toBe('resolved'));
  expect(lastList().get('offset')).toBe('0'); // a new filter starts at page one
  await userEvent.type(screen.getByLabelText('Complaint ID'), 'pth-9');
  await waitFor(() => expect(lastList().get('search')).toBe('pth-9'));
  await userEvent.click(screen.getByText('Clear filters'));
  await waitFor(() => expect(lastList().get('status')).toBeNull());
});

test('a status change asks first, then sends the version that was on screen', async () => {
  answers['/api/complaints/c1'] = ({ method }) => ({ json: method === 'PATCH' ? { ...detail, status: 'verified', allowed_statuses: [] } : detail });
  show(<ComplaintDetailRoute />, '/c1');
  await userEvent.click(await screen.findByRole('button', { name: 'Verified' }));
  expect(calls.some((c) => c.method === 'PATCH')).toBe(false);
  await userEvent.click(screen.getByRole('button', { name: 'Change to Verified' }));
  await screen.findByText('Saved.');
  expect(calls.find((c) => c.method === 'PATCH')!.body).toEqual({ status: 'verified', expected_updated_at: complaint.updated_at });
});

test('assigning needs a department, and a conflict is explained', async () => {
  answers['/api/complaints/c1'] = ({ method }) => (method === 'PATCH' ? { status: 409, json: { detail: 'Someone else changed this.' } } : { json: detail });
  show(<ComplaintDetailRoute />, '/c1');
  expect(((await screen.findByRole('button', { name: 'Assigned' })) as HTMLButtonElement).disabled).toBe(true);
  await screen.findByRole('option', { name: 'Roads' });
  await userEvent.selectOptions(screen.getByLabelText('Department'), 'd1');
  await screen.findByText('Someone else changed this.');
});

test('a doubtful complaint says so until an official decides', async () => {
  const doubtful = { ...detail, doubt: 'a household object' };
  answers['/api/complaints/c1'] = () => ({ json: doubtful });
  show(<ComplaintDetailRoute />, '/c1');
  await screen.findByText('Doubtful');
  await screen.findByText(/thinks it is a household object/);
  answers['/api/complaints/c1'] = () => ({ json: { ...doubtful, status: 'verified' } });
  cleanup();
  show(<ComplaintDetailRoute />, '/c1');
  await screen.findByText('PTH-2026-000001');
  expect(screen.queryByText('Doubtful')).toBeNull();
});

function phone(accuracy: number | null) {
  const watchPosition = (found: (p: unknown) => void, failed: (e: unknown) => void) => {
    setTimeout(() => (accuracy === null ? failed({ code: 1, PERMISSION_DENIED: 1 }) : found({ coords: { latitude: 13, longitude: 80, accuracy } })));
    return 1;
  };
  vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { geolocation: { watchPosition, clearWatch: () => {} } }));
  URL.createObjectURL = () => 'blob:x';
  URL.revokeObjectURL = () => {};
}
const photo = (age = 0) => new File(['x'], 'road.jpg', { type: 'image/jpeg', lastModified: Date.now() - age });

test('the location is saved with the picture, and an unrecognised one can still be sent', async () => {
  phone(8);
  const sent: FormData[] = [];
  vi.stubGlobal('fetch', async (_url: URL, init: RequestInit) => {
    sent.push(init.body as FormData);
    const anyway = sent.at(-1)!.get('send_anyway') === 'true';
    const reports = anyway ? [{ complaint_id: 'c1', complaint_number: 'PTH-2026-000009', severity: 'medium', is_new: true }] : [];
    return new Response(JSON.stringify({ status: anyway ? 'reported' : 'no_pothole', reports }));
  });
  show(<Report userId="u" staff />);
  await userEvent.upload(screen.getByLabelText('Take a photo'), photo());
  await screen.findByText(/Location saved/);
  await screen.findByText(/cannot keep reports/); // there is no storage in this test, and the page must say so
  await userEvent.click(screen.getByRole('button', { name: 'Send report' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Send to staff anyway' }));
  await screen.findByText('PTH-2026-000009');
  expect(screen.queryByLabelText('Report not sent yet')).toBeNull();
  for (const field of ['report_id', 'located_at', 'latitude']) expect(sent[0]!.get(field)).toBe(sent[1]!.get(field));
  expect([sent[0]!.get('latitude'), sent[0]!.get('gps_accuracy')]).toEqual(['13', '8']);
});

test('an old file needs a promise before it gets a location, and a refusal is explained', async () => {
  phone(null);
  show(<Report userId="u" staff={false} />);
  await userEvent.upload(screen.getByLabelText('Choose a file'), photo(3_600_000));
  const save = (await screen.findByRole('button', { name: 'Save my location' })) as HTMLButtonElement;
  expect(save.disabled).toBe(true);
  expect(screen.queryByRole('button', { name: 'Send report' })).toBeNull();
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(save);
  await screen.findByText(/Allow this site to use your location/);
});

test('overview shows no numbers while loading and explains a failure', async () => {
  answers['/api/analytics/overview'] = () => ({ status: 503, json: { detail: 'Server is busy.' } });
  answers['/api/complaints'] = () => ({ json: { items: [], total: 0 } });
  show(<Overview />);
  expect(screen.queryByText('0')).toBeNull();
  const alert = await screen.findByRole('alert');
  expect(within(alert).getByText('Server is busy.')).toBeTruthy();
  await screen.findByText(/No complaints yet/);
});

test('new complaints appear when the data is refreshed', async () => {
  const client = show(<Complaints />);
  await screen.findByText('PTH-2026-000001');
  answers['/api/complaints'] = () => ({ json: { items: [{ ...complaint, id: 'c2', complaint_number: 'PTH-2026-000002' }, complaint], total: 2 } });
  void client.invalidateQueries({ queryKey: ['complaints'] }); // what the live line does
  await screen.findByText('PTH-2026-000002');
});

test('map colours and small helpers', () => {
  expect(markerStyle('high', 'pending')).toMatchObject({ color: '#b3261e', letter: 'H' });
  expect(markerStyle('high', 'resolved')).toMatchObject({ color: '#24704a', letter: '✓' });
  expect(place(complaint)).toBe('Address not available');
  expect(ago('2026-12-27T05:00:00Z', Date.parse('2026-12-27T07:30:00Z'))).toBe('2 h ago');
  expect(Date.parse(dayEnd('2026-12-27')!) - Date.parse(dayStart('2026-12-27')!)).toBe(86_400_000);
});

function ComplaintDetailRoute() {
  return (
    <Routes>
      <Route path=":id" element={<ComplaintPage me={authority} />} />
    </Routes>
  );
}
