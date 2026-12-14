import { useEffect, useRef, useState } from 'react';
import { Button, UnstyledButton } from '@mantine/core';
import { IconArrowRight, IconChevronDown, IconChevronLeft, IconChevronRight } from '@tabler/icons-react';
import { formatDateLocal } from '../../utils/formatters';
import { useAuth } from '../../hooks/useAppStore';
import css from './DatePanel.module.css';

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const WEEK = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
const QUARTERS = [['Q1', 'Apr–Jun', 3], ['Q2', 'Jul–Sep', 6], ['Q3', 'Oct–Dec', 9], ['Q4', 'Jan–Mar', 12]];

const D = (y, m, d) => new Date(y, m, d);
const parseDay = (s) => (s ? new Date(`${String(s).slice(0, 10)}T00:00:00`) : null);
const same = (a, b) => Boolean(a && b && a.getTime() === b.getTime());
const fyOf = (d) => (d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1);
const fyName = (y) => `FY ${y}–${String(y + 1).slice(2)}`;
const nice = (d) => `${d.getDate()} ${MON[d.getMonth()]} ${d.getFullYear()}`;
const p2 = (n) => String(n).padStart(2, '0');
const typedText = (d) => (d ? `${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()}` : '');

/** "1/4/26", "01-04-2026", "1.4.2026" → Date, or null. */
function parseTyped(text) {
  const parts = text.trim().split(/[/\-.\s]+/).map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  const [d, m, y0] = parts;
  const y = y0 < 100 ? 2000 + y0 : y0;
  const out = D(y, m - 1, d);
  return out.getDate() === d && out.getMonth() === m - 1 ? out : null;
}

/** Quick ranges for the side list (chips on phones). MRs get no quarter / FY. */
function buildPresets(today, allLabel, periods) {
  const t = today;
  const y = t.getFullYear(); const m = t.getMonth(); const fy = fyOf(t);
  const qStart = D(fy, 3 + Math.floor(((m - 3 + 12) % 12) / 3) * 3, 1);
  const quick = [
    { id: 'all', label: allLabel, from: null, to: null },
    { id: 'today', label: 'Today', from: t, to: t },
    { id: 'yesterday', label: 'Yesterday', from: D(y, m, t.getDate() - 1), to: D(y, m, t.getDate() - 1) },
    { id: '7d', label: 'Last 7 days', from: D(y, m, t.getDate() - 6), to: t },
    { id: '30d', label: 'Last 30 days', from: D(y, m, t.getDate() - 29), to: t },
  ];
  const period = [
    { id: 'month', label: 'This month', from: D(y, m, 1), to: t },
    { id: 'lastMonth', label: 'Last month', from: D(y, m - 1, 1), to: D(y, m, 0) },
    ...(periods ? [
      { id: 'quarter', label: 'This quarter', from: qStart, to: t },
      { id: 'fy', label: 'This FY', from: D(fy, 3, 1), to: t },
      { id: 'lastFy', label: 'Last FY', from: D(fy - 1, 3, 1), to: D(fy, 2, 31) },
    ] : []),
  ];
  return [...quick, ...period];
}

/**
 * The date picker panel (Option A): quick ranges on the side (chips on top
 * on phones), From / To boxes you can tap or type in, one month calendar.
 * The header zooms out: days → months of the FY (Apr–Mar, with Q1–Q4) →
 * financial years. Tapping a month / quarter / FY picks the whole of it;
 * a second tap makes a range. Quick ranges apply at once; the rest on Apply.
 *
 * value: { from, to } ('YYYY-MM-DD' or ''). firstDate: no dates before it.
 * onApply({ from, to }) — both '' = any date. compact: phone layout.
 */
