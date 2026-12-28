export type State = {
  stopped: boolean; now: number; days_moved: number; latest_job: number | null;
  history_records: number; agents: number; brain: "recorded" | "live" | "rules"; ai_problems: string[];
};

export type Topic = { id: string; name: string; needs: string[]; unlocks: number; askable: boolean };
export type AttackInfo = { id: string; title: string; required: boolean; defence: string; can_switch_off: boolean };
export type Reference = {
  topics: Topic[]; mistakes: Record<string, { name: string; teach_first: string }>; attacks: AttackInfo[];
};

export type JobLine = {
  id: number; class_ref: string; topic: string; topic_name: string; state: string; round: number;
  students: string[]; note: string; finder: string | null; challenger: string | null; coach: string | null;
};

export type TestRow = {
  round: number; student: string; question: string; expected: string | null; real: string | null;
  hit: boolean | null; rival_expected: string | null; shows_mistake: boolean;
};

export type Entry = {
  id: number; job_id: number; kind: "claim" | "lesson" | "plan"; status: string; topic: string;
  class_ref: string; topic_name: string; author: string; made_at: number; sources: string[];
  body: {
    group?: string[]; mistake?: string; reason?: string; made_with?: string; hits?: number; total?: number;
    rival_hits?: number; rival_total?: number; confirmed?: string[]; note?: string; students?: string[];
    practice?: { question: string; answer: string }[]; summary?: string;
    steps?: { topic: string; name: string; students: number; unlocks: number; score: number }[];
  };
};

export type Claim = Entry & {
  tests: TestRow[]; predictions_locked: number;
  challenge: null | { rival: string | null; rival_name: string | null; reason: string; ok: boolean; check: string; made_with: string };
};

export type Candidate = { agent_id: string; name: string; owner_name: string; trust: number; chosen: boolean; reason: string };
export type Record_ = {
  number: number; at: number; actor: string; action: string; job_id: number | null; reason: string;
  body: Record<string, unknown> & { candidates?: Candidate[] }; hash: string; previous: string;
};

export type Job = JobLine & {
  secret_hash: string; students_hash: string; secret: string | null; claims: Claim[]; lessons: Entry[];
  plan: Entry | null; history: Record_[];
};

export type Classroom = {
  class_ref: string; topic: string; first_question: string; first_right: string; questions: number;
  students: {
    code: string; name: string; failing: boolean; first_answer: string;
    wrong: { id: string; question: string; wrote: string; right: string }[];
  }[];
};

export type Agent = {
  id: string; name: string; owner_name: string; skill: string; status: string; warning: string | null;
  trust: number; passes: number; failures: number; stars: number | null; max_group: number;
  permissions: string[]; public_key: string;
};
export type Result = { id: number; case_key: string; passed: number; reason: string; job_id: number | null; overturned: number };
export type AgentDetail = Agent & { no_trial: string | null; results: Result[]; reviews: { stars: number; text: string }[] };

export type Report = {
  id: string; title: string; required: boolean; defence: string; got_through: boolean; defence_on: boolean; saved?: boolean;
  note: string; steps: { tried: string; response: string; stopped: boolean | null }[];
  reputation: { agent: string; before: number; after: number; why: string }[];
};

export type Check = { ok: boolean; problems: string[]; history_records: number; claims_tested_again: number; results_counted: number };
