import { useState } from 'react';
import { Drawer, Group, Menu, Modal, Tooltip, UnstyledButton } from '@mantine/core';
import { IconBook2, IconChartPie } from '@tabler/icons-react';
import ContactActions from '../customers/ContactActions';
import ShowMore from './ShowMore';
import { lakh } from './insightsFormat';
import { useIsMobile } from '../../hooks/useIsMobile';
import css from './CustomersToWatch.module.css';
import MoreButton from '../common/MoreButton';
import { nice } from '../../utils/displayName';

/**
 * Insights > Customers to watch: two lists only.
 *  - Not ordering: each customer against their own ordering rhythm
 *    (blue = due now, amber = late). Order rhythm strip; tap it for every order.
 *  - Overdue: money past the credit period, with a credit bar.
 * Rules: backend app/customer_health.py (follow_ups).
 */
const DAY = 86400000;
const toDay = (iso) => new Date(`${iso}T00:00:00`).getTime();
const short = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const STRIP_ORDERS = 6;
const TAGS = { stopped: 'Stopped', small: 'Small buyer', one: 'One order' };
/** Colour of a reason: due (blue), late (amber), overdue (red), Others (grey). */
const stageOf = (why) => (why.kind === 'overdue' ? 'overdue' : why.kind === 'other' ? 'other' : why.stage);

/** Last 6 orders, the expected date and today on one line. */
function RhythmStrip({ why, onOpen }) {
  const today = todayIso();
  const shown = why.history.slice(-STRIP_ORDERS);
  const start = toDay(shown[0]?.date || why.last_order);
  const end = toDay(today);
  const at = (iso) => (end > start ? ((toDay(iso) - start) / (end - start)) * 92 + 4 : 50);
  const exp = why.expected ? Math.min(at(why.expected), at(today)) : null;
  return (
    <UnstyledButton className={css.strip} data-stage={stageOf(why)} aria-label="See every order"
      onClick={(e) => { e.stopPropagation(); onOpen(); }} onKeyDown={(e) => e.stopPropagation()}>
      <span className={css.track}>
        <i className={css.line} />
        {exp !== null && <i className={css.gap} style={{ left: `${exp}%`, width: `${at(today) - exp}%` }} />}
        {exp !== null && <i className={css.exp} style={{ left: `${exp}%` }} />}
        {shown.map((o) => <i key={o.date} className={css.dot} data-small={o.small || undefined} title={`${short(o.date)} · ${lakh(o.amount)}${o.small ? ' · small top-up' : ''}`} style={{ left: `${at(o.date)}%` }} />)}
        <i className={css.today} style={{ left: `${at(today)}%` }} />
      </span>
      <span className={css.meta}>{why.expected ? `Last ${short(why.last_order)} · expected ${short(why.expected)} · ${why.orders} orders` : `One order · ${short(why.last_order)}`}</span>
    </UnstyledButton>
  );
}

/** Credit days in grey, days past credit in red (oldest unpaid bill). */
function CreditBar({ why }) {
  const total = why.credit_days + why.days_past;
  return (
    <Tooltip withArrow openDelay={250} multiline maw={260}
      label={`Oldest unpaid bill is ${why.bill_age} days old. Credit was ${why.credit_days} days, so it is ${why.days_past} days past credit · ${why.bills} ${why.bills === 1 ? 'bill' : 'bills'} overdue.`}>
    <div className={css.credit}>
      <span className={css.bar}>
        <i style={{ width: `${(why.credit_days / total) * 100}%` }} />
        <i className={css.past} style={{ width: `${(why.days_past / total) * 100}%` }} />
      </span>
      <span className={css.meta}>{why.credit_days} days' credit · then {why.days_past} days late</span>
    </div>
    </Tooltip>
  );
}

/** Every order in the last 6 months: dot size = amount, hollow = small top-up.
 *  Fixed room per day (scrolls sideways, opens at today), so even 2-day gaps show. */
