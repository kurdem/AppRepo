import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { Badge, Button, Group, Menu, Paper, Select, Stack, Tabs, Text } from '@mantine/core';
import { IconCode, IconDots, IconEdit, IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../api/client';
import type { Application, VersionListItem } from '../api/types';
import { useAuth } from '../lib/auth';
import { APP_STATUS, VERSION_STATUS, label } from '../lib/labels';
import { ErrorBox, Loading, StatusBadge, confirmDelete, notifyError, notifySuccess } from '../components/common';
import OverviewTab from '../components/app/OverviewTab';
import VersionsTab from '../components/app/VersionsTab';
import InstallationTab from '../components/app/InstallationTab';
import PackagingTab from '../components/app/PackagingTab';
import IssuesTab from '../components/app/IssuesTab';
import SourcesTab from '../components/app/SourcesTab';
import DocumentsTab from '../components/app/DocumentsTab';
import ChangeLogTab from '../components/app/ChangeLogTab';
import { openExport } from '../components/app/ExportModal';

const VERSION_TABS = ['installation', 'packaging', 'sources'];

export default function ApplicationDetailPage() {
  const { appId } = useParams();
  const [sp, setSp] = useSearchParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { can } = useAuth();
  const tab = sp.get('tab') ?? 'overview';
  const versionId = sp.get('version');

  const app = useQuery({ queryKey: ['application', appId], queryFn: () => api.get<Application>(`/applications/${appId}`) });
  const versions = useQuery({
    queryKey: ['versions', appId],
    queryFn: () => api.get<VersionListItem[]>(`/applications/${appId}/versions`),
  });

  // Standard: neueste freigegebene Version, sonst neueste Version
  useEffect(() => {
    if (!versions.data || versions.data.length === 0) return;
    if (versionId && versions.data.some((v) => v.id === versionId)) return;
    const pick = versions.data.find((v) => v.status === 'released') ?? versions.data[0];
    const next = new URLSearchParams(sp);
    next.set('version', pick.id);
    setSp(next, { replace: true });
  }, [versions.data, versionId, sp, setSp]);

  const del = useMutation({
    mutationFn: () => api.del(`/applications/${appId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      notifySuccess('Applikation gelöscht');
      navigate('/applications');
    },
    onError: notifyError,
  });

  if (app.isLoading) return <Loading />;
  if (app.error) return <ErrorBox error={app.error} />;
  const a = app.data!;
  const selected = versions.data?.find((v) => v.id === versionId) ?? null;

  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(sp);
    if (v) next.set(k, v);
    else next.delete(k);
    setSp(next, { replace: k === 'version' });
  };

  const needsVersion = VERSION_TABS.includes(tab);

  return (
    <Stack>
      <Group justify="space-between" align="flex-start" wrap="wrap">
        <div>
          <Text c="dimmed" size="sm">
            {a.vendor}
          </Text>
          <Group gap="sm">
            <Text fw={700} size="xl" component="h2" m={0}>
              {a.name}
            </Text>
            <StatusBadge value={a.status} labels={APP_STATUS} />
          </Group>
          {a.tags.length > 0 && (
            <Group gap={4} mt={4}>
              {a.tags.map((t) => (
                <Badge key={t} variant="outline" color="gray" size="sm">
                  {t}
                </Badge>
              ))}
            </Group>
          )}
        </div>
        <Group gap="xs">
          {can.write && (
            <Button leftSection={<IconPlus size={16} />} variant="light" onClick={() => navigate(`/applications/${a.id}/versions/new`)}>
              Neue Version
            </Button>
          )}
          {can.write && (
            <Button leftSection={<IconEdit size={16} />} variant="default" onClick={() => navigate(`/applications/${a.id}/edit`)}>
              Bearbeiten
            </Button>
          )}
          {can.delete && (
            <Menu position="bottom-end">
              <Menu.Target>
                <Button variant="default" px="xs" aria-label="Weitere Aktionen">
                  <IconDots size={18} />
                </Button>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Item color="red" leftSection={<IconTrash size={16} />} onClick={() => confirmDelete(`Applikation „${a.name}“ mit allen Versionen`, () => del.mutate())}>
                  Applikation löschen
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          )}
        </Group>
      </Group>

      <Paper withBorder p="sm" radius="md">
        <Group justify="space-between" wrap="wrap">
          <Group gap="sm">
            <Text fw={600} size="sm">
              Version:
            </Text>
            {versions.data && versions.data.length > 0 ? (
              <Select
                aria-label="Version auswählen"
                w={260}
                data={versions.data.map((v) => ({ value: v.id, label: `${v.version} – ${label(VERSION_STATUS, v.status)}` }))}
                value={versionId}
                onChange={(v) => set('version', v)}
                allowDeselect={false}
                searchable={versions.data.length > 10}
              />
            ) : (
              <Text c="dimmed" size="sm">
                Noch keine Version dokumentiert
              </Text>
            )}
            {selected && selected.open_issue_count > 0 && (
              <Badge color="red" variant="light">
                {selected.open_issue_count} offene Probleme
              </Badge>
            )}
          </Group>
          {selected && (
            <Group gap="xs">
              <Button size="xs" variant="subtle" leftSection={<IconCode size={14} />} onClick={() => openExport(selected.id, `${a.name} ${selected.version}`)}>
                Ansible-Export
              </Button>
              {can.write && (
                <Button size="xs" variant="subtle" leftSection={<IconEdit size={14} />} onClick={() => navigate(`/applications/${a.id}/versions/${selected.id}/edit`)}>
                  Version bearbeiten
                </Button>
              )}
            </Group>
          )}
        </Group>
      </Paper>

      <Tabs value={tab} onChange={(v) => set('tab', v === 'overview' ? null : v)} keepMounted={false}>
        <Tabs.List style={{ flexWrap: 'wrap' }}>
          <Tabs.Tab value="overview">Übersicht</Tabs.Tab>
          <Tabs.Tab value="versions">Versionen ({versions.data?.length ?? 0})</Tabs.Tab>
          <Tabs.Tab value="installation">Installation</Tabs.Tab>
          <Tabs.Tab value="packaging">Paketierung</Tabs.Tab>
          <Tabs.Tab value="issues">Probleme</Tabs.Tab>
          <Tabs.Tab value="sources">Quellen</Tabs.Tab>
          <Tabs.Tab value="documents">Dokumentation</Tabs.Tab>
          <Tabs.Tab value="changelog">Änderungsverlauf</Tabs.Tab>
        </Tabs.List>

        <Stack pt="md">
          {needsVersion && !selected ? (
            <Paper withBorder p="xl" radius="md">
              <Text c="dimmed" ta="center">
                Bitte zuerst eine Version anlegen bzw. auswählen.
              </Text>
            </Paper>
          ) : (
            <>
              <Tabs.Panel value="overview">
                <OverviewTab app={a} />
              </Tabs.Panel>
              <Tabs.Panel value="versions">
                <VersionsTab app={a} versions={versions.data ?? []} onSelect={(id) => setSp(new URLSearchParams({ version: id, tab: 'installation' }))} />
              </Tabs.Panel>
              <Tabs.Panel value="installation">{selected && <InstallationTab versionId={selected.id} />}</Tabs.Panel>
              <Tabs.Panel value="packaging">{selected && <PackagingTab app={a} versionId={selected.id} />}</Tabs.Panel>
              <Tabs.Panel value="issues">
                <IssuesTab app={a} versions={versions.data ?? []} versionId={selected?.id ?? null} />
              </Tabs.Panel>
              <Tabs.Panel value="sources">{selected && <SourcesTab versionId={selected.id} />}</Tabs.Panel>
              <Tabs.Panel value="documents">
                <DocumentsTab app={a} versions={versions.data ?? []} />
              </Tabs.Panel>
              <Tabs.Panel value="changelog">
                <ChangeLogTab appId={a.id} versions={versions.data ?? []} />
              </Tabs.Panel>
            </>
          )}
        </Stack>
      </Tabs>
    </Stack>
  );
}
