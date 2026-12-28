# API

Interactive documentation with every field: start the API and open `/docs` (switched off in production).

- Send `Authorization: Bearer <access token>` on everything except register, login, `/health` and `/ready`.
- Times are ISO 8601 with a time zone. Boxes are `[x1, y1, x2, y2]` as fractions of the picture.
- Errors are `{"detail": "..."}`. `401` sign in again · `403` not allowed · `404` not found, or not yours to see ·
  `409` conflict · `413` too large · `422` invalid · `429` wait for `Retry-After` seconds · `503` try again.
- Every answer has an `X-Request-ID`; quote it to find the request in the logs.

| Method and path | Who | Does |
|---|---|---|
| POST `/api/auth/register` · `/login` | anyone | account and session |
| GET `/api/auth/me` | signed in | own name, role, department |
| POST `/api/sessions/start` · `/stop` | signed in | begin and end a recording; the phone chooses the id |
| GET `/api/sessions` | signed in | own recordings |
| POST `/api/detections/analyze` | signed in | one frame |
| POST `/api/detections/batch` | signed in | up to 20 frames in 4.5 MB, each with its own answer |
| POST `/api/reports` | signed in | a photo, or up to 6 pictures of a video, sent on purpose from the website or the app |
| GET `/api/detections/recent` | signed in | own detections; managers see all |
| GET `/api/complaints` | staff | list with filters, sorting and pages |
| POST `/api/complaints` | staff | a complaint entered by hand |
| GET `/api/complaints/map` | staff | points for the map, at most 5,000 |
| GET `/api/complaints/{id}` · `/history` | staff | details with photo links; timeline |
| PATCH `/api/complaints/{id}` | staff | status, department, severity, remark |
| POST `/api/verification/upload` | staff | after-repair photo |
| POST `/api/verification/{id}/review` | managers | confirm the repair, or reopen |
| GET `/api/analytics/overview` · `/severity` · `/areas` · `/trends` · `/hotspots` | staff | figures from real records |
| GET `/api/locations/reverse-geocode` · `/nearby-complaints` | staff | address; complaints near a point |
| GET `/api/notifications`, PATCH `/{id}/read`, POST `/read-all` | signed in | own alerts |
| GET, POST `/api/departments` | staff, super admin | departments |
| GET `/api/users`, PATCH `/api/users/{id}` | super admin | roles and access |
| GET `/health` · `/ready` | anyone | alive · database and model work |
| GET `/api/upkeep` | Vercel, with `CRON_SECRET` | daily clean-up, and addresses that failed |

*Staff* are officers, authorities and super admins. *Managers* are authorities and super admins.

## Sending a report

`multipart/form-data` with `report_id` (a new UUID), `images`, `latitude`, `longitude`, `gps_accuracy` (30 m or better),
`located_at` (when the position was measured, at most 14 days ago) and `send_anyway`. One picture is enough, because a person chose to send it. The answer is like a frame's: `reported`, or
`no_pothole`, after which nothing is stored. Sending again with `send_anyway=true` makes a complaint marked doubtful.

## Sending a frame

`multipart/form-data` with `session_id`, `image` and `frame`:

```json
{"client_frame_id": "uuid", "captured_at": "2026-12-27T10:15:00Z", "latitude": 13.0067, "longitude": 80.2574,
 "gps_accuracy": 6, "gps_fixed_at": "2026-12-27T10:15:00Z"}
```

The answer has `status`, `message`, `detections` and `reports`:

| status | Meaning |
|---|---|
| `no_pothole` | nothing found |
| `candidate` | seen once, waiting for a second sighting |
| `reported` | a complaint was created or updated, see `reports` |
| `duplicate_frame` | same picture as the last one |
| `location_rejected` | pothole found, but the position cannot be trusted |

## Changing a complaint

PATCH needs `expected_updated_at`, the `updated_at` you last saw. If someone changed the complaint since, the answer is
`409`. Allowed next steps come with each complaint in `allowed_statuses`; the rules are in
`backend/app/complaints/workflow.py`.
