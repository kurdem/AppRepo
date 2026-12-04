import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ActionIcon, Badge, Button, Group, Modal, PasswordInput, Select, Stack, Switch, Table, Text, TextInput, Tooltip } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconEdit, IconPlus, IconUserMinus } from '@tabler/icons-react';
import { api } from '../api/client';
import type { TenantMember } from '../api/types';
import { useAuth } from '../lib/auth';
import { ROLE, formatDate, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, confirmDelete, notifyError, notifySuccess } from '../components/common';

function CreateModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const form = useForm({
    initialValues: { email: '', display_name: '', password: '', role: 'read_only' },
    validate: {
      email: (v) => (/^\S+@\S+\.\S+$/.test(v) ? null : 'Ungültige E-Mail'),
      display_name: (v) => (v.trim() ? null : 'Pflichtfeld'),
      password: (v) => (v && v.length < 12 ? 'Mindestens 12 Zeichen' : null),
    },
  });
  const save = useMutation({
    mutationFn: (v: typeof form.values) => api.post('/users', { ...v, password: v.password || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tenant-users'] });
      qc.invalidateQueries({ queryKey: ['members'] });
      notifySuccess('Benutzer hinzugefügt');
      onClose();
    },
    onError: notifyError,
  });
  return (
    <Modal opened onClose={onClose} title="Benutzer hinzufügen">
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack>
          <TextInput label="E-Mail" required {...form.getInputProps('email')} />
          <TextInput label="Name" required {...form.getInputProps('display_name')} />
          <PasswordInput
            label="Initialpasswort"
            description="Für neue Benutzer erforderlich (min. 12 Zeichen). Muss bei der ersten Anmeldung geändert werden. Existiert die E-Mail bereits, wird nur die Mitgliedschaft angelegt."
            {...form.getInputProps('password')}
          />
          <Select label="Rolle" data={options(ROLE)} allowDeselect={false} {...form.getInputProps('role')} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Abbrechen
            </Button>
            <Button type="submit" loading={save.isPending}>
              Hinzufügen
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function EditModal({ member, onClose }: { member: TenantMember; onClose: () => void }) {
  const qc = useQueryClient();
  const exclusive = member.other_tenant_count === 0;
  const form = useForm({
    initialValues: { display_name: member.display_name, role: member.role as string, is_active: member.is_active, password: '' },
    validate: { password: (v) => (v && v.length < 12 ? 'Mindestens 12 Zeichen' : null) },
  });
  const save = useMutation({
    mutationFn: (v: typeof form.values) => {
      const body: Record<string, unknown> = { role: v.role };
      if (exclusive) {
        body.display_name = v.display_name;
        body.is_active = v.is_active;
        if (v.password) body.password = v.password;
      }
      return api.patch(`/users/${member.user_id}`, body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tenant-users'] });
      notifySuccess('Benutzer gespeichert');
      onClose();
    },
    onError: notifyError,
  });
  return (
    <Modal opened onClose={onClose} title={`Benutzer: ${member.email}`}>
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack>
          <Select label="Rolle in diesem Mandanten" data={options(ROLE)} allowDeselect={false} {...form.getInputProps('role')} />
          {exclusive ? (
            <>
              <TextInput label="Name" {...form.getInputProps('display_name')} />
              <PasswordInput label="Neues Passwort" description="Leer lassen, um es nicht zu ändern. Der Benutzer muss es bei der nächsten Anmeldung ändern." {...form.getInputProps('password')} />
              <Switch label="Konto aktiv" {...form.getInputProps('is_active', { type: 'checkbox' })} />
            </>
          ) : (
            <Text size="sm" c="dimmed">
              Dieser Benutzer gehört weiteren Mandanten an. Name, Passwort und Aktiv-Status kann nur ein Platform Administrator ändern.
            </Text>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Abbrechen
            </Button>
            <Button type="submit" loading={save.isPending}>
              Speichern
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export default function UsersPage() {
  const { tenantName, me } = useAuth();
  const qc = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<TenantMember | null>(null);
  const q = useQuery({ queryKey: ['tenant-users'], queryFn: () => api.get<TenantMember[]>('/users') });
  const remove = useMutation({
    mutationFn: (id: string) => api.del(`/users/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tenant-users'] });
      notifySuccess('Benutzer aus Mandant entfernt');
    },
    onError: notifyError,
  });

  return (
    <Stack>
      <PageHeader
        title="Benutzerverwaltung"
        subtitle={tenantName ?? undefined}
        actions={
          <Button leftSection={<IconPlus size={16} />} onClick={() => setCreating(true)}>
            Benutzer hinzufügen
          </Button>
        }
      />
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <Table.ScrollContainer minWidth={700}>
          <Table highlightOnHover withTableBorder>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>E-Mail</Table.Th>
                <Table.Th>Rolle</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>Letzte Anmeldung</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {q.data.map((m) => (
                <Table.Tr key={m.user_id}>
                  <Table.Td>
                    {m.display_name}
                    {m.other_tenant_count > 0 && (
                      <Tooltip label={`Auch Mitglied in ${m.other_tenant_count} weiteren Mandanten`}>
                        <Badge ml={6} size="xs" variant="outline">
                          +{m.other_tenant_count}
                        </Badge>
                      </Tooltip>
                    )}
                  </Table.Td>
                  <Table.Td>{m.email}</Table.Td>
                  <Table.Td>{ROLE[m.role]}</Table.Td>
                  <Table.Td>
                    <Badge color={m.is_active ? 'green' : 'gray'} variant="light">
                      {m.is_active ? 'Aktiv' : 'Deaktiviert'}
                    </Badge>
                  </Table.Td>
                  <Table.Td>{formatDate(m.last_login_at)}</Table.Td>
                  <Table.Td>
                    <Group gap={4} justify="flex-end" wrap="nowrap">
                      <ActionIcon variant="subtle" onClick={() => setEditing(m)} aria-label="Bearbeiten">
                        <IconEdit size={16} />
                      </ActionIcon>
                      {m.user_id !== me?.id && (
                        <ActionIcon variant="subtle" color="red" aria-label="Aus Mandant entfernen" onClick={() => confirmDelete(`Mitgliedschaft von ${m.email}`, () => remove.mutate(m.user_id))}>
                          <IconUserMinus size={16} />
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
      {creating && <CreateModal onClose={() => setCreating(false)} />}
      {editing && <EditModal member={editing} onClose={() => setEditing(null)} />}
    </Stack>
  );
}
