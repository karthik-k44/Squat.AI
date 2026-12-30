export interface Point {
  x: number;
  y: number;
  visibility: number;
  source: string;
}

export interface BarPoint {
  frame_idx: number;
  timestamp: number;
  x: number | null;
  y: number | null;
  radius: number | null;
  confidence: number;
  source: string;
}

export interface OverlayFrame {
  timestamp: number;
  landmarks: Record<string, Point> | null;
  proxies: Record<string, Point> | null;
  bar: BarPoint | null;
}

export interface VideoMetadata {
  width: number;
  height: number;
  fps: number;
  duration_sec: number;
  size_mb: number;
}

export interface RepData {
  rep_number: number;
  start_time: number;
  bottom_time: number;
  end_time: number;
  bottom_frame: number;
  metrics: Record<string, number | null>;
  warnings: string[];
}

export type FindingStatus = "meets_standard" | "does_not_meet_standard" | "cannot_assess";

export interface Finding {
  rep_number: number;
  rule_id: string;
  rule_name: string;
  source_section: string;
  source_quote: string;
  source_pages: string;
  status: FindingStatus;
  decided_by: "measurement" | "agent";
  timestamp_sec: number;
  frame_idx: number;
  measurement: string;
  explanation: string;
  actionable_feedback: string;
  uncertainty: string;
}

export interface Priority {
  rule_id: string;
  rule_name: string;
  feedback: string;
  timestamp_sec: number;
  reps: number[];
}

export interface Assessment {
  skill_title: string;
  overall_summary: string;
  findings: Finding[];
  priorities: Priority[];
  evaluator: "agent" | "measurements";
  model: string | null;
  notice: string | null;
  side_view_limitations: Array<{
    id: string;
    name: string;
    source_section: string;
    standard: string;
    reason: string;
  }>;
}

export interface AnalysisResult {
  facing_side: string;
  framing_stats: {
    detection_rate: number;
    feet_out_of_frame_ratio: number;
    likely_non_side_view: boolean;
  };
  bar_summary: {
    mode: string;
    bar_found: boolean;
    tracked_ratio: number;
    warning: string | null;
  };
  reps: RepData[];
  assessment: Assessment;
  overlay_frames: OverlayFrame[];
}

export interface JobState {
  job_id: string;
  filename: string;
  metadata: VideoMetadata;
  status: "uploaded" | "processing" | "completed" | "failed";
  progress: number;
  stage: string;
  error: string | null;
  video_url: string;
  preview_url: string;
  result: AnalysisResult | null;
}

/** A point on the first frame, as fractions of its width and height. */
export interface SeedPoint {
  x: number;
  y: number;
}

export interface UploadLimits {
  max_video_mb: number;
  max_video_seconds: number;
  supported_formats: string[];
}

export interface HealthInfo {
  mediapipe_available: boolean;
  llm_configured: boolean;
  limits: UploadLimits;
}
