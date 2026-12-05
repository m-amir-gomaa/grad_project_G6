import { useEffect, useRef, useState } from 'react';
import type { ImportPreview, State } from './model';
import { errorText, send, yearLabels, years } from './model';
import { Dialog, Empty, Field, Notice, Title, YearChoices } from './ui';

type Props = { state: State; onState: (state: State) => void };
type StudentDialog = 'add' | 'csv' | 'delete' | null;

export function Students({ state, onState, year, onYear }: Props & {
  year: number; onYear: (year: number) => void;
}) {
  const [dialog, setDialog] = useState<StudentDialog>(null);
  const [deleting, setDeleting] = useState<{ id: string; number: number }>();
  const [demoBusy, setDemoBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ message: string; error?: boolean }>();
  const [removeBusy, setRemoveBusy] = useState(false);
  const count = [0, 0, 0, 0];
  const students = state.students.filter(student => {
    count[student.year - 1]++;
    return student.year === year;
  });
  const names = new Map(state.setup.courses.map(course => [course.id, course.name]));
  const haveCourses = state.setup.courses.length > 0;
  const emptyWorkspace = state.revision === 0 && !state.students.length && !state.setup.courses.length && !state.setup.professors.length &&
    !state.setup.rooms.length && !state.setup.title && !state.results.length &&
    Object.values(state.setup.calendars).every(cal => !cal.start_date && !cal.end_date &&
      !cal.weeks.length && !cal.hours.length && !cal.windows.length && !cal.closed_dates.length);
  const close = () => setDialog(null);
  function finish(next: State, message: string) {
    onState(next);
    setFeedback({ message });
    close();
  }

  async function seed() {
    setFeedback(undefined);
    setDemoBusy(true);
    try {
      finish(await send<State>('/demo', { revision: state.revision }), 'تمت إضافة بيانات المثال التجريبي.');
    } catch (error) {
      setFeedback({ message: errorText(error), error: true });
    } finally {
      setDemoBusy(false);
    }
  }

  async function remove() {
    if (!deleting) return;
    setRemoveBusy(true);
    setFeedback(undefined);
    try {
      const next = await send<State>(`/students/${encodeURIComponent(deleting.id)}?revision=${state.revision}`, null, 'DELETE');
      finish(next, 'حُذف سجل الطالب.');
    } catch (error) {
      setFeedback({ message: errorText(error), error: true });
      close();
    } finally {
      setRemoveBusy(false);
    }
  }

  const actions = <div className="actions">
    <button type="button" disabled={!haveCourses} onClick={() => { setFeedback(undefined); setDialog('add'); }}>إضافة طالب</button>
    <button type="button" disabled={!haveCourses} onClick={() => { setFeedback(undefined); setDialog('csv'); }}>رفع ملف <bdi>CSV</bdi></button>
  </div>;
  return <>
    <Title detail="اختر السنة، ثم أضف طالباً أو ارفع ملف CSV.">أضف الطلاب</Title>
    <YearChoices value={year} onChange={next => { onYear(next); setFeedback(undefined); }} counts={years.map(item => count[item - 1])}/>
    {feedback && <Notice tone={feedback.error ? 'error' : 'success'}>{feedback.message}</Notice>}
    {students.length === 0 ? <Empty
      heading="لم تضف طلاباً لهذه السنة بعد"
      detail={haveCourses ? 'كل ما تحتاجه هو المواد المسجلة لكل طالب.' : 'أضف المواد في الإعدادات أولاً.'}>
      {haveCourses ? actions : <div className="actions">
        <a className="button" href="#settings">إعداد المواد</a>
        {emptyWorkspace && <button type="button" disabled={demoBusy} onClick={() => void seed()}>
          {demoBusy ? 'جارٍ إضافة البيانات…' : 'تحميل مثال ببيانات تجريبية'}
        </button>}
      </div>}
    </Empty> : <>
      {actions}
      <div className="table-surface">
        <table>
          <thead><tr><th scope="col">الطالب</th><th scope="col">المواد المسجلة</th><th scope="col">الإجراء</th></tr></thead>
          <tbody>{students.map((student, index) => <tr key={student.id}>
            <th scope="row">طالب {index + 1}</th>
            <td>{student.courses.map((id, index) => <span key={id}>{index > 0 && '، '}<bdi>{names.get(id) ?? id}</bdi></span>)}</td>
            <td className="action-cell"><button type="button" className="text-button danger" aria-label={`حذف الطالب ${index + 1}`}
              onClick={() => { setDeleting({ id: student.id, number: index + 1 }); setDialog('delete'); }}>حذف</button></td>
          </tr>)}</tbody>
        </table>
      </div>
    </>}
    <footer className="page-actions end">
      {state.students.length > 0 ? <a className="button primary" href="#generate">التالي</a> : <button className="primary" disabled>التالي</button>}
    </footer>
    {dialog === 'add' && <AddStudent state={state} year={year} onClose={close} onSave={finish}/>}
    {dialog === 'csv' && <CsvDialog state={state} year={year} onClose={close} onSave={finish}/>}
    {dialog === 'delete' && deleting && <Dialog title={`حذف الطالب ${deleting.number}`} onClose={close} busy={removeBusy}>
      <p>سيُحذف سجل المواد لهذا الطالب من {yearLabels[year - 1]}.</p>
      <div className="dialog-actions">
        <button type="button" className="primary" disabled={removeBusy} onClick={() => void remove()}>{removeBusy ? 'جارٍ الحذف…' : 'حذف الطالب'}</button>
        <button type="button" disabled={removeBusy} onClick={close}>إلغاء</button>
      </div>
    </Dialog>}
  </>;
}