const PX_DAY = 6;
const PAD = 24;
const stageText = (why) => (!why.expected ? `${why.days_since} days ago` : why.tag === 'stopped' ? `Stopped · ${why.days_since} days` : why.stage === 'late' ? `${why.days_late} days late` : why.days_late === 0 ? 'Due today' : `Due ${why.days_late} days ago`);

/** Usual gap · usual order · now: in the popup's title row on laptop, on top of the sheet on phone. */
function DetailStats({ why }) {
  return (
    <div className={css.stats}>
      {why.gap
        ? <div><span>{why.within ? 'Usually within' : why.few ? 'Judged on' : 'Usually every'}</span><b>{why.within ? `${why.within} days` : why.few ? `${why.gap} days` : `~${why.gap} days`}</b></div>
        : <div><span>Orders</span><b>1</b></div>}
      <div><span>{why.gap ? 'Usual order' : 'Order'}</span><b>{lakh(why.usual_bill)}</b></div>
      <div><span>Now</span><b data-stage={stageOf(why)}>{stageText(why)}</b></div>
    </div>
  );
}

function RhythmDetail({ why, compact = false }) {
  const today = todayIso();
  const orders = why.history;
  const start = toDay(orders[0]?.date || why.last_order);
  const end = toDay(today);
  const width = Math.round((end - start) / DAY) * PX_DAY + PAD * 2;
  // Positions in % of the line's own width: stretches to fill a wide box, scrolls when longer.
  const at = (iso) => ((PAD + Math.round((toDay(iso) - start) / DAY) * PX_DAY) / width) * 100;
  const biggest = Math.max(...orders.map((o) => o.amount), 1);
  const size = (o) => (o.small ? 8 : 9 + Math.sqrt(o.amount / biggest) * 9);
  const exp = why.expected ? Math.min(at(why.expected), at(today)) : null;
  const lastAt = at(why.last_order);
  // Gap labels between neighbouring orders, where there is room for the text.
  const gaps = orders.slice(1).map((o, k) => ({ mid: (at(o.date) + at(orders[k].date)) / 2, room: at(o.date) - at(orders[k].date), days: Math.round((toDay(o.date) - toDay(orders[k].date)) / DAY) }));
  const months = [];
  for (let d = new Date(start); d.getTime() <= end; d = new Date(d.getFullYear(), d.getMonth() + 1, 1)) {
    const first = new Date(d.getFullYear(), d.getMonth(), 1).getTime();
    const left = ((first >= start ? PAD + Math.round((first - start) / DAY) * PX_DAY : PAD) / width) * 100;
    if (first >= start && at(today) - left > (40 / width) * 100) months.push({ left, label: d.toLocaleDateString('en-IN', { month: 'short' }) });
  }
  const scroller = (el) => { if (el) el.scrollLeft = el.scrollWidth; };
  const list = [...orders].reverse();
  const pct = (v) => `${v}%`;
  return (
    <div>
      {compact && <DetailStats why={why} />}
      <div className={css.scroll} ref={scroller}>
        <div className={css.big} data-stage={stageOf(why)} style={{ width: `max(100%, ${width}px)` }}>
          <i className={css.line} />
          {exp !== null && <i className={css.gap} style={{ left: pct(exp), width: pct(at(today) - exp) }} />}
          {exp !== null && <i className={css.exp} style={{ left: pct(exp) }} />}
          {orders.map((o) => <i key={o.date} className={css.dot} data-small={o.small || undefined} title={`${short(o.date)} · ${lakh(o.amount)}`} style={{ left: pct(at(o.date)), width: size(o), height: size(o) }} />)}
          <i className={css.today} style={{ left: pct(at(today)) }} />
          {gaps.map((g, k) => g.room >= (24 / width) * 100 && <span key={k} className={css.gapLbl} style={{ left: pct(g.mid) }}>{g.days}d</span>)}
          <span className={css.gapLbl} style={{ left: pct((at(today) + lastAt) / 2) }}>{why.days_since}d</span>
          {exp !== null && why.days_late > 0 && <span className={css.lateLbl} style={{ left: pct((at(today) + exp) / 2) }}>{why.days_late}d late</span>}
          {months.map((m) => <span key={m.left} className={css.month} style={{ left: pct(m.left) }}>{m.label}</span>)}
          <span className={css.month} style={{ left: pct(at(today)) }}>Today</span>
        </div>
      </div>
      <div className={css.legend}>
        <span><i className={css.ldot} />Order (size = amount)</span>
        <span><i className={css.ldot} data-small />Small top-up, not counted</span>
      </div>
      <div className={css.orders}>
        {list.map((o, k) => {
          const prev = list[k + 1];
          const gap = prev ? Math.round((toDay(o.date) - toDay(prev.date)) / DAY) : null;
          return (
            <div key={o.date} className={css.oRow} data-small={o.small || undefined}>
              <span>{short(o.date)}</span>
              <span className={css.muted}>{o.small ? (compact ? 'Top-up' : 'Small top-up') : gap === null ? (compact ? 'First' : 'First shown') : compact ? `${gap}d` : `${gap} ${gap === 1 ? 'day' : 'days'}`}</span>
              <span>{lakh(o.amount)}</span>
            </div>
          );
        })}
      </div>
      {why.few && why.expected && <div className={css.note}>Few orders so far: judged on their longest gap (at least 14 days).</div>}
    </div>
  );
}

