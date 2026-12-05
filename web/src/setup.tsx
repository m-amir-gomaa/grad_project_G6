import { useEffect, useRef, useState } from 'react';
import type { Calendar, Component, Course, Hours, Kind, Professor, Room, RoomKind, Setup, State, Term, WeekPattern } from './model';
import { academicWeeks, errorText, isTeaching, kinds, orderedDays, removeAt, replaceAt, roomKinds, send, terms, weekdays, weekLabels } from './model';
import { Choices, Field, Notice, Title } from './ui';

export type SetupTab = 'courses' | 'professors' | 'rooms' | 'calendar';
export type SetupFocus = { tab: SetupTab; term: Term; componentId?: string; courseIndex?: number; input?: 'duration' | 'frequency' | 'professors' | 'window' };
const setupTabs: { value: SetupTab; label: string }[] = [
  { value: 'courses', label: 'المواد' }, { value: 'professors', label: 'المدرسون' },
  { value: 'rooms', label: 'القاعات' }, { value: 'calendar', label: 'الأيام والساعات' },
];
const newComponent = (): Component => ({
  id: crypto.randomUUID(), kind: 'lecture', duration: 0, frequency: 0,
  professor_ids: [], room_kind: 'hall', week_pattern: 'all',
});
const newProfessor = (): Professor => ({ id: crypto.randomUUID(), name: '', availability: [] });
const newRoom = (): Room => ({ ...newProfessor(), kind: 'hall', capacity: 0, building: '', floor: '' });
const blankCalendar: Calendar = {
  start_date: '', end_date: '', timezone: 'Africa/Cairo', hours: [], weeks: [], closed_dates: [], windows: [],
};

function HoursEditor({ heading, hours, onChange }: { heading: string; hours: Hours[]; onChange: (hours: Hours[]) => void }) {
  return <section className="form-section">
    <h3>{heading}</h3>
    {hours.length === 0 && <p className="muted">لم تُضف أوقات بعد.</p>}
    <div className="form-rows">
      {hours.map((hour, index) => {
        const update = (change: Partial<Hours>) => onChange(replaceAt(hours, index, { ...hour, ...change }));
        return <div className="form-row hours-row" key={index}>
          <Field label="اليوم"><select value={hour.weekday} onChange={event => update({ weekday: +event.target.value })}>
            {orderedDays.map(day => <option key={day} value={day}>{weekdays[day]}</option>)}
          </select></Field>
          <Field label="من"><input type="time" required dir="ltr" value={hour.start} onChange={event => update({ start: event.target.value })}/></Field>
          <Field label="إلى"><input type="text" inputMode="numeric" pattern="(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00" required dir="ltr"
            placeholder="HH:MM" value={hour.end} onChange={event => update({ end: event.target.value })}/></Field>
          <button type="button" className="text-button danger row-action" aria-label={`حذف فترة الإتاحة ${index + 1}`}
            onClick={() => onChange(removeAt(hours, index))}>حذف</button>
        </div>;
      })}
    </div>
    <button type="button" className="text-button" onClick={() => onChange([...hours, { weekday: 5, start: '', end: '' }])}>إضافة فترة إتاحة</button>
  </section>;
}

function RecordPicker<T extends { name: string }>({ items, index, select, label, addLabel, add }: {
  items: T[]; index: number; select: (index: number) => void; label: string; addLabel: string; add: () => void;
}) {
  return <div className="record-picker">
    {items.length > 0 && <Field label={label}>
      <select value={index} onChange={event => select(+event.target.value)}>
        {items.map((item, i) => <option key={i} value={i}>{item.name.trim() || `مدخل جديد (${i + 1})`}</option>)}
      </select>
    </Field>}
    <button type="button" onClick={add}>{addLabel}</button>
  </div>;
}

