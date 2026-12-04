import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ActionIcon, Badge, Button, Divider, Group, Modal, PasswordInput, Select, Stack, Switch, Table, Text, TextInput } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconEdit, IconPlus, IconTrash, IconX } from '@tabler/icons-react';
import { api } from '../api/client';
import type { Tenant, UserAdmin } from '../api/types';
import { useAuth } from '../lib/auth';
import { ROLE, formatDate, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, confirmDelete, notifyError, notifySuccess } from '../components/common';

function UserModal({ user, tenants, onClose }: { user: UserAdmin | null; tenants: Tenant[]; onClose: () => void }) {
  const qc = useQueryClient();
  const { me } = useAuth();
  const [current, setCurrent] = useState<UserAdmin | null>(user);
  const [mt, setMt] = useState<string | null>(null);
  const [mr, setMr] = useState<string>('read_only');
  const form = useForm({
    initialValues: {
      email: user?.email ?? '',
      display_name: user?.display_name ?? '',
      password: '',
      is_platform_admin: user?.is_platform_admin ?? false,
      is_active: user?.is_active ?? true,
    },
    validate: {
      email: (v) => (/^\S+@\S+\.\S+$/.test(v) ? null : 'Ungültige E-Mail'),
      password: (v) => (!user && v.length < 12) || (v && v.length < 12) ? 'Mindestens 12 Zeichen' : null,
    },
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ['admin-users'] });
  const save = useMutation({
    mutationFn: (v: typeof form.values) => {
      if (current) {
        const body: Record<string, unknown> = { display_name: v.display_name, email: v.email, is_active: v.is_active, is_platform_admin: v.is_platform_admin };
        if (v.password) body.password = v.password;
        return api.patch<UserAdmin>(`/admin/users/${current.id}`, body);
      }
      return api.post<UserAdmin>('/admin/users', { email: v.email, display_name: v.display_name, password: v.password, is_platform_admin: v.is_platform_admin });
    },
    onSuccess: (u) => {
      refresh();
      notifySuccess('Benutzer gespeichert');
      if (!current) setCurrent(u);
      else onClose();
    },
    onError: notifyError,
  });
  const setMembership = useMutation({
    mutationFn: () => api.put<UserAdmin>(`/admin/users/${current!.id}/memberships`, { tenant_id: mt, role: mr }),
    onSuccess: (u) => {
      setCurrent(u);
      setMt(null);
      refresh();
    },
    onError: notifyError,
  });
  const removeMembership = useMutation({
    mutationFn: (tenantId: string) => api.del(`/admin/users/${current!.id}/memberships/${tenantId}`),
    onSuccess: async () => {
      setCurrent(await api.get<UserAdmin[]>('/admin/users').then((us) => us.find((x) => x.id === current!.id) ?? null));
      refresh();
    },
    onError: notifyError,
  });
  const self = current?.id === me?.id;

  return (
    <Modal opened onClose={onClose} title={current ? `Benutzer: ${current.email}` : 'Neuer Benutzer'} size="lg">
      <Stack>
        <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
          <Stack>
            <TextInput label="E-Mail" required {...form.getInputProps('email')} />
            <TextInput label="Name" required {...form.getInputProps('display_name')} />
            <PasswordInput
              label={current ? 'Neues Passwort' : 'Initialpasswort'}
              description={current ? 'Leer lassen, um es nicht zu ändern.' : 'Muss bei der ersten Anmeldung geändert werden.'}
              {...form.getInputProps('password')}
            />
            <Group>
              <Switch label="Platform Administrator" disabled={self} {...form.getInputProps('is_platform_admin', { type: 'checkbox' })} />
              {current && <Switch label="Konto aktiv" disabled={self} {...form.getInputProps('is_active', { type: 'checkbox' })} />}
            </Group>
            <Group justify="flex-end">
              <Button type="submit" loading={save.isPending}>
                {current ? 'Speichern' : 'Anlegen'}
              </Button>
            </Group>
          </Stack>
        </form>
        {current && (
          <>
            <Divider label="Mandanten und Rollen" labelPosition="left" />
            {current.memberships.length === 0 && (
              <Text size="sm" c="dimmed">
                Keinem Mandanten zugeordnet.
              </Text>
            )}
            {current.memberships.map((m) => (
              <Group key={m.tenant_id} justify="space-between">
                <Text size="sm">
                  {m.tenant_name} <Text span c="dimmed">({m.customer_code})</Text>
                </Text>
                <Group gap="xs">
                  <Badge variant="light">{ROLE[m.role]}</Badge>
                  <ActionIcon variant="subtle" color="red" onClick={() => removeMembership.mutate(m.tenant_id)} aria-label="Zuordnung entfernen">
                    <IconX size={16} />
                  </ActionIcon>
                </Group>
              </Group>
            ))}
            <Group align="flex-end">
              <Select label="Mandant" data={tenants.map((t) => ({ value: t.id, label: `${t.name} (${t.customer_code})` }))} value={mt} onChange={setMt} searchable style={{ flex: 1 }} />
              <Select label="Rolle" data={options(ROLE)} value={mr} onChange={(v) => v && setMr(v)} allowDeselect={false} w={200} />
              <Button disabled={!mt} loading={setMembership.isPending} onClick={() => setMembership.mutate()}>
                Zuordnen
              </Button>
            </Group>
          </>
        )}
      </Stack>
    </Modal>
  );
}

