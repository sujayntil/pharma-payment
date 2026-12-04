import { Group, Skeleton, Stack } from '@mantine/core';

/** Shimmering placeholder rows while a list loads, so nothing jumps when the data arrives. */
export default function LoadingRows({ rows = 5 }) {
  return (
    <Stack gap={0} p="sm" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, k) => (
        <Group key={k} justify="space-between" wrap="nowrap" py={12} style={{ borderTop: k ? '1px solid var(--app-line)' : 0 }}>
          <Stack gap={7} style={{ flex: 1 }}>
            <Skeleton height={12} width={`${55 - (k % 3) * 10}%`} radius="xl" />
            <Skeleton height={10} width={`${35 - (k % 2) * 8}%`} radius="xl" />
          </Stack>
          <Skeleton height={14} width={72} radius="xl" />
        </Group>
      ))}
    </Stack>
  );
}
