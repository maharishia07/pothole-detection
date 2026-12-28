# Deployment

**State on 28 Dec 2026:** live at https://pothole-road-desk.vercel.app, first released that day. The checks in step 7, a
rollback, backups and the robot check have not been done on the live site yet.

| Part | Host | Cost for a pilot |
|---|---|---|
| Dashboard, API and model | Vercel, one project and one address | free plan, no payment card |
| Database, sign-in, photos | Supabase | free plan; pauses after a week without use, no backups of its own |
| Robot check | Cloudflare Turnstile | free |

Check current prices and terms before you start. Vercel's free plan is meant for personal, non-commercial use; a city using
this in earnest needs a paid plan.

What Vercel's free plan limits, and how the project deals with it:

| Limit | Effect |
|---|---|
| 4.5 MB for one request | phone and dashboard shrink photos to 1,600 pixels before sending |
| 4 processor-hours a month | the model needs 0.26 s a picture on one processor of the CI machine, so very roughly 40,000 pictures a month with the rest of the work; beyond that Vercel may pause the project |
| one scheduled job a day | clean-up and repeated address lookups run once, at about 02:00 in India |
| 250 MB package, 5 GB with *large functions* (beta) | the API is about 490 MB, mostly OpenCV, so large functions are switched on |
| rollback to the previous release only | older ones: revert the commit and release again |

Two Vercel features used here are still marked beta: *services* (dashboard and API in one project) and *large functions*.
`backend/Dockerfile` stays tested, so the API can move to any container host.

## Set up once

**1. Supabase.** Create a project in **Mumbai (ap-south-1)**, the region set for the API in `vercel.ts`. Note the project URL,
publishable key, secret key, and two connection strings: *transaction pooler* (port 6543) for the API and *session pooler*
(port 5432) for migrations and backups. Keep e-mail confirmation on. The first release creates the tables.
Set Authentication → URL Configuration → Site URL to the dashboard's address. Supabase's own mail sender is only for trying
things out: it writes to members of the Supabase organization only, a few times an hour. For public sign-up, enter your own
mail server under Authentication → Emails → SMTP Settings.

**2. Vercel.** In a terminal in this folder: `npx vercel login`, then `npx vercel link` and choose a new project named
`pothole-road-desk`. Do not connect the Git repository. The file `.vercel/project.json` then holds `orgId` and `projectId`.
In the project's settings on vercel.com:

- Environment Variables, *Production* only, marked *Sensitive*:
  `DATABASE_URL` (transaction pooler, with `postgresql://` replaced by `postgresql+psycopg://`), `SUPABASE_SECRET_KEY`,
  `CRON_SECRET` (a random text of 32 characters)
- Environment Variables, not secret: `APP_ENV` = `production`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`,
  `CORS_ORIGINS` = `https://pothole-road-desk.vercel.app` (your real address), `VERCEL_SUPPORT_LARGE_FUNCTIONS` = `1`
- Functions → Region: Mumbai (bom1)
- Deployment Protection: keep *Standard Protection*, and add a *Protection Bypass for Automation* secret
- Account Settings → Tokens: create a token for the releases

**3. Turnstile.** In Cloudflare create a widget for the dashboard's address. Enter its *secret* key in Supabase under
Authentication → Bot protection. The *site* key is public.

**4. Backups.** `gh repo create road-backups --private --add-readme`, and a fine-grained GitHub token for only that
repository with *Contents: read and write*.

**5. GitHub** → Settings → Secrets and variables → Actions:

- Secrets: `VERCEL_TOKEN`, `VERCEL_AUTOMATION_BYPASS_SECRET`, `MIGRATION_DATABASE_URL` (session pooler, as Supabase shows it),
  `BACKUP_TOKEN`
- Variables: `VERCEL_ORG_ID`, `DASHBOARD_URL` (no slash at the end), `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`,
  `TURNSTILE_SITE_KEY`, `BACKUP_REPO` (`owner/road-backups`), and last `VERCEL_PROJECT_ID`, which switches releases on
- Create the environment `production`. Add yourself as reviewer if you want to approve each release.

Then run *deploy* once by hand: Actions → deploy → Run workflow.

**6. The first super admin.** Sign up on the website, or Supabase → Authentication → Users → Add user. Then
 in the SQL editor:
`update public.users set role = 'super_admin' where email = 'you@example.com';`

**7. Check after the first release,** because these cannot be tested without the real host:

- Sign in from two networks: the `auth-ip:` rows in `rate_limits` must differ.
- Send pictures of one pothole: within a minute the complaint must have its address. It is looked up after the answer is sent.
- Open a complaint in the dashboard after an hour without use, and note how long the first answer takes.
- The next day: Vercel → Logs shows `upkeep finished`.

## Releasing

Push to `main`. When CI is green, `deploy.yml` builds, migrates the database, uploads the release without the public address,
checks that it reaches the database and has its model, and only then switches over. If the public address fails after that, it
goes back by itself.

## Rolling back

- **Dashboard and API together:** GitHub → Actions → operations → Run workflow → `rollback`.
- **Database:** not rolled back. The older release works with the newer schema (see `DATABASE_SCHEMA.md`).

## Monitoring

- `operations.yml` checks API and dashboard every 30 minutes; GitHub sends an e-mail when a check fails. Schedules stop
  after 60 days without a commit, so for real use also add an outside uptime check.
- Logs are JSON, one line per request, without tokens, e-mail addresses or coordinates. Search by `request_id`.
- Set `SENTRY_DSN` to collect errors in Sentry.

## Backup

Every night the database goes to the private repository as a release; the newest 30 are kept. Photos are **not** included; copy
the `evidence` bucket separately if you need that. Practise a restore into a spare Supabase project before relying on it:
`pg_restore --no-owner --data-only --disable-triggers -d "$SPARE_URL" file.dump`, after applying the migrations.

## Phone app

Local network or test: set the three `EXPO_PUBLIC_` values in `mobile/.env`, connect an Android phone with USB debugging and
run `npx expo run:android --variant release` in `mobile/` (needs Android Studio). Without Android Studio, use Expo's build
service: `npx eas-cli@latest build --platform android --profile preview`.

With the robot check on, also set `EXPO_PUBLIC_CAPTCHA_URL=https://pothole-road-desk.vercel.app/captcha.html?key=<site key>`.
A Play Store release needs your own signing key and a privacy policy, since the app records photos and location.
