import { useEffect, useState } from 'react';
import type { Job, Result, Setup, State, WeekPattern } from './model';
import { api, ApiError, compareSlots, errorText, modes, send, terms, weekLabels, yearLabels, years } from './model';
import { Editor } from './editor';
import { jobMessage } from './generate';
import { scheduleLabels } from './review-data';
import { Timetable } from './timetable';
import { Choices, Dialog, Empty, Field, Notice, Title, YearChoices } from './ui';

const formats = [{ value: 'pdf', label: 'PDF' }, { value: 'png', label: 'PNG' }, { value: 'jpeg', label: 'JPG' }] as const;
type ExportFormat = (typeof formats)[number]['value'];

function ExportDialog({ result, job, onJob, onClose, onConflict, watchError }: {
  result: Result; job: Job | null; onJob: (job: Job) => void; onClose: () => void; onConflict: () => void; watchError: string;
}) {
  const [year, setYear] = useState('');
  const [format, setFormat] = useState<ExportFormat>('pdf');
  const [title, setTitle] = useState(result.title);
  const [view, setView] = useState<'default' | 'rooms'>('default');
  const [requested, setRequested] = useState(job?.kind === 'export' && job.result_id === result.id && job.status === 'running' ? job.id : '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const exportJob = requested && job?.id === requested ? job : null;
  const running = exportJob?.status === 'running';
  const complete = exportJob?.status === 'complete';
  const failed = exportJob && !running && !complete;
  const unavailable = result.stale || job?.status === 'running';

  function handleError(error: unknown) {
    setError(errorText(error));
    if (error instanceof ApiError && error.status === 409) onConflict();
  }

  async function submit() {
    if (unavailable || busy || complete) return;
    setError('');
    setBusy(true);
    try {
      const next = await send<Job>('/jobs/export', {
        result_id: result.id, revision: result.revision, format, year: year ? Number(year) : null, title, view,
      });
      setRequested(next.id);
      onJob(next);
    } catch (error) {
      handleError(error);
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    if (!exportJob) return;
    setError('');
    setBusy(true);
    try {
      onJob(await send<Job>(`/jobs/${encodeURIComponent(exportJob.id)}/cancel`, {}));
    } catch (error) {
      handleError(error);
    } finally {
      setBusy(false);
    }
  }

  async function download() {
    if (!exportJob || !complete || result.stale) return;
    setBusy(true);
    setError('');
    try {
      const response = await fetch(`/api/jobs/${encodeURIComponent(exportJob.id)}/download`, { cache: 'no-store' });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new ApiError(response.status, data?.detail ?? 'تعذّر تنزيل الملف.');
      }
      const disposition = response.headers.get('Content-Disposition') ?? '';
      const utf = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
      const filename = utf ? decodeURIComponent(utf) : disposition.match(/filename="?([^";]+)/i)?.[1] ?? 'g6-timetable.' + format;
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
    } catch (error) {
      handleError(error);
    } finally {
      setBusy(false);
    }
  }

  return <Dialog title="تحميل الجدول" onClose={onClose} busy={busy}>
    <form onSubmit={event => { event.preventDefault(); void submit(); }}>
      <fieldset className="plain-fieldset download-fields" disabled={busy || running || complete || result.stale}>
        <Field label="السنوات المطلوبة">
          <select value={year} onChange={event => setYear(event.target.value)}>
            <option value="">كل السنوات</option>
            {years.map(year => <option key={year} value={year}>{yearLabels[year - 1]}</option>)}
          </select>
        </Field>
        <fieldset className="plain-fieldset format-group"><legend>اختر نوع الملف</legend>
          <Choices label="نوع الملف" items={formats} value={format} onChange={setFormat}/>
        </fieldset>
        <div className="fields two">
          <Field label="عنوان الجدول (اختياري)"><input maxLength={200} value={title} onChange={event => setTitle(event.target.value)}/></Field>
          <Field label="عرض الجدول"><select value={view} onChange={event => setView(event.target.value as typeof view)}>
            <option value="default">حسب السنة الدراسية</option>
            <option value="rooms">حسب القاعات</option>
          </select></Field>
        </div>
      </fieldset>
      <p className="muted">سيحتوي الملف على الجدول فقط.</p>
      {error && <Notice><p>{error}</p>
        {complete && <button type="button" onClick={() => { setRequested(''); setError(''); }}>إعداد ملف جديد</button>}
      </Notice>}
      {result.stale && <Notice tone="warning">تغيّرت البيانات. أعد إنشاء الجدول قبل التحميل.</Notice>}
      {running && <Notice tone="neutral">جارٍ إعداد ملف الجدول…</Notice>}
      {running && watchError && <Notice>{watchError}</Notice>}
      {complete && !result.stale && <Notice tone="success">الملف جاهز للتحميل.</Notice>}
      {failed && <Notice tone={exportJob.status === 'cancelled' ? 'neutral' : 'error'}>
        <p>{jobMessage(exportJob)}</p>{exportJob.message && <p><bdi>{exportJob.message}</bdi></p>}
      </Notice>}
      <div className="dialog-actions">
        {running ? <button type="button" disabled={busy} onClick={() => void cancel()}>إلغاء إعداد الملف</button>
          : complete ? <button type="button" className="primary" disabled={busy || result.stale} onClick={() => void download()}>
            {busy ? 'جارٍ التحميل…' : 'تحميل الملف'}</button>
          : <button className="primary" type="submit" disabled={unavailable || busy}>{busy ? 'جارٍ إرسال الطلب…' : failed ? 'إعادة المحاولة' : 'إعداد الملف'}</button>}
        <button type="button" disabled={busy} onClick={onClose}>{running || complete ? 'إغلاق' : 'إلغاء'}</button>
      </div>
    </form>
  </Dialog>;
}

