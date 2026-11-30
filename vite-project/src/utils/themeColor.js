const META = { light: '#14532d', dark: '#0f3a20' };  // same green as the top bar (index.css --app-topbar)
const KEY = 'mantine-color-scheme-value';

/** Keeps the phone's status bar (and the page behind overscroll) in step with the look in use. */
export function syncThemeColor(scheme = localStorage.getItem(KEY) || 'light') {
  const dark = scheme === 'dark' || (scheme === 'auto' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? META.dark : META.light);
  document.documentElement.style.background = dark ? '#1f1f1f' : '';  // page behind overscroll stays dark grey
}

/** "System" follows the phone: keep the status bar right when the phone switches. */
export function watchSystemTheme() {
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => syncThemeColor());
}
