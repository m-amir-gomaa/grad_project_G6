import { useEffect, useRef, useState } from 'react';
import type { Intent, Partner, Partners, Pattern, Proposal, Result, Setup, Slot, SwapMode } from './model';
import { api, ApiError, clock, errorText, minuteOfDay, orderedDays, send, weekdays, weekLabels, yearLabels } from './model';
import { PartnerGraph } from './graph';
import type { ScheduleLabels } from './review-data';
import { slotSummary } from './review-data';
import { CalendarView } from './timetable';
import { Choices, Field, Notice } from './ui';

type Panel = 'calendar' | 'graph';
const panelChoices: { value: Panel; label: string }[] = [
  { value: 'calendar', label: 'الجدول' },
  { value: 'graph', label: 'بدائل التبديل' },
];

function MoveForm({ pattern, result, setup, labels, onPreview, disabled }: {
  pattern: Pattern; result: Result; setup: Setup; labels: ScheduleLabels;
  onPreview: (intent: Intent) => void; disabled: boolean;
}) {
  const [day, setDay] = useState<Slot['day']>(pattern.slot.day);
  const [time, setTime] = useState(clock(pattern.slot.minute));
  const [rooms, setRooms] = useState(pattern.slot.rooms);
  const [customRoom, setCustomRoom] = useState(false);
  const calendar = setup.calendars[result.term];
  const roomKind = labels.roomKind(pattern);
  const choices = setup.rooms.filter(room => room.kind === roomKind || rooms.includes(room.id) || !roomKind);
  return <form className="move-form" onSubmit={event => {
    event.preventDefault();
    if (!time || day === '' || rooms.length === 0) return;
    onPreview({
      kind: 'move', selected: pattern.id, target: { day, minute: minuteOfDay(time), rooms },
      mode: customRoom ? 'time_and_rooms' : 'time_only',
    });
  }}>
    <div className="fields two">
      <Field label={typeof pattern.slot.day === 'number' ? 'اليوم الجديد' : 'تاريخ الامتحان الجديد'}>
        {typeof pattern.slot.day === 'number'
          ? <select value={day} onChange={event => setDay(+event.target.value)}>
            {orderedDays.map(day => <option key={day} value={day}>{weekdays[day]}</option>)}
          </select>
          : <input type="date" dir="ltr" required value={day} min={calendar?.start_date || undefined}
            max={calendar?.end_date || undefined} onChange={event => setDay(event.target.value)}/>}
      </Field>
      <Field label="وقت البدء الجديد"><input type="time" dir="ltr" required value={time} onChange={event => setTime(event.target.value)}/></Field>
    </div>
    <label className="check-line"><input type="checkbox" checked={customRoom} onChange={event => {
      setCustomRoom(event.target.checked);
      if (!event.target.checked) setRooms(pattern.slot.rooms);
    }}/> تغيير المكان</label>
    {customRoom && <fieldset className="inline-checks"><legend>الأماكن المقترحة</legend>
      {choices.map(room => <label key={room.id}><input type="checkbox" checked={rooms.includes(room.id)}
        onChange={event => setRooms(event.target.checked ? [...rooms, room.id] : rooms.filter(id => id !== room.id))}/><bdi>{room.name}</bdi></label>)}
    </fieldset>}
    <button type="submit" disabled={disabled || !rooms.length}>معاينة النقل</button>
  </form>;
}

