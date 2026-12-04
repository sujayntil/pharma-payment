import { UnstyledButton } from '@mantine/core';
import { IconCheck } from '@tabler/icons-react';
import { haptic } from '../../utils/haptic';

/** Round ✓ on the card's edge: filled green when ticked, an empty ring otherwise. */
export default function SelectMark({ selected, onToggle, label }) {
  return (
    <UnstyledButton
      role="checkbox"
      aria-checked={selected}
      aria-label={`Select ${label}`}
      onClick={(event) => { event.stopPropagation(); haptic(10); onToggle(); }}
      style={{
        width: 26, height: 26, borderRadius: '50%', display: 'grid', placeItems: 'center',
        background: selected ? 'var(--app-select-line)' : 'var(--mantine-color-body)',
        border: `2px solid ${selected ? 'var(--app-select-line)' : 'var(--app-faint)'}`,
        boxShadow: '0 1px 3px rgba(0,0,0,.15)',
      }}
    >
      {selected && <IconCheck size={16} stroke={3} color="white" />}
    </UnstyledButton>
  );
}
