import { forwardRef } from 'react';
import { ActionIcon, Tooltip } from '@mantine/core';
import { IconDots } from '@tabler/icons-react';

/** The ⋯ "More actions" button for a Menu.Target, with a hover tooltip. */
const MoreButton = forwardRef(function MoreButton({ iconSize = 16, label = 'More actions', ...props }, ref) {
  return (
    <Tooltip label={label} withArrow openDelay={350}>
      <ActionIcon ref={ref} variant="subtle" color="gray" {...props}><IconDots size={iconSize} /></ActionIcon>
    </Tooltip>
  );
});

export default MoreButton;
