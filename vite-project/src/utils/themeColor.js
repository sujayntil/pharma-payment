// The window's own top strip (installed app on a laptop) and the phone's
// status bar (time, battery) take this colour.
//   Laptop: the page colour (warm paper / slate).
//   Phone:  the top bar's colour (index.css .app-topbar), one band with the app.
const META = {
  laptop: { light: '#f7f4ec', dark: '#14161a' },
  phone: { light: '#fffdf8', dark: '#1b1e23' },
};
const KEY = 'mantine-color-scheme-value';
const LAPTOP = '(min-width: 48em)';

/** Keeps the window strip / status bar (and the page behind overscroll) in step with the look in use. */
export function syncThemeColor(scheme = localStorage.getItem(KEY) || 'light') {
  const dark = scheme === 'dark' || (scheme === 'auto' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
  const device = window.matchMedia?.(LAPTOP).matches ? 'laptop' : 'phone';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', META[device][dark ? 'dark' : 'light']);
  document.documentElement.style.background = dark ? '#14161a' : '';  // page behind overscroll stays dark
}

/** "System" follows the device; a window resized between laptop and phone size updates too. */
export function watchSystemTheme() {
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => syncThemeColor());
  window.matchMedia?.(LAPTOP).addEventListener?.('change', () => syncThemeColor());
}
