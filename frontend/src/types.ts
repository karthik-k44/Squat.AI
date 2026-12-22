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
  confidence: number;
  source: string;
}

export interface OverlayFrame {
  frame_idx: number;
  timestamp: number;
  detected: boolean;
  landmarks: Record<string, Point> | null;
  proxies: Record<string, Point> | null;
  bar: BarPoint | null;
}

export interface VideoMetadata {
  width: number;
  height: number;
  fps: number;
  frame_count: number;
  duration_sec: number;
  aspect_ratio: number;
  is_landscape: boolean;
  size_mb: number;
}

export interface RepData {
  rep_number: number;
  start_idx: number;
  bottom_idx: number;
  end_idx: number;
  start_time: number;
  bottom_time: number;
  end_time: number;
  duration_sec: number;
  valid_pose: boolean;
  metrics: Record<string, number | string | null>;
  warnings: string[];
}

export type FindingStatus = "meets_standard" | "does_not_meet_standard" | "cannot_assess";

export interface Finding {
  rep_number: number;
  rule_id: string;
  rule_name: string;
  source_section: string;
  source_pages: string;
  side_view_status?: string;
  status: FindingStatus;
  timestamp_sec: number;
  frame_idx?: number;
  measurement: string;
  explanation: string;
  actionable_feedback: string;
  uncertainty: string;
}

export interface Assessment {
  skill_id?: string;
  skill_title?: string;
  overall_summary: string;
  findings: Finding[];
  fallback_mode: boolean;
  model_used: string;
  llm_error?: string;
  side_view_limitations: Array<{
    id: string;
    name: string;
    source_section: string;
    reason: string;
  }>;
}

export interface AnalysisResult {
  facing_side: string;
  effective_fps: number;
  framing_stats: {
    total_frames: number;
    detected_frames: number;
    detection_rate: number;
    facing_side: string;
    feet_out_of_frame_ratio: number;
    head_out_of_frame_ratio: number;
    mean_shoulder_spread_to_torso_ratio: number;
    likely_non_side_view: boolean;
  };
  bar_summary: {
    mode: string;
    init_confidence: number;
    tracked_frames: number;
    proxy_fallback_frames: number;
    tracked_ratio: number;
    warning: string | null;
  };
  kinematics_summary: {
    rep_count: number;
    clip_includes_walkout: boolean;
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

export interface SkillRule {
  id: string;
  name: string;
  category: string;
  source_section: string;
  source_pages: string;
  side_view_status: "assessable" | "partial" | "cannot_assess";
  side_view_notes: string;
  document_standard: string;
  has_numeric_threshold: boolean;
  threshold_type: string;
  threshold_description: string;
  feedback_guidance: string;
}

export interface SkillDoc {
  skill_id: string;
  title: string;
  schema_version: string;
  source_document: {
    filename: string;
    description: string;
    page_citation_note: string;
  };
  general_principles: string[];
  criteria: SkillRule[];
}
