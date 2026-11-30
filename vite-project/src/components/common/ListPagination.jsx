import { useState } from 'react';
import { Group, Pagination, Select, Text } from '@mantine/core';
import { PAGE_SIZE_CHOICES, PAGE_SIZE_MAX, PAGE_SIZE_MIN, validPageSize as validSize } from '../../utils/pageSize';

export const PAGE_SIZE = 50;
/**
 * "Rows per page [50 ▾]": pick 25 / 50 / 100, or type a number and press
 * Enter. Typing shows just that number to pick.
 */
function PageSizePicker({ value, onChange }) {
  const [typed, setTyped] = useState(String(value));
  const data = [...new Set([...PAGE_SIZE_CHOICES, value, ...(validSize(typed) ? [Number(typed)] : [])])]
    .sort((a, b) => a - b).map(String);
  return (
    <Group gap={8} wrap="nowrap">
      <Text size="sm" c="dimmed" style={{ whiteSpace: 'nowrap' }}>Rows per page</Text>
      <Select
        size="xs"
        w={76}
        searchable
        selectFirstOptionOnChange
        allowDeselect={false}
        aria-label="Rows per page"
        data={data}
        value={String(value)}
        searchValue={typed}
        onSearchChange={setTyped}
        onChange={(next) => { if (next && validSize(next)) onChange(Number(next)); }}
        onBlur={() => setTyped(String(value))}
        // A typed number shows just that number; one outside 5–100 shows the allowed range.
        filter={({ options, search }) => (/^\d+$/.test(search.trim()) ? (validSize(search) ? options.filter((o) => o.value === String(Number(search))) : []) : options)}
        nothingFoundMessage={`${PAGE_SIZE_MIN}–${PAGE_SIZE_MAX}`}
        comboboxProps={{ withinPortal: true, zIndex: 400 }}
      />
    </Group>
  );
}

/**
 * The line under a list: "Showing 1–50 of 737 invoices", rows per page
 * (when onPageSizeChange is given) and the page numbers. Changing rows per
 * page goes back to page 1.
 */
export default function ListPagination({ total, page, onChange, searchActive = false, label = 'records', pageSize = PAGE_SIZE, onPageSizeChange }) {
  // An empty list already says so; a "0 records" line would repeat it.
  if (!total) return null;
  const summary = searchActive
    ? `${total} matching ${label}`
    : `Showing ${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total} ${label}`;
  const picker = onPageSizeChange && !searchActive && total > PAGE_SIZE_MIN;

  return (
    <Group justify="space-between" mt="md" className="list-pagination" rowGap="xs">
      <Text size="sm" c="dimmed">{summary}</Text>
      {(picker || (!searchActive && total > pageSize)) && (
        <Group gap="md" wrap="wrap" rowGap="xs">
          {picker && <PageSizePicker value={pageSize} onChange={(next) => { onPageSizeChange(next); onChange(1); }} />}
          {!searchActive && total > pageSize && (
            <Pagination size="sm" total={Math.ceil(total / pageSize)} value={page} onChange={onChange} />
          )}
        </Group>
      )}
    </Group>
  );
}
