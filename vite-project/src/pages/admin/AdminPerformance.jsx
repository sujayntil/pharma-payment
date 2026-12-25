import { useEffect, useState } from 'react';
import { Alert, Badge, Paper, Stack, Table, Text } from '@mantine/core';
import { adminApi } from '../../api/adminApi';
import FilterBar from '../../components/filters/FilterBar';
import DateRangeFilter from '../../components/filters/DateRangeFilter';
import { describeRange, EMPTY_RANGE } from '../../components/filters/dateRanges';
import RowCard, { CardList } from '../../components/common/RowCard';
import { listPaperProps } from '../../components/common/listPaper';
import { useIsMobile } from '../../hooks/useIsMobile';
import { errorText, money } from '../../utils/formatters';
import { useAppRefresh } from '../../hooks/useAppRefresh';
import { useFirstInvoiceDate } from '../../hooks/useFirstInvoiceDate';
import TableScroll from '../../components/common/TableScroll';
import TitleBar, { MiniStat } from '../../components/common/TitleBar';
import StickyFilters from '../../components/common/StickyFilters';
import { nice } from '../../utils/displayName';
import LoadingRows from '../../components/common/LoadingRows';

// No sales yet means there is no rate to judge, so show a dash, not a red 0%.
// Someone who left keeps only paid bills, so 100% would mean nothing either.
const rateOf = (row) => (!row.left && Number(row.sales) > 0 ? Math.round(Number(row.collected) / Number(row.sales) * 100) : null);
const RateBadge = ({ rate }) => (rate == null
  ? <Text span c="dimmed" size="sm">—</Text>
  : <Badge color={rate >= 80 ? 'green' : rate >= 50 ? 'yellow' : 'red'}>{rate}%</Badge>);

export default function AdminPerformance() {
  const firstDate = useFirstInvoiceDate(); // month picker fades months before it
  const appRefresh = useAppRefresh(); // top-bar ⟳ / pull-to-refresh reloads this page in place
  const [rows, setRows] = useState([]); const [range, setRange] = useState(EMPTY_RANGE); const [loading, setLoading] = useState(true); const [error, setError] = useState('');
  const isMobile = useIsMobile();

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      setLoading(true); setError('');
      try {
        const result = await adminApi.getMrPerformance({ ...(range.from && { date_from: range.from }), ...(range.to && { date_to: range.to }) });
        if (active) setRows(result);
      } catch (err) { if (active) setError(errorText(err)); }
      finally { if (active) setLoading(false); }
    }, 0);
    return () => { active = false; clearTimeout(timer); };
  }, [range, appRefresh]);

  const rangeLabel = describeRange(range);
  // Laptop: title, MR count and the date filter stay pinned; the column names pin right under.
  return <Stack gap="md"><StickyFilters atTop enabled={!isMobile}><Stack gap="sm"><TitleBar title="MR performance"><MiniStat label="MRs" value={rows.length} /></TitleBar>
    <FilterBar chips={[rangeLabel && { key: 'range', label: `Invoice date: ${rangeLabel}`, onRemove: () => setRange(EMPTY_RANGE) }]} summary={rangeLabel ? null : 'Showing all time'}>
      <DateRangeFilter label="Invoice date" value={range} onChange={setRange} allLabel="All time" months firstDate={firstDate} quick={[]} />
    </FilterBar></Stack></StickyFilters>
    {error && <Alert color="red">{error}</Alert>}
    <Paper {...listPaperProps(isMobile)}>{loading && !rows.length ? <LoadingRows /> : !rows.length ? <Text c="dimmed" ta="center" py="xl">No performance records for this range.</Text> : isMobile ? <CardList>{rows.map((row) => (
      <RowCard
        key={row.mr_id}
        title={<>{nice(row.name)}{row.left && ' (left)'} <span title="Months fully cleared" style={{ fontSize: 13, fontWeight: 600, color: 'var(--app-sales-label)' }}>🏆 {row.trophies ?? 0}</span></>}
        amount={money(row.collected)}
        amountLabel="collected"
        amountColor="green"
        badges={<RateBadge rate={rateOf(row)} />}
        details={[{ label: 'Sales', value: money(row.sales) }, { label: 'Pending', value: <Text span c="red" size="sm">{money(row.pending)}</Text> }]}
      />
    ))}</CardList> : <TableScroll minWidth={640}><Table miw={640} striped verticalSpacing="sm"><Table.Thead><Table.Tr><Table.Th>Medical representative</Table.Th><Table.Th ta="right">Sales</Table.Th><Table.Th ta="right">Collected</Table.Th><Table.Th ta="right">Pending</Table.Th><Table.Th>Collection rate</Table.Th></Table.Tr></Table.Thead><Table.Tbody>{rows.map((row) => <Table.Tr key={row.mr_id}><Table.Td fw={600}>{nice(row.name)}{row.left && <Text span size="sm" c="dimmed"> (left)</Text>} <span title="Months fully cleared" style={{ fontSize: 13, color: 'var(--app-sales-label)' }}>🏆 {row.trophies ?? 0}</span></Table.Td><Table.Td ta="right">{money(row.sales)}</Table.Td><Table.Td ta="right" c="green" fw={700}>{money(row.collected)}</Table.Td><Table.Td ta="right" c="red">{money(row.pending)}</Table.Td><Table.Td><RateBadge rate={rateOf(row)} /></Table.Td></Table.Tr>)}</Table.Tbody></Table></TableScroll>}</Paper>
  </Stack>;
}
