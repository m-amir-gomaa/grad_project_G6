import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import type { Job, Mode, Result, State, Term } from './model';
import { api, ApiError, errorText, send } from './model';
import { Generate } from './generate';
import { Review } from './review';
import { SetupScreen } from './setup';
import type { SetupFocus } from './setup';
import { Students } from './students';
import { Dialog, Notice, Title } from './ui';
import '../../design/tokens.css';
import './style.css';

type Route = { page: 'students' | 'generate' | 'review' | 'settings'; id?: string };
function getRoute(): Route {
  const [page, id] = window.location.hash.slice(1).split('/');
  if (page === 'generate' || page === 'settings') return { page };
  if (page === 'review') {
    try { return { page, id: id ? decodeURIComponent(id) : undefined }; }
    catch { return { page }; }
  }
  return { page: 'students' };
}

function App() {
  const [route, setRoute] = useState(getRoute);
  const [state, setState] = useState<State>();
  const [job, setJob] = useState<Job | null>(null);
  const [year, setYear] = useState(1);
  const [term, setTerm] = useState<Term>('first');
  const [mode, setMode] = useState<Mode>('teaching');
  const [setupFocus, setSetupFocus] = useState<SetupFocus>({ tab: 'courses', term: 'first' });
  const [returnPage, setReturnPage] = useState<'students' | 'generate'>('students');
  const [initialError, setInitialError] = useState('');
  const [initialRetry, setInitialRetry] = useState(0);
  const [jobError, setJobError] = useState('');
  const [jobStart, setJobStart] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [watchError, setWatchError] = useState('');
  const [watchRetry, setWatchRetry] = useState(0);
  const tracked = useRef<string | null>(null);
  const main = useRef<HTMLElement>(null);

  useEffect(() => {
    const onHash = () => setRoute(getRoute());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    window.scrollTo(0, 0);
    if (route.page !== 'settings') main.current?.focus({ preventScroll: true });
  }, [route]);

  useEffect(() => {
    const request = new AbortController();
    void api<State>('/state', { signal: request.signal }).then(next => {
      if (request.signal.aborted) return;
      setState(next);
      setJob(next.job);
      if (next.job?.status === 'running') tracked.current = next.job.id;
      setInitialError('');
    }).catch(error => {
      if (!request.signal.aborted) setInitialError(errorText(error));
    });
    return () => request.abort();
  }, [initialRetry]);

  const jobId = job?.id;
  const running = job?.status === 'running';
  useEffect(() => {
    if (!jobId || !running) return;
    const controller = new AbortController();
    let timer: number;
    let failures = 0;
    const poll = async () => {
      try {
        const next = await api<Job>('/jobs/' + encodeURIComponent(jobId), { signal: controller.signal });
        if (controller.signal.aborted) return;
        failures = 0;
        setWatchError('');
        if (next.status === 'running') {
          timer = window.setTimeout(poll, 650);
        } else {
          setJob(current => current?.id === jobId ? next : current);
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        setWatchError(errorText(error));
        failures++;
        timer = window.setTimeout(poll, Math.min(5000, failures * 1000));
      }
    };
    timer = window.setTimeout(poll, 300);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [jobId, running, watchRetry]);

  useEffect(() => {
    if (!job || job.status === 'running' || tracked.current !== job.id) return;
    tracked.current = null;
    const request = new AbortController();
    const update = async () => {
      if (job.status === 'complete' && job.kind === 'generate' && job.result_id) {
        window.location.hash = '#review/' + encodeURIComponent(job.result_id);
      }
      try {
        const next = await api<State>('/state', { signal: request.signal });
        if (!request.signal.aborted) setState(current => !current || next.revision >= current.revision ? next : current);
      } catch (error) {
        if (!request.signal.aborted) setJobError(errorText(error));
      }
    };
    void update();
    return () => request.abort();
  }, [job]);

  function acceptState(next: State) {
    setState(next);
    if (next.job?.status === 'running' && next.job.id !== job?.id) {
      tracked.current = next.job.id;
      setJob(next.job);
    }
  }

  function acceptJob(next: Job) {
    tracked.current = next.id;
    setJob(next);
  }

  function openSetup(focus: SetupFocus, back: 'students' | 'generate') {
    setSetupFocus(focus);
    setReturnPage(back);
    window.location.hash = '#settings';
  }

  async function launch() {
    if (!state || running || jobStart) return;
    setJobStart(true);
    setJobError('');
    setWatchError('');
    try {
      acceptJob(await send<Job>('/jobs/generate', { term, mode, revision: state.revision }));
    } catch (error) {
      setJobError(errorText(error));
      if (error instanceof ApiError && error.status === 409) {
        const current = await api<State>('/state').catch(() => undefined);
        if (current) acceptState(current);
      }
    } finally {
      setJobStart(false);
    }
  }

  async function cancel() {
    if (!jobId) return;
    setCancelBusy(true);
    setWatchError('');
    try {
      const next = await send<Job>('/jobs/' + encodeURIComponent(jobId) + '/cancel', {});
      setJob(current => current?.id === jobId ? next : current);
    } catch (error) {
      setWatchError(errorText(error));
    } finally {
      setCancelBusy(false);
    }
  }

  function reflectResult(result: Result) {
    setState(current => current && ({
      ...current, results: current.results.map(item => item.id === result.id
        ? { id: result.id, term: result.term, mode: result.mode, revision: result.revision, stale: result.stale } : item),
    }));
  }

  function chooseTerm(next: Term) {
    setTerm(next);
    if (job?.kind === 'generate' && !running) setJob(null);
    setJobError('');
  }

  function chooseMode(next: Mode) {
    setMode(next);
    if (job?.kind === 'generate' && !running) setJob(null);
    setJobError('');
  }

  const defaultResult = state?.results.at(-1)?.id;
  const generating = job?.kind === 'generate' && running;
  const initialLoading = !state && !initialError;
  const headerLink = route.page === 'settings' ? '#' + returnPage : '#settings';
  return <>
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); main.current?.focus(); }}>انتقل إلى المحتوى</a>
    <header className="topbar">
      <div className="shell topbar-inner">
        <a className="brand" href="#students">جدول</a>
        <a className={`header-link ${route.page === 'settings' ? 'return-link' : ''}`} href={headerLink} onClick={event => {
          if (route.page !== 'settings') {
            event.preventDefault();
            openSetup({ tab: 'courses', term }, route.page === 'generate' ? 'generate' : 'students');
          }
        }}>{route.page === 'settings' ? returnPage === 'generate' ? 'العودة لإنشاء الجدول' : 'العودة للطلاب' : 'الإعدادات'}</a>
      </div>
    </header>
    <main ref={main} id="main-content" tabIndex={-1} className={`shell content route-${route.page}`}>
      {route.page !== 'settings' && <nav aria-label="خطوات إعداد الجدول">
        <ol className="steps">
          <li><a href="#students" aria-current={route.page === 'students' ? 'step' : undefined}><span>1</span> الطلاب</a></li>
          <li><a href="#generate" aria-current={route.page === 'generate' ? 'step' : undefined}><span>2</span> إنشاء الجدول</a></li>
          <li>{defaultResult || route.page === 'review'
            ? <a href="#review" aria-current={route.page === 'review' ? 'step' : undefined}><span>3</span> تعديل وتحميل</a>
            : <span><span>3</span> تعديل وتحميل</span>}</li>
        </ol>
      </nav>}
      {initialLoading && <><Title>جدول</Title><Notice tone="neutral">جارٍ تحميل البيانات…</Notice></>}
      {initialError && <Notice><p>{initialError}</p><button type="button" onClick={() => {
        setInitialError('');
        setInitialRetry(value => value + 1);
      }}>حاول مرة أخرى</button></Notice>}
      {state && route.page === 'students' && <Students state={state} onState={acceptState} year={year} onYear={setYear}/>}
      {state && route.page === 'settings' && <SetupScreen state={state} focus={setupFocus} onSave={next => {
        acceptState(next);
        window.location.hash = '#' + returnPage;
      }}/>}
      {state && route.page === 'generate' && <Generate state={state} term={term} mode={mode} setTerm={chooseTerm} setMode={chooseMode}
        job={job?.kind === 'generate' ? job : null} busy={Boolean(running || jobStart)} feedback={jobError || undefined}
        onStart={() => void launch()} onSetup={focus => openSetup(focus, 'generate')}/>}
      {state && route.page === 'review' && <Review id={route.id ?? defaultResult} state={state} job={job} onJob={acceptJob}
        onResult={reflectResult} watchError={watchError} onGenerate={result => {
          chooseTerm(result.term);
          chooseMode(result.mode);
          window.location.hash = '#generate';
        }}/>}
    </main>
    {generating && <Dialog title="جارٍ إنشاء الجدول…" onClose={() => void cancel()} busy={cancelBusy} className="running-dialog">
      <p className="muted" role="status">جارٍ ترتيب مواعيد السنوات الأربع والتحقق من التداخل.</p>
      {watchError && <Notice><p>{watchError}</p><button type="button" onClick={() => setWatchRetry(value => value + 1)}>إعادة التحقق</button></Notice>}
      <div className="dialog-actions center"><button type="button" disabled={cancelBusy} onClick={() => void cancel()}>
        {cancelBusy ? 'جارٍ الإلغاء…' : 'إلغاء'}
      </button></div>
    </Dialog>}
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
