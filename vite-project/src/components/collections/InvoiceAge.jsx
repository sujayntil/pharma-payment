import { Text, Tooltip } from '@mantine/core';
import { daysSince } from '../../utils/formatters';
import { creditDaysFor } from '../../utils/credit';

/** Age colours: red once overdue (30 days; 45 for distributors), amber in the 10 days before. */
function ageColor(days, credit) {
  if (days >= credit) return 'red.7';
  if (days >= credit - 10) return 'orange.7';
  return 'dimmed';
}

/**
 * "19 days" since the invoice date, for invoices still to be collected.
 * Renders nothing for paid invoices or when the date is missing.
 * block: put it on its own line (table cells).
 */
export default function InvoiceAge({ date, pending, customerType, size = 'xs', prefix = ' · ', block = false }) {
  const days = daysSince(date);
  if (days == null || !(Number(pending) > 0)) return null;
  const credit = creditDaysFor(customerType);
  const color = ageColor(days, credit);
  const left = credit - days;
  const why = left > 0
    ? `Bill is ${days} ${days === 1 ? 'day' : 'days'} old · ${credit} days' credit · due in ${left} ${left === 1 ? 'day' : 'days'}`
    : left === 0 ? `Bill is ${days} days old · ${credit} days' credit ends today`
      : `Bill is ${days} days old · ${credit} days' credit · ${-left} ${left === -1 ? 'day' : 'days'} past credit`;
  return (
    <Tooltip label={why} withArrow openDelay={300} events={{ hover: true, focus: true, touch: true }}>
      <Text span size={size} c={color} fw={color === 'dimmed' ? 400 : 600} style={{ whiteSpace: 'nowrap', cursor: 'help', ...(block && { display: 'block' }) }}>
        {prefix}{days === 0 ? 'Today' : days === 1 ? '1 day' : `${days} days`}
      </Text>
    </Tooltip>
  );
}
