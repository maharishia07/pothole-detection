# Deployment

**State on 27 Dec 2026:** the workflows are written but have never run, because no accounts are connected yet. Everything
stays off until the repository variable `GCP_PROJECT` exists.

| Part | Host | Cost for a pilot |
|---|---|---|
| Database, sign-in, photos | Supabase | free plan; pauses after a week without use, no backups of its own |
| API and model | Google Cloud Run | free allowance; needs a payment card |
| Dashboard | Cloudflare Pages | free |
| Robot check | Cloudflare Turnstile | free |

Check the current prices before you start.

## Set up once

**1. Supabase.** Create a project in the region nearest to the users. Note the project URL, publishable key, secret key and
the *session pooler* connection string. Under Authentication keep e-mail confirmation on. The first release creates the tables.

**2. Turnstile.** In Cloudflare create a widget for the dashboard's address. Enter its *secret* key in Supabase under
Authentication → Bot protection. The *site* key is public.

**3. Google Cloud.** Install `gcloud`, sign in, fill in the first lines and run:

```bash
P=your-project R=asia-south1 REPO=maharishia07/pothole-detection
gcloud config set project $P
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com \
  cloudscheduler.googleapis.com iamcredentials.googleapis.com
gcloud artifacts repositories create road --repository-format docker --location $R
gcloud storage buckets create gs://$P-road-backups --location $R --uniform-bucket-level-access --public-access-prevention

# Secrets: paste each value, then Ctrl+D. In DATABASE_URL replace postgresql:// with postgresql+psycopg://
for s in DATABASE_URL SUPABASE_SECRET_KEY; do gcloud secrets create $s --data-file=-; done

# The API runs as its own account that can read those two secrets and nothing else
gcloud iam service-accounts create road-api
for s in DATABASE_URL SUPABASE_SECRET_KEY; do gcloud secrets add-iam-policy-binding $s \
  --member serviceAccount:road-api@$P.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor; done

# GitHub signs in without a stored key, and only from this repository's main branch
gcloud iam service-accounts create road-deployer
for r in run.admin artifactregistry.writer; do gcloud projects add-iam-policy-binding $P \
  --member serviceAccount:road-deployer@$P.iam.gserviceaccount.com --role roles/$r; done
gcloud storage buckets add-iam-policy-binding gs://$P-road-backups \
  --member serviceAccount:road-deployer@$P.iam.gserviceaccount.com --role roles/storage.objectUser
gcloud iam service-accounts add-iam-policy-binding road-api@$P.iam.gserviceaccount.com \
  --member serviceAccount:road-deployer@$P.iam.gserviceaccount.com --role roles/iam.serviceAccountUser
gcloud iam workload-identity-pools create github --location global
gcloud iam workload-identity-pools providers create-oidc github --location global --workload-identity-pool github \
  --issuer-uri https://token.actions.githubusercontent.com \
  --attribute-mapping google.subject=assertion.sub,attribute.repository=assertion.repository \
  --attribute-condition "assertion.repository == '$REPO' && assertion.ref == 'refs/heads/main'"
N=$(gcloud projects describe $P --format 'value(projectNumber)')
gcloud iam service-accounts add-iam-policy-binding road-deployer@$P.iam.gserviceaccount.com \
  --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$N/locations/global/workloadIdentityPools/github/attribute.repository/$REPO"

# The service, with a placeholder until the first release. Fill in the three addresses.
gcloud run deploy api --region $R --image gcr.io/cloudrun/hello --allow-unauthenticated \
  --service-account road-api@$P.iam.gserviceaccount.com --memory 2Gi --cpu 2 --max-instances 3 --concurrency 8 \
  --set-secrets DATABASE_URL=DATABASE_URL:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest \
  --set-env-vars "APP_ENV=production,SUPABASE_URL=https://XXX.supabase.co,SUPABASE_PUBLISHABLE_KEY=sb_publishable_XXX,CORS_ORIGINS=https://road-desk.pages.dev,FORWARDED_ALLOW_IPS=169.254.0.0/16"
```

`FORWARDED_ALLOW_IPS` must never be `*`: callers could then fake their address and get around the sign-in limits. After the
first release, sign in once from two networks and check in `rate_limits` that the `auth-ip:` rows differ.

