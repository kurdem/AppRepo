import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, Grid, Group, Paper, SimpleGrid, Stack, Table, Tabs, Text, Textarea, Title } from '@mantine/core';
import { IconCheck, IconEdit } from '@tabler/icons-react';
import { api } from '../../api/client';
import type { DocumentItem, Version } from '../../api/types';
import { useAuth } from '../../lib/auth';
import { EXIT_CODE_TYPE, INSTALLER_TYPE, REBOOT, VERSION_STATUS, formatDate, label } from '../../lib/labels';
import { CommandBlock, ErrorBox, Field, Loading, Markdown, Section, StatusBadge, notifyError, notifySuccess } from '../common';

function GuideSection({ doc, versionId }: { doc: DocumentItem; versionId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [content, setContent] = useState(doc.content);
  const save = useMutation({
    mutationFn: () => api.put<DocumentItem>(`/versions/${versionId}/guide/${doc.kind}`, { content }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['guide', versionId] });
      setEditing(false);
      notifySuccess(`${doc.title} gespeichert`);
    },
    onError: notifyError,
  });

  if (editing) {
    return (
      <Stack>
        <Textarea
          autosize
          minRows={8}
          value={content}
          onChange={(e) => setContent(e.currentTarget.value)}
          description="Markdown: Überschriften (#), Listen (-), Codeblöcke (```), Tabellen"
          styles={{ input: { fontFamily: 'var(--mantine-font-family-monospace)', fontSize: 13 } }}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={() => { setContent(doc.content); setEditing(false); }}>
            Abbrechen
          </Button>
          <Button loading={save.isPending} onClick={() => save.mutate()}>
            Speichern
          </Button>
        </Group>
      </Stack>
    );
  }
  return (
    <Stack>
      {can.write && (
        <Group justify="flex-end">
          <Button size="xs" variant="light" leftSection={<IconEdit size={14} />} onClick={() => { setContent(doc.content); setEditing(true); }}>
            Bearbeiten
          </Button>
        </Group>
      )}
      <Markdown>{doc.content}</Markdown>
    </Stack>
  );
}

export default function InstallationTab({ versionId }: { versionId: string }) {
  const v = useQuery({ queryKey: ['version', versionId], queryFn: () => api.get<Version>(`/versions/${versionId}`) });
  const guide = useQuery({ queryKey: ['guide', versionId], queryFn: () => api.get<DocumentItem[]>(`/versions/${versionId}/guide`) });

  if (v.isLoading) return <Loading />;
  if (v.error) return <ErrorBox error={v.error} />;
  const d = v.data!;

  return (
    <Stack>
      <Grid>
        <Grid.Col span={{ base: 12, lg: 8 }}>
          <Section title="Installationsinformationen">
            <SimpleGrid cols={{ base: 1, sm: 3 }}>
              <Field label="Installationsdatei">{d.installer_file_name}</Field>
              <Field label="Installer-Typ">{label(INSTALLER_TYPE, d.installer_type)}</Field>
              <Field label="Neustartverhalten">{label(REBOOT, d.reboot_behavior)}</Field>
            </SimpleGrid>
            <CommandBlock label="Installationsbefehl" value={d.install_command} />
            <SimpleGrid cols={{ base: 1, md: 2 }}>
              <CommandBlock label="Installationsparameter / -schalter" value={d.install_parameters} />
              <CommandBlock label="Silent-Install-Parameter" value={d.silent_install_parameters} />
            </SimpleGrid>
            <CommandBlock label="Deinstallationsbefehl" value={d.uninstall_command} />
            <CommandBlock label="Deinstallationsparameter" value={d.uninstall_parameters} />
            <SimpleGrid cols={{ base: 1, md: 2 }}>
              <CommandBlock label="Reparaturbefehl" value={d.repair_command} />
              <CommandBlock label="Reparaturparameter" value={d.repair_parameters} />
            </SimpleGrid>
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 4 }}>
          <Stack>
            <Section title="Versionsinformationen">
              <SimpleGrid cols={2}>
                <Field label="Version">{d.version}</Field>
                <Field label="Hersteller-Build">{d.vendor_build}</Field>
                <Field label="Status">
                  <StatusBadge value={d.status} labels={VERSION_STATUS} />
                </Field>
                <Field label="Paketierer">{d.packager?.display_name}</Field>
                <Field label="Veröffentlicht">{formatDate(d.release_date)}</Field>
                <Field label="Paketiert">{formatDate(d.packaging_date)}</Field>
                <Field label="Support-Ende">{formatDate(d.end_of_support_date)}</Field>
                <Field label="Geändert">{formatDate(d.updated_at)}</Field>
              </SimpleGrid>
              <Field label="Änderungsbeschreibung">
                {d.change_description && <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>{d.change_description}</Text>}
              </Field>
            </Section>
            <Section title="Exitcodes / Return Codes">
              {d.exit_codes.length === 0 ? (
                <Text c="dimmed" size="sm">
                  Keine Exitcodes dokumentiert.
                </Text>
              ) : (
                <Table fz="sm">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Code</Table.Th>
                      <Table.Th>Typ</Table.Th>
                      <Table.Th>Beschreibung</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {d.exit_codes.map((e) => (
                      <Table.Tr key={e.code}>
                        <Table.Td ff="monospace">{e.code}</Table.Td>
                        <Table.Td>{label(EXIT_CODE_TYPE, e.type)}</Table.Td>
                        <Table.Td>{e.description ?? ''}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              )}
            </Section>
          </Stack>
        </Grid.Col>
      </Grid>

      <Paper withBorder p="md" radius="md">
        <Title order={4} mb="sm">
          Installationsanleitung
        </Title>
        {guide.isLoading && <Loading />}
        {guide.data && (
          <Tabs defaultValue={guide.data[0].kind} variant="pills">
            <Tabs.List mb="md" style={{ flexWrap: 'wrap' }}>
              {guide.data.map((g) => (
                <Tabs.Tab key={g.kind} value={g.kind} rightSection={g.content ? <IconCheck size={14} /> : undefined}>
                  {g.title}
                </Tabs.Tab>
              ))}
            </Tabs.List>
            {guide.data.map((g) => (
              <Tabs.Panel key={g.kind} value={g.kind}>
                <GuideSection doc={g} versionId={versionId} />
              </Tabs.Panel>
            ))}
          </Tabs>
        )}
      </Paper>
    </Stack>
  );
}
