export const STATUSES = ['pending', 'verified', 'assigned', 'in_progress', 'resolved', 'rejected', 'reopened'] as const;
export const SEVERITIES = ['high', 'medium', 'low'] as const;
export type Status = (typeof STATUSES)[number];
export type Severity = (typeof SEVERITIES)[number];
export type Role = 'super_admin' | 'municipal_authority' | 'department_officer' | 'monitoring_user';

export interface Me {
  id: string;
  name: string;
  email: string | null;
  role: Role;
  department_id: string | null;
}

export interface MapPoint {
  id: string;
  complaint_number: string;
  latitude: number;
  longitude: number;
  severity: Severity;
  status: Status;
}

export interface Complaint extends MapPoint {
  gps_accuracy: number;
  address: string | null;
  road_name: string | null;
  landmark: string | null;
  area: string | null;
  city: string | null;
  geocode_status: 'pending' | 'done' | 'failed' | 'disabled';
  severity_reasons: string[];
  severity_source: 'estimated' | 'manual';
  confidence: number;
  /** What a second model thinks it is instead of a pothole, 'not recognised' when a person sent it anyway, or null. */
  doubt: string | null;
  image_url: string | null;
  annotated_image_url: string | null;
  source_type: 'smartphone' | 'vehicle';
  assigned_department_id: string | null;
  department_name: string | null;
  detection_count: number;
  reopen_count: number;
  first_detected_at: string;
  last_detected_at: string;
  created_at: string;
  updated_at: string;
  resolution_image_url: string | null;
  resolved_at: string | null;
}

/** What the server says about an uploaded photo or video. */
export interface ReportAnswer {
  status: 'reported' | 'no_pothole';
  reports: { complaint_id: string; complaint_number: string; severity: Severity; is_new: boolean }[];
}

export interface Detection {
  id: string;
  confidence: number;
  latitude: number;
  longitude: number;
  gps_accuracy: number;
  image_url: string | null;
  detected_at: string;
  model_version: string;
  session_id: string;
}

export interface Verification {
  id: string;
  uploaded_image_url: string | null;
  verification_result: 'pothole_visible' | 'not_visible' | 'inconclusive';
  confidence: number | null;
  details: { problems: string[]; scene_similarity: number };
  review_decision: 'confirmed_repaired' | 'not_repaired' | null;
  reviewer_name: string | null;
  remarks: string | null;
  created_at: string;
}

export interface ComplaintDetail extends Complaint {
  allowed_statuses: Status[];
  detections: Detection[];
  verifications: Verification[];
}

export interface HistoryItem {
  id: number;
  event_type: 'status' | 'severity' | 'assignment' | 'remark';
  previous_status: string | null;
  new_status: string | null;
  remarks: string | null;
  updated_by_name: string | null;
  created_at: string;
}

export interface Department {
  id: string;
  department_name: string;
  area: string | null;
  contact_information: string | null;
}

export interface Notification {
  id: string;
  complaint_id: string | null;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface Overview {
  total: number;
  pending: number;
  verified: number;
  assigned: number;
  in_progress: number;
  resolved: number;
  rejected: number;
  reopened: number;
  high_severity_open: number;
  new_today: number;
  average_resolution_hours: number | string | null;
  resolution_rate: number | string | null;
}

export interface PlaceRow {
  id?: string;
  area?: string | null;
  city?: string | null;
  road_name?: string | null;
  department_name?: string;
  total: number;
  open: number;
  high: number;
  sightings: number;
  reopened: number;
  resolved?: number;
  average_resolution_hours: number | string | null;
}

export interface Hotspots {
  clusters: {
    cluster: number;
    complaints: number;
    sightings: number;
    high: number;
    open: number;
    reopened: number;
    latitude: number;
    longitude: number;
    road_name: string | null;
    area: string | null;
    last_seen: string;
  }[];
  points: { latitude: number; longitude: number; weight: number | string }[];
}

export interface Person {
  id: string;
  name: string;
  email: string | null;
  role: Role;
  department_id: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
}
