import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Group, Modal, Radio, Select, Stack, Text } from '@mantine/core';
import { adminApi } from '../../api/adminApi';
import { errorText, money } from '../../utils/formatters';
import { mrPicks, OFFICE, OFFICE_LABEL } from '../../utils/mrs';
import LoadingRows from '../common/LoadingRows';

const plural = (count, word) => `${count} ${word}${Number(count) === 1 ? '' : 's'}`;

/**
 * Customers change hands. One box for all three cases:
 *  - leaving: a user who left (closes the account too)
 *  - from: everyone under one MR, or the office ({ id: 0 })
 *  - customers: just the ticked ones
 *
 * job: { leaving } | { from: { id, name } } | { customers: [...] }, null = closed.
 * onDone(message): after it is saved.
 */
export default function HandoverModal({ job, onClose, onDone }) {
  const [shown, setShown] = useState(job); // keeps the text while the box fades out
  if (job && job !== shown) setShown(job);
  const title = !shown ? '' : shown.leaving ? `Mark ${shown.leaving.name} as left`
    : shown.customers ? `Give ${plural(shown.customers.length, 'customer')} to an MR` : 'Give all to an MR';
  return (
    <Modal opened={Boolean(job)} onClose={onClose} title={title} centered>
      {shown && <HandoverForm key={title} job={shown} onClose={onClose} onDone={onDone} />}
    </Modal>
  );
}

function HandoverForm({ job, onClose, onDone }) {
  const { leaving, from, customers } = job;
  const isAdmin = leaving?.role === 'ADMIN'; // no customers to hand over
  const sourceId = leaving?.id ?? from?.id;
  const [users, setUsers] = useState(null);
  const [counts, setCounts] = useState(customers || isAdmin ? {} : null);
  const [to, setTo] = useState(null);
  const [bills, setBills] = useState('open');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const fail = (err) => { if (active) setError(errorText(err)); };
    adminApi.getUsers().then((list) => { if (active) setUsers(list); }).catch(fail);
    if (!customers && !isAdmin) adminApi.getHandover(sourceId).then((data) => { if (active) setCounts(data); }).catch(fail);
    return () => { active = false; };
  }, [customers, isAdmin, sourceId]);

  const options = useMemo(() => {
    const mrs = mrPicks(users).filter((option) => option.value !== String(sourceId));
    return sourceId === 0 ? mrs : [...mrs, { value: OFFICE, label: `${OFFICE_LABEL}, assign later` }];
  }, [users, sourceId]);

  if (!users || !counts) return error ? <Alert color="red">{error}</Alert> : <LoadingRows />;

  const count = customers ? customers.length : counts.customers || 0;
  const pickMr = !isAdmin && count > 0;
  const toOffice = to === OFFICE;
  const name = toOffice ? 'the office' : options.find((option) => option.value === to)?.label;
  const paidBills = (counts.bills || 0) - (counts.open_bills || 0);

  const save = async () => {
    if (pickMr && !to) { setError('Choose who takes the customers.'); return; }
    setBusy(true); setError('');
    const body = { to_mr_id: !to || toOffice ? null : Number(to), bills };
    try {
      const done = leaving
        ? await adminApi.markUserLeft(leaving.id, body)
        : await adminApi.handOver({ ...body, ...(customers ? { customer_ids: customers.map((customer) => customer.id) } : { from_mr_id: sourceId }) });
      const moved = done.customers ? `${plural(done.customers, 'customer')} moved to ${done.to || 'the office'}.` : '';
      onClose();
      onDone([leaving && `${leaving.name} is marked as left.`, moved].filter(Boolean).join(' ') || 'Nothing to move.');
    } catch (err) { setError(errorText(err)); setBusy(false); }
  };

  return (
    <Stack gap="md">
      {leaving && <Text size="sm" c="dimmed">Signed out on every device now, and can’t sign in again. Past bills and collections keep the name.</Text>}
      {pickMr && (
        <Select label={leaving ? `Give ${plural(count, 'customer')} to` : 'Give to'} placeholder="Choose an MR" data={options} value={to} allowDeselect={false}
          onChange={(value) => { setTo(value); setError(''); }} comboboxProps={{ zIndex: 400 }} />
      )}
      {pickMr && (
        <Radio.Group label="Which bills move" value={bills} onChange={setBills}>
          <Stack gap="sm" mt="xs">
            <Radio value="open" label="Only pending bills" description={customers
              ? 'Paid bills stay with the MR they are under now.'
              : `${plural(counts.open_bills, 'bill')} · ${money(counts.open_amount)} to collect. Paid bills stay as they are.`} />
            <Radio value="all" label="All bills" description={customers
              ? 'Paid ones too. Use this to correct a wrong MR.'
              : `Also ${plural(paidBills, 'paid bill')}. Past months will show under the new MR.`} />
          </Stack>
        </Radio.Group>
      )}
      {!isAdmin && !count && <Text size="sm">No customers to hand over.</Text>}
      {error && <Alert color="red">{error}</Alert>}
      <Group justify="end">
        <Button variant="default" onClick={onClose}>Cancel</Button>
        <Button color={leaving ? 'red' : undefined} loading={busy} disabled={!leaving && !count} onClick={save}>
          {leaving ? 'Mark as left' : name ? `Give to ${name}` : 'Give'}
        </Button>
      </Group>
    </Stack>
  );
}