export function Review({ id, state, job, onJob, onResult, onGenerate, watchError }: {
  id?: string; state: State; job: Job | null; onJob: (job: Job) => void;
  onResult: (result: Result) => void; onGenerate: (result: Result) => void; watchError: string;
}) {
  const [loaded, setLoaded] = useState<Result>();
  const [requestError, setError] = useState<{ id: string; text: string }>();
  const [refresh, setRefresh] = useState(0);
  const summary = state.results.find(result => result.id === id);
  const revision = summary?.revision;
  const stale = summary?.stale;

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    void api<Result>('/results/' + encodeURIComponent(id), { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) { setLoaded(result); setError(undefined); } })
      .catch(error => { if (!controller.signal.aborted) setError({ id, text: errorText(error) }); });
    return () => controller.abort();
  }, [id, revision, stale, refresh]);

  useEffect(() => {
    if (!id) return;
    const refreshVisible = () => { if (document.visibilityState === 'visible') setRefresh(value => value + 1); };
    document.addEventListener('visibilitychange', refreshVisible);
    return () => document.removeEventListener('visibilitychange', refreshVisible);
  }, [id]);

  if (!id) return <>
    <Title>راجع الجدول ثم حمّله</Title>
    <Empty heading="لم يُنشأ جدول بعد"><a className="button primary" href="#generate">إنشاء الجدول</a></Empty>
  </>;
  const changed = loaded?.id === id && summary?.stale && !loaded.stale;
  const result = loaded?.id === id ? (changed ? { ...loaded, stale: true } : loaded) : undefined;
  if (requestError?.id === id) return <>
    <Title>راجع الجدول ثم حمّله</Title>
    <Notice><p>{requestError.text}</p><div className="actions">
      <button type="button" onClick={() => setRefresh(value => value + 1)}>حاول مرة أخرى</button>
      <a className="button" href="#generate">رجوع لإنشاء الجدول</a>
    </div></Notice>
  </>;
  if (!result) return <><Title>راجع الجدول ثم حمّله</Title><Notice tone="neutral">جارٍ تحميل الجدول…</Notice></>;
  return <ReviewBody key={id} result={result} setup={state.setup} summaries={state.results}
    job={job} onJob={onJob} watchError={watchError} onGenerate={() => onGenerate(result)} onConflict={() => setRefresh(value => value + 1)}
    onCommit={next => { setLoaded(next); onResult(next); }}/>;
}

