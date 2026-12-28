# Architecture

```
Phone (Expo)                      API (FastAPI)                          Supabase
camera + GPS ─► queue on disk ─►  check sign-in, limits, image           Auth: accounts, passwords
                                  model finds potholes                   Postgres + PostGIS: all records
                                  track across frames (2 hits needed)    Storage: private photos
                                  match against known complaints    ─►   Realtime ─► Dashboard (React)
                                  create or update the complaint
```

## Rules the design rests on

1. **The API is the only writer.** Browsers and phones have no write access to any table. The dashboard listens to
   Supabase Realtime only to learn that something changed, then asks the API.
2. **One path for frames.** The phone puts every picture in a queue on disk, online or offline, and deletes it only after
   the server has answered for it. Each frame has an id chosen by the phone, so sending it twice changes nothing.
3. **Any API process can take the next frame.** Open tracks are stored with the monitoring session, not in memory.
4. **The picture's own time and place count,** not the time of arrival.

## From frame to complaint (`backend/app/services/pipeline.py`)

| Step | Rule |
|---|---|
| Same frame id again | the first answer is returned |
| Same picture again (parked) | skipped, unless a pothole still waits for its second sighting |
| Detection | confidence 0.5 or more |
| Location | accuracy 30 m or better, measured within 5 s of the picture; otherwise no complaint |
| Confirmation | seen in 2 frames, at most 6 s and 40 m apart |
| Duplicate search | complaints within 50 m |
| Same pothole | within 10 m or the combined GPS error; or further off, with pictures at least 85% alike |
| Never the same | two potholes visible in one frame |
| Resolved earlier | reopened, but only by a picture taken after the repair |
| Rejected earlier | the repeat is added; it stays rejected |

A database lock makes "is this new?" one decision at a time, so two phones passing together create one complaint.

**Severity** is estimated from the size and position of the box and the model's confidence. It is not a measurement of
depth, and every screen says so. A person can correct it, and the system never overwrites that.

## Access

| Role | Can |
|---|---|
| `monitoring_user` | record, and see their own recordings |
| `department_officer` | see and work on complaints of their department |
| `municipal_authority` | see all, verify, assign, reject, review repairs |
| `super_admin` | all of that, and manage people and departments |

Everyone who signs up becomes a `monitoring_user`. The role is read from the database on every request, so removing
access works at once. Row Level Security repeats the same rules for direct reads.

## Security

| Concern | Answer |
|---|---|
| Passwords | only Supabase Auth sees and stores them |
| Bots | Cloudflare Turnstile at sign-in and sign-up, plus limits per address and per account |
| Overload | limits per person on frames, reads and writes, counted in Postgres |
| Uploads | real JPEG, PNG or WebP only, 4 MB and 25 megapixels; re-encoded, so hidden data is dropped |
| Photos | private bucket, links valid for 10 minutes |
| Two people editing | the second gets a conflict message instead of overwriting |
| Traceability | history and audit rows cannot be edited |
| Deletion | the API has no way to delete a complaint |
| Browser | strict Content-Security-Policy (`frontend/headers.ts`), checked in CI |
| Secrets | environment variables only; every push is scanned |
| Fake GPS | the phone refuses to record while a fake-location app is active. A modified app could still lie. |

## Folders

`backend/` API · `frontend/` dashboard · `mobile/` phone app · `supabase/` database · `ml/` model and evaluation ·
`.github/` tests, release, operations
