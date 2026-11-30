import { useRememberedState } from './useRememberedState';
import { PAGE_SIZE } from '../components/common/ListPagination';
import { PAGE_SIZE_MAX, PAGE_SIZE_MIN } from '../utils/pageSize';

/** Rows per page for one list, remembered like its filters (per login). */
export function usePageSize(name) {
  const [size, setSize] = useRememberedState(`page-size:${name}`, PAGE_SIZE);
  const n = Number(size);
  const safe = Number.isInteger(n) && n >= PAGE_SIZE_MIN && n <= PAGE_SIZE_MAX ? n : PAGE_SIZE;
  return [safe, setSize];
}
