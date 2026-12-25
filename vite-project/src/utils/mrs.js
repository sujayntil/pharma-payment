/** Medical reps in the user list, for pickers and filters. */
export const OFFICE = '0'; // "no MR" in the lists' MR filter
export const OFFICE_LABEL = 'Office (no MR)';

const option = (user, left) => ({ value: String(user.id), label: left ? `${user.name} (left)` : user.name });

/** MRs a customer can be given to: only those who still work here. */
export const mrPicks = (users) => (users || []).filter((user) => user.role === 'MR' && !user.left_at).map((user) => option(user));

/** For filters: working MRs, Office, then those who left (their old bills stay under them). */
export const mrFilterPicks = (users) => [
  ...mrPicks(users),
  { value: OFFICE, label: OFFICE_LABEL },
  ...(users || []).filter((user) => user.role === 'MR' && user.left_at).map((user) => option(user, true)),
];
