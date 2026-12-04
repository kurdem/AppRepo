import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ActionIcon, Button, Grid, Group, NavLink, Paper, Select, Stack, Text, TextInput, Textarea, Title } from '@mantine/core';
import { IconEdit, IconFileText, IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../../api/client';
import type { Application, DocumentItem, VersionListItem } from '../../api/types';
import { useAuth } from '../../lib/auth';
import { formatDate } from '../../lib/labels';
import { EmptyState, ErrorBox, Loading, Markdown, confirmDelete, notifyError, notifySuccess } from '../common';

interface Draft {
  id: string | null;
  title: string;
  content: string;
  version_id: string | null;
}

export default function DocumentsTab({ app, versions }: { app: Application; versions: VersionListItem[] }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const q = useQuery({ queryKey: ['documents', app.id], queryFn: () => api.get<DocumentItem[]>(`/applications/${app.id}/documents`) });

  const save = useMutation({
    mutationFn: (d: Draft) =>
      d.id
        ? api.put<DocumentItem>(`/documents/${d.id}`, { title: d.title, content: d.content })
        : api.post<DocumentItem>(`/applications/${app.id}/documents`, { title: d.title, content: d.content, version_id: d.version_id }),
    onSuccess: (doc) => {
      qc.invalidateQueries({ queryKey: ['documents', app.id] });
      setSelected(doc.id);
      setDraft(null);
      notifySuccess('Dokument gespeichert');
    },
    onError: notifyError,
  });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/documents/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['documents', app.id] });
      setSelected(null);
    },
    onError: notifyError,
  });

  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const docs = q.data!;
  const current = docs.find((d) => d.id === selected) ?? docs[0];
  const vname = (id: string | null) => versions.find((v) => v.id === id)?.version;

  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 3 }}>
        <Paper withBorder p="xs" radius="md">
          <Stack gap={2}>
            {docs.map((d) => (
              <NavLink
                key={d.id}
                label={d.title}
                description={d.version_id ? `Version ${vname(d.version_id) ?? ''}` : 'Applikation'}
                leftSection={<IconFileText size={16} />}
                active={current?.id === d.id && !draft}
                onClick={() => {
                  setSelected(d.id);
                  setDraft(null);
                }}
              />
            ))}
            {docs.length === 0 && (
              <Text size="sm" c="dimmed" p="xs">
                Noch keine Dokumente.
              </Text>
            )}
            {can.write && (
              <Button mt="xs" variant="light" size="xs" leftSection={<IconPlus size={14} />} onClick={() => setDraft({ id: null, title: '', content: '', version_id: null })}>
                Neues Dokument
              </Button>
            )}
          </Stack>
        </Paper>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 9 }}>
        {draft ? (
          <Paper withBorder p="md" radius="md">
            <Stack>
              <TextInput label="Titel" required value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.currentTarget.value })} />
              {!draft.id && (
                <Select
                  label="Bezug"
                  placeholder="Applikation (alle Versionen)"
                  data={versions.map((v) => ({ value: v.id, label: `Version ${v.version}` }))}
                  value={draft.version_id}
                  onChange={(v) => setDraft({ ...draft, version_id: v })}
                  clearable
                />
              )}
              <Textarea
                label="Inhalt (Markdown)"
                autosize
                minRows={14}
                value={draft.content}
                onChange={(e) => setDraft({ ...draft, content: e.currentTarget.value })}
                styles={{ input: { fontFamily: 'var(--mantine-font-family-monospace)', fontSize: 13 } }}
              />
              <Group justify="flex-end">
                <Button variant="default" onClick={() => setDraft(null)}>
                  Abbrechen
                </Button>
                <Button loading={save.isPending} disabled={!draft.title.trim()} onClick={() => save.mutate(draft)}>
                  Speichern
                </Button>
              </Group>
            </Stack>
          </Paper>
        ) : current ? (
          <Paper withBorder p="md" radius="md">
            <Group justify="space-between" mb="sm" wrap="nowrap">
              <div>
                <Title order={4}>{current.title}</Title>
                <Text size="xs" c="dimmed">
                  Geändert {formatDate(current.updated_at)}
                </Text>
              </div>
              {can.write && (
                <Group gap={4}>
                  <ActionIcon variant="subtle" onClick={() => setDraft({ id: current.id, title: current.title, content: current.content, version_id: current.version_id })} aria-label="Bearbeiten">
                    <IconEdit size={18} />
                  </ActionIcon>
                  <ActionIcon variant="subtle" color="red" onClick={() => confirmDelete(`Dokument „${current.title}“`, () => del.mutate(current.id))} aria-label="Löschen">
                    <IconTrash size={18} />
                  </ActionIcon>
                </Group>
              )}
            </Group>
            <Markdown>{current.content}</Markdown>
          </Paper>
        ) : (
          <EmptyState>
            Allgemeine Dokumentation (z. B. Lizenzierung, Konfigurationsvorgaben, Betriebshinweise). Die Installationsanleitung je Version befindet sich im Tab „Installation“.
          </EmptyState>
        )}
      </Grid.Col>
    </Grid>
  );
}