function ProposalView({ proposal, patterns, labels }: {
  proposal: Proposal; patterns: Map<string, Pattern>; labels: ScheduleLabels;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), [proposal]);
  return <div className="surface proposal-panel">
    <h2 ref={heading} tabIndex={-1}>{proposal.valid
      ? proposal.changes.length ? 'راجع الحصص قبل التطبيق' : 'الموعد لم يتغير'
      : 'التعديل المقترح غير متاح'}</h2>
    {!proposal.valid && <Notice tone="error" live={false}>
      {proposal.reasons.length
        ? <ul>{proposal.reasons.map((reason, i) => <li key={i}><bdi>{reason}</bdi></li>)}</ul>
        : <p>تعذّر تطبيق هذا التعديل ضمن الأوقات والأماكن المتاحة.</p>}
    </Notice>}
    {[...proposal.changes].sort((a, b) => Number(b.requested) - Number(a.requested)).map(change => {
      const item = patterns.get(change.id);
      if (!item) return null;
      return <section key={change.id} className={`change-card ${change.requested ? '' : 'additional'}`}>
        <h3><bdi>{labels.name(item)}</bdi>{!change.requested && ' · تغيير إضافي'}</h3>
        <p className="muted">المجموعة {item.group} · {item.duration} دقيقة · {item.occurrences.length > 0 && typeof item.slot.day === 'number' ? weekLabels[item.week_pattern] : 'موعد محدد'}</p>
        <dl className="change-slots">
          <div><dt>الآن</dt><dd><bdi>{slotSummary(change.before, item.duration)}</bdi> · <bdi>{labels.rooms(item, change.before)}</bdi></dd></div>
          <div><dt>بعد التعديل</dt><dd><bdi>{slotSummary(change.after, item.duration)}</bdi> · <bdi>{labels.rooms(item, change.after)}</bdi></dd></div>
        </dl>
        <p className="muted">{change.affected_dates} من المواعيد تتغير</p>
      </section>;
    })}
    {proposal.valid && proposal.changes.length > 0 && <p className="proposal-total">المواعيد المتأثرة إجمالاً: {proposal.affected_dates}</p>}
  </div>;
}

