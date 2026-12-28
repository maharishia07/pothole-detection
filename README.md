# Pothole detection and road complaint management

A phone films the road. The model finds potholes, each one gets its place and time, and a complaint is created by itself.
Municipal staff see it live on a map, assign it, and check the repair.

## Status, 28 Dec 2026

| Part | State |
|---|---|
| Database and access rules (`supabase/`) | works; checked in CI on a real Supabase stack |
| API and detection (`backend/`) | works; checked in CI with the real model |
| Dashboard, Road Desk (`frontend/`) | works; checked in CI in a real browser |
| Phone app, Road Watch (`mobile/`) | works on an Android emulator whose camera plays road photos, online and offline; not yet tried on a real phone or road |
| Release to Vercel, rollback, monitoring, backup | the package is built and started in CI; never released: needs accounts, see `docs/DEPLOYMENT.md` |
| Payments | left out by decision |

**Before relying on it:** the model finds about half of the potholes in a single picture and raises false alarms on some
Chennai streets. A person verifies every complaint. Numbers and limits: `docs/ML_DOCUMENTATION.md`.

## Run it on one computer

Needs Docker, the Supabase CLI, Python 3.12 and Node 24.

```bash
supabase start                      # prints the addresses and keys
cp .env.example .env                # fill them in
cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000
cd frontend && npm ci && npx vite   # http://localhost:5173
```

Add a user in Supabase Studio (Authentication → Users), then make them an administrator in its SQL editor:
`update public.users set role = 'super_admin' where email = '...';`

The phone app is described at the end of `docs/DEPLOYMENT.md`.

## Documentation

[Architecture and security](docs/ARCHITECTURE.md) · [API](docs/API_DOCUMENTATION.md) · [Database](docs/DATABASE_SCHEMA.md) ·
[Model](docs/ML_DOCUMENTATION.md) · [Deployment and operations](docs/DEPLOYMENT.md) · [Licences](ml/LICENCES.md)

## Tests

They run in GitHub Actions on every push: rules, API, model, dashboard, phone queue, the whole flow in a browser, the
Vercel package, the container and a secret scan (`ci.yml`), and the app on an Android emulator (`android.yml`).
