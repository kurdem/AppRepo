import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router';
import { Anchor, Card, Group, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core';
import { IconAlertCircle, IconApps, IconStack2 } from '@tabler/icons-react';
import { api } from '../api/client';
import type { AppRef, Dashboard, Kpi, TenantOverview, VersionRef } from '../api/types';
import { useAuth } from '../lib/auth';
import { APP_STATUS, TENANT_STATUS, VERSION_STATUS, formatDate } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, Section, StatusBadge } from '../components/common';

function Stat({ label, value, icon }: { label: string; value: number; icon: React.ReactNode }) {
  return (
    <Card withBorder radius="md" p="md">
      <Group justify="space-between">
        <div>
          <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
            {label}
          </Text>
          <Text fw={700} size="xl">
            {value}
          </Text>
        </div>
        {icon}
      </Group>
    </Card>
  );
}

function AppList({ title, kpi, filterLink, hint }: { title: string; kpi: Kpi<AppRef>; filterLink?: string; hint: string }) {
  return (
    <Section
      title={`${title} (${kpi.count})`}
      actions={
        filterLink && kpi.count > 0 ? (
          <Anchor component={Link} to={filterLink} size="sm">
            Alle anzeigen
          </Anchor>
        ) : undefined
      }
    >
      {kpi.count === 0 ? (
        <Text c="dimmed" size="sm">
          {hint}
        </Text>
      ) : (
        <Stack gap={4}>
          {kpi.items.map((a) => (
            <Group key={a.id} justify="space-between" wrap="nowrap">
              <Anchor component={Link} to={`/applications/${a.id}`} size="sm" truncate>
                {a.vendor} {a.name}
              </Anchor>
              <Text size="xs" c="dimmed">
                {a.info ?? ''}
              </Text>
            </Group>
          ))}
          {kpi.count > kpi.items.length && (
            <Text size="xs" c="dimmed">
              … und {kpi.count - kpi.items.length} weitere
            </Text>
          )}
        </Stack>
      )}
    </Section>
  );
}

function PlatformOverview() {
  const { selectTenant } = useAuth();
  const navigate = useNavigate();
  const q = useQuery({ queryKey: ['admin-overview'], queryFn: () => api.get<TenantOverview[]>('/admin/overview') });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <Section title="Mandantenübergreifende Übersicht">
      <Table.ScrollContainer minWidth={700}>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Mandant</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th ta="right">Benutzer</Table.Th>
              <Table.Th ta="right">Applikationen</Table.Th>
              <Table.Th ta="right">Versionen</Table.Th>
              <Table.Th ta="right">Offene Probleme</Table.Th>
              <Table.Th ta="right">Ohne Owner</Table.Th>
              <Table.Th>Letzte Änderung</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {q.data!.map((t) => (
              <Table.Tr
                key={t.tenant_id}
                className="clickable-row"
                onClick={() => {
                  selectTenant(t.tenant_id);
                  navigate('/applications');
                }}
              >
                <Table.Td>
                  {t.name} <Text span c="dimmed" size="xs">({t.customer_code})</Text>
                </Table.Td>
                <Table.Td>
                  <StatusBadge value={t.status} labels={TENANT_STATUS} />
                </Table.Td>
                <Table.Td ta="right">{t.user_count}</Table.Td>
                <Table.Td ta="right">{t.application_count}</Table.Td>
                <Table.Td ta="right">{t.version_count}</Table.Td>
                <Table.Td ta="right">{t.open_issue_count}</Table.Td>
                <Table.Td ta="right">{t.apps_without_owner}</Table.Td>
                <Table.Td>{formatDate(t.last_change)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Section>
  );
}

export default function DashboardPage() {
  const { me, tenantName } = useAuth();
  const q = useQuery({ queryKey: ['dashboard'], queryFn: () => api.get<Dashboard>('/dashboard') });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;

  return (
    <Stack>
      <PageHeader title="Dashboard" subtitle={tenantName ?? undefined} />
      <SimpleGrid cols={{ base: 1, xs: 3 }}>
        <Stat label="Applikationen" value={d.application_count} icon={<IconApps size={28} color="var(--mantine-color-blue-6)" />} />
        <Stat label="Dokumentierte Versionen" value={d.version_count} icon={<IconStack2 size={28} color="var(--mantine-color-teal-6)" />} />
        <Stat label="Offene Probleme" value={d.open_issue_count} icon={<IconAlertCircle size={28} color="var(--mantine-color-red-6)" />} />
      </SimpleGrid>

      <SimpleGrid cols={{ base: 1, md: 2, xl: 3 }}>
        <AppList title="Ohne Owner" kpi={d.without_owner} filterLink="/applications?without_owner=1" hint="Alle Applikationen haben einen Owner." />
        <AppList title="Ohne Installationsdokumentation" kpi={d.without_install_docs} hint="Für alle Applikationen ist ein Installationsbefehl dokumentiert." />
        <AppList title="Ohne freigegebene Version" kpi={d.without_current_version} hint="Alle Applikationen haben eine freigegebene Version." />
        <AppList title="Mit offenen Problemen" kpi={d.with_open_issues} filterLink="/applications?has_open_issues=1" hint="Keine offenen Probleme." />
        <Section title={`Auslaufende / veraltete Versionen (${d.expiring_versions.count})`}>
          {d.expiring_versions.count === 0 ? (
            <Text c="dimmed" size="sm">
              Keine Versionen mit nahendem Support-Ende.
            </Text>
          ) : (
            <Stack gap={4}>
              {d.expiring_versions.items.map((v: VersionRef) => (
                <Group key={v.id} justify="space-between" wrap="nowrap">
                  <Anchor component={Link} to={`/applications/${v.application_id}?version=${v.id}`} size="sm" truncate>
                    {v.application_name} {v.version}
                  </Anchor>
                  <Group gap={6} wrap="nowrap">
                    <Text size="xs" c="dimmed">
                      {v.end_of_support_date ? `EOS ${formatDate(v.end_of_support_date)}` : ''}
                    </Text>
                    <StatusBadge value={v.status} labels={VERSION_STATUS} />
                  </Group>
                </Group>
              ))}
            </Stack>
          )}
        </Section>
        <Section title="Zuletzt bearbeitet">
          {d.recently_updated.length === 0 ? (
            <Text c="dimmed" size="sm">
              Noch keine Applikationen.
            </Text>
          ) : (
            <Stack gap={4}>
              {d.recently_updated.map((a) => (
                <Group key={a.id} justify="space-between" wrap="nowrap">
                  <Anchor component={Link} to={`/applications/${a.id}`} size="sm" truncate>
                    {a.vendor} {a.name}
                  </Anchor>
                  <StatusBadge value={a.status} labels={APP_STATUS} />
                </Group>
              ))}
            </Stack>
          )}
        </Section>
      </SimpleGrid>

      {me?.is_platform_admin && (
        <>
          <Title order={3} mt="md">
            Plattform
          </Title>
          <PlatformOverview />
        </>
      )}
    </Stack>
  );
}
