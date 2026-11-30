import { Box, Group, Text } from '@mantine/core';

/** One bell line: dot · title / detail (both cut with "…") · amount / time on the right. */
export default function BellRow({ dot, title, detail, badge, amount, amountColor, time, muted }) {
  return (
    <Group gap={10} wrap="nowrap" align="flex-start">
      <Box w={8} mt={7} style={{ flexShrink: 0 }}>
        {dot && <Box w={8} h={8} bg={dot} style={{ borderRadius: '50%' }} aria-label="New" />}
      </Box>
      <Box style={{ flex: 1, minWidth: 0 }}>
        <Text size="sm" fw={600} truncate c={muted ? 'dimmed' : undefined}>{title}</Text>
        <Group gap={6} wrap="nowrap" mt={2} style={{ minWidth: 0 }}>
          <Text size="xs" c="dimmed" truncate>{detail}</Text>
          {badge}
        </Group>
      </Box>
      <Box style={{ flexShrink: 0, textAlign: 'right' }}>
        {amount && <Text size="sm" fw={700} c={amountColor} style={{ whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' }}>{amount}</Text>}
        <Text size="xs" c="dimmed" mt={amount ? 2 : 0} style={{ whiteSpace: 'nowrap' }}>{time}</Text>
      </Box>
    </Group>
  );
}
