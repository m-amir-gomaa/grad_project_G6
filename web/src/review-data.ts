import type { Pattern, Setup, Slot } from './model';
import { clock, dayLabel, kinds } from './model';

export function scheduleLabels(setup: Setup) {
  const courses = new Map(setup.courses.map(course => [course.id, course]));
  const staff = new Map(setup.professors.map(professor => [professor.id, professor.name]));
  const rooms = new Map(setup.rooms.map(room => [room.id, room.name]));
  return {
    time: (pattern: Pattern) => timeRange(pattern),
    summary: (pattern: Pattern) => slotHeading(pattern.slot) + " · " + isolateLeftToRight(timeRange(pattern)),
    course: (pattern: Pattern) => pattern.course_name ?? courses.get(pattern.course_id)?.name ?? pattern.course_id,
    name: (pattern: Pattern) => `${pattern.course_name ?? courses.get(pattern.course_id)?.name ?? pattern.course_id} · ${kinds[pattern.kind]}`,
    professors: (pattern: Pattern) => (pattern.professor_names ?? pattern.professor_ids.map(id => staff.get(id) ?? id)).join('، '),
    rooms: (pattern: Pattern, slot = pattern.slot) => (slot === pattern.slot && pattern.room_names
      ? pattern.room_names : slot.rooms.map(id => rooms.get(id) ?? id)).join('، '),
    roomKind: (pattern: Pattern) => courses.get(pattern.course_id)?.components.find(component => component.id === pattern.component_id)?.room_kind,
  };
}

export type ScheduleLabels = ReturnType<typeof scheduleLabels>;

function isolateLeftToRight(text: string) {
  return `\u2066${text}\u2069`;
}

function slotHeading(slot: Slot) {
  return dayLabel(slot.day) + (typeof slot.day === 'string' ? ' ' + isolateLeftToRight(slot.day) : '');
}

function timeRange(pattern: Pattern) {
  const ends = new Set(pattern.occurrences.map(occurrence => {
    if (occurrence.date === occurrence.end_date) return occurrence.end_time;
    if (typeof pattern.slot.day === 'string') return `${occurrence.end_time} (${occurrence.end_date})`;
    const days = (Date.parse(occurrence.end_date) - Date.parse(occurrence.date)) / 86_400_000;
    return `${occurrence.end_time} (+${days})`;
  }));
  return `${clock(pattern.slot.minute)}–${[...ends].join(' / ')}`;
}

export function slotSummary(slot: Slot, duration: number) {
  const end = slot.minute + duration;
  const offset = Math.floor(end / 1440);
  const range = `${clock(slot.minute)}–${clock(end % 1440)}${offset ? ` (+${offset})` : ''}`;
  return `${slotHeading(slot)} · ${isolateLeftToRight(range)}`;
}
