import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Alert, Badge, Button, Code, Group, Modal, NumberInput, Paper, Select, SimpleGrid, Stack, Table, TagsInput, Tabs, Text, TextInput, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconPlus } from '@tabler/icons-react';
import { api } from '../api/client';
import type { ApiToken, AuditEntry, Tenant, TenantSettings } from '../api/types';
import { useAuth } from '../lib/auth';
import { ARCHITECTURE, PLATFORM, ROLE, formatDate, options } from '../lib/labels';
import { CommandBlock, ErrorBox, Field, Loading, PageHeader, confirmDelete, notifyError, notifySuccess } from '../components/common';

function GeneralSettings() {
  const qc = useQueryClient();
  const tenant = useQuery({ queryKey: ['tenant'], queryFn: () => api.get<Tenant>('/tenant') });
  const settings = useQuery({ queryKey: ['settings'], queryFn: () => api.get<TenantSettings>('/settings') });
  const form = useForm<TenantSettings>({
    initialValues: { categories: [], default_platform: 'windows', default_architecture: 'x64', default_psadt_version: '', intune_assignment_profiles: [], eos_warning_days: 90 },
  });
  useEffect(() => {
    if (settings.data) form.setValues({ ...settings.data, default_psadt_version: settings.data.default_psadt_version ?? '' });
  }, [settings.data]);
  const save = useMutation({
    mutationFn: (v: TenantSettings) => api.put<TenantSettings>('/settings', { ...v, default_psadt_version: v.default_psadt_version || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['settings'] });
      notifySuccess('Einstellungen gespeichert');
    },
    onError: notifyError,
  });
  if (settings.isLoading || tenant.isLoading) return <Loading />;
  const t = tenant.data;
  return (
    <Stack>
      {t && (
        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Mandant
          </Title>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <Field label="Name">{t.name}</Field>
            <Field label="Kundenkennung">{t.customer_code}</Field>
            <Field label="Ansprechpartner">{[t.contact_name, t.contact_email, t.contact_phone].filter(Boolean).join(' · ')}</Field>
          </SimpleGrid>
          <Text size="xs" c="dimmed" mt="sm">
            Stammdaten des Mandanten werden vom Platform Administrator gepflegt.
          </Text>
        </Paper>
      )}
      <Paper withBorder p="md" radius="md">
        <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
          <Stack>
            <Title order={4}>Mandantenspezifische Einstellungen</Title>
            <TagsInput label="Kategorien" description="Vorschläge im Applikationsformular" {...form.getInputProps('categories')} />
            <SimpleGrid cols={{ base: 1, sm: 4 }}>
              <Select label="Standard-Plattform" data={options(PLATFORM)} allowDeselect={false} {...form.getInputProps('default_platform')} />
              <Select label="Standard-Architektur" data={options(ARCHITECTURE)} allowDeselect={false} {...form.getInputProps('default_architecture')} />
              <TextInput label="Standard-PSADT-Version" {...form.getInputProps('default_psadt_version')} />
              <NumberInput label="Warnung Support-Ende (Tage)" min={0} max={3650} {...form.getInputProps('eos_warning_days')} />
            </SimpleGrid>
            <TagsInput label="Intune-Installationsprofile" description="Vorschläge für die Zuordnung in der Paketierung" {...form.getInputProps('intune_assignment_profiles')} />
            <Group justify="flex-end">
              <Button type="submit" loading={save.isPending}>
                Speichern
              </Button>
            </Group>
          </Stack>
        </form>
      </Paper>
    </Stack>
  );
}

