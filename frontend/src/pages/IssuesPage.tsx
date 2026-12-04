import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { Anchor, Group, MultiSelect, Pagination, Paper, Stack, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconSearch } from '@tabler/icons-react';
import { api } from '../api/client';
import type { Issue, Page } from '../api/types';
import { ISSUE_STATUS, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader } from '../components/common';
import { IssueList } from '../components/app/IssuesTab';

const PAGE_SIZE = 50;

export default function IssuesPage() {
  const [qInput, setQInput] = useState('');
  const [q] = useDebouncedValue(qInput, 300);
  const [status, setStatus] = useState<string[]>(['open', 'in_progress', 'workaround']);
  const [page, setPage] = useState(1);
  const params = { q, status, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE };
  const data = useQuery({
    queryKey: ['issues', 'all', params],
    queryFn: () => api.get<Page<Issue>>('/issues', params),
    placeholderData: (prev) => prev,
  });

  return (
    <Stack>
      <PageHeader
        title="Probleme und Workarounds"
        subtitle="Bekannte Fehler aller Applikationen. Bearbeitung erfolgt in der jeweiligen Applikation."
      />
      <Paper withBorder p="md" radius="md">
        <Group grow align="flex-end">
          <TextInput label="Suche" placeholder="Titel, Fehlermeldung, Beschreibung" leftSection={<IconSearch size={16} />} value={qInput} onChange={(e) => { setQInput(e.currentTarget.value); setPage(1); }} />
          <MultiSelect label="Status" data={options(ISSUE_STATUS)} value={status} onChange={(v) => { setStatus(v); setPage(1); }} clearable />
        </Group>
      </Paper>
      {data.error && <ErrorBox error={data.error} />}
      {data.isLoading && <Loading />}
      {data.data && (
        <>
          <IssueList issues={data.data.items} showApp />
          <Group justify="space-between">
            <span />
            {data.data.total > PAGE_SIZE && <Pagination total={Math.ceil(data.data.total / PAGE_SIZE)} value={page} onChange={setPage} />}
          </Group>
          {data.data.items.length > 0 && (
            <Stack gap={2}>
              {Array.from(new Map(data.data.items.map((i) => [i.application_id, i.application_name])).entries()).map(([id, name]) => (
                <Anchor key={id} component={Link} to={`/applications/${id}?tab=issues`} size="xs">
                  → {name}: Probleme bearbeiten
                </Anchor>
              ))}
            </Stack>
          )}
        </>
      )}
    </Stack>
  );
}
