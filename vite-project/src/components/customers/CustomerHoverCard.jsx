import { useState } from 'react';
import { Group, HoverCard, Loader, Text } from '@mantine/core';
import { insightsApi } from '../../api/insightsApi';
import { useIsMobile } from '../../hooks/useIsMobile';
import { money } from '../../utils/formatters';

/**
 * A customer's name that shows a small summary card on hover (laptop, admins):
 * type · MR · area, money owed and overdue, usual monthly buying, last order.
 * Loaded once per customer on first hover. Phones, or no id: just the name.
 */
const cache = new Map();

function Line({ label, value, color }) {
  return (
    <Group justify="space-between" gap={16} wrap="nowrap">
      <Text size="xs" c="dimmed">{label}</Text>
      <Text size="xs" fw={600} c={color} style={{ whiteSpace: 'nowrap' }}>{value}</Text>
    </Group>
  );
}

export default function CustomerHoverCard({ id, name, children }) {
  const isMobile = useIsMobile();
  const [data, setData] = useState(() => cache.get(id) || null);
  const [failed, setFailed] = useState(false);
  const label = children ?? name ?? '—';
  if (!id || isMobile) return label;

  const load = () => {
    if (data || failed) return;
    insightsApi.customer(id)
      .then((d) => { cache.set(id, d); setData(d); })
      .catch(() => setFailed(true));
  };
  const lastOrder = data?.days_since_last_order == null ? '—'
    : data.days_since_last_order === 0 ? 'Today' : `${data.days_since_last_order} days ago`;

  return (
    <HoverCard width={250} openDelay={450} closeDelay={80} shadow="md" withArrow position="bottom-start" onOpen={load} withinPortal>
      <HoverCard.Target>
        <span style={{ cursor: 'help', textDecoration: 'underline dotted var(--app-line-2)', textUnderlineOffset: 3 }}>{label}</span>
      </HoverCard.Target>
      <HoverCard.Dropdown onClick={(e) => e.stopPropagation()}>
        {!data && !failed && <Group justify="center" py={6}><Loader size="xs" /></Group>}
        {failed && <Text size="xs" c="dimmed">Couldn't load details.</Text>}
        {data && (
          <>
            <Text size="sm" fw={700} lh={1.25}>{data.name}</Text>
            <Text size="xs" c="dimmed" mb={8}>{[data.type, data.mr || 'No MR', data.area].filter(Boolean).join(' · ')}</Text>
            <Line label="Owed now" value={money(data.outstanding)} color={data.outstanding > 0 ? undefined : 'dimmed'} />
            <Line label={`Overdue (${data.credit_days} days' credit)`} value={money(data.overdue)} color={data.overdue > 0 ? 'red.7' : 'dimmed'} />
            <Line label="Usual buying" value={data.usual_month ? `${money(data.usual_month)} / month` : '—'} />
            <Line label="Last order" value={lastOrder} />
            {data.paid_on_time != null && <Line label="Paid on time" value={`${data.paid_on_time}%`} />}
            {data.phone && <Text size="xs" c="dimmed" mt={8}>{data.phone}</Text>}
          </>
        )}
      </HoverCard.Dropdown>
    </HoverCard>
  );
}
