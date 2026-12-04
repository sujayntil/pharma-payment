import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AppShell,
  Avatar,
  Box,
  Burger,
  Button,
  Divider,
  Group,
  Menu,
  NavLink,
  ScrollArea,
  Stack,
  Text,
  ThemeIcon,
  Tooltip,
  UnstyledButton,
} from '@mantine/core';
import { IconChevronDown, IconChevronLeft, IconChevronRight, IconDatabaseExport, IconLogout, IconPill } from '@tabler/icons-react';
import BackupPanel from '../backup/BackupPanel';
import { useIsMobile } from '../../hooks/useIsMobile';
import { useBackClose } from '../../hooks/useBackClose';
import { useAppDispatch, useAuth } from '../../hooks/useAppStore';
import DailyWelcome from './DailyWelcome';
import MonthCleared from '../collections/MonthCleared';
import { getToken, isKeptSignedIn, saveToken } from '../../utils/authToken';
import { decodeJwt } from '../../utils/formatters';
import { tokenRenewed } from '../../store/slices/authSlice';

let renewing = false;

/* global __APP_NUMBER__ */
// The release number people see, e.g. "2.0.1" (package.json "version").
const APP_NUMBER = typeof __APP_NUMBER__ === 'undefined' ? 'dev' : __APP_NUMBER__;
import { logout, setUserData } from '../../store/slices/authSlice';
import { authApi } from '../../api/authApi';
import AppRefreshProvider from './AppRefreshProvider';
import PullToRefresh from './PullToRefresh';
import RefreshButton from './RefreshButton';
import GlobalSearch from './GlobalSearch';
import NotificationBell from './NotificationBell';
import BackToTop from './BackToTop';
import backToTopClasses from './SectionNav.module.css';
import MrNotificationBell from './MrNotificationBell';
import { notificationsApi } from '../../api/notificationsApi';
import { BELL_REFRESH_EVENT } from '../../utils/appEvents';
import AppearanceSwitch from './AppearanceSwitch';
import TrophyCounter from '../collections/TrophyCounter';

const NAV_KEY = 'nav-collapsed';
const readCollapsed = () => { try { return window.localStorage.getItem(NAV_KEY) === '1'; } catch { return false; } };
const saveCollapsed = (value) => { try { window.localStorage.setItem(NAV_KEY, value ? '1' : '0'); } catch { /* storage off */ } };

/**
 * bottomNav: on phones, show the sections as a bottom tab bar instead of the
 * burger menu (MR app). Desktop keeps the left sidebar either way.
 *
 * Laptop sidebar can be collapsed with the small round handle on its right
 * edge to a narrow rail of icons with a small label under each; the choice
 * is remembered in this browser.
 * items: [{ id, label, icon, shortLabel? }] -- shortLabel is used in the rail.
 */
