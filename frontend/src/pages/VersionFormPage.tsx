import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router';
import { ActionIcon, Alert, Button, Group, NumberInput, Paper, Select, SimpleGrid, Stack, Text, TextInput, Textarea, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../api/client';
import type { Application, UserRef, Version, VersionInput, VersionListItem } from '../api/types';
import { useAuth } from '../lib/auth';
import { EXIT_CODE_TYPE, INSTALLER_TYPE, REBOOT, VERSION_STATUS, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, blankNulls, confirmDelete, notifyError, notifySuccess, nullify } from '../components/common';

const EMPTY: VersionInput = {
  version: '',
  vendor_build: '',
  release_date: '',
  packaging_date: '',
  end_of_support_date: '',
  status: 'planned',
  change_description: '',
  packager_user_id: null,
  installer_file_name: '',
  installer_type: 'msi',
  install_command: '',
  install_parameters: '',
  silent_install_parameters: '',
  uninstall_command: '',
  uninstall_parameters: '',
  repair_command: '',
  repair_parameters: '',
  reboot_behavior: 'none',
  exit_codes: [
    { code: 0, type: 'success', description: 'Erfolgreich' },
    { code: 3010, type: 'soft_reboot', description: 'Neustart erforderlich' },
  ],
};

const VERSION_FIELDS = ['version', 'vendor_build', 'release_date', 'packaging_date', 'end_of_support_date', 'status', 'change_description', 'packager_user_id'];
const mono = { input: { fontFamily: 'var(--mantine-font-family-monospace)', fontSize: 13 } };

export default function VersionFormPage() {
  const { appId, versionId } = useParams();
  const isEdit = !!versionId;
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { can, me } = useAuth();
  const [cloneFrom, setCloneFrom] = useState<string | null>(null);

  const app = useQuery({ queryKey: ['application', appId], queryFn: () => api.get<Application>(`/applications/${appId}`) });
  const versions = useQuery({ queryKey: ['versions', appId], queryFn: () => api.get<VersionListItem[]>(`/applications/${appId}/versions`) });
  const members = useQuery({ queryKey: ['members'], queryFn: () => api.get<UserRef[]>('/members') });
  const version = useQuery({ queryKey: ['version', versionId], queryFn: () => api.get<Version>(`/versions/${versionId}`), enabled: isEdit });

  const form = useForm<VersionInput>({
    initialValues: { ...EMPTY, packaging_date: new Date().toISOString().slice(0, 10), packager_user_id: me?.id ?? null },
    validate: { version: (v) => (v.trim() ? null : 'Pflichtfeld') },
  });

  useEffect(() => {
    if (version.data) {
      const v = version.data;
      const values = blankNulls(Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (v as unknown as Record<string, unknown>)[k]]))) as unknown as VersionInput;
      values.packager_user_id = v.packager_user_id;
      values.exit_codes = v.exit_codes.map((e) => ({ ...e, description: e.description ?? '' }));
      form.setValues(values);
    }
  }, [version.data]);

  const save = useMutation({
    mutationFn: (v: VersionInput) => {
      const exit_codes = v.exit_codes.map((e) => ({ code: Number(e.code), type: e.type, description: e.description?.trim() || null }));
      const full = { ...nullify(v), version: v.version.trim(), exit_codes };
      if (isEdit) return api.put<Version>(`/versions/${versionId}`, full);
      if (cloneFrom) {
        const partial = Object.fromEntries(VERSION_FIELDS.map((k) => [k, (full as Record<string, unknown>)[k]]));
        return api.post<Version>(`/applications/${appId}/versions`, { ...partial, clone_from_version_id: cloneFrom });
      }
      return api.post<Version>(`/applications/${appId}/versions`, full);
    },
    onSuccess: (saved) => {
      qc.invalidateQueries({ queryKey: ['versions', appId] });
      qc.invalidateQueries({ queryKey: ['version', saved.id] });
      qc.invalidateQueries({ queryKey: ['applications'] });
      notifySuccess(isEdit ? 'Version gespeichert' : 'Version angelegt');
      navigate(`/applications/${appId}?version=${saved.id}&tab=installation`);
    },
    onError: notifyError,
  });

  const del = useMutation({
    mutationFn: () => api.del(`/versions/${versionId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['versions', appId] });
      notifySuccess('Version gelöscht');
      navigate(`/applications/${appId}?tab=versions`);
    },
    onError: notifyError,
  });

  if (app.isLoading || (isEdit && version.isLoading)) return <Loading />;
  if (app.error) return <ErrorBox error={app.error} />;
  if (version.error) return <ErrorBox error={version.error} />;

  const codes = form.values.exit_codes;
  const showInstall = isEdit || !cloneFrom;

  return (
    <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
      <Stack>
        <PageHeader
          title={isEdit ? `Version ${version.data?.version} bearbeiten` : 'Version erstellen'}
          subtitle={`${app.data?.vendor} ${app.data?.name}`}
          actions={
            <>
              {isEdit && can.delete && (
                <Button color="red" variant="subtle" onClick={() => confirmDelete(`Version ${version.data?.version}`, () => del.mutate())}>
                  Löschen
                </Button>
              )}
              <Button variant="default" onClick={() => navigate(-1)}>
                Abbrechen
              </Button>
              <Button type="submit" loading={save.isPending}>
                Speichern
              </Button>
            </>
          }
        />

        {!isEdit && (versions.data?.length ?? 0) > 0 && (
          <Paper withBorder p="md" radius="md">
            <Select
              label="Vorlage (optional)"
              description="Installationsdaten, Paketierung, Quellen, Abhängigkeiten und Installationsanleitung aus einer bestehenden Version übernehmen"
              data={versions.data!.map((v) => ({ value: v.id, label: v.version }))}
              value={cloneFrom}
              onChange={setCloneFrom}
              clearable
              maw={420}
            />
          </Paper>
        )}

        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Versionsinformationen
          </Title>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
            <TextInput label="Versionsnummer" required {...form.getInputProps('version')} />
            <TextInput label="Hersteller-Buildnummer" {...form.getInputProps('vendor_build')} />
            <Select label="Status" data={options(VERSION_STATUS)} allowDeselect={false} {...form.getInputProps('status')} />
            <Select
              label="Verantwortlicher Paketierer"
              data={(members.data ?? []).map((u) => ({ value: u.id, label: u.display_name }))}
              searchable
              clearable
              {...form.getInputProps('packager_user_id')}
            />
            <TextInput label="Veröffentlichungsdatum" type="date" {...form.getInputProps('release_date')} />
            <TextInput label="Datum der Paketierung" type="date" {...form.getInputProps('packaging_date')} />
            <TextInput label="Support-Ende" type="date" {...form.getInputProps('end_of_support_date')} />
          </SimpleGrid>
          <Textarea mt="sm" label="Änderungsbeschreibung" autosize minRows={2} {...form.getInputProps('change_description')} />
        </Paper>

        {!showInstall && (
          <Alert color="blue">
            Installationsinformationen und Exitcodes werden aus der Vorlage übernommen und können danach bearbeitet werden.
          </Alert>
        )}

        {showInstall && (
          <>
            <Paper withBorder p="md" radius="md">
              <Title order={4} mb="sm">
                Installationsinformationen
              </Title>
              <SimpleGrid cols={{ base: 1, sm: 3 }}>
                <TextInput label="Installationsdateiname" {...form.getInputProps('installer_file_name')} />
                <Select label="Installer-Typ" data={options(INSTALLER_TYPE)} allowDeselect={false} {...form.getInputProps('installer_type')} />
                <Select label="Neustartverhalten" data={options(REBOOT)} allowDeselect={false} {...form.getInputProps('reboot_behavior')} />
              </SimpleGrid>
              <Stack mt="sm" gap="sm">
                <Textarea label="Installationsbefehl" placeholder={'setup.exe /s /v"/qn REBOOT=ReallySuppress"'} autosize styles={mono} {...form.getInputProps('install_command')} />
                <SimpleGrid cols={{ base: 1, md: 2 }}>
                  <Textarea label="Installationsparameter / -schalter" autosize styles={mono} {...form.getInputProps('install_parameters')} />
                  <Textarea label="Silent-Install-Parameter" autosize styles={mono} {...form.getInputProps('silent_install_parameters')} />
                </SimpleGrid>
                <Textarea label="Deinstallationsbefehl" autosize styles={mono} {...form.getInputProps('uninstall_command')} />
                <Textarea label="Deinstallationsparameter" autosize styles={mono} {...form.getInputProps('uninstall_parameters')} />
                <SimpleGrid cols={{ base: 1, md: 2 }}>
                  <Textarea label="Reparaturbefehl" autosize styles={mono} {...form.getInputProps('repair_command')} />
                  <Textarea label="Reparaturparameter" autosize styles={mono} {...form.getInputProps('repair_parameters')} />
                </SimpleGrid>
              </Stack>
            </Paper>

            <Paper withBorder p="md" radius="md">
              <Group justify="space-between" mb="sm">
                <Title order={4}>Exitcodes</Title>
                <Button size="xs" variant="light" leftSection={<IconPlus size={14} />} onClick={() => form.insertListItem('exit_codes', { code: 1, type: 'failure', description: '' })}>
                  Exitcode
                </Button>
              </Group>
              {codes.length === 0 && (
                <Text c="dimmed" size="sm">
                  Keine Exitcodes.
                </Text>
              )}
              <Stack gap="xs">
                {codes.map((_, i) => (
                  <Group key={i} wrap="nowrap" align="flex-end">
                    <NumberInput label={i === 0 ? 'Code' : undefined} w={130} allowDecimal={false} {...form.getInputProps(`exit_codes.${i}.code`)} />
                    <Select label={i === 0 ? 'Typ' : undefined} w={180} data={options(EXIT_CODE_TYPE)} allowDeselect={false} {...form.getInputProps(`exit_codes.${i}.type`)} />
                    <TextInput label={i === 0 ? 'Beschreibung' : undefined} style={{ flex: 1 }} {...form.getInputProps(`exit_codes.${i}.description`)} />
                    <ActionIcon color="red" variant="subtle" mb={4} onClick={() => form.removeListItem('exit_codes', i)} aria-label="Entfernen">
                      <IconTrash size={16} />
                    </ActionIcon>
                  </Group>
                ))}
              </Stack>
            </Paper>
          </>
        )}
      </Stack>
    </form>
  );
}
