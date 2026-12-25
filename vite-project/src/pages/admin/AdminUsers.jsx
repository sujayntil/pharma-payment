import { useEffect, useState } from 'react';
import { Alert, Badge, Button, Group, Menu, Modal, Paper, Select, Stack, Table, Text, TextInput } from '@mantine/core';
import { IconBellOff, IconDoorExit, IconPlus, IconTrash, IconUsersGroup } from '@tabler/icons-react';
import { adminApi } from '../../api/adminApi';
import { useAuth } from '../../hooks/useAppStore';
import { useIsMobile } from '../../hooks/useIsMobile';
import RowCard, { CardList } from '../../components/common/RowCard';
import { useAppRefresh } from '../../hooks/useAppRefresh';
import TableScroll from '../../components/common/TableScroll';
import TitleBar from '../../components/common/TitleBar';
import StickyFilters from '../../components/common/StickyFilters';
import MoreButton from '../../components/common/MoreButton';
import LoadingRows from '../../components/common/LoadingRows';
import HandoverModal from '../../components/users/HandoverModal';
import { dayOf, errorText } from '../../utils/formatters';

const emptyUser = { name: '', employee_code: '', role: 'MR', phone: '', password: '', title: 'KING' };
const TITLES = [{ value: 'KING', label: '👑 King' }, { value: 'QUEEN', label: '👸 Queen' }];

