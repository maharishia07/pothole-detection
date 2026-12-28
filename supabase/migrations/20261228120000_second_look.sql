-- A second model's opinion on each spot, and the doubt it leaves on a complaint. Both stay empty when it did not run.
alter table public.detections
  add column pothole_score double precision check (pothole_score between 0 and 1),
  add column looks_like text;

-- What the spot may be instead of a pothole. Only a remark for staff: it never changes the status.
alter table public.complaints add column doubt text;