function Tokens() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [created, setCreated] = useState<ApiToken | null>(null);
  const q = useQuery({ queryKey: ['api-tokens'], queryFn: () => api.get<ApiToken[]>('/api-tokens') });
  const form = useForm({ initialValues: { name: '', role: 'read_only', expires_at: '' } });
  const create = useMutation({
    mutationFn: (v: typeof form.values) => api.post<ApiToken>('/api-tokens', { name: v.name, role: v.role, expires_at: v.expires_at ? `${v.expires_at}T23:59:59Z` : null }),
    onSuccess: (t) => {
      qc.invalidateQueries({ queryKey: ['api-tokens'] });
      setCreated(t);
      setOpen(false);
      form.reset();
    },
    onError: notifyError,
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api.del(`/api-tokens/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['api-tokens'] }),
    onError: notifyError,
  });
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        API-Tokens ermöglichen Automatisierungswerkzeugen (z. B. Ansible) den Zugriff auf die Daten dieses Mandanten. Tokens sind fest an diesen Mandanten
        gebunden und werden nur als Hash gespeichert.
      </Text>
      {created && (
        <Alert color="green" title="Token erstellt – jetzt kopieren" withCloseButton onClose={() => setCreated(null)}>
          <Text size="sm" mb="xs">
            Das Token wird nur dieses eine Mal angezeigt.
          </Text>
          <CommandBlock value={created.token} />
          <Text size="sm" mt="xs">
            Verwendung: <Code>Authorization: Bearer &lt;Token&gt;</Code>
          </Text>
        </Alert>
      )}
      <Group justify="flex-end">
        <Button leftSection={<IconPlus size={16} />} onClick={() => setOpen(true)}>
          Token erstellen
        </Button>
      </Group>
      {q.isLoading && <Loading />}
      {q.data && (
        <Table withTableBorder>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Name</Table.Th>
              <Table.Th>Präfix</Table.Th>
              <Table.Th>Rolle</Table.Th>
              <Table.Th>Erstellt</Table.Th>
              <Table.Th>Läuft ab</Table.Th>
              <Table.Th>Zuletzt genutzt</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {q.data.map((t) => (
              <Table.Tr key={t.id}>
                <Table.Td>{t.name}</Table.Td>
                <Table.Td>
                  <Code>ar_{t.prefix}_…</Code>
                </Table.Td>
                <Table.Td>{ROLE[t.role]}</Table.Td>
                <Table.Td>{formatDate(t.created_at)}</Table.Td>
                <Table.Td>{formatDate(t.expires_at)}</Table.Td>
                <Table.Td>{formatDate(t.last_used_at)}</Table.Td>
                <Table.Td>
                  <Badge color={t.revoked_at ? 'gray' : 'green'} variant="light">
                    {t.revoked_at ? 'Widerrufen' : 'Aktiv'}
                  </Badge>
                </Table.Td>
                <Table.Td>
                  {!t.revoked_at && (
                    <Button size="xs" color="red" variant="subtle" onClick={() => confirmDelete(`Token „${t.name}“ (widerrufen)`, () => revoke.mutate(t.id))}>
                      Widerrufen
                    </Button>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      <Modal opened={open} onClose={() => setOpen(false)} title="API-Token erstellen">
        <form onSubmit={form.onSubmit((v) => create.mutate(v))}>
          <Stack>
            <TextInput label="Name" required placeholder="z. B. ansible-prod" {...form.getInputProps('name')} />
            <Select label="Rolle" data={options({ read_only: ROLE.read_only, app_manager: ROLE.app_manager })} allowDeselect={false} {...form.getInputProps('role')} />
            <TextInput label="Ablaufdatum (optional)" type="date" {...form.getInputProps('expires_at')} />
            <Group justify="flex-end">
              <Button type="submit" loading={create.isPending}>
                Erstellen
              </Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Stack>
  );
}

function Audit() {
  const q = useQuery({ queryKey: ['audit'], queryFn: () => api.get<AuditEntry[]>('/audit', { limit: 200 }) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <Table.ScrollContainer minWidth={700}>
      <Table withTableBorder fz="sm">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Zeitpunkt</Table.Th>
            <Table.Th>Aktion</Table.Th>
            <Table.Th>Benutzer</Table.Th>
            <Table.Th>IP</Table.Th>
            <Table.Th>Details</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {q.data!.map((e) => (
            <Table.Tr key={e.id}>
              <Table.Td>{formatDate(e.created_at)}</Table.Td>
              <Table.Td>
                <Code>{e.action}</Code>
              </Table.Td>
              <Table.Td>{e.user_email ?? (e.api_token_id ? 'API-Token' : '–')}</Table.Td>
              <Table.Td>{e.ip ?? '–'}</Table.Td>
              <Table.Td>
                <Text size="xs" ff="monospace">
                  {Object.keys(e.details).length ? JSON.stringify(e.details) : ''}
                </Text>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

export default function SettingsPage() {
  const { can, tenantName } = useAuth();
  if (!can.manageTenant) return <ErrorBox error={new Error('Keine Berechtigung')} />;
  return (
    <Stack>
      <PageHeader title="Einstellungen" subtitle={tenantName ?? undefined} />
      <Tabs defaultValue="general" keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="general">Allgemein</Tabs.Tab>
          <Tabs.Tab value="tokens">API-Tokens</Tabs.Tab>
          <Tabs.Tab value="audit">Audit-Log</Tabs.Tab>
        </Tabs.List>
        <Stack pt="md">
          <Tabs.Panel value="general">
            <GeneralSettings />
          </Tabs.Panel>
          <Tabs.Panel value="tokens">
            <Tokens />
          </Tabs.Panel>
          <Tabs.Panel value="audit">
            <Audit />
          </Tabs.Panel>
        </Stack>
      </Tabs>
    </Stack>
  );
}
