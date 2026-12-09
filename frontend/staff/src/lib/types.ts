export interface MyCourse {
  id: number;
  name: string;
  semester: string;
  role: 'STUDENT' | 'STAFF';
}

export interface Category {
  id: number;
  course_id: number;
  name: string;
  description: string;
  created_at: string;
}

export interface AuthorSummary {
  id: string;
  display_name: string;
}

export interface QuestionSummary {
  id: number;
  course_id: number;
  title: string;
  status: 'OPEN' | 'CLOSED';
  author: AuthorSummary;
  categories: Category[];
  post_count: number;
  has_accepted_answer: boolean;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  resource_type: string;
  label: string;
  url: string;
  similarity_score: number;
}

export interface Post {
  id: number;
  question_id: number;
  author: AuthorSummary;
  author_role: 'STUDENT' | 'STAFF' | 'AI';
  kind: 'ANSWER' | 'FOLLOWUP';
  body: string;
  citations: Citation[];
  is_accepted: boolean;
  accepted_by: AuthorSummary | null;
  accepted_at: string | null;
  created_at: string;
}

export interface QuestionDetail {
  id: number;
  course_id: number;
  title: string;
  body: string;
  status: 'OPEN' | 'CLOSED';
  author: AuthorSummary;
  categories: Category[];
  posts: Post[];
  closed_by: AuthorSummary | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ResourceType = 'SYLLABUS' | 'SCHEDULE' | 'REPOSITORY' | 'HISTORICAL_QA';
export type IngestionStatus = 'PENDING' | 'RUNNING' | 'SUCCEEDED' | 'FAILED';

export interface Ingestion {
  profile_id: number;
  profile_name: string;
  status: IngestionStatus;
  chunk_count: number;
  commit_sha: string | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Resource {
  id: number;
  resource_type: ResourceType;
  origin: 'URL' | 'UPLOAD' | 'BOARD';
  url: string | null;
  original_location: string | null;
  display_name: string;
  created_at: string;
  ingestions: Ingestion[];
}

export type ChunkingConfig =
  | { method: 'sliding_window'; chunk_size: number; chunk_overlap: number }
  | {
      method: 'semantic';
      unit: 'sentence';
      similarity_threshold: number;
      max_size: number;
      fallback: { chunk_size: number; chunk_overlap: number };
    };

export interface Profile {
  id: number;
  name: string;
  embedding_model: string;
  query_prefix: string;
  chunking: { web: ChunkingConfig; markdown: ChunkingConfig; pdf: ChunkingConfig };
  created_at: string;
}

export interface RagSettings {
  enabled: boolean;
  active_profile_id: number | null;
  similarity_threshold: number;
  system_prompt: string;
  generation_model: string;
}
