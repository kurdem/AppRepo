import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router';
import { Autocomplete, Button, Paper, Select, SimpleGrid, Stack, TagsInput, TextInput, Textarea, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { api } from '../api/client';
import type { Application, ApplicationInput, Facets, TenantSettings, UserRef } from '../api/types';
import { APP_STATUS, ARCHITECTURE, PLATFORM, options } from '../lib/labels';
import { ErrorBox, Loading, PageHeader, notifyError, notifySuccess, nullify } from '../components/common';

const EMPTY: ApplicationInput = {
  name: '',
  vendor: '',
  description: '',
  category: '',
  owner_user_id: null,
  technical_contact: '',
  business_contact: '',
  vendor_website: '',
  download_website: '',
  internal_download_path: '',
  repository_link: '',
  support_url: '',
  license_info: '',
  platform: 'windows',
  architecture: 'x64',
  status: 'in_preparation',
  tags: [],
};

export default function ApplicationFormPage() {
  const { appId } = useParams();
  const isEdit = !!appId;
  const navigate = useNavigate();
  const qc = useQueryClient();

  const app = useQuery({ queryKey: ['application', appId], queryFn: () => api.get<Application>(`/applications/${appId}`), enabled: isEdit });
  const members = useQuery({ queryKey: ['members'], queryFn: () => api.get<UserRef[]>('/members') });
  const facets = useQuery({ queryKey: ['facets'], queryFn: () => api.get<Facets>('/applications/facets') });
  const settings = useQuery({ queryKey: ['settings'], queryFn: () => api.get<TenantSettings>('/settings') });

  const form = useForm<ApplicationInput>({
    initialValues: EMPTY,
    validate: {
      name: (v) => (v.trim() ? null : 'Pflichtfeld'),
      vendor: (v) => (v.trim() ? null : 'Pflichtfeld'),
    },
  });

  useEffect(() => {
    if (app.data) {
      const a = app.data;
      const values = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (a as unknown as Record<string, unknown>)[k] ?? ''])) as unknown as ApplicationInput;
      values.owner_user_id = a.owner_user_id;
      values.tags = a.tags;
      form.setValues(values);
      form.resetDirty(values);
    } else if (!isEdit && settings.data) {
      form.setFieldValue('platform', settings.data.default_platform);
      form.setFieldValue('architecture', settings.data.default_architecture);
    }
  }, [app.data, settings.data]);

  const save = useMutation({
    mutationFn: (values: ApplicationInput) => {
      const body = { ...nullify(values), name: values.name.trim(), vendor: values.vendor.trim(), tags: values.tags };
      return isEdit ? api.put<Application>(`/applications/${appId}`, body) : api.post<Application>('/applications', body);
    },
    onSuccess: (saved) => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      qc.invalidateQueries({ queryKey: ['application', saved.id] });
      qc.invalidateQueries({ queryKey: ['facets'] });
      notifySuccess(isEdit ? 'Applikation gespeichert' : 'Applikation angelegt');
      navigate(`/applications/${saved.id}`);
    },
    onError: notifyError,
  });

  if (isEdit && app.isLoading) return <Loading />;
  if (app.error) return <ErrorBox error={app.error} />;

  const categories = Array.from(new Set([...(settings.data?.categories ?? []), ...(facets.data?.categories ?? [])])).sort();

  return (
    <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
      <Stack>
        <PageHeader
          title={isEdit ? `Applikation bearbeiten: ${app.data?.name}` : 'Neue Applikation'}
          actions={
            <>
              <Button variant="default" onClick={() => navigate(-1)}>
                Abbrechen
              </Button>
              <Button type="submit" loading={save.isPending}>
                Speichern
              </Button>
            </>
          }
        />
        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Allgemein
          </Title>
          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <TextInput label="Applikationsname" required {...form.getInputProps('name')} />
            <Autocomplete label="Hersteller" required data={facets.data?.vendors ?? []} {...form.getInputProps('vendor')} />
            <Autocomplete label="Kategorie" data={categories} {...form.getInputProps('category')} />
            <Select label="Status" data={options(APP_STATUS)} allowDeselect={false} {...form.getInputProps('status')} />
            <Select label="Plattform" data={options(PLATFORM)} allowDeselect={false} {...form.getInputProps('platform')} />
            <Select label="Architektur" data={options(ARCHITECTURE)} allowDeselect={false} {...form.getInputProps('architecture')} />
            <TagsInput label="Tags" description="Enter zum Hinzufügen" data={facets.data?.tags ?? []} {...form.getInputProps('tags')} />
          </SimpleGrid>
          <Textarea mt="sm" label="Beschreibung" description="Markdown wird unterstützt" autosize minRows={4} {...form.getInputProps('description')} />
        </Paper>

        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Verantwortlichkeiten
          </Title>
          <SimpleGrid cols={{ base: 1, md: 3 }}>
            <Select
              label="Applikations-Owner"
              data={(members.data ?? []).map((u) => ({ value: u.id, label: `${u.display_name} (${u.email})` }))}
              searchable
              clearable
              {...form.getInputProps('owner_user_id')}
            />
            <TextInput label="Technischer Ansprechpartner" {...form.getInputProps('technical_contact')} />
            <TextInput label="Fachlicher Ansprechpartner" {...form.getInputProps('business_contact')} />
          </SimpleGrid>
        </Paper>

        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Links und Ablagen
          </Title>
          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <TextInput label="Hersteller-Webseite" placeholder="https://…" {...form.getInputProps('vendor_website')} />
            <TextInput label="Ursprüngliche Download-Webseite" placeholder="https://…" {...form.getInputProps('download_website')} />
            <TextInput label="Interner Downloadpfad" placeholder="\\server\freigabe\… oder https://…" {...form.getInputProps('internal_download_path')} />
            <TextInput label="Link zur Softwareablage" placeholder="\\server\freigabe\… oder https://…" {...form.getInputProps('repository_link')} />
            <TextInput label="Hersteller-Supportseite" placeholder="https://…" {...form.getInputProps('support_url')} />
          </SimpleGrid>
          <Textarea mt="sm" label="Lizenzinformationen" autosize minRows={2} {...form.getInputProps('license_info')} />
        </Paper>
      </Stack>
    </form>
  );
}
