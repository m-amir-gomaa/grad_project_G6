import { useEffect, useId, useRef } from 'react';
import type { ReactNode } from 'react';
import { yearLabels } from './model';

export function Title({ children, detail }: { children: ReactNode; detail?: ReactNode }) {
  return <header className="page-title"><h1>{children}</h1>{detail && <p>{detail}</p>}</header>;
}

export function Notice({ children, tone = 'error', live = true }: {
  children: ReactNode; tone?: 'error' | 'warning' | 'success' | 'neutral'; live?: boolean;
}) {
  return <div className={`notice ${tone}`} role={live ? (tone === 'error' ? 'alert' : 'status') : undefined}>{children}</div>;
}

export function Field({ label, children, className = '' }: { label: ReactNode; children: ReactNode; className?: string }) {
  return <label className={`field ${className}`}><span>{label}</span>{children}</label>;
}

export function Choices<T extends string | number>({ label, items, value, onChange }: {
  label: string; items: readonly { value: T; label: ReactNode }[]; value: T; onChange: (value: T) => void;
}) {
  return <div className="choices" role="group" aria-label={label}>
    {items.map(item => <button type="button" key={item.value} aria-pressed={item.value === value}
      onClick={() => onChange(item.value)}>{item.label}</button>)}
  </div>;
}

export function YearChoices({ value, onChange, counts }: { value: number; onChange: (n: number) => void; counts?: number[] }) {
  return <Choices label="السنة الدراسية" value={value} onChange={onChange}
    items={yearLabels.map((label, i) => ({ value: i + 1, label: <>{label}{counts ? <span className="year-count"> · {counts[i]} {counts[i] === 1 ? 'طالب' : counts[i] > 2 && counts[i] < 11 ? 'طلاب' : 'طالب'}</span> : null}</> }))} />;
}

export function Dialog({ title, children, onClose, busy = false, className = '' }: {
  title: string; children: ReactNode; onClose: () => void; busy?: boolean; className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current!;
    const opener = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return <dialog ref={ref} aria-labelledby={titleId} className={className}
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <h2 id={titleId}>{title}</h2>
    {children}
  </dialog>;
}

export function Empty({ heading, detail, children }: { heading: string; detail?: ReactNode; children?: ReactNode }) {
  return <section className="surface empty"><h2>{heading}</h2>{detail && <p>{detail}</p>}{children}</section>;
}
