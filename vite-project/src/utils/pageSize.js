// Rows per page: the usual choices, or any number from MIN to MAX
// (the server sends at most 100 rows at a time).
export const PAGE_SIZE_CHOICES = [25, 50, 100];
export const PAGE_SIZE_MIN = 5;
export const PAGE_SIZE_MAX = 100;
export const validPageSize = (text) => /^\d+$/.test(String(text).trim()) && Number(text) >= PAGE_SIZE_MIN && Number(text) <= PAGE_SIZE_MAX;
