import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useSearchParams } from 'react-router';
import {
  Badge,
  Button,
  Checkbox,
  Group,
  MultiSelect,
  Pagination,
  Paper,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  UnstyledButton,
} from '@mantine/core';
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks';
import { IconChevronDown, IconChevronUp, IconFilterOff, IconPlus, IconSearch } from '@tabler/icons-react';
import { api } from '../api/client';
import type { ApplicationListItem, Facets, Page, UserRef } from '../api/types';
import { useAuth } from '../lib/auth';
import { APP_STATUS, ARCHITECTURE, PLATFORM, formatDate, label, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, StatusBadge } from '../components/common';

const PAGE_SIZE = 50;

export default function ApplicationsPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [sp, setSp] = useSearchParams();
  const [qInput, setQInput] = useState(sp.get('q') ?? '');
  const [q] = useDebouncedValue(qInput, 300);
  const isMobile = useMediaQuery('(max-width: 48em)', false, { getInitialValueInEffect: false });
  const [showFilters, setShowFilters] = useState(!isMobile);

  const list = (k: string) => sp.getAll(k);
  const setParam = (k: string, v: string | string[] | null) => {
    const next = new URLSearchParams(sp);
    next.delete(k);
    if (Array.isArray(v)) v.forEach((x) => next.append(k, x));
    else if (v) next.set(k, v);
    next.delete('page');
    setSp(next, { replace: true });
  };
  const page = Number(sp.get('page') ?? 1);
  const sort = sp.get('sort') ?? 'name';
  const order = sp.get('order') ?? 'asc';

  const params = {
    q,
    vendor: list('vendor'),
    category: list('category'),
    platform: list('platform'),
    architecture: list('architecture'),
    status: list('status'),
    tag: list('tag'),
    owner_user_id: sp.get('owner'),
    version: sp.get('version'),
    without_owner: sp.get('without_owner') ? true : undefined,
    has_open_issues: sp.get('has_open_issues') ? true : undefined,
    updated_after: sp.get('updated_after') ? `${sp.get('updated_after')}T00:00:00Z` : undefined,
    sort,
    order,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  };

  const facets = useQuery({ queryKey: ['facets'], queryFn: () => api.get<Facets>('/applications/facets') });
  const members = useQuery({ queryKey: ['members'], queryFn: () => api.get<UserRef[]>('/members') });
  const apps = useQuery({
    queryKey: ['applications', params],
    queryFn: () => api.get<Page<ApplicationListItem>>('/applications', params),
    placeholderData: (prev) => prev,
  });

  const sortBy = (col: string) => {
    const next = new URLSearchParams(sp);
    next.set('sort', col);
    next.set('order', sort === col && order === 'asc' ? 'desc' : 'asc');
    setSp(next, { replace: true });
  };
  const Th = ({ col, children }: { col: string; children: React.ReactNode }) => (
    <Table.Th>
      <UnstyledButton onClick={() => sortBy(col)} fw={600} fz="sm">
        <Group gap={4} wrap="nowrap">
          {children}
          {sort === col && (order === 'asc' ? <IconChevronUp size={14} /> : <IconChevronDown size={14} />)}
        </Group>
      </UnstyledButton>
    </Table.Th>
  );

  return (
    <Stack>
      <PageHeader
        title="Applikationen"
        subtitle={apps.data ? `${apps.data.total} Applikationen` : undefined}
        actions={
          <>
            <Button variant="default" onClick={() => setShowFilters((s) => !s)}>
              {showFilters ? 'Filter ausblenden' : 'Filter einblenden'}
            </Button>
            {can.write && (
              <Button leftSection={<IconPlus size={16} />} onClick={() => navigate('/applications/new')}>
                Neue Applikation
              </Button>
            )}
          </>
        }
      />

      <Paper withBorder p="md" radius="md">
        <Stack gap="sm">
          <TextInput
            placeholder="Name, Hersteller, Kategorie, Beschreibung oder Tag…"
            leftSection={<IconSearch size={16} />}
            value={qInput}
            onChange={(e) => {
              setQInput(e.currentTarget.value);
              setParam('q', e.currentTarget.value || null);
            }}
          />
          {showFilters && (
            <>
              <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
                <MultiSelect label="Hersteller" data={facets.data?.vendors ?? []} value={list('vendor')} onChange={(v) => setParam('vendor', v)} searchable clearable />
                <MultiSelect label="Kategorie" data={facets.data?.categories ?? []} value={list('category')} onChange={(v) => setParam('category', v)} searchable clearable />
                <MultiSelect label="Status" data={options(APP_STATUS)} value={list('status')} onChange={(v) => setParam('status', v)} clearable />
                <MultiSelect label="Tags" data={facets.data?.tags ?? []} value={list('tag')} onChange={(v) => setParam('tag', v)} searchable clearable />
                <MultiSelect label="Plattform" data={options(PLATFORM)} value={list('platform')} onChange={(v) => setParam('platform', v)} clearable />
                <MultiSelect label="Architektur" data={options(ARCHITECTURE)} value={list('architecture')} onChange={(v) => setParam('architecture', v)} clearable />
                <Select
                  label="Owner"
                  data={(members.data ?? []).map((u) => ({ value: u.id, label: u.display_name }))}
                  value={sp.get('owner')}
                  onChange={(v) => setParam('owner', v)}
                  searchable
                  clearable
                />
                <TextInput label="Version enthält" value={sp.get('version') ?? ''} onChange={(e) => setParam('version', e.currentTarget.value || null)} />
                <TextInput label="Geändert seit" type="date" value={sp.get('updated_after') ?? ''} onChange={(e) => setParam('updated_after', e.currentTarget.value || null)} />
              </SimpleGrid>
              <Group justify="space-between">
                <Group>
                  <Checkbox label="Ohne Owner" checked={!!sp.get('without_owner')} onChange={(e) => setParam('without_owner', e.currentTarget.checked ? '1' : null)} />
                  <Checkbox label="Mit offenen Problemen" checked={!!sp.get('has_open_issues')} onChange={(e) => setParam('has_open_issues', e.currentTarget.checked ? '1' : null)} />
                </Group>
                <Button
                  variant="subtle"
                  leftSection={<IconFilterOff size={16} />}
                  onClick={() => {
                    setQInput('');
                    setSp(new URLSearchParams(), { replace: true });
                  }}
                >
                  Filter zurücksetzen
                </Button>
              </Group>
            </>
          )}
        </Stack>
      </Paper>

      {apps.error && <ErrorBox error={apps.error} />}
      {apps.isLoading ? (
        <Loading />
      ) : (
        apps.data && (
          <Paper withBorder radius="md">
            <Table.ScrollContainer minWidth={900}>
              <Table highlightOnHover verticalSpacing="sm">
                <Table.Thead>
                  <Table.Tr>
                    <Th col="name">Applikation</Th>
                    <Th col="vendor">Hersteller</Th>
                    <Table.Th>Aktuelle Version</Table.Th>
                    <Table.Th>Kategorie</Table.Th>
                    <Table.Th>Plattform</Table.Th>
                    <Table.Th>Owner</Table.Th>
                    <Th col="status">Status</Th>
                    <Table.Th>Probleme</Table.Th>
                    <Th col="updated_at">Geändert</Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {apps.data.items.length === 0 && (
                    <Table.Tr>
                      <Table.Td colSpan={9}>
                        <Text c="dimmed" ta="center" py="md">
                          Keine Applikationen gefunden.
                        </Text>
                      </Table.Td>
                    </Table.Tr>
                  )}
                  {apps.data.items.map((a) => (
                    <Table.Tr key={a.id} className="clickable-row" onClick={() => navigate(`/applications/${a.id}`)}>
                      <Table.Td>
                        <Text component={Link} to={`/applications/${a.id}`} fw={600} size="sm" onClick={(e) => e.stopPropagation()}>
                          {a.name}
                        </Text>
                        {a.tags.length > 0 && (
                          <Group gap={4} mt={2}>
                            {a.tags.slice(0, 4).map((t) => (
                              <Badge key={t} size="xs" variant="outline" color="gray">
                                {t}
                              </Badge>
                            ))}
                          </Group>
                        )}
                      </Table.Td>
                      <Table.Td>{a.vendor}</Table.Td>
                      <Table.Td>
                        {a.latest_version ?? <Text c="dimmed">–</Text>}
                        {a.version_count > 1 && (
                          <Text span size="xs" c="dimmed">
                            {' '}
                            ({a.version_count})
                          </Text>
                        )}
                      </Table.Td>
                      <Table.Td>{a.category ?? '–'}</Table.Td>
                      <Table.Td>
                        {label(PLATFORM, a.platform)} / {label(ARCHITECTURE, a.architecture)}
                      </Table.Td>
                      <Table.Td>{a.owner?.display_name ?? <Text c="orange" size="sm">kein Owner</Text>}</Table.Td>
                      <Table.Td>
                        <StatusBadge value={a.status} labels={APP_STATUS} />
                      </Table.Td>
                      <Table.Td>
                        {a.open_issue_count > 0 ? (
                          <Badge color="red" variant="light">
                            {a.open_issue_count} offen
                          </Badge>
                        ) : (
                          '–'
                        )}
                      </Table.Td>
                      <Table.Td>{formatDate(a.updated_at)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
            {apps.data.total > PAGE_SIZE && (
              <Group justify="center" p="sm">
                <Pagination
                  total={Math.ceil(apps.data.total / PAGE_SIZE)}
                  value={page}
                  onChange={(p) => {
                    const next = new URLSearchParams(sp);
                    next.set('page', String(p));
                    setSp(next);
                  }}
                />
              </Group>
            )}
          </Paper>
        )
      )}
    </Stack>
  );
}
