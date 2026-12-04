import { Grid, SimpleGrid, Stack, Text } from '@mantine/core';
import type { Application } from '../../api/types';
import { ARCHITECTURE, PLATFORM, formatDate, label } from '../../lib/labels';
import { Field, LinkValue, Markdown, Section } from '../common';

export default function OverviewTab({ app }: { app: Application }) {
  return (
    <Grid>
      <Grid.Col span={{ base: 12, lg: 8 }}>
        <Stack>
          <Section title="Beschreibung">
            <Markdown>{app.description}</Markdown>
          </Section>
          <Section title="Links und Ablagen">
            <SimpleGrid cols={{ base: 1, md: 2 }}>
              <Field label="Hersteller-Webseite">
                <LinkValue value={app.vendor_website} />
              </Field>
              <Field label="Download-Webseite">
                <LinkValue value={app.download_website} />
              </Field>
              <Field label="Interner Downloadpfad">
                <LinkValue value={app.internal_download_path} />
              </Field>
              <Field label="Softwareablage">
                <LinkValue value={app.repository_link} />
              </Field>
              <Field label="Supportseite">
                <LinkValue value={app.support_url} />
              </Field>
            </SimpleGrid>
          </Section>
          <Section title="Lizenzinformationen">
            <Text style={{ whiteSpace: 'pre-wrap' }} c={app.license_info ? undefined : 'dimmed'}>
              {app.license_info ?? '–'}
            </Text>
          </Section>
        </Stack>
      </Grid.Col>
      <Grid.Col span={{ base: 12, lg: 4 }}>
        <Stack>
          <Section title="Stammdaten">
            <Field label="Hersteller">{app.vendor}</Field>
            <Field label="Kategorie">{app.category}</Field>
            <Field label="Plattform / Architektur">
              {label(PLATFORM, app.platform)} / {label(ARCHITECTURE, app.architecture)}
            </Field>
          </Section>
          <Section title="Verantwortlichkeiten">
            <Field label="Applikations-Owner">
              {app.owner ? (
                `${app.owner.display_name} (${app.owner.email})`
              ) : (
                <Text c="orange" size="sm">
                  Kein Owner zugeordnet
                </Text>
              )}
            </Field>
            <Field label="Technischer Ansprechpartner">{app.technical_contact}</Field>
            <Field label="Fachlicher Ansprechpartner">{app.business_contact}</Field>
          </Section>
          <Section title="Metadaten">
            <Field label="Erstellt">
              {formatDate(app.created_at)} {app.created_by_user ? `von ${app.created_by_user.display_name}` : ''}
            </Field>
            <Field label="Letzte Änderung">
              {formatDate(app.updated_at)} {app.updated_by_user ? `von ${app.updated_by_user.display_name}` : ''}
            </Field>
          </Section>
        </Stack>
      </Grid.Col>
    </Grid>
  );
}
