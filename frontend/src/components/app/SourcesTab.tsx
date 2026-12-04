import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ActionIcon, Button, Card, Code, Group, Modal, Select, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconEdit, IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../../api/client';
import type { Source, SourceInput } from '../../api/types';
import { useAuth } from '../../lib/auth';
import { AVAILABILITY, CONTENT_KIND, SOURCE_PURPOSE, SOURCE_TYPE, formatDate, label, options } from '../../lib/labels';
import { EmptyState, ErrorBox, Field, LinkValue, Loading, StatusBadge, blankNulls, confirmDelete, notifyError, notifySuccess, nullify } from '../common';

const EMPTY: SourceInput = {
  label: '',
  source_type: 'vendor_download',
  location: '',
  purpose: 'vendor_original',
  content_kind: 'original',
  description: '',
  access_notes: '',
  availability: 'unknown',
  sha256: '',
  last_verified_at: '',
};

const PLACEHOLDER: Record<string, string> = {
  smb: '\\\\fileserver\\software\\hersteller\\produkt',
  azure_blob: 'https://konto.blob.core.windows.net/container/datei.exe',
  sharepoint: 'https://firma.sharepoint.com/sites/…',
  onedrive: 'https://firma-my.sharepoint.com/…',
};

function SourceModal({ versionId, source, onClose }: { versionId: string; source: Source | null; onClose: () => void }) {
  const qc = useQueryClient();
  const form = useForm<SourceInput>({
    initialValues: source ? (blankNulls(Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (source as unknown as Record<string, unknown>)[k]]))) as unknown as SourceInput) : EMPTY,
    validate: {
      label: (v) => (v.trim() ? null : 'Pflichtfeld'),
      location: (v) => (v.trim() ? null : 'Pflichtfeld'),
      sha256: (v) => (!v || /^[0-9a-fA-F]{64}$/.test(v.trim()) ? null : '64 Hexadezimalzeichen erwartet'),
    },
  });
  const save = useMutation({
    mutationFn: (v: SourceInput) => {
      const body = nullify({ ...v, sha256: v.sha256?.trim() ?? null });
      return source ? api.put<Source>(`/sources/${source.id}`, body) : api.post<Source>(`/versions/${versionId}/sources`, body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sources', versionId] });
      notifySuccess('Quelle gespeichert');
      onClose();
    },
    onError: notifyError,
  });
  return (
    <Modal opened onClose={onClose} title={source ? 'Quelle bearbeiten' : 'Quelle hinzufügen'} size="lg">
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack>
          <TextInput label="Bezeichnung" required {...form.getInputProps('label')} />
          <SimpleGrid cols={2}>
            <Select label="Typ" data={options(SOURCE_TYPE)} allowDeselect={false} {...form.getInputProps('source_type')} />
            <Select label="Verwendung" data={options(SOURCE_PURPOSE)} allowDeselect={false} {...form.getInputProps('purpose')} />
          </SimpleGrid>
          <TextInput
            label="URL oder Pfad"
            required
            placeholder={PLACEHOLDER[form.values.source_type] ?? 'https://…'}
            description="Keine Zugangsdaten, Tokens oder SAS-Signaturen in der URL speichern."
            {...form.getInputProps('location')}
          />
          <SimpleGrid cols={2}>
            <Select label="Inhalt" data={options(CONTENT_KIND)} allowDeselect={false} {...form.getInputProps('content_kind')} />
            <Select label="Verfügbarkeit" data={options(AVAILABILITY)} allowDeselect={false} {...form.getInputProps('availability')} />
          </SimpleGrid>
          <SimpleGrid cols={2}>
            <TextInput label="SHA256" placeholder="optional" {...form.getInputProps('sha256')} styles={{ input: { fontFamily: 'var(--mantine-font-family-monospace)' } }} />
            <TextInput label="Zuletzt geprüft" type="date" {...form.getInputProps('last_verified_at')} />
          </SimpleGrid>
          <Textarea label="Beschreibung" autosize {...form.getInputProps('description')} />
          <Textarea label="Zugriffshinweise" description="z. B. benötigte Gruppe, Freigabeberechtigung, Ansprechpartner" autosize {...form.getInputProps('access_notes')} />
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

export default function SourcesTab({ versionId }: { versionId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [edit, setEdit] = useState<Source | null | 'new'>(null);
  const q = useQuery({ queryKey: ['sources', versionId], queryFn: () => api.get<Source[]>(`/versions/${versionId}/sources`) });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/sources/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['sources', versionId] }),
    onError: notifyError,
  });

  return (
    <Stack>
      {can.write && (
        <Group justify="flex-end">
          <Button leftSection={<IconPlus size={16} />} onClick={() => setEdit('new')}>
            Quelle hinzufügen
          </Button>
        </Group>
      )}
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && q.data.length === 0 && <EmptyState>Keine Softwarequellen oder Ablagen hinterlegt.</EmptyState>}
      <SimpleGrid cols={{ base: 1, lg: 2 }}>
        {q.data?.map((s) => (
          <Card key={s.id} withBorder radius="md">
            <Group justify="space-between" mb="xs" wrap="nowrap">
              <div>
                <Text fw={600}>{s.label}</Text>
                <Text size="xs" c="dimmed">
                  {label(SOURCE_TYPE, s.source_type)} · {label(SOURCE_PURPOSE, s.purpose)} · {label(CONTENT_KIND, s.content_kind)}
                </Text>
              </div>
              <Group gap={4} wrap="nowrap">
                <StatusBadge value={s.availability} labels={AVAILABILITY} />
                {can.write && (
                  <>
                    <ActionIcon variant="subtle" onClick={() => setEdit(s)} aria-label="Bearbeiten">
                      <IconEdit size={16} />
                    </ActionIcon>
                    <ActionIcon variant="subtle" color="red" onClick={() => confirmDelete(`Quelle „${s.label}“`, () => del.mutate(s.id))} aria-label="Löschen">
                      <IconTrash size={16} />
                    </ActionIcon>
                  </>
                )}
              </Group>
            </Group>
            <Stack gap="xs">
              <LinkValue value={s.location} />
              {s.description && <Text size="sm">{s.description}</Text>}
              {s.access_notes && <Field label="Zugriffshinweise">{s.access_notes}</Field>}
              {s.sha256 && (
                <Field label="SHA256">
                  <Code style={{ wordBreak: 'break-all' }}>{s.sha256}</Code>
                </Field>
              )}
              {s.last_verified_at && (
                <Text size="xs" c="dimmed">
                  Zuletzt geprüft: {formatDate(s.last_verified_at)}
                </Text>
              )}
            </Stack>
          </Card>
        ))}
      </SimpleGrid>
      {edit && <SourceModal versionId={versionId} source={edit === 'new' ? null : edit} onClose={() => setEdit(null)} />}
    </Stack>
  );
}