export default function AdminUsersPage() {
  const { me } = useAuth();
  const qc = useQueryClient();
  const [edit, setEdit] = useState<UserAdmin | null | 'new'>(null);
  const [filter, setFilter] = useState('');
  const users = useQuery({ queryKey: ['admin-users'], queryFn: () => api.get<UserAdmin[]>('/admin/users'), enabled: !!me?.is_platform_admin });
  const tenants = useQuery({ queryKey: ['tenants'], queryFn: () => api.get<Tenant[]>('/tenants'), enabled: !!me?.is_platform_admin });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/admin/users/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin-users'] });
      notifySuccess('Benutzer gelöscht');
    },
    onError: notifyError,
  });
  if (!me?.is_platform_admin) return <ErrorBox error={new Error('Nur für Platform Administratoren')} />;
  const f = filter.toLowerCase();
  const list = (users.data ?? []).filter((u) => !f || u.email.includes(f) || u.display_name.toLowerCase().includes(f));

  return (
    <Stack>
      <PageHeader
        title="Alle Benutzer"
        actions={
          <Button leftSection={<IconPlus size={16} />} onClick={() => setEdit('new')}>
            Neuer Benutzer
          </Button>
        }
      />
      <TextInput placeholder="Filtern nach Name oder E-Mail" value={filter} onChange={(e) => setFilter(e.currentTarget.value)} maw={400} />
      {users.isLoading && <Loading />}
      {users.error && <ErrorBox error={users.error} />}
      {users.data && (
        <Table.ScrollContainer minWidth={800}>
          <Table withTableBorder highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>E-Mail</Table.Th>
                <Table.Th>Mandanten</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>Letzte Anmeldung</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {list.map((u) => (
                <Table.Tr key={u.id}>
                  <Table.Td>
                    {u.display_name}
                    {u.is_platform_admin && (
                      <Badge ml={6} size="xs" color="grape">
                        Platform Admin
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>{u.email}</Table.Td>
                  <Table.Td>
                    <Group gap={4}>
                      {u.memberships.map((m) => (
                        <Badge key={m.tenant_id} size="sm" variant="outline" title={ROLE[m.role]}>
                          {m.customer_code}: {ROLE[m.role]}
                        </Badge>
                      ))}
                    </Group>
                  </Table.Td>
                  <Table.Td>
                    <Badge color={u.is_active ? 'green' : 'gray'} variant="light">
                      {u.is_active ? 'Aktiv' : 'Deaktiviert'}
                    </Badge>
                  </Table.Td>
                  <Table.Td>{formatDate(u.last_login_at)}</Table.Td>
                  <Table.Td>
                    <Group gap={4} justify="flex-end" wrap="nowrap">
                      <ActionIcon variant="subtle" onClick={() => setEdit(u)} aria-label="Bearbeiten">
                        <IconEdit size={16} />
                      </ActionIcon>
                      {u.id !== me.id && (
                        <ActionIcon variant="subtle" color="red" aria-label="Löschen" onClick={() => confirmDelete(`Benutzer ${u.email}`, () => del.mutate(u.id))}>
                          <IconTrash size={16} />
                        </ActionIcon>
                      )}
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {edit && <UserModal user={edit === 'new' ? null : edit} tenants={tenants.data ?? []} onClose={() => setEdit(null)} />}
    </Stack>
  );
}
