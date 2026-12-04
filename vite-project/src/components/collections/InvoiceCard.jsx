import { Button, Text } from '@mantine/core';
import { IconCash } from '@tabler/icons-react';
import SelectMark from '../common/SelectMark';
import { nice } from '../../utils/displayName';
import classes from './InvoiceCard.module.css';
import RowCard from '../common/RowCard';
import { money, shortDate } from '../../utils/formatters';
import { StatusCell } from './CollectionBadges';
import { recorderOf, useActorLabel } from './collectionUtils';
import InvoiceAge from './InvoiceAge';
import { useLongPress } from '../../hooks/useLongPress';

/**
 * The one short phone card for an invoice, three lines:
 *   invoice number · date · 19 days   pending amount (red) / bill amount (grey)
 *   customer · MR                     pending / paid
 *   status badges                 Recorded by <who>
 * The age shows only while something is pending (red once overdue: 30 days, 45 for distributors).
 * A paid invoice with no collection in the app (e.g. older data) leaves the
 * "who" line blank rather than saying "No collection yet".
 * Tapping it opens the invoice sheet (summary, Collect, history).
 *
 * invoice: any invoice-shaped row (invoice list, outstanding list, ledger).
 * actions: optional buttons shown at the bottom of the card (tapping them
 *          does not open the invoice sheet).
 * afterStatus: optional small controls shown right after the status badge.
 * onCollect: a small Collect button on the status line of a pending invoice
 *   (in place of "No collection yet"); who recorded moves next to the badge.
 * showMr: add the invoice's MR after the customer (Admin lists).
 * onSelect / selected / selecting: press and hold a pending invoice to start
 *   selecting (customer screen); while selecting, taps tick instead of opening.
 */
export default function InvoiceCard({ invoice, customerType, showCustomer = true, showMr = false, onOpen, actions, afterStatus, onSelect, selected = false, selecting = false, canTick, onCollect }) {
  const label = useActorLabel();
  const pending = Number(invoice.pending_amount || 0);
  const customer = invoice.customer_name ?? invoice.customer;
  const date = invoice.invoice_date ?? invoice.date;
  const recorder = recorderOf(invoice);
  const bill = invoice.total_amount ?? invoice.amount;
  const settled = pending <= 0;
  // Normally only pending invoices can be ticked; a list can allow more (Admin delete).
  const canSelect = Boolean(onSelect) && (canTick ? canTick(invoice) : !settled);
  const tap = selecting ? (canSelect ? () => onSelect(invoice) : undefined) : onOpen;
  const press = useLongPress(() => onSelect?.(invoice), tap, { enabled: canSelect && !selecting });
  return (
    <RowCard
      onClick={press.onClick}
      press={canSelect && !selecting ? press : undefined}
      // Selecting: same layout; a ticked card turns green with a ✓ on its left edge.
      highlight={selecting && selected ? 'var(--app-row-selected)' : undefined}
      borderColor={selecting && selected ? 'var(--app-select-line)' : undefined}
      marker={selecting && canSelect ? <SelectMark selected={selected} onToggle={() => onSelect(invoice)} label={invoice.invoice_number} /> : null}
      title={<>
        <span className="inv-no" style={{ whiteSpace: 'nowrap' }}>{invoice.invoice_number}</span>
        {date && (
          // The date never splits across lines: it stays whole beside the number.
          <Text span size="xs" c="dimmed" fw={400} ml={8} style={{ whiteSpace: 'nowrap' }}>
            {shortDate(date)}<InvoiceAge date={date} pending={pending} customerType={invoice.customer_type ?? customerType} />
          </Text>
        )}
      </>}
      subtitle={[showCustomer && (nice(customer) || '—'), showMr && (invoice.mr_name || 'Unassigned')].filter(Boolean).join(' · ') || null}
      amount={money(settled && bill != null ? bill : pending)}
      amountLabel={settled ? 'paid' : 'pending'}
      amountColor={settled ? 'dimmed' : 'red'}
      badges={<>
        <StatusCell row={invoice} />
        {afterStatus}
        {onCollect && !settled ? (
          <>
            {recorder && <Text size="xs" c="dimmed" style={{ minWidth: 0 }} truncate>by <Text span size="xs" fw={600} c="var(--mantine-color-text)">{label(recorder)}</Text></Text>}
            <Button size="compact-sm" variant="light" ml="auto" leftSection={<IconCash size={14} />} disabled={selecting} style={{ flexShrink: 0 }}
              onClick={(event) => { event.stopPropagation(); onCollect(invoice); }} onPointerDown={(event) => event.stopPropagation()}>Collect</Button>
          </>
        ) : (recorder || !settled) && (
          <Text size="xs" c="dimmed" ta="right" ml="auto" style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
            {recorder ? <>Recorded by <Text span size="xs" fw={600} c="var(--mantine-color-text)">{label(recorder)}</Text></> : 'No collection yet'}
          </Text>
        )}
      </>}
      // While selecting, Collect greys out in place (nothing moves); call / WhatsApp stay.
      actions={actions && <div data-selecting={selecting || undefined} className={classes.actionsWrap}>{actions}</div>}
    />
  );
}

