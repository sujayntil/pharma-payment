import { getToken } from './authToken';
import { decodeJwt } from './formatters';

/**
 * The customers this person opened most recently (newest first, at most 5),
 * shown as the "Recent" row on My customers.
 *
 * Kept per login on this device: two MRs sharing a phone never see each
 * other's recent customers. The "remembered:" prefix means sign-out clears
 * it along with the remembered filters (authToken.clearToken).
 */
const LEGACY = 'recent-customers'; // old shared list (one per phone), removed on first read
const MAX = 5;

const key = () => `remembered:${decodeJwt(getToken())?.sub || 'anon'}:recent-customers`;

export function recentCustomers() {
  try {
    localStorage.removeItem(LEGACY);
    const list = JSON.parse(localStorage.getItem(key()) || '[]');
    return Array.isArray(list) ? list.filter((item) => item && item.id && item.name).slice(0, MAX) : [];
  } catch {
    return [];
  }
}

export function rememberCustomer(customer) {
  if (!customer?.id || !customer?.name) return;
  try {
    const rest = recentCustomers().filter((item) => item.id !== customer.id);
    localStorage.setItem(key(), JSON.stringify([{ id: customer.id, name: customer.name }, ...rest].slice(0, MAX)));
  } catch { /* storage unavailable */ }
}