type DialogProps = { state: State; year: number; onClose: () => void; onSave: (state: State, message: string) => void };

function AddStudent({ state, year, onClose, onSave }: DialogProps) {
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function save() {
    setBusy(true);
    setError('');
    try {
      onSave(await send<State>('/students', { year, courses: selected, revision: state.revision }), 'تم حفظ الطالب.');
    } catch (error) {
      setError(errorText(error));
    } finally {
      setBusy(false);
    }
  }
  return <Dialog title={`إضافة طالب · ${yearLabels[year - 1]}`} onClose={onClose} busy={busy}>
    <p className="muted">حدد المواد المسجلة لهذا الطالب فقط.</p>
    <form onSubmit={event => { event.preventDefault(); void save(); }}>
      <fieldset className="plain-fieldset" disabled={busy}>
        <div className="check-list">
          {state.setup.courses.map(course => <label key={course.id}>
            <input type="checkbox" checked={selected.includes(course.id)} onChange={event => {
              setSelected(event.target.checked ? [...selected, course.id] : selected.filter(id => id !== course.id));
            }}/>
            <bdi>{course.name}</bdi><bdi className="reference" dir="ltr">{course.id}</bdi>
          </label>)}
        </div>
        {error && <Notice>{error}</Notice>}
        <div className="dialog-actions">
          <button type="submit" className="primary" disabled={!selected.length}>{busy ? 'جارٍ الحفظ…' : 'حفظ الطالب'}</button>
          <button type="button" onClick={onClose}>إلغاء</button>
        </div>
      </fieldset>
    </form>
  </Dialog>;
}

function csvError(message: string) {
  const translations: Record<string, string> = {
    "Use the single-column header 'courses'.": 'استخدم العمود الوحيد courses في رأس الملف.',
    'Enter one field of course references per row.': 'أدخل حقلاً واحداً لرموز المواد في كل صف.',
    'Enter at least one course reference and fill every slot.': 'أدخل رمز مادة واحداً على الأقل وتأكد من عدم وجود رموز فارغة.',
    'A row repeats a course reference.': 'رمز مادة مكرر في هذا الصف.',
    'The CSV quoting or field length is invalid.': 'تحقق من علامات الاقتباس أو طول الحقل.',
    'The file contains no student rows.': 'الملف لا يحتوي على صفوف طلاب.',
  };
  if (message.startsWith('Unknown course references: ')) return 'رموز مواد غير مسجلة: ' + message.slice('Unknown course references: '.length);
  return translations[message] ?? message;
}

