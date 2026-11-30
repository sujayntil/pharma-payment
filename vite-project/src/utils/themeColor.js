// The window's own top strip (installed app on a laptop) and the phone's
// status bar (time, battery) take this colour.
//   Laptop: the page's grey, so only the app's top bar is green.
//   Phone:  the top bar's green (index.css --app-topbar), one green band.
const META = {
  laptop: { light: '#f8f9fa', dark: '#1f1f1f' },
  phone: { light: '#14532d', dark: '#0f3a20' },
};
const KEY = 'mantine-color-scheme-value';
const LAPTOP = '(min-width: 48em)';

/** Keeps the window strip / status bar (and the page behind overscroll) in step with the look in use. */
export function syncThemeColor(scheme = localStorage.getItem(KEY) || 'light') {
  const dark = scheme === 'dark' || (scheme === 'auto' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
  const device = window.matchMedia?.(LAPTOP).matches ? 'laptop' : 'phone';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', META[device][dark ? 'dark' : 'light']);
  document.documentElement.style.background = dark ? '#1f1f1f' : '';  // page behind overscroll stays dark grey
}

/** "System" follows the device; a window resized between laptop and phone size updates too. */
export function watchSystemTheme() {
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => syncThemeColor());
  window.matchMedia?.(LAPTOP).addEventListener?.('change', () => syncThemeColor());
}
