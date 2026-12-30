export interface SkillRule {
  id: string;
  name: string;
  source_section: string;
  source_quote: string;
  source_pages?: string;
  side_view_status: "assessable" | "partial" | "cannot_assess";
  side_view_notes: string;
  document_standard: string;
  evaluation?: {
    mode: "measured" | "agent" | "not_measurable";
    label?: string;
    unit?: string;
    pass_min?: number;
    pass_max?: number;
    margin?: number;
    threshold_origin?: "document" | "app_setting";
    reason?: string;
  };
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