function Why({ why }) {
  return (
    <div className={css.why}>
      <div className={css.w1}><i className={css.wdot} data-stage={stageOf(why)} />{why.text}
        {why.tag && <span className={css.tag}>{TAGS[why.tag]}</span>}
        {why.few && !why.tag && <span className={css.tag}>Few orders</span>}
      </div>
      <div className={css.w2}>{why.sub}</div>
    </div>
  );
}

function Stake({ row }) {
  return (
    <span className={css.stake}>
      {row.overdue > 0 && <span><b className={css.red}>{lakh(row.overdue)}</b><small>overdue</small></span>}
      {row.reasons.some((x) => x.kind === 'quiet') && <span><b>{lakh(row.usual_month)}</b><small>usual / month</small></span>}
      {row.reasons.filter((x) => x.kind === 'other').map((x) => <span key="o"><b>{lakh(x.amount)}</b><small>{x.unit}</small></span>)}
    </span>
  );
}

export default function CustomersToWatch({ data, listKey, onCustomer, onOpenCustomer, empty }) {
  const isMobile = useIsMobile();
  const [kind, setKind] = useState('all');
  const [detail, setDetail] = useState(null);
  const fu = data.follow_up;
  const others = fu.others || [];
  const rows = kind === 'other' ? others : fu.rows.filter((r) => kind === 'all' || r.reasons.some((x) => x.kind === kind));
  const chips = [['all', 'All', fu.rows.length], ['quiet', 'Not ordering', fu.counts.quiet], ['overdue', 'Overdue', fu.counts.overdue], ['other', 'Others', others.length]];

  const render = (c) => {
    const reasons = kind === 'all' ? c.reasons : c.reasons.filter((x) => x.kind === kind);
    const quiet = reasons.find((x) => x.kind === 'quiet' || x.kind === 'other');
    const overdue = reasons.find((x) => x.kind === 'overdue');
    const openIt = () => onCustomer(c);
    const who = [c.type, c.mr].filter(Boolean).join(' · ');
    const visual = (
      <div className={css.visual}>
        {quiet && <RhythmStrip why={quiet} onOpen={() => setDetail({ row: c, why: quiet })} />}
        {overdue && <CreditBar why={overdue} />}
      </div>
    );
    const actions = (
      <Group gap={2} wrap="nowrap" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
        <ContactActions size="sm" name={nice(c.name)} phone={c.phone} alternatePhone={c.alternate_phone} whatsappOn={c.whatsapp_on} />
        <Menu position="bottom-end" shadow="md" withinPortal>
          <Menu.Target><MoreButton aria-label={`More actions for ${nice(c.name)}`} iconSize={16} /></Menu.Target>
          <Menu.Dropdown>
            <Menu.Item leftSection={<IconChartPie size={15} />} onClick={openIt}>Customer insights</Menu.Item>
            {onOpenCustomer && <Menu.Item leftSection={<IconBook2 size={15} />} onClick={() => onOpenCustomer({ id: c.customer_id, name: c.name })}>Open ledger</Menu.Item>}
          </Menu.Dropdown>
        </Menu>
      </Group>
    );
    const whys = reasons.map((x) => <Why key={x.kind} why={x} />);
    const keyProps = { role: 'button', tabIndex: 0, onClick: openIt, onKeyDown: (e) => { if (e.key === 'Enter') openIt(); } };
    if (isMobile) {
      return (
        <div key={c.customer_id} className={css.card} {...keyProps}>
          <Group justify="space-between" wrap="nowrap" gap={8} align="flex-start">
            <div style={{ minWidth: 0 }}><div className={css.nm}>{nice(c.name)}</div><div className={css.sub}>{who}</div></div>
            <Stake row={{ ...c, reasons }} />
          </Group>
          <div className={css.cardWhy}>{whys}</div>
          <Group justify="space-between" wrap="nowrap" gap={6} align="flex-end">
            <div style={{ flex: 1, minWidth: 0 }}>{visual}</div>
            {actions}
          </Group>
        </div>
      );
    }
    return (
      <div key={c.customer_id} className={css.row} {...keyProps}>
        <span style={{ minWidth: 0 }}><div className={css.nm}>{nice(c.name)}</div><div className={css.sub}>{who}</div></span>
        <span style={{ minWidth: 0 }} className={css.whys}>{whys}</span>
        {visual}
        <Stake row={{ ...c, reasons }} />
        {actions}
      </div>
    );
  };

  const title = detail && `${detail.row.name}`;
  const body = detail && <RhythmDetail why={detail.why} compact={isMobile} />;
  return (
    <>
      <div className={css.top}>
        <div className={css.chips}>
          {chips.map(([k, text, count]) => (
            <UnstyledButton key={k} className={css.chip} data-on={kind === k || undefined} onClick={() => setKind(k)}>
              {k !== 'all' && <i className={css.wdot} data-stage={k === 'quiet' ? 'late' : k} />}{text} <b>{count}</b>
            </UnstyledButton>
          ))}
        </div>
        <div className={css.totals}>
          <div><span>Not ordering / month</span><b>{lakh(fu.totals.quiet_month)}</b></div>
          <div><span>Overdue</span><b className={css.red}>{lakh(fu.totals.overdue)}</b></div>
        </div>
      </div>
      {!isMobile && rows.length > 0 && (
        <div className={`${css.row} ${css.head}`}><span>Customer</span><span>Why</span><span>Order rhythm / credit</span><span className={css.num}>At stake</span><span /></div>
      )}
      <ShowMore key={`${listKey}-${kind}`} items={rows} initial={8} render={render} />
      {!rows.length && empty('Nobody needs a follow-up right now 🎉')}
      {rows.length > 0 && (
        <div className={css.key}>
          <span><i className={css.wdot} data-stage="due" />Due now</span>
          <span><i className={css.wdot} data-stage="late" />Late</span>
          <span><i className={css.wdot} data-stage="overdue" />Overdue</span>
          <span><i className={css.wdot} data-stage="other" />Others</span>
          <span className={css.muted}>Tap the rhythm line to see every order</span>
        </div>
      )}
      {isMobile ? (
        <Drawer opened={Boolean(detail)} onClose={() => setDetail(null)} position="bottom" radius="lg" size="auto" styles={{ content: { height: 'auto', maxHeight: '92dvh', flex: '0 0 auto', width: '100%' } }} title={<b>{title}</b>}>
          {body}
        </Drawer>
      ) : (
        <Modal opened={Boolean(detail)} onClose={() => setDetail(null)} size="min(980px, 94vw)" centered
          title={detail && <div className={css.detailHead}><div><b>{title}</b><div className={css.sub}>Order rhythm · last 6 months</div></div><DetailStats why={detail.why} /></div>}>
          {body}
        </Modal>
      )}
    </>
  );
}
