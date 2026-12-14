import { useState } from 'react';
import { Button, Popover, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconCalendar, IconChevronDown, IconX } from '@tabler/icons-react';
import DatePanel from '../filters/DatePanel';
import DayStepper from '../filters/DayStepper';
import classes from '../filters/filters.module.css';

/**
 * One date control for Insights: shows the period in use and opens the
 * shared date picker (quick ranges, From/To, calendar → months → FYs).
 * "All time" there = everything.
 */
export default function PeriodPicker({ value, firstDate, label, onPick, onClear, isCustom = false, fullWidth = false }) {
  const [opened, setOpened] = useState(false);
  const compact = useMediaQuery('(max-width: 35.99em)', false, { getInitialValueInEffect: false });
  const pick = (range) => { onPick(range); setOpened(false); };

  return (
    <DayStepper value={isCustom ? value : null} firstDate={firstDate} onChange={pick}>
    <Popover opened={opened} onChange={setOpened} position="bottom-end" shadow="md" width={compact ? 360 : 520} trapFocus middlewares={{ flip: true, shift: { padding: 12 } }}>
      <Popover.Target>
        <Button variant="default" fullWidth={fullWidth} justify="flex-start" styles={{ label: { flex: 1 } }} leftSection={<IconCalendar size={16} />} rightSection={onClear ? <span role="button" tabIndex={0} aria-label="Clear dates" className={classes.clearX}
              onClick={(e) => { e.stopPropagation(); setOpened(false); onClear(); }}
              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); setOpened(false); onClear(); } }}><IconX size={14} /></span> : <IconChevronDown size={14} />}
          onClick={() => setOpened((o) => !o)} className={classes.trigger} aria-label={`Period: ${label}`}>
          <Text span size="sm" fw={600} truncate ta="left" style={{ flex: 1 }}>{label}</Text>
        </Button>
      </Popover.Target>
      <Popover.Dropdown maw="calc(100vw - 24px)">
        <DatePanel key={`${opened}-${value?.from}-${value?.to}`} value={value || {}} firstDate={firstDate} allLabel="All time" compact={compact} onApply={pick} />
      </Popover.Dropdown>
    </Popover>
    </DayStepper>
  );
}
