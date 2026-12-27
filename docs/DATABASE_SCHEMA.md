# Database

Postgres 17 with PostGIS. The migrations in `supabase/migrations/` are the truth; this page is the overview.

| Table | One row is | Notes |
|---|---|---|
| `users` | a person | made by a trigger at sign-up, always as `monitoring_user` |
| `departments` | a department | |
| `monitoring_sessions` | a recording | also holds the open tracks between frames |
| `complaints` | a pothole on the map | `geog` is computed from the coordinates and indexed for distance search |
| `detections` | one box in one frame | linked to its complaint once confirmed |
| `processed_frames` | an accepted frame and its answer | makes repeated uploads harmless |
| `complaint_history` | one event of a complaint | cannot be edited |
| `repair_verifications` | an after-repair photo | machine result and human decision are separate |
| `notifications` | an alert for one person | |
| `audit_log` | an administrative action | cannot be edited or deleted |
| `geocode_cache` | a known address | cells of about 11 m |
| `rate_limits` | a counter | |

```
users ─< monitoring_sessions ─< detections >─ complaints ─< complaint_history
departments ─< users                           complaints ─< repair_verifications
departments ─< complaints                      complaints ─< notifications >─ users
```

**Access.** Row Level Security is on for every table. Signed-in browsers can only read, and only what their role allows.
`detections`, `processed_frames`, `audit_log`, `geocode_cache` and `rate_limits` are closed to them entirely. The helper
functions live in the schema `app`, which Supabase does not expose.

**Kept for how long** (`backend/app/maintenance.py`): unconfirmed detections and their photos 7 days, frame answers 15 days.
Evidence of a complaint is never deleted.

## Changing the schema

Add a new file with `supabase migration new <name>`; never edit an old one. The previous release must still work with the
new schema, because a rollback goes back to it. So add first, and remove only in a later release.