function CsvDialog({ state, year, onClose, onSave }: DialogProps) {
  const [file, setFile] = useState<{ name: string; csv: string }>();
  const [preview, setPreview] = useState<ImportPreview>();
  const [previewing, setPreviewing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function choose(selected?: File) {
    request.current?.abort();
    setFile(undefined);
    setError('');
    setPreview(undefined);
    setConfirmed(false);
    setPreviewing(Boolean(selected));
    if (!selected) return;
    const controller = new AbortController();
    request.current = controller;
    try {
      const bytes = await selected.arrayBuffer();
      if (controller.signal.aborted) return;
      let csv: string;
      try {
        csv = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
      } catch {
        setError('احفظ الملف بترميز UTF-8 ثم اختره مرة أخرى.');
        return;
      }
      setFile({ name: selected.name, csv });
      setPreview(await send<ImportPreview>('/import/preview', { year, csv, revision: state.revision }, 'POST', controller.signal));
    } catch (error) {
      if (!controller.signal.aborted) setError(errorText(error));
    } finally {
      if (!controller.signal.aborted) setPreviewing(false);
    }
  }

  async function importStudents() {
    if (!file || !preview || preview.errors.length || !preview.count || (preview.duplicate && !confirmed)) return;
    setSaving(true);
    setError('');
    try {
      const next = await send<State>('/import', { year, csv: file.csv, revision: state.revision, confirm_duplicate: confirmed });
      onSave(next, `تمت إضافة ${preview.count} من سجلات الطلاب.`);
    } catch (error) {
      setError(errorText(error));
    } finally {
      setSaving(false);
    }
  }

  const sample = file && preview && preview.errors.length === 0
    ? file.csv.split(/\r?\n/).slice(1, 6).filter(Boolean) : [];
  return <Dialog title="إضافة طلاب من ملف" onClose={onClose} busy={saving}>
    <p className="muted">{yearLabels[year - 1]} · كل صف في الملف يمثل طالباً واحداً.</p>
    <form onSubmit={event => { event.preventDefault(); void importStudents(); }}>
      <fieldset className="plain-fieldset" disabled={saving}>
        <Field label="ملف CSV"><input type="file" accept=".csv,text/csv" onChange={event => void choose(event.target.files?.[0])}/></Field>
        <a className="text-link" href="/api/import/template" download>تحميل قالب <bdi>CSV</bdi></a>
        {previewing && <Notice tone="neutral">جارٍ فحص الملف…</Notice>}
        {error && <Notice>{error}</Notice>}
        {preview && preview.errors.length > 0 && <div className="table-surface">
          <table>
            <caption>صحّح هذه الصفوف ثم اختر الملف مجدداً.</caption>
            <thead><tr><th scope="col">الصف</th><th scope="col">الخطأ</th></tr></thead>
            <tbody>{preview.errors.map(({ row, message }, i) => <tr key={i}><td>{row}</td><td><bdi>{csvError(message)}</bdi></td></tr>)}</tbody>
          </table>
        </div>}
        {preview && preview.errors.length === 0 && <>
          {sample.length > 0 && <div className="table-surface">
            <table><caption>معاينة <bdi dir="ltr">{file?.name}</bdi></caption>
              <thead><tr><th scope="col">الصف</th><th scope="col">المواد</th></tr></thead>
              <tbody>{sample.map((value, i) => <tr key={i}><td>{i + 2}</td><td><bdi dir="ltr">{value.replace(/^"|"$/g, '')}</bdi></td></tr>)}</tbody>
            </table>
          </div>}
          <p className="muted">ستُضاف {preview.count} من سجلات الطلاب إلى {yearLabels[year - 1]}.</p>
          {preview.duplicate && <Notice tone="warning">
            <label className="check-line"><input type="checkbox" checked={confirmed}
              onChange={event => setConfirmed(event.target.checked)}/> سبق استيراد هذا الملف. أريد إضافته مرة أخرى.</label>
          </Notice>}
        </>}
        <div className="dialog-actions">
          <button type="submit" className="primary" disabled={!preview?.count || previewing || Boolean(preview.errors.length) || (preview.duplicate && !confirmed)}>
            {saving ? 'جارٍ الإضافة…' : 'إضافة الطلاب'}
          </button>
          <button type="button" onClick={onClose}>إلغاء</button>
        </div>
      </fieldset>
    </form>
  </Dialog>;
}