export default function AdminUsers() {
  const appRefresh = useAppRefresh(); // top-bar ⟳ / pull-to-refresh reloads this page in place
  const { user: currentUser } = useAuth();
  const isMobile = useIsMobile();
  const [users, setUsers] = useState([]); const [loading, setLoading] = useState(true); const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const [createOpen, setCreateOpen] = useState(false); const [editing, setEditing] = useState(null); const [deleting, setDeleting] = useState(null); const [form, setForm] = useState(emptyUser); const [busy, setBusy] = useState(false);
  const load = () => adminApi.getUsers().then(setUsers).catch((err) => setError(err.detail || err.message)).finally(() => setLoading(false));
  useEffect(() => { load(); }, [appRefresh]);
  const create = async (event) => { event.preventDefault(); setBusy(true); setError(''); try { await adminApi.createUser({ ...form, name: form.name.trim(), employee_code: form.employee_code.trim(), phone: form.phone.trim() || null, title: form.title }); setNotice('User created.'); setCreateOpen(false); setForm(emptyUser); await load(); } catch (err) { setError(err.detail || err.message); } finally { setBusy(false); } };
  const edit = (target) => { setEditing(target); setForm({ name: target.name, employee_code: target.employee_code, role: target.role, phone: target.phone || '', password: '', title: target.title || 'KING' }); };
  const save = async (event) => { event.preventDefault(); setBusy(true); setError(''); try { const payload = { name: form.name.trim(), role: form.role, phone: form.phone.trim() || null, title: form.title }; if (form.password) payload.password = form.password; await adminApi.updateUser(editing.id, payload); setNotice('User updated.'); setEditing(null); await load(); } catch (err) { setError(err.detail || err.message); } finally { setBusy(false); } };
  // Empty MRs' "Updates from office" bells: one MR or all (asks first).
  const [clearing, setClearing] = useState(null); // { id?, name? } or 'all'
  const mrCount = users.filter((u) => u.role === 'MR' && !u.left_at).length;
  // An MR leaves, or gives all customers to someone else; bringing someone back.
  const [handover, setHandover] = useState(null); const [returning, setReturning] = useState(null); const [password, setPassword] = useState('');
  const working = users.filter((u) => !u.left_at); const left = users.filter((u) => u.left_at);
  const bringBack = async (event) => { event.preventDefault(); setBusy(true); setError(''); try { await adminApi.bringUserBack(returning.id, password); setNotice(`${returning.name} can sign in again.`); setReturning(null); setPassword(''); await load(); } catch (err) { setError(errorText(err)); setReturning(null); } finally { setBusy(false); } };
  const clearBells = async () => { setBusy(true); setError(''); try { const one = clearing !== 'all' ? clearing : null; await adminApi.clearMrBells(one?.id); setNotice(one ? `${one.name}'s bell cleared.` : "All MRs' bells cleared."); setClearing(null); } catch (err) { setError(err.detail || err.message); } finally { setBusy(false); } };
  const bellItem = (target) => target.role === 'MR' && <Menu.Item leftSection={<IconBellOff size={15} />} onClick={() => setClearing(target)}>Clear bell</Menu.Item>;
  const isMe = (target) => target.id === currentUser?.id;
  const rowMenu = (target) => (
    <Menu position="bottom-end" shadow="md" withinPortal>
      <Menu.Target><MoreButton aria-label={`More actions for ${target.name}`} iconSize={16} /></Menu.Target>
      <Menu.Dropdown>
        {target.role === 'MR' && <Menu.Item leftSection={<IconUsersGroup size={15} />} onClick={() => setHandover({ from: target })}>Give customers to another MR</Menu.Item>}
        {bellItem(target)}
        {target.role === 'MR' && <Menu.Divider />}
        <Menu.Item leftSection={<IconDoorExit size={15} />} disabled={isMe(target)} onClick={() => setHandover({ leaving: target })}>Mark as left</Menu.Item>
        <Menu.Item color="red" leftSection={<IconTrash size={15} />} disabled={isMe(target)} onClick={() => setDeleting(target)}>Delete user</Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
  const remove = async () => { setBusy(true); setError(''); try { await adminApi.deleteUser(deleting.id); setNotice('User deleted.'); setDeleting(null); await load(); } catch (err) { setError(err.detail || err.message); } finally { setBusy(false); } };
  // Laptop: the title and buttons stay pinned; the column names pin right under.
  return <Stack gap="md"><StickyFilters atTop bare enabled={!isMobile}><TitleBar title="Users"><Group gap="xs" wrap="nowrap"><Button leftSection={<IconPlus size={16} />} onClick={() => { setForm(emptyUser); setCreateOpen(true); }}>Add user</Button>
    {mrCount > 0 && (
      <Menu position="bottom-end" shadow="md" withinPortal>
        <Menu.Target><MoreButton variant="default" size="lg" aria-label="More user actions" iconSize={16} /></Menu.Target>
        <Menu.Dropdown><Menu.Item leftSection={<IconBellOff size={15} />} onClick={() => setClearing('all')}>Clear all MRs' bells</Menu.Item></Menu.Dropdown>
      </Menu>
    )}</Group></TitleBar></StickyFilters>{error && <Alert color="red" onClose={() => setError('')} withCloseButton>{error}</Alert>}{notice && <Alert color="green" onClose={() => setNotice('')} withCloseButton>{notice}</Alert>}<Paper withBorder p="md">{loading ? <LoadingRows /> : isMobile ? <CardList>{working.map((target) => (
      <RowCard
        key={target.id}
        title={target.name}
        subtitle={target.employee_code}
        badges={<Badge variant="light" color={target.role === 'ADMIN' ? 'blue' : 'green'}>{target.role === 'ADMIN' ? 'Admin' : 'MR'}</Badge>}
        details={[{ label: 'Phone', value: target.phone || '—' }]}
        actions={<><Button size="sm" variant="default" onClick={() => edit(target)}>Edit</Button>{rowMenu(target)}</>}
      />
    ))}</CardList> : <TableScroll minWidth={650}><Table striped highlightOnHover><Table.Thead><Table.Tr><Table.Th>Name</Table.Th><Table.Th>Employee code</Table.Th><Table.Th>Phone</Table.Th><Table.Th>Role</Table.Th><Table.Th /></Table.Tr></Table.Thead><Table.Tbody>{working.map((target) => <Table.Tr key={target.id}><Table.Td fw={600}>{target.name} <span aria-label={target.title === 'QUEEN' ? 'Queen' : 'King'}>{target.title === 'QUEEN' ? '👸' : '👑'}</span></Table.Td><Table.Td>{target.employee_code}</Table.Td><Table.Td>{target.phone || '—'}</Table.Td><Table.Td><Badge variant="light" color={target.role === 'ADMIN' ? 'blue' : 'green'}>{target.role === 'ADMIN' ? 'Admin' : 'MR'}</Badge></Table.Td><Table.Td><Group gap="xs"><Button size="xs" variant="default" onClick={() => edit(target)}>Edit</Button>{rowMenu(target)}</Group></Table.Td></Table.Tr>)}</Table.Tbody></Table></TableScroll>}</Paper>
    {left.length > 0 && <Paper withBorder p="md"><Text fw={600} mb="xs">Left</Text>{left.map((target, index) => (
      <Group key={target.id} justify="space-between" wrap="nowrap" py="xs" style={{ borderTop: index ? '1px solid var(--app-line)' : undefined }}>
        <div style={{ minWidth: 0 }}><Text size="sm" fw={600} c="dimmed" truncate>{target.name}</Text><Text size="xs" c="dimmed">{target.employee_code} · {target.role === 'ADMIN' ? 'Admin' : 'MR'} · Left {dayOf(target.left_at)}</Text></div>
        <Button size="xs" variant="default" onClick={() => { setPassword(''); setReturning(target); }}>Bring back</Button>
      </Group>
    ))}</Paper>}
    <HandoverModal job={handover} onClose={() => setHandover(null)} onDone={(text) => { setNotice(text); load(); }} />
    <Modal opened={!!returning} onClose={() => setReturning(null)} title={`Bring ${returning?.name || 'user'} back`} centered><form onSubmit={bringBack}><Stack><Text size="sm" c="dimmed">They can sign in again with this new password. Customers don’t move back by themselves.</Text><TextInput type="password" label="New password" description="At least 8 characters" minLength={8} required value={password} onChange={(e) => setPassword(e.currentTarget.value)} /><Button type="submit" loading={busy}>Bring back</Button></Stack></form></Modal>
    <Modal opened={createOpen} onClose={() => setCreateOpen(false)} title="Add user" centered><form onSubmit={create}><Stack><TextInput label="Full name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.currentTarget.value })} /><TextInput label="Employee code" required value={form.employee_code} onChange={(e) => setForm({ ...form, employee_code: e.currentTarget.value })} /><Select label="Role" data={[{ value: 'MR', label: 'Medical representative' }, { value: 'ADMIN', label: 'Administrator' }]} value={form.role} onChange={(value) => setForm({ ...form, role: value || 'MR' })} /><TextInput label="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.currentTarget.value })} /><Select label="Title" description="Crown on their Home screen" data={TITLES} value={form.title} allowDeselect={false} onChange={(value) => setForm({ ...form, title: value || 'KING' })} /><TextInput type="password" label="Temporary password" description="At least 8 characters" minLength={8} required value={form.password} onChange={(e) => setForm({ ...form, password: e.currentTarget.value })} /><Button type="submit" loading={busy}>Create user</Button></Stack></form></Modal>
    <Modal opened={!!editing} onClose={() => setEditing(null)} title={`Edit ${editing?.name || 'user'}`} centered><form onSubmit={save}><Stack><TextInput label="Full name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.currentTarget.value })} /><TextInput label="Employee code" value={form.employee_code} disabled /><Select label="Role" data={[{ value: 'MR', label: 'Medical representative' }, { value: 'ADMIN', label: 'Administrator' }]} value={form.role} onChange={(value) => setForm({ ...form, role: value || 'MR' })} /><TextInput label="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.currentTarget.value })} /><Select label="Title" description="Crown on their Home screen" data={TITLES} value={form.title} allowDeselect={false} onChange={(value) => setForm({ ...form, title: value || 'KING' })} /><TextInput type="password" label="New password (optional)" description="At least 8 characters" minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.currentTarget.value })} /><Button type="submit" loading={busy}>Save changes</Button></Stack></form></Modal>
    <Modal opened={!!clearing} onClose={() => setClearing(null)} title={clearing === 'all' ? "Clear all MRs' bells" : 'Clear bell'} centered><Stack><Text>{clearing === 'all' ? `Clear the "Updates from office" list for all ${mrCount} MRs?` : `Clear the "Updates from office" list for ${clearing?.name}?`} New updates will still arrive. Nothing in the books changes.</Text><Group justify="end"><Button variant="default" onClick={() => setClearing(null)}>Cancel</Button><Button loading={busy} onClick={clearBells}>Clear</Button></Group></Stack></Modal>
    <Modal opened={!!deleting} onClose={() => setDeleting(null)} title="Delete user" centered><Stack><Text>Delete {deleting?.name}? This cannot be undone.</Text><Group justify="end"><Button variant="default" onClick={() => setDeleting(null)}>Cancel</Button><Button color="red" loading={busy} onClick={remove}>Delete user</Button></Group></Stack></Modal>
  </Stack>;
}
