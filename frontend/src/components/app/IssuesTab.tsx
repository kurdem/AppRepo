import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Accordion,
  ActionIcon,
  Badge,
  Button,
  Checkbox,
  Group,
  Modal,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconEdit, IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../../api/client';
import type { Application, Issue, IssueInput, UserRef, VersionListItem } from '../../api/types';
import { useAuth } from '../../lib/auth';
import { ISSUE_STATUS, formatDate, options } from '../../lib/labels';
import { CommandBlock, EmptyState, ErrorBox, Field, Loading, StatusBadge, blankNulls, confirmDelete, notifyError, notifySuccess, nullify } from '../common';

const EMPTY: IssueInput = {
  title: '',
  version_id: null,
  is_cross_version: false,
  description: '',
  symptom: '',
  error_message: '',
  cause: '',
  resolution: '',
  workaround: '',
  status: 'open',
  reported_on: new Date().toISOString().slice(0, 10),
  responsible_user_id: null,
};

export function IssueModal({ appId, versions, issue, defaultVersionId, onClose }: {
  appId: string;
  versions: VersionListItem[];
  issue: Issue | null;
  defaultVersionId: string | null;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const members = useQuery({ queryKey: ['members'], queryFn: () => api.get<UserRef[]>('/members') });
  const initial: IssueInput = issue
    ? (blankNulls(Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (issue as unknown as Record<string, unknown>)[k]]))) as unknown as IssueInput)
    : { ...EMPTY, version_id: defaultVersionId };
  if (issue) {
    initial.version_id = issue.version_id;
    initial.responsible_user_id = issue.responsible_user_id;
  }
  const form = useForm<IssueInput>({
    initialValues: initial,
    validate: {
      title: (v) => (v.trim() ? null : 'Pflichtfeld'),
      version_id: (v, all) => (!v && !all.is_cross_version ? 'Version wählen oder als versionsübergreifend markieren' : null),
    },
  });
  const save = useMutation({
    mutationFn: (v: IssueInput) => {
      const body = { ...nullify(v), title: v.title.trim() };
      return issue ? api.put<Issue>(`/issues/${issue.id}`, body) : api.post<Issue>(`/applications/${appId}/issues`, body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['issues'] });
      qc.invalidateQueries({ queryKey: ['versions', appId] });
      notifySuccess('Problem gespeichert');
      onClose();
    },
    onError: notifyError,
  });

  return (
    <Modal opened onClose={onClose} title={issue ? 'Problem bearbeiten' : 'Problem erfassen'} size="xl">
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack>
          <TextInput label="Titel" required {...form.getInputProps('title')} />
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <Select label="Betroffene Version" data={versions.map((v) => ({ value: v.id, label: v.version }))} clearable {...form.getInputProps('version_id')} />
            <Select label="Status" data={options(ISSUE_STATUS)} allowDeselect={false} {...form.getInputProps('status')} />
            <TextInput label="Datum" type="date" {...form.getInputProps('reported_on')} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Select
              label="Verantwortlicher"
              data={(members.data ?? []).map((u) => ({ value: u.id, label: u.display_name }))}
              searchable
              clearable
              {...form.getInputProps('responsible_user_id')}
            />
            <Checkbox mt="xl" label="Versionsübergreifend (bei allen Versionen anzeigen)" {...form.getInputProps('is_cross_version', { type: 'checkbox' })} />
          </SimpleGrid>
          <Textarea label="Beschreibung" autosize minRows={2} {...form.getInputProps('description')} />
          <Textarea label="Fehlerbild" autosize minRows={2} {...form.getInputProps('symptom')} />
          <Textarea label="Fehlermeldung" autosize minRows={2} styles={{ input: { fontFamily: 'var(--mantine-font-family-monospace)' } }} {...form.getInputProps('error_message')} />
          <Textarea label="Ursache" autosize minRows={2} {...form.getInputProps('cause')} />
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Textarea label="Lösung" autosize minRows={3} {...form.getInputProps('resolution')} />
            <Textarea label="Workaround" autosize minRows={3} {...form.getInputProps('workaround')} />
          </SimpleGrid>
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

export function IssueList({ issues, onEdit, onDelete, showApp = false }: {
  issues: Issue[];
  onEdit?: (i: Issue) => void;
  onDelete?: (i: Issue) => void;
  showApp?: boolean;
}) {
  if (issues.length === 0) return <EmptyState>Keine Probleme dokumentiert.</EmptyState>;
  return (
    <Accordion variant="separated" multiple>
      {issues.map((i) => (
        <Accordion.Item key={i.id} value={i.id}>
          <Accordion.Control>
            <Group justify="space-between" wrap="nowrap" pr="sm">
              <div>
                <Text fw={600} size="sm">
                  {i.title}
                </Text>
                <Text size="xs" c="dimmed">
                  {showApp && `${i.application_name} · `}
                  {i.is_cross_version ? 'Versionsübergreifend' : `Version ${i.version ?? '(gelöscht)'}`} · {formatDate(i.reported_on)}
                  {i.responsible && ` · ${i.responsible.display_name}`}
                </Text>
              </div>
              <Group gap={6} wrap="nowrap">
                {i.is_cross_version && (
                  <Badge size="sm" variant="outline">
                    alle Versionen
                  </Badge>
                )}
                <StatusBadge value={i.status} labels={ISSUE_STATUS} />
              </Group>
            </Group>
          </Accordion.Control>
          <Accordion.Panel>
            <Stack gap="sm">
              <SimpleGrid cols={{ base: 1, md: 2 }}>
                <Field label="Beschreibung">{i.description && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{i.description}</Text>}</Field>
                <Field label="Fehlerbild">{i.symptom && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{i.symptom}</Text>}</Field>
              </SimpleGrid>
              {i.error_message && <CommandBlock label="Fehlermeldung" value={i.error_message} />}
              <Field label="Ursache">{i.cause && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{i.cause}</Text>}</Field>
              <SimpleGrid cols={{ base: 1, md: 2 }}>
                <Field label="Lösung">{i.resolution && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{i.resolution}</Text>}</Field>
                <Field label="Workaround">{i.workaround && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{i.workaround}</Text>}</Field>
              </SimpleGrid>
              {(onEdit || onDelete) && (
                <Group justify="flex-end" gap="xs">
                  {onEdit && (
                    <Button size="xs" variant="light" leftSection={<IconEdit size={14} />} onClick={() => onEdit(i)}>
                      Bearbeiten
                    </Button>
                  )}
                  {onDelete && (
                    <ActionIcon variant="subtle" color="red" onClick={() => onDelete(i)} aria-label="Löschen">
                      <IconTrash size={16} />
                    </ActionIcon>
                  )}
                </Group>
              )}
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>
      ))}
    </Accordion>
  );
}

export default function IssuesTab({ app, versions, versionId }: { app: Application; versions: VersionListItem[]; versionId: string | null }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [scope, setScope] = useState(versionId ? 'version' : 'all');
  const [edit, setEdit] = useState<Issue | null | 'new'>(null);
  const effectiveScope = versionId ? scope : 'all';
  const q = useQuery({
    queryKey: ['issues', app.id, effectiveScope, versionId],
    queryFn: () =>
      effectiveScope === 'version' ? api.get<Issue[]>(`/versions/${versionId}/issues`) : api.get<Issue[]>(`/applications/${app.id}/issues`),
  });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/issues/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['issues'] });
      notifySuccess('Problem gelöscht');
    },
    onError: notifyError,
  });
  const vname = versions.find((v) => v.id === versionId)?.version;

  return (
    <Stack>
      <Group justify="space-between">
        {versionId ? (
          <SegmentedControl
            value={effectiveScope}
            onChange={setScope}
            data={[
              { value: 'version', label: `Version ${vname} (inkl. versionsübergreifend)` },
              { value: 'all', label: 'Alle Versionen' },
            ]}
          />
        ) : (
          <span />
        )}
        {can.write && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setEdit('new')}>
            Problem erfassen
          </Button>
        )}
      </Group>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <IssueList
          issues={q.data}
          onEdit={can.write ? (i) => setEdit(i) : undefined}
          onDelete={can.write ? (i) => confirmDelete(`Problem „${i.title}“`, () => del.mutate(i.id)) : undefined}
        />
      )}
      {edit && (
        <IssueModal appId={app.id} versions={versions} issue={edit === 'new' ? null : edit} defaultVersionId={versionId} onClose={() => setEdit(null)} />
      )}
    </Stack>
  );
}
