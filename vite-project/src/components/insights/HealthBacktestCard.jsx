import { useEffect, useState } from 'react';
import { Alert, Badge, Button, Group, NumberInput, Paper, Progress, SegmentedControl, SimpleGrid, Stack, Table, Text } from '@mantine/core';
import { DatePickerInput } from '@mantine/dates';
import { IconCalendar, IconDownload, IconPlayerPlay, IconPlayerStop, IconSparkles } from '@tabler/icons-react';
import { insightsApi } from '../../api/insightsApi';
import { errorText, saveDownload, shortDate } from '../../utils/formatters';

const LIVE = ['running', 'stopping'];
const STATUS = {
  running: { label: 'Running', color: 'blue' },
  stopping: { label: 'Stopping', color: 'blue' },
  done: { label: 'Done', color: 'green' },
  stopped: { label: 'Stopped', color: 'gray' },
  capped: { label: 'Cost cap reached', color: 'orange' },
  failed: { label: 'Failed', color: 'red' },
};
const rupees = (v) => `₹${Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

/**
 * Admin › Insights: customer-health back-test (trial). Pick a past day; the
 * AI judges customers as they looked then, and the report compares that with
 * what really happened next (and with today's follow-up rules). Nothing
 * changes for customers or MRs. Runs on the server; this card starts it,
 * shows progress and the result, and downloads the Excel report.
 */
export default function HealthBacktestCard() {
  const [info, setInfo] = useState(null);
  const [asOf, setAsOf] = useState(null);
  const [scope, setScope] = useState('150');
  const [cap, setCap] = useState(100);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Fetch on open and whenever `tick` moves (after start / stop, and every 3 s while running).
  const [tick, setTick] = useState(0);
  const load = () => setTick((v) => v + 1);
  useEffect(() => {
    let alive = true;
    insightsApi.healthBacktests()
      .then((next) => { if (alive) { setInfo(next); setAsOf((current) => current || next.latest_as_of); } })
      .catch((err) => { if (alive) setError(errorText(err)); });
    return () => { alive = false; };
  }, [tick]);

  const latest = info?.runs?.[0];
  const live = latest && LIVE.includes(latest.status);
  useEffect(() => {
    if (!live) return undefined;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [live]);

  const start = async () => {
    setBusy(true); setError('');
    try {
      await insightsApi.startHealthBacktest({ as_of: asOf, sample: Number(scope), cap_inr: cap || 100 });
      load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const stop = async () => {
    try { await insightsApi.stopHealthBacktest(latest.id); load(); } catch (err) { setError(errorText(err)); }
  };
  const download = async (run) => {
    try { saveDownload(await insightsApi.exportHealthBacktest(run.id), `health-backtest-${run.as_of}.xlsx`); } catch (err) { setError(errorText(err)); }
  };

  return (
    <Paper withBorder radius="lg" p="md">
      <Stack gap="sm">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <div>
            <Group gap={8}><IconSparkles size={18} color="var(--mantine-color-violet-6)" /><Text fw={700} fz={15}>Customer health · AI back-test</Text><Badge size="sm" variant="light" color="violet">Trial · Admins only</Badge></Group>
            <Text size="xs" c="dimmed" mt={2}>See how the AI would have judged your customers on a past day, next to what really happened after it and today's follow-up rules. Nothing changes for customers or MRs.</Text>
          </div>
        </Group>

        {info && !info.ready && <Alert color="orange" variant="light">AI isn't set up yet: add <b>GEMINI_API_KEY</b> in Render › Environment, then refresh.</Alert>}
        {info?.ready && (
          <Text size="xs" c="dimmed">{info.stand_in ? 'Stand-in AI (local test mode).' : `AI: ${info.models.join(' → ')}`} · names, phones and GSTIN are never sent; only a customer code and the numbers.</Text>
        )}

        {!live && (
          <Group align="flex-end" gap="sm" wrap="wrap">
            <DatePickerInput label="As of" leftSection={<IconCalendar size={16} />} value={asOf} onChange={setAsOf} maxDate={info?.latest_as_of}
              valueFormat="D MMM YYYY" w={170} description="At least 60 days ago" allowDeselect={false} />
            <div>
              <Text size="sm" fw={500} mb={4}>Customers</Text>
              <SegmentedControl value={scope} onChange={setScope} data={[{ value: '150', label: 'Sample of 150' }, { value: '0', label: 'All active' }]} />
            </div>
            <NumberInput label="Cost cap" prefix="₹" value={cap} onChange={setCap} min={10} max={2000} step={50} w={110} />
            <Button leftSection={<IconPlayerPlay size={16} />} onClick={start} loading={busy} disabled={!info?.ready || !asOf}>Run back-test</Button>
          </Group>
        )}

        {live && (
          <Paper radius="md" p="sm" bg="var(--app-soft)">
            <Group justify="space-between" mb={6}>
              <Text size="sm" fw={600}>Reviewing customers as of {shortDate(latest.as_of)}…</Text>
              <Button size="xs" variant="default" leftSection={<IconPlayerStop size={14} />} onClick={stop} disabled={latest.status === 'stopping'}>Stop</Button>
            </Group>
            <Progress value={latest.total ? (100 * latest.done) / latest.total : 5} animated />
            <Text size="xs" c="dimmed" mt={6}>{latest.done} of {latest.total || '…'} customers · {rupees(latest.cost_inr)} so far (cap {rupees(latest.cap_inr)})</Text>
          </Paper>
        )}

        {latest && !live && latest.summary && <Result run={latest} onDownload={download} />}
        {latest && !live && !latest.summary && latest.error && <Alert color="red" variant="light">{latest.error}</Alert>}
        {error && <Alert color="red" variant="light">{error}</Alert>}

        {info?.runs?.length > 1 && (
          <Table verticalSpacing={6} fz="sm">
            <Table.Thead><Table.Tr><Table.Th>As of</Table.Th><Table.Th ta="right">Customers</Table.Th><Table.Th ta="right">AI caught</Table.Th><Table.Th ta="right">Old rules caught</Table.Th><Table.Th ta="right">Cost</Table.Th><Table.Th>Status</Table.Th><Table.Th /></Table.Tr></Table.Thead>
            <Table.Tbody>
              {info.runs.slice(1).map((run) => (
                <Table.Tr key={run.id}>
                  <Table.Td>{shortDate(run.as_of)}</Table.Td>
                  <Table.Td ta="right">{run.summary?.customers ?? run.done}</Table.Td>
                  <Table.Td ta="right">{run.summary ? `${run.summary.ai.caught} of ${run.summary.problems}` : '—'}</Table.Td>
                  <Table.Td ta="right">{run.summary ? `${run.summary.old.caught} of ${run.summary.problems}` : '—'}</Table.Td>
                  <Table.Td ta="right">{rupees(run.cost_inr)}</Table.Td>
                  <Table.Td><Badge size="sm" variant="light" color={STATUS[run.status]?.color}>{STATUS[run.status]?.label || run.status}</Badge></Table.Td>
                  <Table.Td ta="right">{run.summary && <Button size="compact-xs" variant="subtle" onClick={() => download(run)}>Excel</Button>}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Stack>
    </Paper>
  );
}

/** The latest finished run: what really happened, and how each method did. */
function Result({ run, onDownload }) {
  const s = run.summary;
  const kinds = s.problem_kinds || {};
  const pct = (v) => (v == null ? '—' : `${v}%`);
  return (
    <Stack gap="xs">
      <Group justify="space-between">
        <Text size="sm">As of <b>{shortDate(run.as_of)}</b> · {s.customers} customers · checked the next {run.window_days} days · <Badge size="sm" variant="light" color={STATUS[run.status]?.color}>{STATUS[run.status]?.label}</Badge></Text>
        <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} onClick={() => onDownload(run)}>Download report</Button>
      </Group>
      <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
        <Paper withBorder radius="md" p="sm">
          <Text size="xs" c="dimmed">Real problems after that day</Text>
          <Text fw={700} fz={22}>{s.problems}</Text>
          <Text size="xs" c="dimmed">Stopped {kinds.stopped || 0} · bought much less {kinds.slowed || 0} · overdue not cleared {kinds.still_overdue || 0}</Text>
        </Paper>
        <Paper withBorder radius="md" p="sm" style={{ borderColor: 'var(--mantine-color-violet-3)' }}>
          <Text size="xs" c="violet.7" fw={600}>AI health</Text>
          <Text fw={700} fz={22}>{s.ai.caught} <Text span size="sm" c="dimmed" fw={500}>of {s.problems} caught</Text></Text>
          <Text size="xs" c="dimmed">Catch rate {pct(s.ai.catch_rate)} · {s.ai.false_alarms} false alarms · right {pct(s.ai.precision)} of the time</Text>
        </Paper>
        <Paper withBorder radius="md" p="sm">
          <Text size="xs" c="dimmed" fw={600}>Today's rules</Text>
          <Text fw={700} fz={22}>{s.old.caught} <Text span size="sm" c="dimmed" fw={500}>of {s.problems} caught</Text></Text>
          <Text size="xs" c="dimmed">Catch rate {pct(s.old.catch_rate)} · {s.old.false_alarms} false alarms · right {pct(s.old.precision)} of the time</Text>
        </Paper>
      </SimpleGrid>
      <Text size="xs" c="dimmed">
        Cost {rupees(run.cost_inr)} · {Object.entries(run.models_used || {}).map(([m, n]) => `${m}: ${n}`).join(' · ')}
        {s.texts_replaced ? ` · ${s.texts_replaced} AI texts replaced by the number check` : ''}
        {s.floored ? ` · ${s.floored} bands raised by safety floors` : ''}
      </Text>
    </Stack>
  );
}