export default function AppFrame({ items, active, onChange, children, bottomNav = false }) {
  const [opened, setOpened] = useState(false);
  const isMobile = useIsMobile();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const compact = collapsed && !isMobile;
  const toggleCollapsed = () => setCollapsed((value) => { saveCollapsed(!value); return !value; });
  const useBottomNav = bottomNav && isMobile;
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { user, role, token } = useAuth();
  const [backupOpen, setBackupOpen] = useState(false);
  const userId = user?.id;
  const initials = user?.name?.trim().slice(0, 1).toUpperCase() || '';

  // Profile refreshed once per app open, so a change made in Admin → Users
  // (name, King / Queen) shows without signing in again.
  useEffect(() => {
    if (!userId) return undefined;
    let active = true;
    authApi.getCurrentUser()
      .then((profile) => {
        if (active) dispatch(setUserData(profile));
      })
      .catch(() => { /* Keep the session on transient profile-load errors. */ });
    return () => { active = false; };
  }, [dispatch, userId]);

  // "Keep me signed in": renew the 30-day session when the app is opened or
  // comes back, at most once a day, so an MR who uses the app never has to
  // sign in again. Sessions without it (shared devices) are never renewed.
  useEffect(() => {
    if (!userId) return undefined;
    const renew = () => {
      if (document.visibilityState !== 'visible' || !isKeptSignedIn()) return;
      const current = getToken();
      const claims = decodeJwt(current);
      if (!claims || claims.rmb === false) return;
      if (claims.iat && Date.now() / 1000 - claims.iat < 24 * 60 * 60) return;
      if (renewing) return;  // one renewal at a time
      renewing = true;
      authApi.refresh()
        .then(({ access_token: fresh }) => {
          // Only if still signed in with that same login (not logged out meanwhile).
          if (!fresh || getToken() !== current) return;
          saveToken(fresh, true);
          dispatch(tokenRenewed(fresh));
        })
        .catch(() => { /* offline: try next time; an ended session signs out via the 401 handler */ })
        .finally(() => { renewing = false; });
    };
    renew();
    document.addEventListener('visibilitychange', renew);
    return () => document.removeEventListener('visibilitychange', renew);
  }, [dispatch, userId]);

  // Alerts follow whoever is signed in on this device: an existing phone-alert
  // subscription is linked to this person again (sign-out unlinks it).
  useEffect(() => {
    if (!userId || !('serviceWorker' in navigator) || typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
    navigator.serviceWorker.getRegistration('/')
      .then((registration) => registration?.pushManager?.getSubscription())
      .then((current) => current && notificationsApi.save(current.toJSON()))
      .catch(() => {});
  }, [userId]);

  // Messages from the service worker: a tapped payment alert asks to open
  // its invoice (the app was already open), and an alert that arrives while
  // the app is open refreshes the bell.
  useEffect(() => {
    if (!('serviceWorker' in navigator)) return undefined;
    const onMessage = (event) => {
      const message = event.data || {};
      if (message.type === 'open' && typeof message.path === 'string' && message.path.startsWith('/')) navigate(message.path);
      if (message.type === 'payment') window.dispatchEvent(new Event(BELL_REFRESH_EVENT));
    };
    navigator.serviceWorker.addEventListener('message', onMessage);
    return () => navigator.serviceWorker.removeEventListener('message', onMessage);
  }, [navigate]);

  // Phone Back closes the ☰ menu (Admin) instead of leaving the screen.
  const menuOpen = opened && isMobile && !useBottomNav;
  useBackClose(menuOpen, () => setOpened(false));
  // Picking a section from the open ☰ menu: close the menu first (which also
  // drops its Back entry), then go to the section once that has settled, so
  // Back from the new section returns to the previous one in a single press.
  const choose = (id) => {
    if (menuOpen) {
      setOpened(false);
      setTimeout(() => onChange(id), 120);
      return;
    }
    onChange(id);
  };

  const signOut = async () => {
    // This device stops getting this person's alerts (a shared phone must not
    // show the next person someone else's payments). Never blocks signing out.
    try {
      const registration = 'serviceWorker' in navigator ? await navigator.serviceWorker.getRegistration('/') : null;
      const current = await registration?.pushManager?.getSubscription();
      if (current) await Promise.race([notificationsApi.remove(current.endpoint), new Promise((r) => setTimeout(r, 1500))]);
    } catch { /* offline or unsupported: sign out anyway */ }
    // Tell the server to end this session; signing out locally never waits on it.
    authApi.logout(getToken() || token).catch(() => {});
    dispatch(logout());
    navigate('/login', { replace: true });
  };

  return (
    <AppRefreshProvider>
    {/* MR on phone: pull down from the top to refresh (no button needed). */}
    {useBottomNav && <PullToRefresh top={52} />}
    <AppShell
      // Phones get a slimmer header so the lists below have more room.
      header={{ height: isMobile ? 52 : 64 }}
      navbar={{ width: compact ? 84 : 244, breakpoint: 'sm', collapsed: { mobile: useBottomNav || !opened } }}
      footer={useBottomNav ? { height: 'calc(64px + env(safe-area-inset-bottom, 0px))' } : undefined}
      padding="md"
    >
      <AppShell.Header px="md" className="app-topbar">
        {/* Laptop: brand left, search in the middle, actions right (three equal columns),
            so the search stays centred at every screen width. Phones: brand left, icons right. */}
        <Box h="100%" style={isMobile ? { display: 'flex', alignItems: 'center', justifyContent: 'space-between' } : { display: 'grid', gridTemplateColumns: '1fr minmax(0, auto) 1fr', alignItems: 'center', gap: 16 }}>
          <Group gap="sm" wrap="nowrap" style={{ minWidth: 0 }}>
            {!useBottomNav && <Burger opened={opened} onClick={() => setOpened((value) => !value)} hiddenFrom="sm" size="sm" aria-label="Toggle navigation" />}
            <ThemeIcon size={isMobile ? 28 : 34} radius="md" variant="filled"><IconPill size={isMobile ? 16 : 19} /></ThemeIcon>
            <div>
              <Text fw={700} size="sm">Portal</Text>
              {!isMobile && <Text c="dimmed" size="xs">Collection workspace</Text>}
            </div>
          </Group>
          {/* Search, every page (Ctrl K). Phones: an icon on the right. */}
          {!isMobile && <GlobalSearch base={role === 'ADMIN' ? '/admin' : '/mr'} />}
          <Group gap={isMobile ? 'xs' : 'md'} wrap="nowrap" justify="flex-end">
          {isMobile && <GlobalSearch base={role === 'ADMIN' ? '/admin' : '/mr'} />}
          {/* Refresh: Admin everywhere, MR on laptop (MR phones pull down instead). */}
          {!useBottomNav && <RefreshButton size={isMobile ? 34 : 38} />}
          {role === 'ADMIN' && <NotificationBell size={isMobile ? 34 : 38} />}
          {role === 'MR' && <MrNotificationBell size={isMobile ? 32 : 36} />}
          {role === 'MR' && <TrophyCounter size={isMobile ? 32 : 36} />}
          <Menu shadow="md" width={250} position="bottom-end">
            <Menu.Target>
              <UnstyledButton aria-label="Open user menu">
                <Group gap="xs">
                  <Avatar color="green" radius="xl" size={isMobile ? 32 : 38}>{initials}</Avatar>
                  <Box visibleFrom="sm">
                    <Text size="sm" fw={600}>{user?.name || 'User'}</Text>
                    <Text size="xs" c="dimmed">{role === 'ADMIN' ? 'Administrator' : 'Medical representative'}</Text>
                  </Box>
                  {!isMobile && <IconChevronDown size={15} />}
                </Group>
              </UnstyledButton>
            </Menu.Target>
            <Menu.Dropdown>
              {/* Who is signed in, the look (Light / Dark / System), then Log out. */}
              <Box px="sm" py={6}>
                <Text size="sm" fw={600} style={{ overflowWrap: 'anywhere' }}>{user?.name || 'User'}</Text>
                <Text size="xs" c="dimmed">{role === 'ADMIN' ? 'Administrator' : 'Medical representative'}</Text>
                {/* Which build this is, so anyone can check they have the latest update. */}
                <Text size="xs" c="dimmed" mt={4}>Version {APP_NUMBER}</Text>
              </Box>
              <Menu.Divider />
              <AppearanceSwitch />
              <Menu.Divider />
              {role === 'ADMIN' && <Menu.Item leftSection={<IconDatabaseExport size={15} />} onClick={() => setBackupOpen(true)}>Backup</Menu.Item>}
              <Menu.Item color="red" leftSection={<IconLogout size={15} />} onClick={signOut}>Log out</Menu.Item>
            </Menu.Dropdown>
          </Menu>
          </Group>
        </Box>
      </AppShell.Header>

      <AppShell.Navbar p={compact ? 6 : 'sm'} style={{ transition: 'width 150ms ease', overflow: 'visible' }}>
        {!isMobile && (
          // Round handle on the sidebar's right border.
          <Tooltip label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} position="right" withArrow openDelay={300}>
            <UnstyledButton
              onClick={toggleCollapsed}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              aria-expanded={!collapsed}
              style={{
                position: 'absolute', top: compact ? 10 : 18, right: -12, zIndex: 5, width: 24, height: 24, borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: 'var(--mantine-color-body)', border: '1px solid var(--app-line-2)',
                boxShadow: '0 1px 3px rgba(0,0,0,0.08)', color: 'var(--app-text-2)',
              }}
            >
              {collapsed ? <IconChevronRight size={14} stroke={2.2} /> : <IconChevronLeft size={14} stroke={2.2} />}
            </UnstyledButton>
          </Tooltip>
        )}
        <AppShell.Section grow component={ScrollArea}>
          {compact ? (
            // Narrow rail: icon with a small label under it; full name on hover.
            // The top gap keeps the edge handle clear of the first item.
            <Stack gap={4} align="stretch" mt={34}>
              {items.map((item) => {
                const Icon = item.icon;
                const current = active === item.id;
                return (
                  <Tooltip key={item.id} label={item.label} position="right" withArrow openDelay={300}>
                    <UnstyledButton
                      onClick={() => choose(item.id)}
                      aria-label={item.label}
                      aria-current={current ? 'page' : undefined}
                      style={{
                        display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3, padding: '8px 2px', borderRadius: 8,
                        background: current ? 'var(--mantine-color-green-light)' : undefined,
                        color: current ? 'var(--mantine-color-green-8)' : 'var(--app-text-2)',
                      }}
                    >
                      <Icon size={22} stroke={current ? 2.1 : 1.8} />
                      <Text size="11px" fw={current ? 700 : 500} lh={1.2} ta="center" style={{ maxWidth: 76 }}>{item.shortLabel || item.label}</Text>
                    </UnstyledButton>
                  </Tooltip>
                );
              })}
            </Stack>
          ) : (
            <Stack gap={4}>
              <Text size="xs" tt="uppercase" fw={700} c="dimmed" px="sm" mb={4}>Workspace</Text>
              {items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.id}
                    active={active === item.id}
                    label={item.label}
                    leftSection={<Icon size={18} stroke={1.8} />}
                    onClick={() => choose(item.id)}
                    variant="light"
                    color="green"
                    // Softer selected item: faint tint, darker green text and icon.
                    styles={{ root: { borderRadius: 8, ...(active === item.id && { background: 'var(--mantine-color-green-light)', color: 'var(--mantine-color-green-8)', fontWeight: 600 }) } }}
                  />
                );
              })}
            </Stack>
          )}
        </AppShell.Section>
        <AppShell.Section>
          <Divider my="sm" />
          {compact ? (
            <Stack gap={4} align="stretch">
              <Tooltip label="Log out" position="right" withArrow openDelay={300}>
                <UnstyledButton onClick={signOut} aria-label="Log out" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3, padding: '8px 2px', borderRadius: 8, color: 'var(--app-text-2)' }}>
                  <IconLogout size={20} />
                  <Text size="11px" fw={500}>Log out</Text>
                </UnstyledButton>
              </Tooltip>
            </Stack>
          ) : (
            <Button variant="subtle" color="gray" fullWidth justify="flex-start" leftSection={<IconLogout size={17} />} onClick={signOut}>Log out</Button>
          )}
        </AppShell.Section>
      </AppShell.Navbar>

      {useBottomNav && (
        <AppShell.Footer style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}>
          <nav aria-label="Main" style={{ display: 'grid', gridTemplateColumns: `repeat(${items.length}, 1fr)`, height: 64 }}>
            {items.map((item) => {
              const Icon = item.icon;
              const current = active === item.id;
              return (
                <UnstyledButton
                  key={item.id}
                  // Tapping the tab you're already on glides that page back to the top.
                  onClick={() => (current ? window.scrollTo({ top: 0, behavior: 'smooth' }) : choose(item.id))}
                  aria-current={current ? 'page' : undefined}
                  style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 2, color: current ? 'var(--mantine-color-green-7)' : 'var(--app-muted)' }}
                >
                  <Icon size={22} stroke={current ? 2.2 : 1.8} />
                  <Text size="xs" fw={current ? 700 : 500} c="inherit">{item.label}</Text>
                </UnstyledButton>
              );
            })}
          </nav>
        </AppShell.Footer>
      )}

      <BackToTop aboveBottomNav={useBottomNav} />
      <AppShell.Main>
        <div style={{ maxWidth: 1440, margin: '0 auto' }}>{children}</div>
        <div className={backToTopClasses.endSpace} aria-hidden />
      </AppShell.Main>
    </AppShell>
    {/* First open of the day: a short welcome, then the app. */}
    <DailyWelcome />
    {role === 'MR' && <MonthCleared />}
    {role === 'ADMIN' && <BackupPanel opened={backupOpen} onClose={() => setBackupOpen(false)} />}
    </AppRefreshProvider>
  );
}
