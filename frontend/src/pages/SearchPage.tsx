import { useQuery } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router';
import { Badge, Group, Paper, Stack, Text } from '@mantine/core';
import { api } from '../api/client';
import type { SearchHit } from '../api/types';
import { SEARCH_TYPE } from '../lib/labels';
import { EmptyState, ErrorBox, Loading, PageHeader } from '../components/common';

const TAB_FOR: Record<string, string> = {
  application: 'overview',
  version: 'installation',
  packaging: 'packaging',
  issue: 'issues',
  document: 'documents',
  source: 'sources',
};
const COLOR: Record<string, string> = {
  application: 'blue',
  version: 'teal',
  packaging: 'grape',
  issue: 'red',
  document: 'orange',
  source: 'cyan',
};

function Highlight({ text, term }: { text: string; term: string }) {
  const idx = text.toLowerCase().indexOf(term.toLowerCase());
  if (idx < 0 || !term) return <>{text}</>;
  return (
    <>
      {text.slice(0, idx)}
      <mark>{text.slice(idx, idx + term.length)}</mark>
      {text.slice(idx + term.length)}
    </>
  );
}

export default function SearchPage() {
  const [sp] = useSearchParams();
  const navigate = useNavigate();
  const q = sp.get('q') ?? '';
  const res = useQuery({
    queryKey: ['search', q],
    queryFn: () => api.get<{ total: number; hits: SearchHit[] }>('/search', { q, limit: 50 }),
    enabled: q.length >= 2,
  });

  const open = (h: SearchHit) => {
    const params = new URLSearchParams({ tab: TAB_FOR[h.type] });
    if (h.version_id) params.set('version', h.version_id);
    navigate(`/applications/${h.application_id}?${params.toString()}`);
  };

  return (
    <Stack>
      <PageHeader title={`Suche: „${q}“`} subtitle={res.data ? `${res.data.total} Treffer` : undefined} />
      {res.isLoading && <Loading />}
      {res.error && <ErrorBox error={res.error} />}
      {res.data && res.data.hits.length === 0 && <EmptyState>Keine Treffer.</EmptyState>}
      {res.data?.hits.map((h) => (
        <Paper key={`${h.type}-${h.object_id}`} withBorder p="sm" radius="md" className="clickable-row" onClick={() => open(h)}>
          <Group justify="space-between" wrap="nowrap">
            <div style={{ minWidth: 0 }}>
              <Text fw={600} size="sm">
                {h.title}
              </Text>
              <Text size="xs" c="dimmed">
                {h.application_name}
                {h.version && ` · Version ${h.version}`} · Feld: {h.field}
              </Text>
              <Text size="sm" mt={4} ff={h.type === 'version' || h.type === 'packaging' ? 'monospace' : undefined} style={{ wordBreak: 'break-word' }}>
                <Highlight text={h.snippet} term={q} />
              </Text>
            </div>
            <Badge color={COLOR[h.type]} variant="light">
              {SEARCH_TYPE[h.type]}
            </Badge>
          </Group>
        </Paper>
      ))}
    </Stack>
  );
}
