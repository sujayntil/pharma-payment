// Filling a phone number from the phone's contacts.
//   Android (Chrome): the phone's own contact picker; only the picked contact
//   is shared with the app. iPhone: Apple doesn't allow websites to open
//   contacts, so the same button pastes a number copied from Contacts.
//   Laptop: no button (type as usual).

export const canPickContacts = () => typeof navigator !== 'undefined' && 'contacts' in navigator && typeof window !== 'undefined' && 'ContactsManager' in window;
const touchOnly = () => typeof window !== 'undefined' && window.matchMedia?.('(hover: none)').matches;
export const contactButtonMode = () => (canPickContacts() ? 'pick' : touchOnly() ? 'paste' : null);

/** "+91 98765-43210" / "919876543210" -> "9876543210"; numbers starting with 0 (area codes) stay as they are. */
export function cleanNumber(raw) {
  let n = String(raw || '').replace(/[^\d+]/g, '');
  if (n.startsWith('+')) n = n.startsWith('+91') ? n.slice(3) : n.slice(1);
  if (n.startsWith('0091')) n = n.slice(4);
  if (n.length === 12 && n.startsWith('91')) n = n.slice(2);
  // A leading 0 stays: it may be an area code (080, 079...), so it isn't guessed away.
  return n;
}

/** All numbers of the one contact the person picks ([] if they cancel). */
export async function pickContactNumbers() {
  const [contact] = await navigator.contacts.select(['tel'], { multiple: false });
  const seen = new Set();
  return (contact?.tel || []).map(cleanNumber).filter((n) => n.length >= 8 && !seen.has(n) && seen.add(n));
}

/** A number copied to the clipboard (iPhone), or '' if what's copied isn't a phone number. */
export async function pastedNumber() {
  const text = await navigator.clipboard.readText();
  const n = cleanNumber(text);
  return n.length >= 8 && n.length <= 13 ? n : '';
}
