import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Badge, Code, Group, Paper, Select, Stack, Table, Text, Timeline } from '@mantine/core';
import { api } from '../../api/client';
import type { ChangeLogEntry, VersionListItem } from '../../api/types';
import { CHANGE_ACTION, ENTITY_TYPE, formatDate, label } from '../../lib/labels';
import { EmptyState, ErrorBox, Loading } from '../common';

function fmt(v: unknown): string {
  if (v === null || v === undefined || v === '') return '–';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

const ACTION_COLOR: Record<string, string> = { create: 'teal', update: 'blue', delete: 'red' };

export default function ChangeLogTab({ appId, versions }: { appId: string; versions: VersionListItem[] }) {
  const [versionId, setVersionId] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ['changelog', appId, versionId],
    queryFn: () => api.get<ChangeLogEntry[]>(`/applications/${appId}/changelog`, { version_id: versionId }),
  });
  const vname = (id: string | null) => versions.find((v) => v.id === id)?.version;

  return (
    <Stack>
      <Group>
        <Select
          placeholder="Alle Versionen"
          data={versions.map((v) => ({ value: v.id, label: v.version }))}
          value={versionId}
          onChange={setVersionId}
          clearable
          w={220}
        />
      </Group>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && q.data.length === 0 && <EmptyState>Keine Änderungen protokolliert.</EmptyState>}
      {q.data && q.data.length > 0 && (
        <Paper withBorder p="md" radius="md">
          <Timeline bulletSize={14} lineWidth={2}>
            {q.data.map((e) => (
              <Timeline.Item
                key={e.id}
                color={ACTION_COLOR[e.action]}
                title={
                  <Group gap="xs">
                    <Text fw={600} size="sm">
                      {e.summary ?? `${label(ENTITY_TYPE, e.entity_type)} ${label(CHANGE_ACTION, e.action)}`}
                    </Text>
                    <Badge size="xs" variant="light" color={ACTION_COLOR[e.action]}>
                      {label(ENTITY_TYPE, e.entity_type)}
                    </Badge>
                    {vname(e.version_id) && (
                      <Badge size="xs" variant="outline">
                        {vname(e.version_id)}
                      </Badge>
                    )}
                  </Group>
                }
              >
                <Text size="xs" c="dimmed">
                  {formatDate(e.created_at)} · {e.user?.display_name ?? (e.api_token_id ? 'API-Token' : 'System')}
                </Text>
                {e.action === 'update' && Object.keys(e.changes).length > 0 && (
                  <Table mt={4} withTableBorder fz="xs" layout="fixed">
                    <Table.Tbody>
                      {Object.entries(e.changes).map(([field, [oldV, newV]]) => (
                        <Table.Tr key={field}>
                          <Table.Td w={180}>
                            <Code>{field}</Code>
                          </Table.Td>
                          <Table.Td style={{ wordBreak: 'break-all' }} c="red.7">
                            {fmt(oldV).slice(0, 300)}
                          </Table.Td>
                          <Table.Td style={{ wordBreak: 'break-all' }} c="teal.8">
                            {fmt(newV).slice(0, 300)}
                          </Table.Td>
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                )}
              </Timeline.Item>
            ))}
          </Timeline>
        </Paper>
      )}
    </Stack>
  );
}
