// Forma datelor primite de la backend

export type StatusProgramareApi = "PLANIFICAT" | "EFECTUAT" | "ANULAT_FAMILIE" | "ANULAT_ASOCIATIE" | "ABSENT";
export type StatusSedintaApi = "ACTIVA" | "INCHISA" | "NECESITA_VERIFICARE" | "ANULATA";

export type SedintaApi = {
  id: number;
  status: StatusSedintaApi;
  start_real: string | null;
  end_real: string | null;
  start_real_recorded: string | null;
  end_real_recorded: string | null;
  corrected: boolean;
  correction_reason: string | null;
  real_minutes: number | null;
  group_activity_key: string | null;
  pending_review: string[];
};

export type ProgramareApi = {
  id: number;
  child_id: number;
  child_name: string;
  therapist_id: number;
  therapist_name: string;
  start_planned: string;
  end_planned: string;
  planned_minutes: number;
  original_start_planned: string;
  original_end_planned: string;
  original_therapist_name: string | null;
  rescheduled: boolean;
  status: StatusProgramareApi;
  status_reason: string | null;
  group_id: number | null;
  group_name: string | null;
  is_group: boolean;
  group_children: string[];
  session: SedintaApi | null;
  takeover: {
    exception_id: number;
    status: string;
    reason: string | null;
    closed_session_therapist: string | null;
    closed_session_start: string | null;
    closed_at: string | null;
  } | null;
  is_first_of_day: boolean;
  is_last_of_day: boolean;
  child_arrived_at: string | null;
  child_arrival_delay_minutes: number | null;
  child_handed_over_at: string | null;
  parent_delay_minutes: number | null;
};

export type OrarApi = { server_time: string; count: number; items: ProgramareApi[] };

export type StareTerapeut = "IN_SEDINTA" | "PROGRAMAT_NEINCEPUT" | "LIBER" | "INDISPONIBIL" | "CONCEDIU";
export type StareCopil = "IN_SEDINTA" | "IN_CENTRU" | "PREDAT" | "NESOSIT" | "ASTEPTAT";

export type LiveSedinta = {
  session_id: number;
  child_id: number;
  child: string;
  start_real: string;
  group: boolean;
  group_name: string | null;
  planned_start: string | null;
  planned_end: string | null;
  planned_minutes: number | null;
  started_other_day: boolean;
  flagged: boolean;
};

export type LiveApi = {
  server_time: string;
  therapists: {
    id: number;
    name: string;
    state: StareTerapeut;
    sessions: LiveSedinta[];
    planned_now: { appointment_id: number; child: string; start: string; end: string }[];
    next: { child: string; start: string; end: string } | null;
    hours_today: string | null;
    day_off: string | null;
    appointments_today: number;
  }[];
  children: {
    id: number;
    name: string;
    state: StareCopil;
    therapist: string | null;
    session_start: string | null;
    arrived_at: string | null;
    handed_over_at: string | null;
    next: { start: string; therapist: string } | null;
    appointments_today: number;
  }[];
};

export type ExceptieApi = {
  id: number;
  type: string;
  type_label: string;
  status: "IN_ASTEPTARE" | "APROBAT" | "RESPINS";
  reason: string | null;
  created_at: string;
  created_by: string | null;
  session_id: number | null;
  related_session_id: number | null;
  taken_over_by: string | null;
  taken_over_at: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  resolution_note: string | null;
  child?: string;
  child_id?: number;
  therapist?: string;
  therapist_id?: number;
  session_status?: StatusSedintaApi;
  start_real?: string | null;
  end_real?: string | null;
  start_real_recorded?: string | null;
  end_real_recorded?: string | null;
  real_minutes?: number | null;
  planned_start?: string | null;
  planned_end?: string | null;
  correction_reason?: string | null;
};

export type Interval = { weekday: number; start_time: string; end_time: string };

export type TerapeutApi = {
  id: number;
  full_name: string;
  email: string;
  is_active: boolean;
  contract_hours_per_day: number | null;
  therapy_hours_per_day: number | null;
  availability?: Interval[];
  blocks?: (Interval & { id: number; note: string | null; needs_clarification: boolean })[];
  child_ids?: number[];
};

export type CopilApi = { id: number; full_name: string; notes: string | null; is_active: boolean; availability?: Interval[] };

export type GrupApi = {
  id: number;
  name: string;
  approved: boolean;
  child_ids: number[];
  children: string[];
  therapist_ids: number[];
  therapists: string[];
};

export type PerecheApi = { id: number; child_a_id: number; child_b_id: number; children: string[]; note: string | null };

export type ZiLiberaApi = {
  id: number;
  therapist_id: number | null;
  therapist: string | null;
  date_from: string;
  date_to: string;
  type: "CONCEDIU" | "MEDICAL" | "NELUCRATOR";
  note: string | null;
};

export type MutarePlan = {
  appointment_ids: number[];
  children: string[];
  from_therapist: string;
  date: string;
  start: string;
  end: string;
  to_therapist: string | null;
  new_start: string | null;
  new_end: string | null;
  same_time: boolean | null;
  reasons?: string[];
};
