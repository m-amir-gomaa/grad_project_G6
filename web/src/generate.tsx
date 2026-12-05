import type { Job, Mode, State, Term } from './model';
import { isTeaching, kinds, modes, terms } from './model';
import type { SetupFocus, SetupTab } from './setup';
import { Field, Notice, Title } from './ui';

type Missing = { message: string; focus?: SetupFocus; link?: string };
const tabs: Partial<Record<string, SetupTab>> = {
  courses: 'courses', professors: 'professors', rooms: 'rooms', calendar: 'calendar',
};

function missingInput({ setup, students }: State, term: Term, mode: Mode): Missing | undefined {
  const enrolled = new Set(students.flatMap(student => student.courses));
  if (!enrolled.size) return { message: 'أضف طلاباً وموادهم المسجلة أولاً.', link: 'students' };
  const calendar = setup.calendars[term];
  let active = false;
  for (const [courseIndex, course] of setup.courses.entries()) {
    if (!enrolled.has(course.id)) continue;
    if (!course.components.length) return { message: `أضف أجزاء المادة ${course.name}.`, focus: { tab: 'courses', term, courseIndex } };
    for (const component of course.components) {
      if (isTeaching(component.kind) !== (mode === 'teaching')) continue;
      const windowOutsideTerm = component.window_id && !calendar?.windows.some(window => window.id === component.window_id);
      if (windowOutsideTerm && Object.values(setup.calendars).some(item =>
        item.windows.some(window => window.id === component.window_id))) continue;
      active = true;
      const focus: SetupFocus = { tab: 'courses', term, courseIndex, componentId: component.id };
      const label = `${kinds[component.kind]} ${course.name}`;
      if (!component.duration) return { message: `أدخل مدة ${label} أولاً.`, focus: { ...focus, input: 'duration' } };
      if (!component.frequency) return { message: `أدخل عدد مرات ${label}.`, focus: { ...focus, input: 'frequency' } };
      if (!component.professor_ids.length) return { message: `عيّن مدرساً لـ${label}.`, focus: { ...focus, input: 'professors' } };
      if (windowOutsideTerm || (mode === 'exams' && !component.window_id)) {
        return { message: `حدد فترة ${label} في ${terms[term]}.`, focus: { ...focus, input: 'window' } };
      }
      if (component.professor_ids.some(id => !setup.professors.find(professor => professor.id === id)?.availability.length)) {
        return { message: `أدخل مواعيد إتاحة المدرسين لـ${label}.`, focus: { tab: 'professors', term } };
      }
      if (!setup.rooms.some(room => room.kind === component.room_kind && room.capacity > 0 && room.availability.length)) {
        return { message: `أضف مكاناً مناسباً لـ${label} وحدد سعته ومواعيد إتاحته.`, focus: { tab: 'rooms', term } };
      }
    }
  }
  if (!active) return { message: 'أضف جزءاً من نوع الجدول المختار لإحدى المواد المسجلة.', focus: { tab: 'courses', term } };
  if (!calendar?.start_date || !calendar.end_date || !calendar.hours.length || (mode === 'teaching' && !calendar.weeks.length)) {
    return { message: mode === 'teaching' ? 'أدخل تواريخ الفصل وساعات العمل والأسابيع الدراسية.' : 'أدخل تواريخ الفصل وساعات العمل.', focus: { tab: 'calendar', term } };
  }
}

export function jobMessage(job: Job) {
  switch (job.status) {
    case 'cancelled': return 'أُلغي الطلب.';
    case 'interrupted': return 'توقفت العملية. يمكنك المحاولة مجدداً.';
    case 'invalid': return 'تحتاج بعض البيانات إلى تصحيح.';
    case 'infeasible': return 'تعذّر العثور على جدول يناسب القيود المدخلة.';
    case 'unknown': return 'لم تُحسم النتيجة خلال وقت المحاولة. يمكنك إعادة المحاولة أو تعديل البيانات.';
    case 'failed': return 'تعذّر إتمام العملية. حاول مرة أخرى.';
    default: return '';
  }
}

export function Generate({ state, term, mode, setTerm, setMode, job, busy, feedback, onStart, onSetup }: {
  state: State; term: Term; mode: Mode; setTerm: (term: Term) => void; setMode: (mode: Mode) => void;
  job: Job | null; busy: boolean; feedback?: string; onStart: () => void; onSetup: (focus: SetupFocus) => void;
}) {
  const missing = missingInput(state, term, mode);
  const failed = job && job.status !== 'running' && job.status !== 'complete' ? job : null;
  const errorTab = failed?.field && tabs[failed.field];
  const existing = state.results.find(result => result.term === term && result.mode === mode);
  return <>
    <Title detail="سنرتب الجداول لكل السنوات الأربع معاً.">أنشئ الجدول</Title>
    <form className="surface generate-card" onSubmit={event => { event.preventDefault(); onStart(); }}>
      <div className="fields two">
        <Field label="الفصل الدراسي"><select value={term} disabled={busy} onChange={event => setTerm(event.target.value as Term)}>
          {Object.entries(terms).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></Field>
        <Field label="نوع الجدول"><select value={mode} disabled={busy} onChange={event => setMode(event.target.value as Mode)}>
          {Object.entries(modes).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></Field>
      </div>
      {missing ? <Notice live={false}>
        <p>{missing.message}</p>
        {missing.focus && <button type="button" onClick={() => onSetup(missing.focus!)}>
          {missing.focus.input === 'duration' ? 'تحديد المدة' : 'تعديل البيانات'}
        </button>}
        {missing.link && <a className="button" href={`#${missing.link}`}>رجوع للطلاب</a>}
      </Notice> : <p className="generate-detail">باستخدام المواد والمدرسين والقاعات التي أدخلتها.</p>}
      {feedback && <Notice>{feedback}</Notice>}
      {failed && !missing && <Notice tone={failed.status === 'cancelled' ? 'neutral' : 'error'}>
        <p>{jobMessage(failed)}</p>
        {failed.message && <p><bdi>{failed.message}</bdi></p>}
        {errorTab && <button type="button" onClick={() => onSetup({ tab: errorTab, term })}>تعديل البيانات</button>}
        {failed.field === 'students' && <a className="button" href="#students">تعديل بيانات الطلاب</a>}
      </Notice>}
      <div className="actions center">
        <button type="submit" className="primary" disabled={busy || Boolean(missing)}>
          {busy ? 'جارٍ إنشاء الجدول…' : failed ? 'إعادة المحاولة' : 'إنشاء الجدول'}
        </button>
      </div>
    </form>
    <footer className="page-actions between"><a className="button" href="#students">رجوع للطلاب</a>
      {existing && <a className="button" href={`#review/${encodeURIComponent(existing.id)}`}>عرض الجدول السابق</a>}
    </footer>
  </>;
}
