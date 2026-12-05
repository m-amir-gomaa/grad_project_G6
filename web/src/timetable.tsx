import type { Pattern, Result, Slot } from './model';
import { clock, compareSlots, dayLabel, weekLabels, yearLabels, years } from './model';
import type { ScheduleLabels } from './review-data';
import { Empty, Field } from './ui';

export function Timetable({ patterns, labels }: { patterns: Pattern[]; labels: ScheduleLabels }) {
  if (!patterns.length) return <Empty heading="لا توجد حصص في هذا العرض" detail="اختر سنة أو نمط أسابيع آخر." />;
  return <>
    <div className="table-surface schedule-table">
      <table>
        <thead><tr><th scope="col">اليوم</th><th scope="col">الوقت</th><th scope="col">المادة</th><th scope="col">المدرس</th><th scope="col">المكان</th></tr></thead>
        <tbody>{patterns.map(pattern => <tr key={pattern.id}>
          <td>{dayLabel(pattern.slot.day)}{typeof pattern.slot.day === 'string' && <> <bdi dir="ltr">{pattern.slot.day}</bdi></>}</td>
          <td><bdi dir="ltr">{labels.time(pattern)}</bdi></td>
          <th scope="row"><bdi>{labels.name(pattern)}</bdi>
            <small className="table-meta">المجموعة {pattern.group}{pattern.week_pattern !== 'all' && ' · ' + weekLabels[pattern.week_pattern]}</small></th>
          <td><bdi>{labels.professors(pattern)}</bdi></td><td><bdi>{labels.rooms(pattern)}</bdi></td>
        </tr>)}</tbody>
      </table>
    </div>
    <ul className="schedule-mobile" aria-label="الجدول">
      {patterns.map(pattern => <li className="surface" key={pattern.id}>
        <p className="muted"><bdi>{labels.summary(pattern)}</bdi></p>
        <strong><bdi>{labels.name(pattern)}</bdi></strong>
        <p><bdi>{labels.professors(pattern)}</bdi> · <bdi>{labels.rooms(pattern)}</bdi></p>
        <p className="muted">المجموعة {pattern.group}{pattern.week_pattern !== 'all' && ' · ' + weekLabels[pattern.week_pattern]}</p>
      </li>)}
    </ul>
  </>;
}

export function CalendarView({ result, patterns, labels, selected, onSelect, day, onDay }: {
  result: Result; patterns: Pattern[]; labels: ScheduleLabels; selected: string; onSelect: (pattern: Pattern) => void;
  day: Slot['day'] | undefined; onDay: (day: Slot['day']) => void;
}) {
  const days = [...new Set(patterns.map(pattern => pattern.slot.day))];
  days.sort((a, b) => compareSlots({ day: a, minute: 0, rooms: [] }, { day: b, minute: 0, rooms: [] }));
  const activeDay = day !== undefined && days.includes(day) ? day : days[0];
  const active = patterns.filter(pattern => pattern.slot.day === activeDay);
  if (!active.length) return <Empty heading="لا توجد حصص في نمط الأسابيع المختار" detail="اختر عرضاً آخر للأسابيع لعرض الحصص." />;
  const earliest = Math.min(...active.map(pattern => pattern.slot.minute));
  const latest = Math.max(...active.map(pattern => pattern.slot.minute + pattern.duration));
  const start = Math.floor(earliest / 60) * 60;
  const end = Math.max(Math.min(1440, start + 240), Math.ceil(latest / 60) * 60);
  const interval = end - start > 600 ? 120 : 60;
  const ticks = Array.from({ length: Math.floor((end - start) / interval) + 1 }, (_, index) => start + interval * index);
  const positions = (minute: number) => `${(minute - start) / (end - start) * 100}%`;
  return <div className="surface calendar-panel">
    <Field label={result.mode === 'exams' ? 'تاريخ الامتحان' : 'اليوم'} className="short-field">
      <select value={String(activeDay)} onChange={event => {
        const raw = event.target.value;
        onDay(result.mode === 'exams' ? raw : +raw);
      }}>
        {days.map(day => <option key={day} value={String(day)}>{dayLabel(day)}{typeof day === 'string' ? ' ' + day : ''}</option>)}
      </select>
    </Field>
    <div className="timeline-scroll" tabIndex={0} aria-label="الحصص على الخط الزمني">
      <div className="timeline" style={{ minWidth: Math.max(620, (end - start) / 60 * 72) }}>
        <div className="timeline-row timeline-header">
          <span>السنة</span><div className="timeline-track" aria-hidden="true">
            {ticks.map(tick => <bdi key={tick} dir="ltr" style={{ insetInlineStart: positions(tick) }}>{clock(tick % 1440)}{tick >= 1440 && ` (+${Math.floor(tick / 1440)})`}</bdi>)}
          </div>
        </div>
        {years.map(year => {
          const lanes: number[] = [];
          const sessions = active.filter(pattern => pattern.years.includes(year)).map(pattern => {
            let lane = lanes.findIndex(end => end <= pattern.slot.minute);
            if (lane < 0) lane = lanes.length;
            lanes[lane] = pattern.slot.minute + pattern.duration;
            return { pattern, lane };
          });
          return <div key={year} className="timeline-row">
            <span className="timeline-year">{yearLabels[year - 1]}</span>
            <div className="timeline-track" style={{ minHeight: Math.max(lanes.length, 1) * 80 }}>
              {ticks.map(tick => <span key={tick} className="timeline-tick" style={{ insetInlineStart: positions(tick) }} aria-hidden="true"/>)}
              {sessions.map(({ pattern, lane }) => <button key={pattern.id} type="button"
                className={`timeline-event year-${year}`} aria-pressed={selected === pattern.id}
                style={{ insetInlineStart: positions(pattern.slot.minute), inlineSize: `${pattern.duration / (end - start) * 100}%`, top: 5 + lane * 80 }}
                title={labels.name(pattern)} aria-label={`${labels.name(pattern)} · ${yearLabels[year - 1]} · ${labels.summary(pattern)}`} onClick={() => onSelect(pattern)}>
                <strong><bdi>{labels.course(pattern)}</bdi></strong>
                <small><bdi dir="ltr">{labels.time(pattern)}</bdi></small>
                {result.pins.includes(pattern.id) && <small>مثبتة</small>}
              </button>)}
            </div>
          </div>;
        })}
      </div>
    </div>
    <div className="calendar-mobile">
      {active.map(pattern => <button type="button" key={pattern.id} aria-pressed={selected === pattern.id} onClick={() => onSelect(pattern)}>
        <strong><bdi>{labels.name(pattern)}</bdi></strong><span>{pattern.years.map(year => yearLabels[year - 1]).join('، ')}</span>
        <span><bdi>{labels.summary(pattern)}</bdi> · <bdi>{labels.rooms(pattern)}</bdi></span>
      </button>)}
    </div>
  </div>;
}
