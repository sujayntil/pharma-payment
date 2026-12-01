import { useState } from 'react';
import { Alert, Button, Group, Modal, Paper, Stack, Text, TextInput } from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import { notifications } from '@mantine/notifications';
import { IconCalendar } from '@tabler/icons-react';
import { adminApi } from '../../api/adminApi';
import { useBackClose } from '../../hooks/useBackClose';
import { errorText, formatDateLocal, money, shortDate } from '../../utils/formatters';

/**
 * Admin only: move a collection to the day it really happened (a cheque
 * received yesterday, entered today). Any day from the bill date up to today,
 * with a reason. Amount, mode and who collected stay; the time of day stays.
 * A "Collect from customer" payment (several bills) moves together. Shown in
 * the invoice history and the Audit log. The server refuses MRs.
 *
 * payment: { payment_id, amount, mode, payment_date, invoice_number,
 *            customer_name, collected_by, invoice_date?, batch_id? }
 */
export default function ChangeDateModal({ payment, onClose, onSaved }) {
  useBackClose(!!payment, onClose);
  return (
    <Modal opened={!!payment} onClose={onClose} title={`Change collection date · ${payment?.invoice_number || ''}`} centered zIndex={250}>
      {payment && <ChangeDateForm key={payment.payment_id} payment={payment} onClose={onClose} onSaved={onSaved} />}
    </Modal>
  );
}

/** The day a stored timestamp falls on in India ('YYYY-MM-DD'). */
const dayOf = (value) => (value ? formatDateLocal(new Date(value)) : null);

function ChangeDateForm({ payment, onClose, onSaved }) {
  const current = dayOf(payment.payment_date);
  const today = formatDateLocal(new Date());
  const [day, setDay] = useState(current);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const ready = day && day !== current && reason.trim().length >= 3;

  const save = async () => {
    setBusy(true); setError('');
    try {
      const result = await adminApi.changePaymentDate(payment.payment_id, { payment_date: day, reason: reason.trim() });
      notifications.show({ color: 'green', message: `Date changed to ${shortDate(day)}${result.moved > 1 ? ` · ${result.moved} bills moved together` : ''}` });
      onSaved?.();
      onClose();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack gap="md">
      {/* What is being moved: amount, mode and who collected stay. */}
      <Paper withBorder radius="md" p="sm" bg="var(--app-soft)">
        <Group justify="space-between" wrap="nowrap">
          <div style={{ minWidth: 0 }}>
            <Text fw={700} size="lg">{money(payment.amount)}{payment.mode ? <Text span c="dimmed" fw={400} size="sm"> · {payment.mode}</Text> : null}</Text>
            <Text size="xs" c="dimmed" truncate>{[payment.customer_name, payment.collected_by && `by ${payment.collected_by}`].filter(Boolean).join(' · ')}</Text>
          </div>
          <Text size="xs" c="dimmed" ta="right" style={{ flexShrink: 0 }}>Now: <b style={{ color: 'var(--mantine-color-text)' }}>{current ? shortDate(current) : '—'}</b></Text>
        </Group>
      </Paper>
      <DatePickerInput
        label="New date"
        leftSection={<IconCalendar size={16} />}
        value={day}
        onChange={(v) => { setDay(v); setError(''); }}
        maxDate={today}
        minDate={payment.invoice_date ? String(payment.invoice_date).slice(0, 10) : undefined}
        valueFormat="D MMM YYYY"
        popoverProps={{ zIndex: 300 }}
        allowDeselect={false}
      />
      <TextInput label="Reason" required placeholder="Cheque received a day earlier" maxLength={200}
        value={reason} onChange={(e) => { setReason(e.currentTarget.value); setError(''); }} />
      {payment.batch_id && <Text size="xs" c="orange.8">Paid together with other bills in one collection: they move to this date too.</Text>}
      <Text size="xs" c="dimmed">From the bill date up to today. Only the date changes; the change and reason show in the invoice history and Audit log.</Text>
      {error && <Alert color="red" variant="light">{error}</Alert>}
      <Group justify="flex-end" gap="xs">
        <Button variant="default" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={save} loading={busy} disabled={!ready}>Save date</Button>
      </Group>
    </Stack>
  );
}
