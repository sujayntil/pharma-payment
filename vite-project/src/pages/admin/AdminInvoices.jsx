import { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, Button, Group, Menu, Modal, NumberInput, Paper, SegmentedControl, Select, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { /* IconArrowBackUp, IconDots, IconHistory, */ IconArrowsSort, IconCash, IconCategory, IconCircleCheck, IconEdit, IconEye, IconPlus, IconTrash, IconUser } from '@tabler/icons-react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { invoicesApi } from '../../api/invoicesApi';
import { adminApi } from '../../api/adminApi';
import ListPagination from '../../components/common/ListPagination';
import { usePageSize } from '../../hooks/usePageSize';
import { CardList } from '../../components/common/RowCard';
import { listPaperProps, reloadingStyle } from '../../components/common/listPaper';
import { useIsMobile } from '../../hooks/useIsMobile';
import { useSidePanelSpace } from '../../hooks/useSidePanelSpace';
import { TYPE_GROUPS, listLabel } from '../../utils/customerTypes';
import OverdueFilter from '../../components/filters/OverdueFilter';
import { dueLabel, dueParams } from '../../components/filters/dueFilter';
import FilterBar, { FilterChecks, FilterSelect } from '../../components/filters/FilterBar';
import DateRangeFilter from '../../components/filters/DateRangeFilter';
// Replaced by the Pending / Paid / All tabs + "Show only" below:
// import StatusTabs from '../../components/filters/StatusTabs';
import { describeRange, EMPTY_RANGE } from '../../components/filters/dateRanges';
import RecordCollectionModal from '../../components/collections/RecordCollectionModal';
// Disabled: Mark unpaid (use Reverse payment per collection). Re-enable if needed:
// import MarkUnpaidModal from '../../components/collections/MarkUnpaidModal';
import InvoiceHistory from '../../components/collections/InvoiceHistory';
import InvoiceCard from '../../components/collections/InvoiceCard';
import { deleteWithUndo } from '../../components/collections/deleteWithUndo';
import DeleteInvoicesModal from '../../components/collections/DeleteInvoicesModal';
import CustomerCollectModal from '../../components/collections/CustomerCollectModal';
import MultiCollectModal from '../../components/collections/MultiCollectModal';
import { TickAllCell, TickCell, TickedBar } from '../../components/collections/InvoiceTicks';
import { groupByCustomer, useInvoiceTicks } from '../../hooks/useInvoiceTicks';
import ContactActions from '../../components/customers/ContactActions';
import { PAYMENT_MODES } from '../../components/collections/collectionUtils';
import { RecordedBy, StatusCell } from '../../components/collections/CollectionBadges';
import { downloadErrorText, errorText, money, saveDownload, shortDate } from '../../utils/formatters';
import { useAppRefresh } from '../../hooks/useAppRefresh';
import EmptyResults from '../../components/common/EmptyResults';
import { notifications } from '@mantine/notifications';
import ManualInvoiceModal from './ManualInvoiceModal';
import { useFirstInvoiceDate } from '../../hooks/useFirstInvoiceDate';
import TableScroll from '../../components/common/TableScroll';
import StickyFilters from '../../components/common/StickyFilters';
import TitleBar, { MiniStat } from '../../components/common/TitleBar';
import ExportMenu from '../../components/common/ExportMenu';
import { useRememberedState } from '../../hooks/useRememberedState';
import { offerUndo } from '../../utils/undo';
import MoreButton from '../../components/common/MoreButton';
import CustomerHoverCard from '../../components/customers/CustomerHoverCard';
import { nice } from '../../utils/displayName';
import LoadingRows from '../../components/common/LoadingRows';

/*
 * Admin Invoices. Same pattern as the MR Invoices screen:
 *   Pending / Paid / All tabs (+ "Show only", labelled after the tab),
 *   MR, invoice date and sort filters, all applied by the server.
 * Rows show one action (Record). Clicking a row opens the invoice panel with
 * the summary, Collect, history and a "⋯" menu for Edit / Delete.
 */
const TABS = [{ value: 'pending', label: 'Pending' }, { value: 'paid', label: 'Paid' }, { value: 'all', label: 'All' }];
const ONLY_OPTIONS = {
  pending: [{ value: 'UNPAID', label: 'Unpaid' }, { value: 'PARTIAL', label: 'Part paid' }, { value: 'REVERSED', label: 'Reversed' }],
  paid: [],
  all: [{ value: 'UNPAID', label: 'Unpaid' }, { value: 'PARTIAL', label: 'Part paid' }, { value: 'PAID', label: 'Paid' }, { value: 'REVERSED', label: 'Reversed' }],
};
const ONLY_PLACEHOLDER = { pending: 'All pending', paid: 'All paid', all: 'All invoices' };
const SORTS = [{ value: 'newest', label: 'Newest invoice first' }, { value: 'oldest', label: 'Oldest invoice first' }, { value: 'amount', label: 'Highest pending first' }];
// sort '' = the tab's default: Pending oldest first, Paid / All newest first.
const ANY = () => true;
const BLANK = { mrId: '', customerType: '', only: '', due: '', overdueDays: '', range: EMPTY_RANGE, sort: '' };
// Same groups as Insights and the Dashboard.

function tabParams(tab, only) {
  if (tab === 'paid') return { status: 'PAID' };
  if (tab === 'pending') return { pending_only: true, ...(only && { status: only }) };
  return only ? { status: only } : {};
}

export default function AdminInvoices() {
  const firstDate = useFirstInvoiceDate(); // month picker fades months before it
  const appRefresh = useAppRefresh(); // top-bar ⟳ / pull-to-refresh reloads this page in place
  const [invoices, setInvoices] = useState([]); const [total, setTotal] = useState(0); const [pendingTotal, setPendingTotal] = useState(0); const [mrs, setMrs] = useState([]);
  // From the Dashboard search's "See all in Invoices": that text, across all invoices.
  const [fromSearch] = useState(() => window.history.state?.usr?.search || '');
  // Tab, search and filters are remembered (a search link brings its own).
  const [tab, setTab] = useRememberedState('invoices:tab', fromSearch ? 'all' : 'pending', { skip: Boolean(fromSearch) }); const [counts, setCounts] = useState({});
  const [search, setSearch] = useRememberedState('invoices:search', fromSearch, { skip: Boolean(fromSearch) }); const [debouncedSearch] = useDebouncedValue(search, 300);
  const [filters, setFilters] = useRememberedState('invoices:filters', BLANK, { skip: Boolean(fromSearch) }); const [page, setPage] = useState(1); const [refresh, setRefresh] = useState(0);
  const [editing, setEditing] = useState(null); const [form, setForm] = useState(null); const [deleting, setDeleting] = useState(null); const [loading, setLoading] = useState(true); const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const isMobile = useIsMobile();
  const [pageSize, setPageSize] = usePageSize('invoices');
  const [recording, setRecording] = useState(null); /* Disabled: Mark unpaid (use Reverse payment per collection). Re-enable if needed: const [reversing, setReversing] = useState(null); */ const [historyId, setHistoryId] = useState(null); const [historyKey, setHistoryKey] = useState(0);
  const panelSpace = useSidePanelSpace(Boolean(historyId));
  // "?invoice=<id>" (from the bell or a tapped phone alert) opens that
  // invoice's panel. The link is first swapped for a clean address (so Back
  // closes the panel and a reload doesn't reopen it); the panel opens once
  // that has happened, so its Back step sits on top of the clean entry.
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const linkedParam = Number(params.get('invoice')) || null;
  useEffect(() => {
    if (linkedParam) navigate(location.pathname, { replace: true, state: { openInvoice: linkedParam, linkId: Date.now() } });
  }, [linkedParam, location.pathname, navigate]);
  const wanted = location.state?.openInvoice;
  const linkId = location.state?.linkId;
  const [handledLink, setHandledLink] = useState(null);
  if (wanted && linkId !== handledLink) {
    setHandledLink(linkId);
    setHistoryId(wanted);
  }
  const defaultSort = tab === 'pending' ? 'oldest' : 'newest';
  const sort = filters.sort || defaultSort;
  // Laptop: with the invoice panel open, drop Bill, Collected and Recorded by
  // (all shown in the panel) so the table never scrolls sideways.
  const panelOpen = Boolean(historyId) && !isMobile;

  useEffect(() => {
    let active = true;
    adminApi.getUsers().then((users) => { if (active) setMrs(users.filter((user) => user.role === 'MR')); }).catch((err) => { if (active) setError(errorText(err)); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      setLoading(true); setError('');
      try {
        const result = await invoicesApi.getInvoices({
          limit: pageSize, offset: (page - 1) * pageSize,
          ...tabParams(tab, filters.only),
          sort_order: sort,
          ...(debouncedSearch.trim() && { search: debouncedSearch.trim() }),
          ...(filters.mrId && { mr_id: filters.mrId }),
          ...(filters.customerType && { customer_type: filters.customerType }),
          ...(tab !== 'paid' && dueParams(filters.due, filters.overdueDays)),
          ...(filters.range.from && { date_from: filters.range.from }),
          ...(filters.range.to && { date_to: filters.range.to }),
        });
        if (active) { setInvoices(result.items); setTotal(result.total); setPendingTotal(result.filtered_outstanding ?? 0); }
      } catch (err) { if (active) setError(errorText(err)); }
      finally { if (active) setLoading(false); }
    }, 0);
    return () => { active = false; clearTimeout(timer); };
  }, [tab, filters, sort, page, pageSize, refresh, debouncedSearch, appRefresh]);

  // Tab counts (unfiltered), refreshed after every change.
  useEffect(() => {
    let active = true;
    Promise.all(TABS.map((t) => invoicesApi.getInvoices({ ...tabParams(t.value, ''), limit: 1, offset: 0 })))
      .then((results) => { if (active) setCounts({ pending: results[0].total, paid: results[1].total, all: results[2].total }); })
      .catch(() => { /* counts are a convenience; the list shows its own errors */ });
    return () => { active = false; };
  }, [refresh, appRefresh]);

  // Export: every invoice matching the current tab, filters, search and sort (not just this page).
  const [exporting, setExporting] = useState(false);
  const exportExcel = async (format = 'xlsx') => {
    setExporting(true); setError('');
    try {
      saveDownload(await invoicesApi.exportInvoices({
        format,
        ...tabParams(tab, filters.only),
        sort_order: sort,
        ...(search.trim() && { search: search.trim() }),
        ...(filters.mrId && { mr_id: filters.mrId }),
        ...(filters.customerType && { customer_type: filters.customerType }),
        ...(tab !== 'paid' && dueParams(filters.due, filters.overdueDays)),
        ...(filters.range.from && { date_from: filters.range.from }),
        ...(filters.range.to && { date_to: filters.range.to }),
      }), `invoices.${format}`);
    } catch (err) { setError(await downloadErrorText(err)); }
    finally { setExporting(false); }
  };

  const update = (patch) => { setFilters((current) => ({ ...current, ...patch })); setPage(1); };
  const changeTab = (next) => {
    setTab(next);
    const clear = {
      ...(!ONLY_OPTIONS[next].some((o) => o.value === filters.only) && { only: '' }),
      ...(next === 'paid' && filters.due && { due: '', overdueDays: '' }), // paid bills are never overdue
    };
    if (Object.keys(clear).length) update(clear);
    setPage(1);
  };
  const onSearch = (value) => { setSearch(value); setPage(1); };
  const reset = () => {
    const before = { filters, search };
    setFilters(BLANK); setSearch(''); setPage(1);
    offerUndo('Filters cleared', () => { setFilters(before.filters); setSearch(before.search); setPage(1); });
  };
  const reload = useCallback(() => { setRefresh((value) => value + 1); setHistoryKey((value) => value + 1); }, []);
  // "Add invoice": the same form as on Import & mapping.
  const [manualOpen, setManualOpen] = useState(false);
  // Ticks stay while searching / filtering, so several customers can be collected together.
  // Admin can tick any invoice (to delete); Collect uses only the pending ones.
  const ticks = useInvoiceTicks('invoices', { selectable: ANY });
  const [collectingOne, setCollectingOne] = useState(null);
  const [collectingMany, setCollectingMany] = useState(null);
  const clearTicksSoon = ticks.clearSoon;
  const onTickedSaved = useCallback(() => { reload(); clearTicksSoon(); }, [reload, clearTicksSoon]);
  const collectTicked = () => {
    const list = groupByCustomer(ticks.invoices().filter((invoice) => Number(invoice.pending_amount) > 0));
    if (!list.length) return;
    if (list.length === 1) setCollectingOne({ id: list[0].customerId, name: list[0].customer, invoiceIds: list[0].invoices.map((item) => item.invoice_id) });
    else setCollectingMany(list);
  };
  const mrOptions = useMemo(() => mrs.map((mr) => ({ value: String(mr.id), label: mr.name })), [mrs]);
  // The MR filter also offers "Unassigned" (sent as mr_id 0: no MR).
  const mrFilterOptions = useMemo(() => [...mrOptions, { value: '0', label: 'Unassigned' }], [mrOptions]);
  const rangeLabel = describeRange(filters.range);
  const onlyOptions = ONLY_OPTIONS[tab];
  const tabData = TABS.map((t) => ({ value: t.value, label: counts[t.value] == null ? t.label : `${t.label} ${counts[t.value]}` }));
  /* Replaced: the per-row history icon and "⋯" menu (history, edit, delete).
     A row click now opens the invoice panel; Edit / Delete are in its "⋯" menu.
  const rowActions = (invoice) => (
    <Group gap={4} wrap="nowrap" justify="flex-end">
          {invoice.pending_amount > 0 && <Button size="xs" variant="light" leftSection={<IconCash size={14} />} onClick={() => setRecording(invoice)}>Collect</Button>}
          <Tooltip label="Invoice history" withArrow>
            <ActionIcon variant="light" color="gray" size={isMobile ? 'lg' : 'md'} aria-label={`History for ${invoice.invoice_number}`} onClick={() => setHistoryId(invoice.id)}><IconHistory size={isMobile ? 18 : 16} /></ActionIcon>
          </Tooltip>
          <Menu position="bottom-end" shadow="md" withinPortal>
            <Menu.Target><MoreButton aria-label={`More actions for ${invoice.invoice_number}`} iconSize={16} /></Menu.Target>
            <Menu.Dropdown>
              <Menu.Item leftSection={<IconHistory size={15} />} onClick={() => setHistoryId(invoice.id)}>Collection history</Menu.Item>
              <Menu.Item leftSection={<IconEdit size={15} />} onClick={() => openEdit(invoice)}>Edit invoice</Menu.Item>
              {invoice.paid_amount > 0 && <Menu.Item color="orange" leftSection={<IconArrowBackUp size={15} />} onClick={() => setReversing(invoice)}>Mark unpaid</Menu.Item>}
              <Menu.Divider />
              <Menu.Item color="red" leftSection={<IconTrash size={15} />} onClick={() => setDeleting(invoice)}>Delete invoice</Menu.Item>
            </Menu.Dropdown>
          </Menu>
        </Group>
  );
  */
  const chips = [
    filters.only && { key: 'only', label: `Show only: ${onlyOptions.find((o) => o.value === filters.only)?.label}`, onRemove: () => update({ only: '' }) },
    tab !== 'paid' && filters.due && { key: 'due', label: dueLabel(filters.due, filters.overdueDays), onRemove: () => update({ due: '', overdueDays: '' }) },
    filters.customerType && { key: 'ctype', label: `Type: ${listLabel(filters.customerType)}`, onRemove: () => update({ customerType: '' }) },
    filters.mrId && { key: 'mr', label: `MR: ${mrFilterOptions.find((o) => o.value === filters.mrId)?.label || '—'}`, onRemove: () => update({ mrId: '' }) },
    rangeLabel && { key: 'range', label: `Invoice date: ${rangeLabel}`, onRemove: () => update({ range: EMPTY_RANGE }) },
    filters.sort && { key: 'sort', label: SORTS.find((s) => s.value === filters.sort)?.label, onRemove: () => update({ sort: '' }) },
    search.trim() && { key: 'q', label: `“${search.trim()}”`, onRemove: () => onSearch('') },
  ];

  const openEdit = (invoice) => { setEditing(invoice); setForm({ invoice_number: invoice.invoice_number, invoice_date: invoice.invoice_date || '', customer_name: invoice.customer_name || '', total_amount: invoice.total_amount, payment_mode: invoice.payment_mode || '', remarks: invoice.remarks || '' }); };
  const save = async (event) => { event.preventDefault(); setBusy(true); setError(''); try { await invoicesApi.updateInvoice(editing.id, { ...form, invoice_number: form.invoice_number.trim(), customer_name: form.customer_name.trim(), total_amount: Number(form.total_amount), payment_mode: form.payment_mode || null, remarks: form.remarks.trim() || null }); setEditing(null); setNotice('Invoice updated.'); reload(); } catch (err) { setError(errorText(err)); } finally { setBusy(false); } };
  // Deleted invoices leave the list at once; the server delete waits for the Undo bar.
  const [hiddenIds, setHiddenIds] = useState(() => new Set());
  const setHidden = (id, hidden) => setHiddenIds((current) => { const next = new Set(current); if (hidden) next.add(id); else next.delete(id); return next; });
  const reasonQuery = (reason) => (reason ? `?reason=${encodeURIComponent(reason)}` : '');
  const remove = (reason) => {
    const invoice = deleting;
    setDeleting(null);
    if (historyId === invoice.id) setHistoryId(null);
    if (ticks.isTicked(invoice)) ticks.toggle(invoice);
    deleteWithUndo({
      path: `/invoices/${invoice.id}${reasonQuery(reason)}`,
      message: `${invoice.invoice_number} deleted`,
      onHide: () => setHidden(invoice.id, true),
      onRestore: () => setHidden(invoice.id, false),
      onDone: reload,
    });
  };
  // Several at once (up to 20): same confirm box, then the Undo bar.
  const [bulkDeleting, setBulkDeleting] = useState(null);
  const removeMany = (reason) => {
    const list = bulkDeleting;
    setBulkDeleting(null);
    const ids = list.map((invoice) => invoice.id);
    if (ids.includes(historyId)) setHistoryId(null);
    ticks.clearSoon();
    deleteWithUndo({
      path: '/invoices/bulk-delete',
      method: 'POST',
      body: { ids, ...(reason && { reason }) },
      message: `${ids.length} invoices deleted`,
      onHide: () => ids.forEach((id) => setHidden(id, true)),
      onRestore: () => ids.forEach((id) => setHidden(id, false)),
      onDone: reload,
    });
  };
  const panelActions = [
    { label: 'Edit invoice', icon: <IconEdit size={15} />, onClick: openEdit },
    { label: 'Delete invoice', icon: <IconTrash size={15} />, color: 'red', onClick: setDeleting },
  ];
  const contactFor = (invoice) => <ContactActions name={nice(invoice.customer_name) || 'customer'} phone={invoice.customer_phone} alternatePhone={invoice.customer_alternate_phone} whatsappOn={invoice.customer_whatsapp_on} />;
  // Laptop rows: [Collect] [⋯]. Paid rows keep an empty slot so ⋯ lines up.
  const recordButton = (invoice) => (Number(invoice.pending_amount) > 0 ? (
    <Button size="xs" variant="light" leftSection={<IconCash size={14} />} onClick={(event) => { event.stopPropagation(); setRecording(invoice); }}>Collect</Button>
  ) : <div style={{ width: 82 }} />);
  const rowMenu = (invoice) => (
    <div onClick={(event) => event.stopPropagation()}>
      <Menu position="bottom-end" shadow="md" withinPortal>
        <Menu.Target><MoreButton aria-label={`More actions for ${invoice.invoice_number}`} iconSize={16} /></Menu.Target>
        <Menu.Dropdown>
          <Menu.Item leftSection={<IconEye size={15} />} onClick={() => setHistoryId(invoice.id)}>View details</Menu.Item>
          <Menu.Item leftSection={<IconEdit size={15} />} onClick={() => openEdit(invoice)}>Edit invoice</Menu.Item>
          <Menu.Divider />
          <Menu.Item color="red" leftSection={<IconTrash size={15} />} onClick={() => setDeleting(invoice)}>Delete invoice</Menu.Item>
        </Menu.Dropdown>
      </Menu>
    </div>
  );

  const shownInvoices = invoices.filter((invoice) => !hiddenIds.has(invoice.id));
  const tabs = <SegmentedControl fullWidth={isMobile} style={isMobile ? undefined : { alignSelf: 'flex-start' }} data={tabData} value={tab} onChange={changeTab} aria-label="Invoice status" />;
  const addButton = <Button leftSection={<IconPlus size={16} />} onClick={() => setManualOpen(true)}>Add invoice</Button>;
  const filterBar = (
    <FilterBar search={search} onSearch={onSearch} searchPlaceholder="Invoice, customer, MR" chips={chips} onReset={reset}
      moreAsButton moreActive={[tab !== 'paid' && filters.due, filters.customerType, filters.sort].filter(Boolean).length} more={<>
        {tab !== 'paid' && <OverdueFilter due={filters.due} days={filters.overdueDays} onChange={({ due, days }) => update({ due, overdueDays: days })} />}
        <FilterChecks placeholder="All customer types" icon={<IconCategory size={16} />} data={TYPE_GROUPS} value={filters.customerType} onChange={(customerType) => update({ customerType })} />
        <FilterSelect placeholder="Sort" icon={<IconArrowsSort size={16} />} data={SORTS} value={sort} clearable={false} allowDeselect={false} onChange={(next) => update({ sort: next && next !== defaultSort ? next : '' })} />
      </>}>
      {onlyOptions.length > 0 && <FilterSelect placeholder={ONLY_PLACEHOLDER[tab]} icon={<IconCircleCheck size={16} />} data={onlyOptions} value={filters.only} onChange={(only) => update({ only })} />}
      <FilterSelect placeholder="All MRs" icon={<IconUser size={16} />} data={mrFilterOptions} value={filters.mrId} onChange={(mrId) => update({ mrId })} />
      <DateRangeFilter label="Invoice date" value={filters.range} onChange={(range) => update({ range })} months firstDate={firstDate} quick={['today', 'yesterday']} />
    </FilterBar>
  );
  return <Stack gap="md" style={panelSpace}>
    {isMobile && <Group justify="space-between" wrap="nowrap"><Title order={1}>Invoices</Title>{addButton}</Group>}
    {error && <Alert color="red" withCloseButton onClose={() => setError('')}>{error}</Alert>}{notice && <Alert color="green" withCloseButton onClose={() => setNotice('')}>{notice}</Alert>}
    {isMobile ? (
      <>
        {tabs}
        {filterBar}
    <Group justify="space-between" gap="xs"><Text fw={700}>{total} {total === 1 ? 'invoice' : 'invoices'}</Text><Group gap="sm" wrap="nowrap"><Text size="sm" c="dimmed">{money(pendingTotal)} pending</Text><ExportMenu iconOnly={isMobile} loading={exporting} disabled={!total} onExport={exportExcel} /></Group></Group>
      </>
    ) : (
      // Laptop: title, tabs, totals, search and filters stay pinned; rows scroll.
      <StickyFilters atTop>
        <Stack gap="sm">
          <TitleBar title="Invoices" left={tabs}>
            <MiniStat label={total === 1 ? 'Invoice' : 'Invoices'} value={total} />
            {pendingTotal > 0 && <MiniStat tone="red" label="Pending" value={money(pendingTotal)} />}
            <ExportMenu size="sm" loading={exporting} disabled={!total} onExport={exportExcel} />
            {addButton}
          </TitleBar>
          {filterBar}
        </Stack>
      </StickyFilters>
    )}
    <Paper {...listPaperProps(isMobile)} {...reloadingStyle(loading && invoices.length > 0)}>{loading && !shownInvoices.length ? <LoadingRows /> : !shownInvoices.length ? (chips.some(Boolean) ? <EmptyResults search={search} noun="invoices" onClear={reset} /> : <Text ta="center" c="dimmed" py="xl">{tab === 'pending' ? 'Nothing pending. All invoices are settled.' : tab === 'paid' ? 'No paid invoices yet.' : 'No invoices yet.'}</Text>) : isMobile ? <CardList>{shownInvoices.map((invoice) => (
      <InvoiceCard
        key={invoice.id}
        invoice={invoice}
        showMr
        onOpen={() => setHistoryId(invoice.id)}
        // Same as the MR cards: call / WhatsApp + Collect while pending,
        // icons beside the status badge once paid.
        actions={Number(invoice.pending_amount) > 0 ? <>{contactFor(invoice)}<Button className="collect-button" size="sm" leftSection={<IconCash size={15} />} onClick={() => setRecording(invoice)}>Collect</Button></> : undefined}
        afterStatus={Number(invoice.pending_amount) > 0 ? undefined : contactFor(invoice)}
        onSelect={ticks.toggle}
        selected={ticks.isTicked(invoice)}
        selecting={ticks.count > 0}
        canTick={ANY}
      />
    ))}</CardList> : <TableScroll minWidth={panelOpen ? 640 : 960}><Table className="pin-last" striped highlightOnHover verticalSpacing="sm"><Table.Thead><Table.Tr><Table.Th w={36}><TickAllCell ticks={ticks} invoices={invoices} /></Table.Th><Table.Th>Invoice</Table.Th><Table.Th>Date</Table.Th><Table.Th>Customer</Table.Th><Table.Th>MR</Table.Th>{!panelOpen && <><Table.Th ta="right">Bill</Table.Th><Table.Th ta="right">Collected</Table.Th></>}<Table.Th ta="right">Pending</Table.Th><Table.Th>Status</Table.Th>{!panelOpen && <Table.Th>Recorded by</Table.Th>}<Table.Th /></Table.Tr></Table.Thead><Table.Tbody>{shownInvoices.map((invoice) => <Table.Tr key={invoice.id} onClick={() => setHistoryId(invoice.id)} style={{ cursor: 'pointer' }}  data-selected={historyId === invoice.id || undefined}>
      <Table.Td onClick={(event) => event.stopPropagation()}><TickCell ticks={ticks} invoice={invoice} /></Table.Td>
      <Table.Td className="inv-no" style={{ whiteSpace: 'nowrap' }}>{invoice.invoice_number}</Table.Td><Table.Td style={{ whiteSpace: 'nowrap' }}>{shortDate(invoice.invoice_date)}</Table.Td><Table.Td><CustomerHoverCard id={invoice.customer_id} name={nice(invoice.customer_name) || '—'} /></Table.Td><Table.Td>{invoice.mr_name || <Text span c="dimmed" size="sm">Unassigned</Text>}</Table.Td>
      {!panelOpen && <><Table.Td ta="right">{money(invoice.total_amount)}</Table.Td><Table.Td ta="right">{money(invoice.paid_amount)}</Table.Td></>}<Table.Td ta="right" fw={600} c={invoice.pending_amount ? 'red' : 'dimmed'}>{money(invoice.pending_amount)}</Table.Td>
      <Table.Td><StatusCell row={invoice} /></Table.Td>
      {!panelOpen && <Table.Td maw={170}><RecordedBy row={invoice} /></Table.Td>}
      <Table.Td><Group justify="flex-end" gap={6} wrap="nowrap">{recordButton(invoice)}{rowMenu(invoice)}</Group></Table.Td>
    </Table.Tr>)}</Table.Tbody></Table></TableScroll>}
      <ListPagination total={total} page={page} onChange={setPage} searchActive={Boolean(debouncedSearch.trim())} label="invoices" pageSize={pageSize} onPageSizeChange={setPageSize} />
    </Paper>
    <TickedBar ticks={ticks} invoices={invoices} onCollect={ticks.invoices().some((invoice) => Number(invoice.pending_amount) > 0) ? collectTicked : undefined} onDelete={() => setBulkDeleting(ticks.invoices())} deleteLabel="Delete invoices" />
    <RecordCollectionModal invoice={recording} onClose={() => setRecording(null)} onSaved={reload} />
    <ManualInvoiceModal opened={manualOpen} onClose={() => setManualOpen(false)} mrOptions={mrOptions} onSaved={(text) => { notifications.show({ color: 'green', message: text || 'Invoice added.' }); reload(); }} />
    <CustomerCollectModal customer={collectingOne} onClose={() => setCollectingOne(null)} onSaved={onTickedSaved} />
    <MultiCollectModal groups={collectingMany} onClose={() => setCollectingMany(null)} onSaved={onTickedSaved} />
    {/* Disabled: Mark unpaid (use Reverse payment per collection). Re-enable if needed:
    <MarkUnpaidModal invoice={reversing} onClose={() => setReversing(null)} onSaved={reload} /> */}
    <InvoiceHistory invoiceId={historyId} onClose={() => setHistoryId(null)} onChanged={reload} onRecord={setRecording} refreshKey={historyKey} actions={panelActions} />
    <Modal opened={!!editing} onClose={() => setEditing(null)} title={`Edit invoice ${editing?.invoice_number || ''}`} centered zIndex={250}><form onSubmit={save}><Stack><TextInput required label="Invoice number" value={form?.invoice_number || ''} onChange={(event) => setForm({ ...form, invoice_number: event.currentTarget.value })} /><TextInput required type="date" label="Invoice date" value={form?.invoice_date || ''} onChange={(event) => setForm({ ...form, invoice_date: event.currentTarget.value })} /><TextInput required label="Customer" value={form?.customer_name || ''} onChange={(event) => setForm({ ...form, customer_name: event.currentTarget.value })} /><NumberInput required min={0.01} decimalScale={2} label="Bill amount (₹)" value={form?.total_amount || ''} onChange={(value) => setForm({ ...form, total_amount: value })} /><Select label="Payment mode" clearable data={PAYMENT_MODES} value={form?.payment_mode || null} onChange={(value) => setForm({ ...form, payment_mode: value || '' })} /><TextInput label="Remarks" value={form?.remarks || ''} onChange={(event) => setForm({ ...form, remarks: event.currentTarget.value })} /><Button type="submit" loading={busy}>Save changes</Button></Stack></form></Modal>
    {/* Reason needed when money was collected on them; restorable for 30 days. */}
    <DeleteInvoicesModal invoices={bulkDeleting} onClose={() => setBulkDeleting(null)} onConfirm={removeMany} />
    <DeleteInvoicesModal invoices={deleting ? [deleting] : null} onClose={() => setDeleting(null)} onConfirm={remove} />
  </Stack>;
}
