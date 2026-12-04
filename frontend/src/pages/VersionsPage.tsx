import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { Badge, Group, MultiSelect, Pagination, Paper, Select, Stack, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconSearch } from '@tabler/icons-react';
import { api } from '../api/client';
import type { Page, VersionListItem } from '../api/types';
import { INSTALLER_TYPE, VERSION_STATUS, formatDate, label, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, StatusBadge } from '../components/common';

const PAGE_SIZE = 50;

export default function VersionsPage() {
  const navigate = useNavigate();
  const [qInput, setQInput] = useState('');
  const [q] = useDebouncedValue(qInput, 300);
  const [status, setStatus] = useState<string[]>([]);
  const [types, setTypes] = useState<string[]>([]);
  const [eos, setEos] = useState('');
  const [sort, setSort] = useState('updated_at');
  const [page, setPage] = useState(1);
  const today = new Date().toISOString().slice(0, 10);

  const params = {
    q,
    status,
    installer_type: types,
    eos_before: eos || undefined,
    sort,
    order: sort === 'application' || sort === 'end_of_support_date' ? 'asc' : 'desc',
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  };
  const data = useQuery({
    queryKey: ['all-versions', params],
    queryFn: () => api.get<Page<VersionListItem>>('/versions', params),
    placeholderData: (prev) => prev,
  });

  return (
    <Stack>
      <PageHeader title="Versionsübersicht" subtitle={data.data ? `${data.data.total} Versionen` : undefined} />
      <Paper withBorder p="md" radius="md">
        <Group grow align="flex-end" wrap="wrap">
          <TextInput label="Suche" placeholder="Applikation, Hersteller, Version, Build" leftSection={<IconSearch size={16} />} value={qInput} onChange={(e) => { setQInput(e.currentTarget.value); setPage(1); }} />
          <MultiSelect label="Status" data={options(VERSION_STATUS)} value={status} onChange={(v) => { setStatus(v); setPage(1); }} clearable />
          <MultiSelect label="Installer-Typ" data={options(INSTALLER_TYPE)} value={types} onChange={(v) => { setTypes(v); setPage(1); }} clearable />
          <TextInput label="Support-Ende vor" type="date" value={eos} onChange={(e) => { setEos(e.currentTarget.value); setPage(1); }} />
          <Select
            label="Sortierung"
            data={[
              { value: 'updated_at', label: 'Zuletzt geändert' },
              { value: 'application', label: 'Applikation' },
              { value: 'release_date', label: 'Veröffentlichung' },
              { value: 'end_of_support_date', label: 'Support-Ende' },
            ]}
            value={sort}
            onChange={(v) => v && setSort(v)}
            allowDeselect={false}
          />
        </Group>
      </Paper>
      {data.error && <ErrorBox error={data.error} />}
      {data.isLoading ? (
        <Loading />
      ) : (
        data.data && (
          <Paper withBorder radius="md">
            <Table.ScrollContainer minWidth={900}>
              <Table highlightOnHover>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Applikation</Table.Th>
                    <Table.Th>Version</Table.Th>
                    <Table.Th>Status</Table.Th>
                    <Table.Th>Installer</Table.Th>
                    <Table.Th>Veröffentlicht</Table.Th>
                    <Table.Th>Paketiert</Table.Th>
                    <Table.Th>Support-Ende</Table.Th>
                    <Table.Th>Probleme</Table.Th>
                    <Table.Th>Geändert</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {data.data.items.length === 0 && (
                    <Table.Tr>
                      <Table.Td colSpan={9}>
                        <Text c="dimmed" ta="center" py="md">
                          Keine Versionen gefunden.
                        </Text>
                      </Table.Td>
                    </Table.Tr>
                  )}
                  {data.data.items.map((v) => (
                    <Table.Tr key={v.id} className="clickable-row" onClick={() => navigate(`/applications/${v.application_id}?version=${v.id}&tab=installation`)}>
                      <Table.Td>
                        <Text size="sm" fw={600}>
                          {v.application_name}
                        </Text>
                        <Text size="xs" c="dimmed">
                          {v.application_vendor}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        {v.version}
                        {v.vendor_build && (
                          <Text span size="xs" c="dimmed">
                            {' '}
                            ({v.vendor_build})
                          </Text>
                        )}
                      </Table.Td>
                      <Table.Td>
                        <StatusBadge value={v.status} labels={VERSION_STATUS} />
                      </Table.Td>
                      <Table.Td>{label(INSTALLER_TYPE, v.installer_type)}</Table.Td>
                      <Table.Td>{formatDate(v.release_date)}</Table.Td>
                      <Table.Td>{formatDate(v.packaging_date)}</Table.Td>
                      <Table.Td>
                        <Text size="sm" c={v.end_of_support_date && v.end_of_support_date < today ? 'red' : undefined}>
                          {formatDate(v.end_of_support_date)}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        {v.open_issue_count > 0 ? (
                          <Badge color="red" variant="light">
                            {v.open_issue_count}
                          </Badge>
                        ) : (
                          '–'
                        )}
                      </Table.Td>
                      <Table.Td>{formatDate(v.updated_at)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
            {data.data.total > PAGE_SIZE && (
              <Group justify="center" p="sm">
                <Pagination total={Math.ceil(data.data.total / PAGE_SIZE)} value={page} onChange={setPage} />
              </Group>
            )}
          </Paper>
        )
      )}
    </Stack>
  );
}