**4. Cloudflare Pages.** Create a project named `road-desk` (direct upload), and an API token with *Cloudflare Pages: Edit*.

**5. GitHub** → Settings → Secrets and variables → Actions:

- Variables: `GCP_REGION`, `GCP_IDENTITY_PROVIDER` (`projects/N/locations/global/workloadIdentityPools/github/providers/github`),
  `GCP_DEPLOYER` (`road-deployer@P.iam.gserviceaccount.com`), `BACKUP_BUCKET`, `API_URL`, `DASHBOARD_URL`, `SUPABASE_URL`,
  `SUPABASE_PUBLISHABLE_KEY`, `TURNSTILE_SITE_KEY`, `CLOUDFLARE_ACCOUNT_ID`, and last `GCP_PROJECT`, which switches it on.
- Secrets: `MIGRATION_DATABASE_URL` (as Supabase shows it), `CLOUDFLARE_API_TOKEN`.
- Create the environment `production`. Add yourself as reviewer if you want to approve each release.

**6. After the first release,** add the hourly upkeep:

```bash
IMAGE=$(gcloud run services describe api --region $R --format 'value(spec.template.spec.containers[0].image)')
gcloud run jobs create upkeep --region $R --image $IMAGE --command python --args=-m,app.maintenance \
  --service-account road-api@$P.iam.gserviceaccount.com --memory 1Gi \
  --set-secrets DATABASE_URL=DATABASE_URL:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest \
  --set-env-vars "APP_ENV=production,SUPABASE_URL=https://XXX.supabase.co,SUPABASE_PUBLISHABLE_KEY=sb_publishable_XXX,CORS_ORIGINS=https://road-desk.pages.dev"
gcloud run jobs add-iam-policy-binding upkeep --region $R \
  --member serviceAccount:road-api@$P.iam.gserviceaccount.com --role roles/run.invoker
gcloud scheduler jobs create http upkeep --location $R --schedule "7 * * * *" --http-method POST \
  --uri "https://run.googleapis.com/v2/projects/$P/locations/$R/jobs/upkeep:run" \
  --oauth-service-account-email road-api@$P.iam.gserviceaccount.com
```

**7. The first super admin.** Supabase → Authentication → Users → Add user, then in the SQL editor:
`update public.users set role = 'super_admin' where email = 'you@example.com';`

## Releasing

Push to `main`. When CI is green, `deploy.yml` migrates the database, starts the new API without traffic, checks that it
reaches the database and has its model, and only then switches over. It goes back by itself if checks fail in the next 30 seconds.

## Rolling back

- **API:** GitHub → Actions → operations → Run workflow → `rollback`.
- **Dashboard:** Cloudflare → Pages → road-desk → Deployments → pick an older one → Rollback.
- **Database:** not rolled back. The older release works with the newer schema (see `DATABASE_SCHEMA.md`).

## Monitoring

- `operations.yml` checks API and dashboard every 30 minutes; GitHub sends an e-mail when a check fails. Schedules stop
  after 60 days without a commit, so for real use also add an uptime check in Google Cloud Monitoring.
- Logs are JSON, one line per request, without tokens, e-mail addresses or coordinates. Search by `request_id`.
- Set `SENTRY_DSN` to collect errors in Sentry.

## Backup

Every night the database goes to the private bucket. Photos are **not** included; copy the `evidence` bucket separately if you
need that. Delete old backups with a lifecycle rule on the bucket. Practise a restore into a spare Supabase project before
relying on it: `pg_restore --no-owner --data-only --disable-triggers -d "$SPARE_URL" file.dump`, after applying the migrations.

## Phone app

Local network or test: set the three `EXPO_PUBLIC_` values in `mobile/.env`, connect an Android phone with USB debugging and
run `npx expo run:android --variant release` in `mobile/` (needs Android Studio). Without Android Studio, use Expo's build
service: `npx eas-cli@latest build --platform android --profile preview`.

With the robot check on, also set `EXPO_PUBLIC_CAPTCHA_URL=https://road-desk.pages.dev/captcha.html?key=<site key>`.
A Play Store release needs your own signing key and a privacy policy, since the app records photos and location.
