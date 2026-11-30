// Open straight into the saved look (Light / Dark / System) - no white flash.
// A file, not inline in index.html, so the page's security policy can refuse
// every inline script.
(function () {
  try {
    var saved = localStorage.getItem('mantine-color-scheme-value') || 'light';
    var dark = saved === 'dark' || (saved === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.setAttribute('data-mantine-color-scheme', dark ? 'dark' : 'light');
    // Window strip / phone status bar: page grey on laptops, top bar green on phones (src/utils/themeColor.js).
    var laptop = window.matchMedia('(min-width: 48em)').matches;
    var colour = laptop ? (dark ? '#1f1f1f' : '#f8f9fa') : (dark ? '#0f3a20' : '#14532d');
    document.querySelector('meta[name="theme-color"]').setAttribute('content', colour);
    if (dark) document.documentElement.style.background = '#1f1f1f';
  } catch (e) { /* no storage: light */ }
})();