function ReviewBody({ result, setup, summaries, job, onJob, onCommit, onGenerate, onConflict, watchError }: {
  result: Result; setup: Setup; summaries: State['results']; job: Job | null; onJob: (job: Job) => void;
  onCommit: (result: Result) => void; onGenerate: () => void; onConflict: () => void; watchError: string;
}) {
  const [year, setYear] = useState(() => result.patterns[0]?.years[0] ?? 1);
  const [week, setWeek] = useState<WeekPattern>('all');
  const [selection, setSelection] = useState('');
  const [exportOpen, setExportOpen] = useState(false);
  const [feedback, setFeedback] = useState('');
  const labels = scheduleLabels(setup);
  const filtered = result.patterns.filter(pattern => week === 'all' || pattern.week_pattern === 'all' || pattern.week_pattern === week)
    .sort((a, b) => compareSlots(a.slot, b.slot));
  const visible = filtered.filter(pattern => pattern.years.includes(year));
  const selected = result.stale ? undefined : filtered.find(pattern => pattern.id === selection);
  const edit = () => {
    setFeedback('');
    setSelection(visible[0]?.id ?? filtered[0]?.id ?? '');
  };
  const staleMessage = 'تغيّرت بيانات الطلاب أو الإعدادات. أعد إنشاء الجدول قبل التعديل أو التحميل.';
  return <>
    <Title detail={<>{result.title && <><bdi>{result.title}</bdi> · </>}{terms[result.term]} · {modes[result.mode]}</>}>
      {selected ? 'راجع الجدول وعدّل ما تحتاجه' : 'راجع الجدول ثم حمّله'}
    </Title>
    {summaries.length > 1 && <Field label="الجدول المحفوظ" className="short-field saved-schedule">
      <select value={result.id} onChange={event => { window.location.hash = '#review/' + encodeURIComponent(event.target.value); }}>
        {!summaries.some(item => item.id === result.id) && <option value={result.id}>{terms[result.term]} · {modes[result.mode]}</option>}
        {summaries.map(item => <option key={item.id} value={item.id}>{terms[item.term]} · {modes[item.mode]}{item.stale && ' · يحتاج إلى تحديث'}</option>)}
      </select>
    </Field>}
    {result.stale && <Notice tone="warning"><p>{staleMessage}</p>
      <button type="button" onClick={onGenerate}>إعادة إنشاء الجدول</button></Notice>}
    {!selected && <YearChoices value={year} onChange={setYear}/>}
    {result.mode === 'teaching' && <div className="review-filter">
      <Field label="عرض الأسابيع">
        <select value={week} onChange={event => {
          const next = event.target.value as WeekPattern;
          if (selected && next !== 'all' && selected.week_pattern !== 'all' && selected.week_pattern !== next) {
            setSelection(result.patterns.find(pattern => pattern.week_pattern === 'all' || pattern.week_pattern === next)?.id ?? '');
          }
          setWeek(next);
        }}>{Object.entries(weekLabels).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
      </Field>
    </div>}
    {feedback && !result.stale && <Notice tone="success">{feedback}</Notice>}
    {selected ? <Editor key={`${result.revision}/${selected.id}`} result={result} selected={selected} allVisible={filtered} setup={setup} labels={labels}
      onSelect={pattern => {
        if (!filtered.some(item => item.id === pattern.id)) setWeek('all');
        setSelection(pattern.id);
        setFeedback('');
      }}
      onCommit={(next, message) => { setFeedback(message); onCommit(next); }} onConflict={onConflict}/>
      : <Timetable patterns={visible} labels={labels}/>}
    <footer className="page-actions between review-actions">
      <a className="button" href="#students">تعديل البيانات</a>
      <div className="actions">
        {selected ? <button type="button" onClick={() => setSelection('')}>العودة للعرض</button>
          : <button type="button" disabled={result.stale || !filtered.length} onClick={edit}>تعديل الجدول</button>}
        <button className="primary" type="button" disabled={result.stale} onClick={() => setExportOpen(true)}>تحميل الجدول</button>
      </div>
    </footer>
    {exportOpen && <ExportDialog key={result.revision} result={result} job={job} onJob={onJob} watchError={watchError} onClose={() => setExportOpen(false)} onConflict={onConflict}/>}
  </>;
}
