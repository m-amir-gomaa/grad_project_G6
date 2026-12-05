export type Term = 'first' | 'second' | 'summer';
export type Mode = 'teaching' | 'exams';
export type WeekPattern = 'all' | 'odd' | 'even';
export type RoomKind = 'hall' | 'lab';
export type Kind = 'lecture' | 'section' | 'lab' | 'midterm' | 'final' | 'practical' | 'oral' | 'retake' | 'deferred';

export interface Hours { weekday: number; start: string; end: string }
export interface AcademicWeek { monday: string; number: number }
export interface AssessmentWindow { id: string; name: string; start_date: string; end_date: string }
export interface Calendar {
  start_date: string;
  end_date: string;
  timezone: string;
  hours: Hours[];
  weeks: AcademicWeek[];
  closed_dates: string[];
  windows: AssessmentWindow[];
}

export interface Component {
  id: string;
  kind: Kind;
  duration: number;
  frequency: number;
  professor_ids: string[];
  room_kind: RoomKind;
  week_pattern: WeekPattern;
  window_id?: string;
}

export interface Course { id: string; name: string; components: Component[] }
export interface Professor { id: string; name: string; availability: Hours[] }
export interface Room extends Professor { kind: RoomKind; capacity: number; building: string; floor: string }
export interface Setup {
  title: string;
  courses: Course[];
  professors: Professor[];
  rooms: Room[];
  calendars: Record<Term, Calendar>;
}

export interface Student { id: string; year: number; courses: string[] }
export interface ResultSummary { id: string; term: Term; mode: Mode; stale: boolean; revision: number }
export interface State { setup: Setup; students: Student[]; revision: number; results: ResultSummary[]; job: Job | null }

export type JobStatus = 'running' | 'complete' | 'cancelled' | 'interrupted' | 'invalid' | 'infeasible' | 'unknown' | 'failed';
export interface Job { id: string; kind: string; status: JobStatus; message?: string; field?: string; result_id?: string }

export interface Slot { day: number | string; minute: number; rooms: string[] }
export interface Occurrence { id: string; date: string; start: number; end: number; week: number | null; end_date: string; end_time: string }
export interface Pattern {
  id: string; course_id: string; component_id: string; kind: Kind; group: number;
  years: number[]; professor_ids: string[]; duration: number; week_pattern: WeekPattern;
  slot: Slot; occurrences: Occurrence[];
  course_name?: string; professor_names?: string[]; room_names?: string[];
}

export interface Result extends ResultSummary {
  title: string;
  patterns: Pattern[];
  statistics: Record<string, unknown>;
  pins: string[];
  can_undo: boolean;
  can_redo: boolean;
}

export type SwapMode = 'time_only' | 'time_and_rooms';
export type Intent =
  | { kind: 'move'; selected: string; target: Slot; mode: SwapMode }
  | { kind: 'swap'; selected: string; other: string; mode: SwapMode };
export type PartnerStatus = 'eligible' | 'blocked' | 'pinned' | 'unchanged' | 'unchecked';
export interface Partner { id: string; status: PartnerStatus; reasons: string[] }
export interface Partners { revision: number; partners: Partner[] }
export interface Change { id: string; before: Slot; after: Slot; affected_dates: number; requested: boolean }
export interface Proposal {
  revision: number; proposal_id?: string; valid: boolean; status: string;
  reasons: string[]; changes: Change[]; affected_dates: number;
}
export interface ImportPreview { count: number; errors: { row: number; message: string }[]; duplicate: boolean }

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly field?: string) {
    super(message);
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch('/api' + path, {
      ...options,
      headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}) },
      cache: 'no-store',
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, 'تعذّر الاتصال بالخدمة. حاول مرة أخرى.');
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const detail = typeof data?.detail === 'string' ? data.detail : 'تعذّر إتمام العملية. حاول مرة أخرى.';
    throw new ApiError(response.status, detail, data?.field);
  }
  return response.json();
}

export function send<T>(path: string, body: unknown, method = 'POST', signal?: AbortSignal) {
  return api<T>(path, { method, body: JSON.stringify(body), signal });
}

export function errorText(error: unknown) {
  return error instanceof ApiError && error.status === 409
    ? 'تغيّرت البيانات أو توجد عملية جارية. حدّث الصفحة قبل المحاولة مجدداً.'
    : error instanceof Error ? error.message : 'تعذّر إتمام العملية.';
}

export const terms: Record<Term, string> = {
  first: 'الفصل الأول', second: 'الفصل الثاني', summer: 'الفصل الصيفي',
};
export const modes: Record<Mode, string> = {
  teaching: 'محاضرات وسكاشن ومعامل', exams: 'الامتحانات',
};
export const kinds: Record<Kind, string> = {
  lecture: 'محاضرة', section: 'سكشن', lab: 'معمل', midterm: 'منتصف الفصل',
  final: 'امتحان نهائي', practical: 'امتحان عملي', oral: 'امتحان شفوي',
  retake: 'إعادة امتحان', deferred: 'امتحان مؤجل',
};
export const years = [1, 2, 3, 4] as const;
export const yearLabels = ['السنة الأولى', 'السنة الثانية', 'السنة الثالثة', 'السنة الرابعة'];
export const weekdays = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد'];
export const orderedDays = [5, 6, 0, 1, 2, 3, 4];
export const weekLabels: Record<WeekPattern, string> = {
  all: 'كل الأسابيع', odd: 'الأسابيع الفردية', even: 'الأسابيع الزوجية',
};
export const roomKinds: Record<RoomKind, string> = { hall: 'قاعة', lab: 'معمل' };

export function isTeaching(kind: Kind) {
  return kind === 'lecture' || kind === 'section' || kind === 'lab';
}

export const replaceAt = <T,>(items: T[], i: number, value: T) =>
  items.map((item, index) => index === i ? value : item);
export const removeAt = <T,>(items: T[], i: number) => items.filter((_, index) => index !== i);

export function dayLabel(day: Slot['day']) {
  if (typeof day === 'number') return weekdays[day] ?? String(day);
  const date = new Date(day + 'T00:00:00Z');
  return Number.isNaN(+date) ? day : weekdays[(date.getUTCDay() + 6) % 7];
}

export function clock(minute: number) {
  return Math.floor(minute / 60).toString().padStart(2, '0') + ':' + (minute % 60).toString().padStart(2, '0');
}

export function minuteOfDay(time: string) {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

export const compareSlots = (a: Slot, b: Slot) =>
  (typeof a.day === 'number' && typeof b.day === 'number'
    ? orderedDays.indexOf(a.day) - orderedDays.indexOf(b.day)
    : String(a.day).localeCompare(String(b.day))) || a.minute - b.minute;

export function academicWeeks(start: string, end: string): AcademicWeek[] {
  const monday = new Date(start + 'T00:00:00Z');
  const last = Date.parse(end + 'T00:00:00Z');
  if (Number.isNaN(+monday) || Number.isNaN(last) || +monday > last) return [];
  monday.setUTCDate(monday.getUTCDate() - (monday.getUTCDay() + 6) % 7);
  const weeks: AcademicWeek[] = [];
  while (+monday <= last) {
    weeks.push({ monday: monday.toISOString().slice(0, 10), number: weeks.length + 1 });
    monday.setUTCDate(monday.getUTCDate() + 7);
  }
  return weeks;
}
