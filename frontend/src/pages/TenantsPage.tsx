import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ActionIcon, Button, Group, Modal, Select, SimpleGrid, Stack, Table, Text, TextInput, Textarea } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconEdit, IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../api/client';
import type { Tenant } from '../api/types';
import { useAuth } from '../lib/auth';
import { TENANT_STATUS, formatDate, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, StatusBadge, blankNulls, confirmDelete, notifyError, notifySuccess, nullify } from '../components/common';

const EMPTY = { name: '', customer_code: '', description: '', contact_name: '', contact_email: '', contact_phone: '', status: 'active' };

function TenantModal({ tenant, onClose }: { tenant: Tenant | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { reload } = useAuth();
  const form = useForm({
    initialValues: tenant ? blankNulls(Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (tenant as unknown as Record<string, unknown>)[k]]))) as typeof EMPTY : EMPTY,
    validate: {
      name: (v) => (v.trim() ? null : 'Pflichtfeld'),
      customer_code: (v) => (/^[A-Za-z0-9_-]{2,50}$/.test(v) ? null : '2–50 Zeichen: Buchstaben, Ziffern, - und _'),
    },
  });
  const save = useMutation({
    mutationFn: (v: typeof EMPTY) => (tenant ? api.patch(`/tenants/${tenant.id}`, nullify(v)) : api.post('/tenants', nullify(v))),
    onSuccess: async () => {
      qc.invalidateQueries({ queryKey: ['tenants'] });
      notifySuccess('Mandant gespeichert');
      await reload();
      onClose();
    },
    onError: notifyError,
  });
  return (
    <Modal opened onClose={onClose} title={tenant ? 'Mandant bearbeiten' : 'Neuer Mandant'} size="lg">
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack>
          <SimpleGrid cols={2}>
            <TextInput label="Name" required {...form.getInputProps('name')} />
            <TextInput label="Kundenkennung" required {...form.getInputProps('customer_code')} />
          </SimpleGrid>
          <Textarea label="Beschreibung" autosize {...form.getInputProps('description')} />
          <SimpleGrid cols={3}>
            <TextInput label="Ansprechpartner" {...form.getInputProps('contact_name')} />
            <TextInput label="E-Mail" {...form.getInputProps('contact_email')} />
            <TextInput label="Telefon" {...form.getInputProps('contact_phone')} />
          </SimpleGrid>
          <Select label="Status" data={options(TENANT_STATUS)} allowDeselect={false} {...form.getInputProps('status')} w={200} />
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

export default function TenantsPage() {
  const { me, reload } = useAuth();
  const qc = useQueryClient();
  const [edit, setEdit] = useState<Tenant | null | 'new'>(null);
  const q = useQuery({ queryKey: ['tenants'], queryFn: () => api.get<Tenant[]>('/tenants'), enabled: !!me?.is_platform_admin });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/tenants/${id}`),
    onSuccess: async () => {
      qc.invalidateQueries({ queryKey: ['tenants'] });
      notifySuccess('Mandant gelöscht');
      await reload();
    },
    onError: notifyError,
  });
  if (!me?.is_platform_admin) return <ErrorBox error={new Error('Nur für Platform Administratoren')} />;

  return (
    <Stack>
      <PageHeader
        title="Mandantenverwaltung"
        actions={
          <Button leftSection={<IconPlus size={16} />} onClick={() => setEdit('new')}>
            Neuer Mandant
          </Button>
        }
      />
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <Table.ScrollContainer minWidth={800}>
          <Table withTableBorder highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>Kundenkennung</Table.Th>
                <Table.Th>Ansprechpartner</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>Erstellt</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {q.data.map((t) => (
                <Table.Tr key={t.id}>
                  <Table.Td>
                    <Text size="sm" fw={600}>
                      {t.name}
                    </Text>
                    {t.description && (
                      <Text size="xs" c="dimmed" lineClamp={1}>
                        {t.description}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td>{t.customer_code}</Table.Td>
                  <Table.Td>
                    {t.contact_name ?? '–'}
                    {t.contact_email && (
                      <Text size="xs" c="dimmed">
                        {t.contact_email}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <StatusBadge value={t.status} labels={TENANT_STATUS} />
                  </Table.Td>
                  <Table.Td>{formatDate(t.created_at)}</Table.Td>
                  <Table.Td>
                    <Group gap={4} justify="flex-end" wrap="nowrap">
                      <ActionIcon variant="subtle" onClick={() => setEdit(t)} aria-label="Bearbeiten">
                        <IconEdit size={16} />
                      </ActionIcon>
                      {t.status === 'inactive' && (
                        <ActionIcon variant="subtle" color="red" aria-label="Löschen" onClick={() => confirmDelete(`Mandant „${t.name}“ mit allen Daten`, () => del.mutate(t.id))}>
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
      <Text size="xs" c="dimmed">
        Mandanten können nur im Status „Inaktiv“ gelöscht werden. Benutzer und Rollen werden unter „Alle Benutzer“ zugeordnet.
      </Text>
      {edit && <TenantModal tenant={edit === 'new' ? null : edit} onClose={() => setEdit(null)} />}
    </Stack>
  );
}
