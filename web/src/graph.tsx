import { useState } from 'react';
import type { Partner, PartnerStatus, Pattern } from './model';
import { weekLabels, yearLabels } from './model';

const labels: Record<PartnerStatus, string> = {
  eligible: 'يمكن التبديل', blocked: 'يوجد تعارض', pinned: 'حصة مثبتة',
  unchanged: 'الموعد نفسه', unchecked: 'لم يُفحص',
};
const positions = [
  { x: 18, y: 17 }, { x: 47, y: 17 }, { x: 18, y: 50 },
  { x: 47, y: 50 }, { x: 18, y: 83 }, { x: 47, y: 83 },
];
const anchor = { x: 80, y: 50 };

export function PartnerGraph({ selected, partners, patterns, getName, getTime, onSelect, busy }: {
  selected: Pattern; partners: Partner[]; patterns: Map<string, Pattern>;
  getName: (pattern: Pattern) => string; getTime: (pattern: Pattern) => string;
  onSelect: (partner: Partner) => void; busy: boolean;
}) {
  const [page, setPage] = useState(0);
  const entries = partners.filter(partner => partner.id !== selected.id && patterns.has(partner.id));
  const visible = entries.slice(page * positions.length, (page + 1) * positions.length);
  return <div className="surface graph-panel">
    <div className="graph-canvas" aria-label="شبكة بدائل التبديل لنمط الحصة المحدّد">
      <svg className="graph-edges" aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
        {visible.map((partner, index) => <path key={partner.id} className={partner.status}
          d={`M ${anchor.x} ${anchor.y} C 59 ${anchor.y}, 61 ${positions[index].y}, ${positions[index].x} ${positions[index].y}`}/>)}
      </svg>
      <div className="graph-node selected" style={{ left: anchor.x + '%', top: anchor.y + '%' }}>
        <strong><bdi>{getName(selected)}</bdi></strong>
        <span>{getTime(selected)}</span><span>{weekLabels[selected.week_pattern]}</span>
        <span>الحصة المختارة</span>
      </div>
      {visible.map((partner, index) => {
        const pattern = patterns.get(partner.id)!;
        const position = positions[index];
        const description = <>
          <strong><bdi>{getName(pattern)}</bdi></strong>
          <span>{pattern.years.map(year => yearLabels[year - 1]).join('، ')}</span>
          <span>{getTime(pattern)}</span>
          <span className="node-status">{labels[partner.status]}</span>
          {partner.reasons[0] && <span className="node-reason"><bdi>{partner.reasons[0]}</bdi></span>}
        </>;
        const style = { left: position.x + '%', top: position.y + '%' };
        return partner.status === 'pinned'
          ? <div key={partner.id} className="graph-node pinned" style={style}>{description}</div>
          : <button key={partner.id} type="button" className={`graph-node ${partner.status}`} style={style}
            disabled={busy} onClick={() => onSelect(partner)}>{description}</button>;
      })}
    </div>
    {entries.length === 0 && <p className="muted">لا توجد حصص أخرى للاختيار.</p>}
    <ul className="graph-legend" aria-label="حالات بدائل التبديل">
      <li className="eligible">يمكن التبديل</li><li className="blocked">يوجد تعارض</li>
      <li>مثبتة أو بلا تغيير أو لم تُفحص</li>
    </ul>
    {entries.length > positions.length && <div className="actions between">
      <button type="button" disabled={!page} onClick={() => setPage(page - 1)}>البدائل السابقة</button>
      <span className="muted" role="status">{page + 1} / {Math.ceil(entries.length / positions.length)}</span>
      <button type="button" disabled={(page + 1) * positions.length >= entries.length} onClick={() => setPage(page + 1)}>البدائل التالية</button>
    </div>}
  </div>;
}
