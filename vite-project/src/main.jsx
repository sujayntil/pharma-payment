import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { Provider } from 'react-redux';
import { HashRouter } from 'react-router-dom';
import { MantineProvider } from '@mantine/core';
import { Notifications } from '@mantine/notifications';
// The app's font, bundled (no calls to Google Fonts).
import '@fontsource/ibm-plex-sans/400.css';
import '@fontsource/ibm-plex-sans/500.css';
import '@fontsource/ibm-plex-sans/600.css';
import '@fontsource/ibm-plex-sans/700.css';
import '@fontsource/ibm-plex-mono/400.css';
import '@fontsource/ibm-plex-mono/500.css';
import '@mantine/core/styles.css';
import '@mantine/notifications/styles.css';
import '@mantine/dates/styles.css';
import store from './store';
import './index.css';
import App from './App.jsx';
import UpdateRequired from './components/common/UpdateRequired';
import { watchSystemTheme } from './utils/themeColor';

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(console.error));
}

watchSystemTheme();

// Calm ledger: one deep "ink" green for the whole app (buttons, active menu,
// collected amounts), from pale wash to near-black. Replaces Mantine's bright green.
const FONT = 'IBM Plex Sans, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif';
const THEME = {
  primaryColor: 'green',
  primaryShade: { light: 7, dark: 6 },
  colors: {
    green: ['#edf5f0', '#d6e9dd', '#afd3bd', '#86bd9c', '#5fa87d', '#43966a', '#2f855a', '#1f6b45', '#175636', '#0f4128'],
    // Warm paper greys for light mode; cool slate for dark mode.
    gray: ['#faf7f0', '#f1ece0', '#e8e2d4', '#ddd6c6', '#c6bfae', '#a8a191', '#857f71', '#55514a', '#3a3833', '#24231f'],
    dark: ['#e7e9ec', '#c9ced5', '#9aa1ab', '#6b727d', '#3a404a', '#2b3038', '#20242a', '#1b1e23', '#14161a', '#0e1013'],
  },
  defaultRadius: 'md',
  fontFamily: FONT,
  fontFamilyMonospace: 'IBM Plex Mono, ui-monospace, SFMono-Regular, Menlo, monospace',
  headings: { fontFamily: FONT },
  components: { Badge: { styles: { label: { textTransform: 'none' } } } },
};

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Provider store={store}>
      <MantineProvider defaultColorScheme="light" theme={THEME}>
        <Notifications position="top-right" />
        <HashRouter>
          <App />
        </HashRouter>
        {/* A newer version is live: everyone updates before going on. */}
        <UpdateRequired />
      </MantineProvider>
    </Provider>
  </StrictMode>
);

