// A short tap of the phone's vibration to confirm an action (Android browsers;
// iPhone browsers don't allow it, so nothing happens there).
export function haptic(pattern = 12) {
  try { if (navigator.vibrate) navigator.vibrate(pattern); } catch { /* not supported */ }
}