export function Editor({ result, selected, allVisible, setup, labels, onSelect, onCommit, onConflict }: {
  result: Result; selected: Pattern; allVisible: Pattern[]; setup: Setup; labels: ScheduleLabels;
  onSelect: (pattern: Pattern) => void; onCommit: (result: Result, message: string) => void; onConflict: () => void;
}) {
  const [panel, setPanel] = useState<Panel>('calendar');
  const [mode, setMode] = useState<SwapMode>('time_only');
  const [moving, setMoving] = useState(false);
  const [day, setDay] = useState<Slot['day']>();
  const [partners, setPartners] = useState<{ key: string; items?: Partner[]; error?: string }>();
  const [partnerRetry, setPartnerRetry] = useState(0);
  const [proposal, setProposal] = useState<{ intent: Intent; value: Proposal; broader: boolean }>();
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const previewRequest = useRef<AbortController | null>(null);
  const endpoint = `/results/${encodeURIComponent(result.id)}`;
  const pinned = result.pins.includes(selected.id);
  const dictionary = new Map(result.patterns.map(pattern => [pattern.id, pattern]));
  const graphKey = `${selected.id}/${mode}/${result.revision}/${partnerRetry}`;
  const checked = partners?.key === graphKey ? partners : undefined;

  useEffect(() => () => previewRequest.current?.abort(), []);

  useEffect(() => {
    if (panel !== 'graph' || pinned || result.stale) return;
    const request = new AbortController();
    const query = new URLSearchParams({ selected: selected.id, mode });
    void api<Partners>(endpoint + '/partners?' + query, { signal: request.signal })
      .then(data => {
        if (request.signal.aborted) return;
        if (data.revision !== result.revision) {
          setPartners({ key: graphKey, error: 'تغيّر الجدول. حدّثه لإعادة فحص البدائل.' });
        } else {
          setPartners({ key: graphKey, items: data.partners });
        }
      })
      .catch(error => { if (!request.signal.aborted) setPartners({ key: graphKey, error: errorText(error) }); });
    return () => request.abort();
  }, [endpoint, graphKey, mode, panel, pinned, result.revision, result.stale, selected.id]);

  function clearProposal() {
    previewRequest.current?.abort();
    setProposal(undefined);
    setPending('');
    setError('');
  }

  async function preview(intent: Intent, broader = false) {
    if (pinned || result.stale) return;
    clearProposal();
    const request = new AbortController();
    previewRequest.current = request;
    setPending(broader ? 'جارٍ البحث عن ترتيب أوسع…' : 'جارٍ فحص التعديل…');
    try {
      const value = await send<Proposal>(endpoint + '/preview', { revision: result.revision, intent, broader }, 'POST', request.signal);
      if (request.signal.aborted) return;
      if (value.revision !== result.revision) {
        setError('تغيّر الجدول أثناء الفحص. حدّثه وأعد المعاينة.');
        onConflict();
      } else {
        setProposal({ intent, value, broader });
      }
    } catch (error) {
      if (request.signal.aborted) return;
      setError(errorText(error));
      if (error instanceof ApiError && error.status === 409) onConflict();
    } finally {
      if (!request.signal.aborted) setPending('');
    }
  }

  async function commit(action: 'apply' | 'pin' | 'undo' | 'redo') {
    const proposalId = proposal?.value.proposal_id;
    if (action === 'apply' && (!proposal?.value.valid || !proposalId || proposal.value.revision !== result.revision)) return;
    const payload = action === 'apply' ? { proposal_id: proposalId } : action === 'pin' ? { selected: selected.id, pinned: !pinned } : {};
    const messages = {
      apply: proposal?.broader ? 'تم تطبيق الترتيب الأوسع.' : 'تم تطبيق التعديل.',
      pin: pinned ? 'أُلغي تثبيت الحصة.' : 'تم تثبيت الحصة.',
      undo: 'تم التراجع عن التعديل.', redo: 'تمت إعادة التعديل.',
    };
    setPending('جارٍ حفظ التعديل…');
    setError('');
    try {
      const next = await send<Result>(endpoint + '/' + action, { revision: result.revision, ...payload });
      setProposal(undefined);
      onCommit(next, messages[action]);
    } catch (error) {
      setError(errorText(error));
      if (error instanceof ApiError && error.status === 409) {
        setProposal(undefined);
        onConflict();
      }
    } finally {
      setPending('');
    }
  }

  function switchPanel(value: Panel) {
    clearProposal();
    setMoving(false);
    setPanel(value);
  }

  return <div className="editor-layout">
    <aside className="surface editor-controls" aria-label="الحصة المختارة">
      <span className="muted">الحصة المختارة</span>
      <h2><bdi>{labels.name(selected)}</bdi></h2>
      <p><bdi>{labels.summary(selected)}</bdi> · <bdi>{labels.rooms(selected)}</bdi></p>
      <p className="muted">{selected.duration} دقيقة · المجموعة {selected.group} · <bdi>{labels.professors(selected)}</bdi></p>
      <p className="muted">{selected.years.map(year => yearLabels[year - 1]).join('، ')}</p>
      <p className="muted">{typeof selected.slot.day === 'number'
        ? `النمط الأسبوعي بالكامل · ${weekLabels[selected.week_pattern]} · ${selected.occurrences.length} مواعيد` : 'امتحان بتاريخ محدد'}</p>
      <Field label="اختيار حصة"><select value={selected.id} disabled={Boolean(pending)} onChange={event => {
        const next = dictionary.get(event.target.value);
        if (next) onSelect(next);
      }}>
        {result.patterns.map(pattern => <option key={pattern.id} value={pattern.id}>
          {labels.name(pattern)} · {labels.summary(pattern)} · {pattern.years.map(year => yearLabels[year - 1]).join('، ')}
        </option>)}
      </select></Field>
      {pinned && <Notice tone="neutral">هذه الحصة مثبتة.</Notice>}
      <div className="actions editor-actions">
        <button type="button" disabled={Boolean(pending) || pinned} aria-pressed={moving} onClick={() => {
          switchPanel('calendar');
          setMoving(!moving);
        }}>نقل</button>
        <button type="button" disabled={Boolean(pending) || pinned} aria-pressed={panel === 'graph'}
          onClick={() => switchPanel('graph')}>تبديل</button>
        <button type="button" disabled={Boolean(pending)} aria-pressed={pinned} onClick={() => void commit('pin')}>{pinned ? 'إلغاء التثبيت' : 'تثبيت الحصة'}</button>
      </div>
      {moving && !pinned && <MoveForm pattern={selected} result={result} setup={setup} labels={labels} disabled={Boolean(pending)}
        onPreview={intent => void preview(intent)}/>}
      {panel === 'graph' && !pinned && <Field label="أسلوب التبديل"><select value={mode} disabled={Boolean(pending)}
        onChange={event => { clearProposal(); setMode(event.target.value as SwapMode); }}>
        <option value="time_only">المواعيد فقط</option>
        <option value="time_and_rooms">المواعيد والأماكن</option>
      </select></Field>}
      {pending && <Notice tone="neutral">{pending}</Notice>}
      {error && <Notice>{error}</Notice>}
      {proposal && <div className="proposal-actions">
        <Notice tone={proposal.value.valid ? 'success' : 'error'} live={false}>
          {proposal.value.valid ? proposal.value.changes.length
            ? `يمكن تطبيق التعديل على ${proposal.value.affected_dates} من المواعيد.` : 'لا توجد مواعيد لتغييرها.'
            : 'التعديل الحالي غير متاح. راجع أسباب التعارض.'}
        </Notice>
        {proposal.value.valid && proposal.value.proposal_id && <button type="button" className="primary" disabled={Boolean(pending)}
          onClick={() => void commit('apply')}>{proposal.broader ? 'تطبيق كل التغييرات' : 'تطبيق التعديل'}</button>}
        {!proposal.value.valid && !proposal.broader && <button type="button" className="primary" disabled={Boolean(pending)}
          onClick={() => void preview(proposal.intent, true)}>اقتراح ترتيب أوسع</button>}
        <button type="button" disabled={Boolean(pending)} onClick={clearProposal}>إلغاء المعاينة</button>
      </div>}
      <div className="actions history-actions" aria-label="سجل التعديلات">
        <button type="button" disabled={Boolean(pending) || !result.can_undo} onClick={() => void commit('undo')}>تراجع</button>
        <button type="button" disabled={Boolean(pending) || !result.can_redo} onClick={() => void commit('redo')}>إعادة</button>
      </div>
    </aside>
    <div className="editor-main">
      <Choices label="عرض التعديل" items={pinned ? panelChoices.slice(0, 1) : panelChoices} value={panel}
        onChange={value => { if (!pending) switchPanel(value); }}/>
      {proposal ? <ProposalView proposal={proposal.value} patterns={dictionary} labels={labels}/>
        : panel === 'calendar' || pinned ? <CalendarView result={result} patterns={allVisible} labels={labels} selected={selected.id}
          onSelect={item => { if (!pending) onSelect(item); }} day={day ?? selected.slot.day} onDay={setDay}/>
        : checked?.items ? <PartnerGraph key={graphKey} selected={selected} partners={checked.items} patterns={dictionary}
          getName={labels.name} getTime={pattern => labels.summary(pattern)} busy={Boolean(pending)}
          onSelect={partner => void preview({ kind: 'swap', selected: selected.id, other: partner.id, mode })}/>
        : checked?.error ? <Notice><p>{checked.error}</p><div className="actions">
          <button type="button" onClick={() => setPartnerRetry(tries => tries + 1)}>إعادة الفحص</button>
          <button type="button" onClick={onConflict}>تحديث الجدول</button>
        </div></Notice> : <div className="surface settings-card" role="status">جارٍ فحص بدائل التبديل في السنوات الأربع…</div>}
    </div>
  </div>;
}