function CourseEditor({ course, setup, term, change, remove }: {
  course: Course; setup: Setup; term: Term; change: (course: Course) => void; remove: () => void;
}) {
  const windows = new Map<string, string>();
  const calendars = [term, ...Object.keys(terms).filter(key => key !== term)] as Term[];
  for (const key of calendars) {
    for (const window of setup.calendars[key]?.windows ?? []) {
      if (!windows.has(window.id)) windows.set(window.id, `${window.name || 'فترة بلا اسم'} · ${terms[key]}`);
    }
  }
  return <section className="surface settings-card">
    <div className="record-heading">
      <Field label="اسم المادة"><input required maxLength={200} value={course.name} onChange={event => change({ ...course, name: event.target.value })}/></Field>
      {course.id && <p className="muted">رمز الملف: <bdi dir="ltr">{course.id}</bdi></p>}
    </div>
    <h3>حدد تفاصيل كل جزء من المادة</h3>
    {course.components.length === 0 && <p className="muted">لم تُضف أجزاء لهذه المادة بعد.</p>}
    <div className="form-rows">
      {course.components.map((component, index) => {
        const update = (value: Partial<Component>) => change({ ...course, components: replaceAt(course.components, index, { ...component, ...value }) });
        const teaching = isTeaching(component.kind);
        return <fieldset key={component.id} className="component-row">
          <legend>{kinds[component.kind]} {index + 1}</legend>
          <div className="fields component-fields">
            <Field label="الجزء"><select value={component.kind} onChange={event => {
              const kind = event.target.value as Kind;
              update({ kind, room_kind: kind === 'lab' || kind === 'practical' ? 'lab' : 'hall' });
            }}>{Object.entries(kinds).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
            <Field label="المدة بالدقائق"><input id={`duration-${component.id}`} type="number" min="1" max="1440" step="1" dir="ltr"
              value={component.duration || ''} onChange={event => update({ duration: +event.target.value })}/></Field>
            <Field label={teaching ? 'مرات في الأسبوع' : 'عدد مرات الامتحان'}><input id={`frequency-${component.id}`} type="number" min="1" max="365" step="1" dir="ltr"
              value={component.frequency || ''} onChange={event => update({ frequency: +event.target.value })}/></Field>
            <Field label="نوع المكان"><select value={component.room_kind} onChange={event => update({ room_kind: event.target.value as RoomKind })}>
              {Object.entries(roomKinds).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select></Field>
            {teaching && <Field label="نمط الأسابيع"><select value={component.week_pattern} onChange={event => update({ week_pattern: event.target.value as WeekPattern })}>
              {Object.entries(weekLabels).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select></Field>}
            <Field label={teaching ? 'فترة محددة (اختياري)' : 'فترة الامتحان'}>
              <select id={`window-${component.id}`} value={component.window_id ?? ''} onChange={event => update({ window_id: event.target.value || undefined })}>
                <option value="">{teaching ? 'الفصل بأكمله' : 'اختر فترة'}</option>
                {component.window_id && !windows.has(component.window_id) && <option value={component.window_id}>فترة محذوفة</option>}
                {[...windows].map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </select>
            </Field>
          </div>
          <fieldset id={`professors-${component.id}`} className="inline-checks" tabIndex={-1}>
            <legend>المدرسون المعيّنون</legend>
            {setup.professors.length === 0 && <span className="muted">أضف المدرسين من تبويب المدرسين.</span>}
            {setup.professors.map(professor => <label key={professor.id}>
              <input type="checkbox" checked={component.professor_ids.includes(professor.id)}
                onChange={event => update({ professor_ids: event.target.checked
                  ? [...component.professor_ids, professor.id] : component.professor_ids.filter(id => id !== professor.id) })}/>
              <bdi>{professor.name || 'مدرس بلا اسم'}</bdi>
            </label>)}
          </fieldset>
          <button type="button" className="text-button danger" onClick={() => change({ ...course, components: removeAt(course.components, index) })}>حذف الجزء</button>
        </fieldset>;
      })}
    </div>
    <div className="between">
      <button type="button" className="text-button" onClick={() => change({ ...course, components: [...course.components, newComponent()] })}>
        إضافة محاضرة أو سكشن أو معمل أو امتحان
      </button>
      <button type="button" className="text-button danger" onClick={remove}>حذف المادة</button>
    </div>
  </section>;
}

function ProfessorEditor({ item, change, remove }: { item: Professor; change: (item: Professor) => void; remove: () => void }) {
  return <section className="surface settings-card">
    <Field label="اسم المدرس" className="short-field"><input required maxLength={200} value={item.name}
      onChange={event => change({ ...item, name: event.target.value })}/></Field>
    <HoursEditor heading="أوقات الإتاحة" hours={item.availability} onChange={availability => change({ ...item, availability })}/>
    <button type="button" className="text-button danger" onClick={remove}>حذف المدرس</button>
  </section>;
}

function RoomEditor({ item, change, remove }: { item: Room; change: (item: Room) => void; remove: () => void }) {
  return <section className="surface settings-card">
    <div className="fields three">
      <Field label="اسم القاعة أو المعمل"><input required maxLength={200} value={item.name} onChange={event => change({ ...item, name: event.target.value })}/></Field>
      <Field label="النوع"><select value={item.kind} onChange={event => change({ ...item, kind: event.target.value as RoomKind })}>
        {Object.entries(roomKinds).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></Field>
      <Field label="السعة"><input type="number" min="1" max="50000" step="1" dir="ltr" value={item.capacity || ''}
        onChange={event => change({ ...item, capacity: +event.target.value })}/></Field>
    </div>
    <HoursEditor heading="أوقات إتاحة المكان" hours={item.availability} onChange={availability => change({ ...item, availability })}/>
    <div className="fields two">
      <Field label="المبنى (اختياري)"><input maxLength={200} value={item.building} onChange={event => change({ ...item, building: event.target.value })}/></Field>
      <Field label="الطابق (اختياري)"><input maxLength={200} value={item.floor} onChange={event => change({ ...item, floor: event.target.value })}/></Field>
    </div>
    <button type="button" className="text-button danger" onClick={remove}>حذف المكان</button>
  </section>;
}

function CalendarEditor({ term, selectTerm, calendars, change }: {
  term: Term; selectTerm: (term: Term) => void; calendars: Setup['calendars']; change: (calendar: Calendar) => void;
}) {
  const calendar = calendars[term] ?? blankCalendar;
  const update = (changes: Partial<Calendar>) => change({ ...calendar, ...changes });
  const autoWeeks = academicWeeks(calendar.start_date, calendar.end_date);
  const reusableWindows = new Map<string, string>();
  const existingIds = new Set(calendar.windows.map(window => window.id));
  for (const other of Object.keys(terms) as Term[]) {
    if (other === term) continue;
    for (const window of calendars[other]?.windows ?? []) {
      if (!existingIds.has(window.id) && !reusableWindows.has(window.id)) {
        reusableWindows.set(window.id, window.name);
      }
    }
  }

  function fillWeeks() {
    const saved = new Map(calendar.weeks.filter(week => week.monday).map(week => [week.monday, week]));
    const used = new Set(calendar.weeks.map(week => week.number));
    const weeks = [...calendar.weeks];
    for (const week of autoWeeks) {
      if (saved.has(week.monday)) continue;
      while (used.has(week.number)) week.number++;
      used.add(week.number);
      weeks.push(week);
    }
    update({ weeks: weeks.sort((a, b) => (a.monday || '9999').localeCompare(b.monday || '9999')) });
  }

  return <section className="surface settings-card">
    <div className="fields three">
      <Field label="الفصل الدراسي"><select value={term} onChange={event => selectTerm(event.target.value as Term)}>
        {Object.entries(terms).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></Field>
      <Field label="من تاريخ"><input type="date" dir="ltr" value={calendar.start_date ?? ''} onChange={event => update({ start_date: event.target.value })}/></Field>
      <Field label="إلى تاريخ"><input type="date" dir="ltr" value={calendar.end_date ?? ''} onChange={event => update({ end_date: event.target.value })}/></Field>
    </div>
    <HoursEditor heading="الأيام والساعات المسموح بها" hours={calendar.hours} onChange={hours => update({ hours })}/>
    <section className="form-section">
      <h3>الأسابيع الدراسية</h3>
      <p className="muted">أضف تاريخ الاثنين ورقم كل أسبوع تدريس. يمكنك تعديل الأسابيع المعبأة أو حذفها.</p>
      <div className="actions">
        <button type="button" onClick={fillWeeks} disabled={!autoWeeks.length || autoWeeks.length > 366 ||
          autoWeeks.every(week => calendar.weeks.some(saved => saved.monday === week.monday))}>تعبئة الأسابيع من تواريخ الفصل</button>
        <button type="button" onClick={() => update({ weeks: [...calendar.weeks, { monday: '', number: 1 }] })}>إضافة أسبوع</button>
      </div>
      {calendar.weeks.map((week, index) => <div className="form-row week-row" key={index}>
        <Field label="تاريخ الاثنين"><input required type="date" dir="ltr" value={week.monday}
          onChange={event => update({ weeks: replaceAt(calendar.weeks, index, { ...week, monday: event.target.value }) })}/></Field>
        <Field label="رقم الأسبوع"><input required type="number" min="1" max="366" step="1" dir="ltr" value={week.number || ''}
          onChange={event => update({ weeks: replaceAt(calendar.weeks, index, { ...week, number: +event.target.value }) })}/></Field>
        <button type="button" className="text-button danger row-action" aria-label={`حذف الأسبوع ${index + 1}`}
          onClick={() => update({ weeks: removeAt(calendar.weeks, index) })}>حذف</button>
      </div>)}
    </section>
    <section className="form-section">
      <h3>الإجازات وأيام الإغلاق</h3>
      {calendar.closed_dates.map((date, index) => <div className="form-row date-row" key={index}>
        <Field label="تاريخ الإغلاق"><input type="date" required dir="ltr" value={date}
          onChange={event => update({ closed_dates: replaceAt(calendar.closed_dates, index, event.target.value) })}/></Field>
        <button type="button" className="text-button danger row-action" aria-label={`حذف تاريخ الإغلاق ${index + 1}`}
          onClick={() => update({ closed_dates: removeAt(calendar.closed_dates, index) })}>حذف</button>
      </div>)}
      <button type="button" className="text-button" onClick={() => update({ closed_dates: [...calendar.closed_dates, ''] })}>إضافة تاريخ إغلاق</button>
    </section>
    <section className="form-section">
      <h3>الفترات المحددة والامتحانات</h3>
      <div className="form-rows">
        {calendar.windows.map((window, index) => {
          const changeWindow = (changes: Partial<typeof window>) => update({ windows: replaceAt(calendar.windows, index, { ...window, ...changes }) });
          return <div className="form-row window-row" key={window.id}>
            <Field label="اسم الفترة"><input required maxLength={200} value={window.name} onChange={event => changeWindow({ name: event.target.value })}/></Field>
            <Field label="من تاريخ"><input type="date" required dir="ltr" value={window.start_date}
              onChange={event => changeWindow({ start_date: event.target.value })}/></Field>
            <Field label="إلى تاريخ"><input type="date" required dir="ltr" value={window.end_date}
              onChange={event => changeWindow({ end_date: event.target.value })}/></Field>
            <button type="button" className="text-button danger row-action" aria-label={`حذف الفترة ${window.name || index + 1}`}
              onClick={() => update({ windows: removeAt(calendar.windows, index) })}>حذف</button>
          </div>;
        })}
      </div>
      <button type="button" className="text-button" onClick={() => update({ windows: [...calendar.windows, {
        id: crypto.randomUUID(), name: '', start_date: '', end_date: '',
      }] })}>إضافة فترة</button>
      {reusableWindows.size > 0 && <Field label="استخدام فترة من فصل آخر" className="short-field">
        <select value="" onChange={event => {
          const id = event.target.value;
          if (id) update({ windows: [...calendar.windows, { id, name: reusableWindows.get(id) ?? '', start_date: '', end_date: '' }] });
        }}>
          <option value="">اختر فترة لتحديد تواريخها في هذا الفصل</option>
          {[...reusableWindows].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </Field>}
    </section>
  </section>;
}

function validateSetup(setup: Setup): { tab: SetupTab; message: string; term?: Term; index?: number } | undefined {
  for (const [tab, items] of [['courses', setup.courses], ['professors', setup.professors], ['rooms', setup.rooms]] as const) {
    const index = items.findIndex(item => !item.name.trim() ||
      ('availability' in item && item.availability.some(hour => !hour.start || !hour.end || hour.start >= hour.end)));
    if (index !== -1) return { tab, index, message: 'أدخل الاسم وتأكد أن نهاية كل فترة إتاحة بعد بدايتها.' };
  }
  for (const term of Object.keys(terms) as Term[]) {
    const calendar = setup.calendars[term];
    if (!calendar) continue;
    const error = (message: string) => ({ tab: 'calendar' as const, term, message });
    if (calendar.start_date && calendar.end_date && calendar.start_date > calendar.end_date) return error('يجب أن يكون تاريخ نهاية الفصل بعد بدايته أو في اليوم نفسه.');
    if (calendar.hours.some(hour => !hour.start || !hour.end || hour.start >= hour.end)) return error('أدخل ساعات العمل وتأكد أن نهاية كل فترة بعد بدايتها.');
    if (calendar.closed_dates.some(date => !date)) return error('أدخل تاريخاً لكل يوم إغلاق.');
    if (calendar.weeks.some(week => !week.monday || !week.number || week.number > 366 ||
      new Date(week.monday + 'T00:00:00Z').getUTCDay() !== 1)) return error('لكل أسبوع اختر تاريخ يوم اثنين وأدخل رقماً من 1 إلى 366.');
    if (new Set(calendar.weeks.map(week => week.monday)).size !== calendar.weeks.length ||
      new Set(calendar.weeks.map(week => week.number)).size !== calendar.weeks.length) return error('استخدم تاريخاً ورقماً مختلفين لكل أسبوع دراسي.');
    if (calendar.windows.some(window => !window.name.trim() || !window.start_date ||
      !window.end_date || window.start_date > window.end_date)) return error('أدخل اسم وتواريخ كل فترة، وتأكد أن النهاية بعد البداية أو في اليوم نفسه.');
  }
}

export function SetupScreen({ state, focus, onSave }: {
  state: State; focus: SetupFocus; onSave: (state: State) => void;
}) {
  const [draft, setDraft] = useState(state.setup);
  const [tab, setTab] = useState(focus.tab);
  const [term, setTerm] = useState(focus.term);
  const [indices, setIndices] = useState({ courses: focus.courseIndex ?? 0, professors: 0, rooms: 0 });
  const [feedback, setFeedback] = useState('');
  const [saving, setSaving] = useState(false);
  const initialRevision = useRef(state.revision);
  const content = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focus.componentId && focus.input) {
      document.getElementById(focus.input + '-' + focus.componentId)?.focus();
    }
  }, [focus.componentId, focus.input]);

  function select(key: keyof typeof indices, index: number) {
    setIndices(old => ({ ...old, [key]: index }));
  }

  function add(key: 'courses' | 'professors' | 'rooms') {
    select(key, draft[key].length);
    setDraft(current => {
      if (key === 'courses') return { ...current, courses: [...current.courses, { id: '', name: '', components: [] }] };
      if (key === 'professors') return { ...current, professors: [...current.professors, newProfessor()] };
      return { ...current, rooms: [...current.rooms, newRoom()] };
    });
    requestAnimationFrame(() => content.current?.querySelector<HTMLInputElement>('.settings-card input')?.focus());
  }

  function remove(key: 'courses' | 'professors' | 'rooms', index: number) {
    select(key, Math.min(index, Math.max(0, draft[key].length - 2)));
    const id = draft[key][index]?.id;
    setDraft(current => ({
      ...current, [key]: removeAt(current[key] as (Course | Professor | Room)[], index),
      ...(key === 'professors' ? { courses: current.courses.map(course => ({
        ...course, components: course.components.map(component => ({
          ...component, professor_ids: component.professor_ids.filter(professor => professor !== id),
        })),
      })) } : {}),
    }));
  }

  async function save() {
    const invalid = validateSetup(draft);
    if (invalid) {
      setTab(invalid.tab);
      if (invalid.term) setTerm(invalid.term);
      if (invalid.index !== undefined && invalid.tab !== 'calendar') select(invalid.tab, invalid.index);
      setFeedback(invalid.message);
      return;
    }
    setFeedback('');
    setSaving(true);
    try {
      onSave(await send<State>('/setup', { setup: draft, revision: initialRevision.current }, 'PUT'));
    } catch (error) {
      setFeedback(errorText(error));
    } finally {
      setSaving(false);
    }
  }

  const course = draft.courses[indices.courses];
  const professor = draft.professors[indices.professors];
  const room = draft.rooms[indices.rooms];
  return <>
    <Title detail="أدخل هذه البيانات يدوياً، ثم استخدمها عند إنشاء الجداول.">إعدادات الجدول</Title>
    <Choices label="الإعدادات" items={setupTabs} value={tab} onChange={setTab}/>
    <form onSubmit={event => { event.preventDefault(); void save(); }} className="setup-form">
      <fieldset className="plain-fieldset" disabled={saving}>
        <div ref={content}>
          {tab === 'courses' && <>
            <div className="settings-top">
              <RecordPicker items={draft.courses} index={indices.courses} select={index => select('courses', index)}
                label="المادة" addLabel="إضافة مادة" add={() => add('courses')}/>
              <Field label="عنوان الجدول (اختياري)"><input maxLength={200} value={draft.title}
                onChange={event => setDraft({ ...draft, title: event.target.value })}/></Field>
            </div>
            {course ? <CourseEditor key={indices.courses} course={course} setup={draft} term={term}
              change={value => setDraft({ ...draft, courses: replaceAt(draft.courses, indices.courses, value) })}
              remove={() => remove('courses', indices.courses)}/> : <p className="surface settings-card muted">لم تُضف مواد بعد.</p>}
          </>}
          {tab === 'professors' && <>
            <RecordPicker items={draft.professors} index={indices.professors} select={index => select('professors', index)}
              label="المدرس" addLabel="إضافة مدرس" add={() => add('professors')}/>
            {professor ? <ProfessorEditor key={professor.id} item={professor}
              change={value => setDraft({ ...draft, professors: replaceAt(draft.professors, indices.professors, value) })}
              remove={() => remove('professors', indices.professors)}/> : <p className="surface settings-card muted">لم تُضف مدرسين بعد.</p>}
          </>}
          {tab === 'rooms' && <>
            <RecordPicker items={draft.rooms} index={indices.rooms} select={index => select('rooms', index)}
              label="المكان" addLabel="إضافة قاعة أو معمل" add={() => add('rooms')}/>
            {room ? <RoomEditor key={room.id} item={room}
              change={value => setDraft({ ...draft, rooms: replaceAt(draft.rooms, indices.rooms, value) })}
              remove={() => remove('rooms', indices.rooms)}/> : <p className="surface settings-card muted">لم تُضف قاعات أو معامل بعد.</p>}
          </>}
          {tab === 'calendar' && <CalendarEditor term={term} selectTerm={setTerm} calendars={draft.calendars}
            change={calendar => setDraft({ ...draft, calendars: { ...draft.calendars, [term]: calendar } })}/>}
        </div>
        {feedback && <Notice>{feedback}</Notice>}
        <footer className="page-actions end"><button className="primary" type="submit">{saving ? 'جارٍ الحفظ…' : 'حفظ والعودة'}</button></footer>
      </fieldset>
    </form>
  </>;
}