export default function DatePanel({ value = {}, firstDate, allLabel = 'Any date', onApply, onCancel, applyText = 'Apply', compact = false }) {
  const periods = useAuth().role !== 'MR';
  const now = new Date();
  const today = D(now.getFullYear(), now.getMonth(), now.getDate());
  const minDay = parseDay(firstDate);
  const presets = buildPresets(today, allLabel, periods);
  const cap = (d) => (d > today ? today : d);

  const [from, setFrom] = useState(() => parseDay(value.from));
  const [to, setTo] = useState(() => parseDay(value.to));
  const startView = parseDay(value.to) || parseDay(value.from) || today;
  const [view, setView] = useState({ y: startView.getFullYear(), m: startView.getMonth() });
  const [fy, setFy] = useState(fyOf(startView));
  const [level, setLevel] = useState('d');
  const [anchor, setAnchor] = useState(null); // first tap of a month / FY range: { a, b }
  const [hover, setHover] = useState(null); // day under the mouse while picking an end date
  const [typed, setTyped] = useState({ from: null, to: null }); // text being typed
  const [error, setError] = useState('');
  // Phones: bring the chip in use into view (the row scrolls sideways).
  const chipRow = useRef(null);
  useEffect(() => { chipRow.current?.querySelector('[data-on]')?.scrollIntoView({ inline: 'center', block: 'nearest' }); }, []);

  const minFy = minDay ? fyOf(minDay) : fyOf(today) - 4;
  const minMonth = minDay ? minDay.getFullYear() * 12 + minDay.getMonth() : -Infinity;
  const curMonth = today.getFullYear() * 12 + today.getMonth();
  const viewMonth = view.y * 12 + view.m;

  const off = (a, b) => a > today || (minDay && b < minDay);
  const active = presets.find((p) => (p.from ? same(p.from, from) && same(p.to, to || from) : !from && !to));

  const applyRange = (a, b) => onApply(a ? { from: formatDateLocal(a), to: formatDateLocal(b || a) } : { from: '', to: '' });

  const pickDay = (d) => {
    setAnchor(null); setHover(null); setError('');
    if (!from || to) { setFrom(d); setTo(null); } else if (d < from) setFrom(d); else setTo(d);
  };
  const pickSpan = (a, b) => {
    setError('');
    const end = cap(b);
    if (!anchor) { setFrom(a); setTo(end); setAnchor({ a, b: end }); return; }
    if (a < anchor.a) { setFrom(a); setTo(anchor.b); } else { setFrom(anchor.a); setTo(end); }
    setAnchor(null);
  };

  // Shading: start, end and the days / months between.
  const endShown = to || (hover && from && hover > from ? hover : from);
  const marks = (a, b) => {
    if (!from) return {};
    return {
      'data-s': (a <= from && from <= b) || undefined,
      'data-e': (a <= endShown && endShown <= b) || undefined,
      'data-in': (a > from && b < endShown) || undefined,
    };
  };

  const cell = (key, label, a, b, onPick, isNow, isDay) => {
    const disabled = off(a, b);
    return (
      <UnstyledButton key={key} className={css.cell} disabled={disabled} data-off={disabled || undefined} data-now={isNow || undefined}
        {...marks(a, b)} onClick={() => onPick(a, b)}
        onMouseEnter={isDay && from && !to ? () => setHover(a) : undefined}>
        <span>{label}</span>
      </UnstyledButton>
    );
  };

  let header; let body; let canPrev = false; let canNext = false; let prev; let next;
  if (level === 'd') {
    header = `${LONG[view.m]} ${view.y}`;
    canPrev = viewMonth > minMonth; canNext = viewMonth < curMonth;
    prev = () => setView(({ y, m }) => (m === 0 ? { y: y - 1, m: 11 } : { y, m: m - 1 }));
    next = () => setView(({ y, m }) => (m === 11 ? { y: y + 1, m: 0 } : { y, m: m + 1 }));
    const lead = (D(view.y, view.m, 1).getDay() + 6) % 7;
    const count = D(view.y, view.m + 1, 0).getDate();
    body = (
      <div className={css.days} onMouseLeave={() => setHover(null)}>
        {WEEK.map((w, i) => <span key={`w${i}`} className={css.week}>{w}</span>)}
        {Array.from({ length: lead }, (_, i) => <span key={`b${i}`} />)}
        {Array.from({ length: count }, (_, i) => {
          const d = D(view.y, view.m, i + 1);
          return cell(i, i + 1, d, d, pickDay, same(d, today), true);
        })}
      </div>
    );
  } else if (level === 'm') {
    header = fyName(fy);
    canPrev = fy > minFy; canNext = fy < fyOf(today);
    prev = () => setFy(fy - 1); next = () => setFy(fy + 1);
    body = (
      <>
        <div className={css.months}>
          {Array.from({ length: 12 }, (_, k) => {
            const m = (k + 3) % 12; const y = k < 9 ? fy : fy + 1;
            return cell(`${y}-${m}`, MON[m], D(y, m, 1), D(y, m + 1, 0), pickSpan, y * 12 + m === curMonth);
          })}
        </div>
        {periods && (
          <div className={css.quarters}>
            {QUARTERS.map(([q, months, start]) => {
              const a = D(fy, start, 1); const b = cap(D(fy, start + 3, 0));
              const disabled = off(a, b);
              return (
                <UnstyledButton key={q} className={css.quarter} disabled={disabled} data-off={disabled || undefined}
                  data-on={(same(from, a) && same(to, b)) || undefined}
                  onClick={() => { setAnchor(null); setError(''); setFrom(a); setTo(b); }}>
                  <b>{q}</b> {months}
                </UnstyledButton>
              );
            })}
          </div>
        )}
      </>
    );
  } else {
    header = 'Financial years';
    const years = [];
    for (let y = fyOf(today); y >= minFy; y -= 1) years.push(y);
    body = (
      <div className={css.years}>
        {years.map((y) => cell(y, fyName(y), D(y, 3, 1), D(y + 1, 2, 31), pickSpan, y === fyOf(today)))}
      </div>
    );
  }

  const zoomOut = () => {
    setAnchor(null); setHover(null);
    if (level === 'd') { setFy(fyOf(D(view.y, view.m, 1))); setLevel('m'); } else if (level === 'm' && periods) setLevel('y');
    else setLevel('d');
  };

  // Typed dates: checked on Enter or when leaving the box.
  const commitTyped = (which) => {
    const text = typed[which];
    if (text === null) return;
    setTyped((s) => ({ ...s, [which]: null }));
    if (!text.trim()) { if (which === 'from') { setFrom(null); setTo(null); } else setTo(null); setError(''); return; }
    const d = parseTyped(text);
    if (!d) { setError('Use dd/mm/yyyy, like 01/04/2026'); return; }
    if (d > today) { setError("That date is in the future"); return; }
    if (minDay && d < minDay) { setError(`No bills before ${nice(minDay)}`); return; }
    if (which === 'to' && from && d < from) { setError('To must be on or after From'); return; }
    setError(''); setAnchor(null);
    if (which === 'from') { setFrom(d); if (to && to < d) setTo(null); } else { setTo(d); if (!from) setFrom(d); }
    setLevel('d'); setView({ y: d.getFullYear(), m: d.getMonth() });
  };
  const field = (which, label, date, act) => (
    <label className={css.field} data-act={act || undefined} data-bad={(error && typed[which] !== null) || undefined}>
      <small>{label}</small>
      <input value={typed[which] ?? typedText(date)} placeholder="dd/mm/yyyy" inputMode="numeric" aria-label={`${label} date`}
        onChange={(e) => { setError(''); setTyped((s) => ({ ...s, [which]: e.target.value })); }}
        onBlur={() => commitTyped(which)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); commitTyped(which); } }} />
    </label>
  );

  const days = from ? Math.round(((to || from) - from) / 864e5) + 1 : 0;
  const summary = !from ? (level === 'd' ? 'Pick a range, or tap a date' : level === 'm' ? 'Tap a month, or two for a range' : 'Tap a year, or two for a range')
    : !to ? 'Now tap the end date, or Apply for one day'
      : anchor ? 'Tap another to make a range, or Apply'
        : null;

  const presetList = (
    <div ref={chipRow} className={compact ? css.chips : css.side}>
      {presets.map((p, i) => (
        <UnstyledButton key={p.id} className={compact ? css.chip : css.preset} data-on={active?.id === p.id || undefined}
          data-gap={(!compact && i === 5) || undefined} onClick={() => applyRange(p.from, p.to)}>
          {p.label}
        </UnstyledButton>
      ))}
    </div>
  );

  return (
    <div className={css.panel} data-compact={compact || undefined}>
      {presetList}
      <div className={css.main}>
        <div className={css.fields}>
          {field('from', 'From', from, !from)}
          <IconArrowRight size={14} className={css.arrow} aria-hidden />
          {field('to', 'To', to, Boolean(from && !to))}
        </div>
        {error && <div className={css.error}>{error}</div>}
        <div className={css.nav}>
          <UnstyledButton className={css.navBtn} aria-label="Previous" disabled={!canPrev} data-hide={level === 'y' || undefined} onClick={prev}><IconChevronLeft size={16} /></UnstyledButton>
          <UnstyledButton className={css.header} onClick={zoomOut} aria-label={`${header}, change view`}>
            {header} <IconChevronDown size={14} />
          </UnstyledButton>
          <UnstyledButton className={css.navBtn} aria-label="Next" disabled={!canNext} data-hide={level === 'y' || undefined} onClick={next}><IconChevronRight size={16} /></UnstyledButton>
        </div>
        {body}
        <div className={css.foot}>
          <span className={css.summary}>
            {summary || <>{same(from, to) ? nice(from) : `${nice(from)} – ${nice(to)}`} <span className={css.pill}>{days} {days === 1 ? 'day' : 'days'}</span></>}
          </span>
          <div className={css.actions}>
            {onCancel && <Button size="xs" variant="subtle" color="gray" onClick={onCancel}>Cancel</Button>}
            <Button size="xs" variant="subtle" color="gray" onClick={() => { setFrom(null); setTo(null); setAnchor(null); setError(''); setTyped({ from: null, to: null }); }}>Clear</Button>
            <Button size="xs" onClick={() => applyRange(from, to || from)}>{applyText}</Button>
          </div>
        </div>
      </div>
    </div>
  );
}
