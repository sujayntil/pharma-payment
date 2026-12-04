import { useEffect, useState } from 'react';
import { Loader, Text, UnstyledButton } from '@mantine/core';
import { IconCircleCheck, IconTrendingDown } from '@tabler/icons-react';
import { mrApi } from '../../api/mrApi';
import ContactActions from '../customers/ContactActions';
import { useAppRefresh } from '../../hooks/useAppRefresh';
import { money } from '../../utils/formatters';
import css from './AttentionCard.module.css';
import { nice } from '../../utils/displayName';

const SHOW = 5;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
// Overdue days are always red, as on invoice cards: every row here is past its credit period.

const initials = (name) => (name || '?').replace(/^(dr|m\/s)\.?\s+/i, '').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

/** Last 6 months of buying: grey = before, blue = the last 2 (the drop). */
function Spark({ months }) {
  const max = Math.max(...months, 1);
  const now = new Date();
  const label = months.map((v, i) => `${MONTHS[(now.getMonth() - 5 + i + 12) % 12]} ${money(v)}`).join(', ');
  return (
    <svg className={css.spark} width="54" height="26" viewBox="0 0 54 26" role="img" aria-label={`Last 6 months: ${label}`}>
      {months.map((v, i) => {
        const h = Math.max(2, Math.round((v / max) * 24));
        return <rect key={i} x={i * 9} y={26 - h} width="6" height={h} rx="1.5" className={i >= 4 ? css.barNow : css.barBefore} />;
      })}
    </svg>
  );
}

function Row({ name, tone, sub, amount, contact, aside, onOpen }) {
  return (
    <div className={css.row}>
      <UnstyledButton className={css.rowMain} onClick={onOpen} aria-label={`Open ${name}`}>
        <span className={css.avatar} data-tone={tone}>{initials(name)}</span>
        <span className={css.text}>
          <span className={css.name}>{name}</span>
          <span className={css.sub}>{sub}</span>
        </span>
        {aside}
        {amount != null && <span className={css.amount}>{money(amount)}</span>}
      </UnstyledButton>
      <ContactActions {...contact} name={name} size="md" />
    </div>
  );
}

/**
 * MR Home: who needs a call. Two halves of one switch:
 *   Overdue: own customers with bills past their credit, biggest first.
 *   Losing:  own customers who stopped ordering or buy much less than usual.
 * Five rows each, "See all" for the rest. A name opens the customer's panel.
 */
export default function AttentionCard({ onOpenCustomer }) {
  const { refreshKey } = useAppRefresh();
  const [data, setData] = useState({ key: null, overdue: null, losing: null });
  const [tab, setTab] = useState('overdue');
  const [all, setAll] = useState(false);

  useEffect(() => {
    let live = true;
    Promise.all([mrApi.getOverdueAlerts().catch(() => []), mrApi.getLosingCustomers().catch(() => [])])
      .then(([overdue, losing]) => live && setData({ key: refreshKey, overdue, losing }));
    return () => { live = false; };
  }, [refreshKey]);

  const { overdue, losing } = data;
  const loading = overdue === null;
  const owed = (overdue || []).reduce((s, r) => s + (r.overdue_amount || 0), 0);
  // Nobody losing: the Losing half reads "All clear" and can't be picked.
  const noLosing = losing !== null && !losing.length;
  const view = noLosing ? 'overdue' : tab;
  const rows = view === 'overdue' ? overdue || [] : losing || [];
  const shown = all ? rows : rows.slice(0, SHOW);
  const pick = (next) => { setTab(next); setAll(false); };
  const open = (r) => onOpenCustomer?.({ id: r.customer_id, name: r.customer });
  const contact = (r) => ({ phone: r.phone, alternatePhone: r.alternate_phone, whatsappOn: r.whatsapp_on });

  return (
    <section className={css.card} aria-label="Needs your attention">
      <div className={css.head}>
        <span className={css.title}>Needs your attention</span>
        <span className={css.muted}>Today</span>
      </div>

      <div className={css.seg} role="tablist" aria-label="Show">
        <UnstyledButton role="tab" aria-selected={view === 'overdue'} className={css.tile} data-on={view === 'overdue' || undefined} onClick={() => pick('overdue')}>
          {!loading && !overdue.length ? (
            <>
              <span className={css.tileLabel} data-tone="green">Overdue</span>
              <span className={css.tileValue} data-tone="green"><IconCircleCheck size={20} /> All clear</span>
              <span className={css.muted}>No late bills</span>
            </>
          ) : (
            <>
              <span className={css.tileLabel} data-tone="red">Overdue <i className={css.dot} /></span>
              <span className={css.tileValue}>{loading ? '…' : money(owed)}</span>
              <span className={css.sev} aria-hidden="true">{owed > 0 && <i style={{ flex: 1 }} data-tone="red" />}</span>
              <span className={css.muted}>{loading ? ' ' : plural(overdue.length, 'customer')}</span>
            </>
          )}
        </UnstyledButton>
        <UnstyledButton role="tab" aria-selected={view === 'losing'} className={css.tile} data-on={view === 'losing' || undefined} disabled={noLosing} onClick={() => pick('losing')}>
          {noLosing ? (
            <>
              <span className={css.tileLabel} data-tone="green">Losing</span>
              <span className={css.tileValue} data-tone="green"><IconCircleCheck size={20} /> All clear</span>
              <span className={css.sev} aria-hidden="true" />
              <span className={css.muted}>All buying as usual</span>
            </>
          ) : (
            <>
              <span className={css.tileLabel} data-tone="blue">Losing <IconTrendingDown size={15} /></span>
              <span className={css.tileValue}>{losing === null ? '…' : losing.length}</span>
              <span className={css.sev} aria-hidden="true" />
              <span className={css.muted}>{losing === null ? ' ' : view === 'losing' ? 'Listed below' : 'Tap to see who'}</span>
            </>
          )}
        </UnstyledButton>
      </div>

      <div className={css.list} role="tabpanel">
        {loading ? <div className={css.empty}><Loader size="sm" /></div> : !rows.length ? (
          <Text className={css.empty}>{view === 'overdue' ? 'No overdue bills. Nice work.' : 'Everyone is buying as usual.'}</Text>
        ) : shown.map((r) => (view === 'overdue' ? (
          <Row key={r.customer_id} name={nice(r.customer)} tone="red" onOpen={() => open(r)} contact={contact(r)}
            sub={<><b data-tone="red">{plural(r.days_overdue, 'day')}</b> · {plural(r.invoice_count, 'bill')}</>}
            amount={r.overdue_amount} />
        ) : (
          <Row key={r.customer_id} name={nice(r.customer)} tone="blue" onOpen={() => open(r)} contact={contact(r)}
            sub={r.reason} aside={<Spark months={r.months} />} />
        )))}
        {rows.length > SHOW && (
          <UnstyledButton className={css.more} onClick={() => setAll((v) => !v)}>{all ? 'Show less' : `See all ${rows.length}`}</UnstyledButton>
        )}
      </div>
    </section>
  );
}
