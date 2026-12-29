export type ClassificationStatus = "Confirmed" | "Unclear" | "Missing";
export type QuestionPriority = "High" | "Medium" | "Low";
export type BriefStatus = "Draft" | "Approved";

export interface TextSpan {
  start: number;
  end: number;
}

export interface VerifiedVaguePhrase {
  id: string;
  phrase: string;
  reason: string;
  span: TextSpan | null;
  verified: boolean;
}

export interface VerifiedConflict {
  id: string;
  requirement_ids: string[];
  reason: string;
}

export interface VerifiedItem {
  id: string;
  category: string;
  category_label: string;
  status: ClassificationStatus;
  display_text: string;
  quote: string | null;
  span: TextSpan | null;
  is_negated: boolean;
  reasons: string[];
  overlapping_vague_ids: string[];
  conflict_ids: string[];
}

export interface BriefSection {
  id: string;
  heading: string;
  content: string;
  source_ids: string[];
  has_unresolved_details: boolean;
}

export interface DeliverableItem {
  id: string;
  title: string;
  details: string;
  source_ids: string[];
  status: "Confirmed" | "To be confirmed";
}

export interface ProjectBrief {
  title: string;
  overview: string;
  sections: BriefSection[];
  deliverables: DeliverableItem[];
  status: BriefStatus;
}

export interface ClientQuestion {
  id: string;
  priority: QuestionPriority;
  question: string;
  linked_item_ids: string[];
  why_it_matters: string;
}

export interface AnalyzeResponse {
  original_request: string;
  project_type: string;
  summary: string;
  confirmed_items: VerifiedItem[];
  unclear_items: VerifiedItem[];
  missing_items: VerifiedItem[];
  vague_phrases: VerifiedVaguePhrase[];
  conflicts: VerifiedConflict[];
  brief: ProjectBrief;
  questions: ClientQuestion[];
  verification_warnings: string[];
  model_used: string;
}

export interface ActiveHighlight {
  id: string;
  label: string;
  kind: "confirmed" | "unclear" | "vague";
  spans: TextSpan[];
}
