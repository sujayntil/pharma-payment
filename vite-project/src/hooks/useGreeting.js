import { useEffect, useState } from 'react';

/** "Good morning" 5am–12, "Good afternoon" 12–5pm, "Good evening" 5pm–5am, on the phone's own clock. */
function greetingFor(date) {
  const hour = date.getHours();
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 17) return 'Good afternoon';
  return 'Good evening';
}

/** The greeting for now; re-checked every minute so it changes if the app stays open. */
export function useGreeting() {
  const [greeting, setGreeting] = useState(() => greetingFor(new Date()));
  useEffect(() => {
    const timer = setInterval(() => setGreeting(greetingFor(new Date())), 60 * 1000);
    return () => clearInterval(timer);
  }, []);
  return greeting;
}

/** Sky for the greeting banner: sunrise 5–12, day 12–5pm, sunset 5–7pm, night 7pm–5am (phone's clock). */
function sceneFor(date) {
  const hour = date.getHours();
  if (hour >= 5 && hour < 12) return 'morning';
  if (hour >= 12 && hour < 17) return 'afternoon';
  if (hour >= 17 && hour < 19) return 'evening';
  return 'night';
}

export function useSkyScene() {
  const [scene, setScene] = useState(() => sceneFor(new Date()));
  useEffect(() => {
    const timer = setInterval(() => setScene(sceneFor(new Date())), 60 * 1000);
    return () => clearInterval(timer);
  }, []);
  return scene;
}
