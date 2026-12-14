import { useState } from 'react';
import { Button, Collapse, Popover, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconCalendar, IconChevronDown, IconX } from '@tabler/icons-react';
import { describeRange, EMPTY_RANGE } from './dateRanges';
import DatePanel from './DatePanel';
import DayStepper from './DayStepper';
import classes from './filters.module.css';
import { useInFilterSheet } from './filterSheetContext';

/**
 * Date filter button: opens the date picker (quick ranges, From/To you can
 * type, one calendar that zooms out to months and FYs). On phones it shows
 * the compact layout; in the filter sheet it opens in place.
 * months: name whole months / quarters / FYs on the button ("October 2026").
 */
export default function DateRangeFilter({ label = 'Date', value = EMPTY_RANGE, onChange, allLabel = 'Any date', months = false, firstDate }) {
  const inSheet = useInFilterSheet();
  const compact = useMediaQuery('(max-width: 35.99em)', false, { getInitialValueInEffect: false }) || inSheet;
  const [opened, setOpened] = useState(false);
  const summary = describeRange(value, { business: months });

  const open = () => setOpened(true);
  const close = () => setOpened(false);
  const commit = (range) => { onChange({ from: range.from, to: range.to }); setOpened(false); };

  const panel = (
    <DatePanel key={`${opened}-${value.from}-${value.to}`} value={value} firstDate={firstDate} allLabel={allLabel} compact={compact}
      onApply={commit} applyText={inSheet ? 'Use these dates' : 'Apply'} />
  );
  const trigger = (
        <Button
          variant={summary ? 'light' : 'default'}
          leftSection={<IconCalendar size={16} />}
          // Dates set: a small × clears them in one tap (no need to open the picker).
          rightSection={summary ? <span role="button" tabIndex={0} aria-label="Clear dates" className={classes.clearX}
              onClick={(e) => { e.stopPropagation(); setOpened(false); onChange(EMPTY_RANGE); }}
              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); setOpened(false); onChange(EMPTY_RANGE); } }}><IconX size={14} /></span> : <IconChevronDown size={14} />}
          onClick={() => (opened ? close() : open())}
          className={classes.trigger}
        >
          <Text span size="sm" c="dimmed" mr={4}>{label}:</Text>
          <Text span size="sm" fw={600} truncate>{summary || allLabel}</Text>
        </Button>
  );

  // One day chosen: ‹ › step to the day before / after.
  const stepped = (node) => <DayStepper value={value} firstDate={firstDate} onChange={(r) => { setOpened(false); onChange(r); }}>{node}</DayStepper>;

  // Phone filter sheet: open in place under the Dates row (no second layer on top).
  if (inSheet) {
    return (
      <div className={classes.inlineDates}>
        {stepped(trigger)}
        <Collapse expanded={opened}><div className={classes.inlinePanel}>{panel}</div></Collapse>
      </div>
    );
  }

  return stepped(
    <Popover opened={opened} onChange={(o) => (o ? setOpened(true) : close())} position="bottom-start" shadow="md" width={compact ? 360 : 520} trapFocus middlewares={{ flip: true, shift: { padding: 12 } }}>
      <Popover.Target>{trigger}</Popover.Target>
      <Popover.Dropdown maw="calc(100vw - 24px)">{panel}</Popover.Dropdown>
    </Popover>
  );
}
