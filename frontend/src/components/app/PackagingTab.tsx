import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ActionIcon,
  Badge,
  Button,
  Checkbox,
  Grid,
  Group,
  Modal,
  MultiSelect,
  NumberInput,
  Paper,
  Select,
  SimpleGrid,
  Stack,
  Table,
  TagsInput,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { IconEdit, IconPlus, IconTrash } from '@tabler/icons-react';
import { api } from '../../api/client';
import type { Application, ApplicationListItem, Dependency, DetectionRule, Packaging, Page, Requirements, TenantSettings } from '../../api/types';
import { useAuth } from '../../lib/auth';
import {
  DEPENDENCY_TYPE,
  DETECTION_METHOD,
  INSTALL_CONTEXT,
  INTUNE_RESTART,
  MECM_DEPLOYMENT_TYPE,
  MECM_INSTALL_BEHAVIOR,
  MECM_INTERACTION,
  MECM_LOGON,
  PACKAGING_METHOD,
  label,
  options,
} from '../../lib/labels';
import { CommandBlock, ErrorBox, Field, Loading, Section, blankNulls, confirmDelete, notifyError, notifySuccess, nullify } from '../common';

const EMPTY_REQ: Requirements = { os_min_version: null, architectures: [], min_disk_space_mb: null, min_memory_mb: null, additional: [] };

const OPERATORS = [
  { value: 'equals', label: '=' },
  { value: 'not_equals', label: '≠' },
  { value: 'greater', label: '>' },
  { value: 'greater_equal', label: '≥' },
  { value: 'less', label: '<' },
  { value: 'less_equal', label: '≤' },
];
const OP_LABEL = Object.fromEntries(OPERATORS.map((o) => [o.value, o.label]));

const NEW_RULE: Record<string, DetectionRule> = {
  msi: { type: 'msi', product_code: '', product_version: '', operator: null },
  registry: { type: 'registry', hive: 'HKLM', key: '', value_name: '', check: 'exists', operator: null, value: '', is_64bit: true },
  file: { type: 'file', path: '', file_name: '', check: 'exists', operator: null, value: '', is_64bit: true },
  script: { type: 'script', language: 'powershell', script: '', run_as_32bit: false },
};

function describeRule(r: DetectionRule): string {
  const s = (k: string) => (r[k] as string | null | undefined) ?? '';
  switch (r.type) {
    case 'msi':
      return `MSI ${s('product_code')}${r.operator ? ` Version ${OP_LABEL[s('operator')]} ${s('product_version')}` : ''}`;
    case 'registry':
      return `${s('hive')}\\${s('key')}${s('value_name') ? ` → ${s('value_name')}` : ''} [${s('check')}${r.operator ? ` ${OP_LABEL[s('operator')]} ${s('value')}` : ''}]${r.is_64bit ? '' : ' (32-Bit)'}`;
    case 'file':
      return `${s('path')}\\${s('file_name')} [${s('check')}${r.operator ? ` ${OP_LABEL[s('operator')]} ${s('value')}` : ''}]`;
    case 'script':
      return `${s('language')}-Skript`;
    default:
      return JSON.stringify(r);
  }
}

function RuleEditor({ rule, onChange, onRemove }: { rule: DetectionRule; onChange: (r: DetectionRule) => void; onRemove: () => void }) {
  const set = (k: string, v: unknown) => onChange({ ...rule, [k]: v });
  const str = (k: string) => (rule[k] as string | null | undefined) ?? '';
  return (
    <Paper withBorder p="sm" radius="sm">
      <Group justify="space-between" mb="xs">
        <Badge>{label(DETECTION_METHOD, rule.type === 'msi' ? 'msi_product_code' : rule.type)}</Badge>
        <ActionIcon color="red" variant="subtle" onClick={onRemove} aria-label="Regel entfernen">
          <IconTrash size={16} />
        </ActionIcon>
      </Group>
      {rule.type === 'msi' && (
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <TextInput label="Product Code" placeholder="{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}" value={str('product_code')} onChange={(e) => set('product_code', e.currentTarget.value)} />
          <Select label="Operator" data={OPERATORS} value={str('operator') || null} onChange={(v) => set('operator', v)} clearable />
          <TextInput label="Produktversion" value={str('product_version')} onChange={(e) => set('product_version', e.currentTarget.value)} />
        </SimpleGrid>
      )}
      {rule.type === 'registry' && (
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <Select label="Hive" data={['HKLM', 'HKCU', 'HKCR', 'HKU']} value={str('hive')} onChange={(v) => set('hive', v)} allowDeselect={false} />
          <TextInput label="Schlüssel" placeholder="SOFTWARE\Hersteller\Produkt" value={str('key')} onChange={(e) => set('key', e.currentTarget.value)} />
          <TextInput label="Wertname" value={str('value_name')} onChange={(e) => set('value_name', e.currentTarget.value)} />
          <Select label="Prüfung" data={[{ value: 'exists', label: 'Existiert' }, { value: 'string', label: 'Zeichenfolge' }, { value: 'version', label: 'Version' }, { value: 'integer', label: 'Ganzzahl' }]} value={str('check')} onChange={(v) => set('check', v)} allowDeselect={false} />
          <Select label="Operator" data={OPERATORS} value={str('operator') || null} onChange={(v) => set('operator', v)} clearable />
          <TextInput label="Wert" value={str('value')} onChange={(e) => set('value', e.currentTarget.value)} />
          <Checkbox label="64-Bit-Registry" checked={!!rule.is_64bit} onChange={(e) => set('is_64bit', e.currentTarget.checked)} />
        </SimpleGrid>
      )}
      {rule.type === 'file' && (
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <TextInput label="Pfad" placeholder="%ProgramFiles%\Hersteller" value={str('path')} onChange={(e) => set('path', e.currentTarget.value)} />
          <TextInput label="Datei/Ordner" value={str('file_name')} onChange={(e) => set('file_name', e.currentTarget.value)} />
          <Select label="Prüfung" data={[{ value: 'exists', label: 'Existiert' }, { value: 'version', label: 'Version' }, { value: 'size', label: 'Größe' }, { value: 'modified', label: 'Änderungsdatum' }]} value={str('check')} onChange={(v) => set('check', v)} allowDeselect={false} />
          <Select label="Operator" data={OPERATORS} value={str('operator') || null} onChange={(v) => set('operator', v)} clearable />
          <TextInput label="Wert" value={str('value')} onChange={(e) => set('value', e.currentTarget.value)} />
          <Checkbox label="64-Bit-Pfad" checked={!!rule.is_64bit} onChange={(e) => set('is_64bit', e.currentTarget.checked)} />
        </SimpleGrid>
      )}
      {rule.type === 'script' && (
        <Stack gap="xs">
          <Group>
            <Select label="Sprache" data={[{ value: 'powershell', label: 'PowerShell' }, { value: 'vbscript', label: 'VBScript' }, { value: 'jscript', label: 'JScript' }]} value={str('language')} onChange={(v) => set('language', v)} allowDeselect={false} />
            <Checkbox mt="lg" label="Als 32-Bit-Prozess ausführen" checked={!!rule.run_as_32bit} onChange={(e) => set('run_as_32bit', e.currentTarget.checked)} />
          </Group>
          <Textarea label="Skript" autosize minRows={4} value={str('script')} onChange={(e) => set('script', e.currentTarget.value)} styles={{ input: { fontFamily: 'var(--mantine-font-family-monospace)', fontSize: 13 } }} />
        </Stack>
      )}
    </Paper>
  );
}

/** Leere Felder aus Regeln entfernen (Backend validiert strikt). */
function cleanRule(r: DetectionRule): DetectionRule {
  const out: Record<string, unknown> = {};
  Object.entries(r).forEach(([k, v]) => {
    out[k] = typeof v === 'string' && v.trim() === '' ? null : v;
  });
  return out as DetectionRule;
}

function PackagingForm({ initial, versionId, onDone }: { initial: Packaging; versionId: string; onDone: () => void }) {
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ['settings'], queryFn: () => api.get<TenantSettings>('/settings') });
  const form = useForm<Packaging>({
    initialValues: {
      ...blankNulls(initial),
      requirements: blankNulls({ ...EMPTY_REQ, ...(initial.requirements ?? {}) }),
      detection_rules: initial.detection_rules,
    },
  });
  const save = useMutation({
    mutationFn: (v: Packaging) => {
      const rest: Record<string, unknown> = { ...v };
      delete rest.updated_at;
      delete rest.version_id;
      const body = {
        ...nullify(rest),
        detection_rules: v.detection_rules.map(cleanRule),
        requirements: { ...nullify(v.requirements), architectures: v.requirements.architectures, additional: v.requirements.additional },
        intune_assignment_profiles: v.intune_assignment_profiles,
      };
      return api.put<Packaging>(`/versions/${versionId}/packaging`, body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['packaging', versionId] });
      notifySuccess('Paketierung gespeichert');
      onDone();
    },
    onError: notifyError,
  });
  const rules = form.values.detection_rules;
  const mono = { input: { fontFamily: 'var(--mantine-font-family-monospace)', fontSize: 13 } };

  return (
    <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
      <Stack>
        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Paketierung
          </Title>
          <SimpleGrid cols={{ base: 1, md: 3 }}>
            <Select label="Paketierungsverfahren" data={options(PACKAGING_METHOD)} clearable {...form.getInputProps('packaging_method')} />
            <TextInput label="PSADT-Version" placeholder={settings.data?.default_psadt_version ?? '4.1.0'} {...form.getInputProps('psadt_version')} />
            <TextInput label="Verwendete Tools" {...form.getInputProps('packaging_tools')} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, md: 2 }} mt="sm">
            <Textarea label="Paket-Installationsbefehl (MECM/Intune)" autosize minRows={2} styles={mono} {...form.getInputProps('package_install_command')} />
            <Textarea label="Paket-Deinstallationsbefehl (MECM/Intune)" autosize minRows={2} styles={mono} {...form.getInputProps('package_uninstall_command')} />
            <Textarea label="Installationsskript" autosize minRows={6} styles={mono} {...form.getInputProps('install_script')} />
            <Textarea label="Deinstallationsskript" autosize minRows={6} styles={mono} {...form.getInputProps('uninstall_script')} />
          </SimpleGrid>
        </Paper>

        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Detection
          </Title>
          <Select label="Detection Method" data={options(DETECTION_METHOD)} clearable w={300} mb="sm" {...form.getInputProps('detection_method')} />
          <Stack gap="sm">
            {rules.map((r, i) => (
              <RuleEditor
                key={i}
                rule={r}
                onChange={(nr) => form.setFieldValue('detection_rules', rules.map((x, j) => (j === i ? nr : x)))}
                onRemove={() => form.setFieldValue('detection_rules', rules.filter((_, j) => j !== i))}
              />
            ))}
          </Stack>
          <Group mt="sm" gap="xs">
            {(['msi', 'registry', 'file', 'script'] as const).map((t) => (
              <Button key={t} size="xs" variant="light" leftSection={<IconPlus size={14} />} onClick={() => form.setFieldValue('detection_rules', [...rules, { ...NEW_RULE[t] }])}>
                {label(DETECTION_METHOD, t === 'msi' ? 'msi_product_code' : t)}
              </Button>
            ))}
          </Group>
        </Paper>

        <Paper withBorder p="md" radius="md">
          <Title order={4} mb="sm">
            Requirements
          </Title>
          <SimpleGrid cols={{ base: 1, md: 4 }}>
            <TextInput label="Mindest-OS-Version" placeholder="10.0.19045" {...form.getInputProps('requirements.os_min_version')} />
            <MultiSelect label="Architekturen" data={['x86', 'x64', 'arm64']} {...form.getInputProps('requirements.architectures')} />
            <NumberInput label="Freier Speicher (MB)" min={0} {...form.getInputProps('requirements.min_disk_space_mb')} />
            <NumberInput label="Arbeitsspeicher (MB)" min={0} {...form.getInputProps('requirements.min_memory_mb')} />
          </SimpleGrid>
          <TagsInput mt="sm" label="Weitere Anforderungen" description="Enter zum Hinzufügen" {...form.getInputProps('requirements.additional')} />
        </Paper>

        <Grid>
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Paper withBorder p="md" radius="md" h="100%">
              <Title order={4} mb="sm">
                Configuration Manager (MECM)
              </Title>
              <SimpleGrid cols={{ base: 1, sm: 2 }}>
                <Select label="Deployment Type" data={options(MECM_DEPLOYMENT_TYPE)} clearable {...form.getInputProps('mecm_deployment_type')} />
                <Select label="Installationsverhalten" data={options(MECM_INSTALL_BEHAVIOR)} clearable {...form.getInputProps('mecm_install_behavior')} />
                <Select label="Anmeldeanforderung" data={options(MECM_LOGON)} clearable {...form.getInputProps('mecm_logon_requirement')} />
                <Select label="Benutzerinteraktion" data={options(MECM_INTERACTION)} clearable {...form.getInputProps('mecm_user_interaction')} />
                <NumberInput label="Max. Laufzeit (Min.)" min={15} max={720} {...form.getInputProps('mecm_max_runtime_minutes')} />
                <NumberInput label="Geschätzte Laufzeit (Min.)" min={0} max={720} {...form.getInputProps('mecm_estimated_runtime_minutes')} />
              </SimpleGrid>
              <Textarea mt="sm" label="Hinweise" autosize minRows={2} {...form.getInputProps('mecm_notes')} />
            </Paper>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Paper withBorder p="md" radius="md" h="100%">
              <Title order={4} mb="sm">
                Microsoft Intune (Win32)
              </Title>
              <SimpleGrid cols={{ base: 1, sm: 2 }}>
                <Select label="Installationskontext" data={options(INSTALL_CONTEXT)} clearable {...form.getInputProps('intune_install_context')} />
                <Select label="Neustartverhalten" data={options(INTUNE_RESTART)} clearable {...form.getInputProps('intune_restart_behavior')} />
              </SimpleGrid>
              <TagsInput mt="sm" label="Zuordnung zu Installationsprofilen" data={settings.data?.intune_assignment_profiles ?? []} {...form.getInputProps('intune_assignment_profiles')} />
              <Textarea mt="sm" label="Hinweise" autosize minRows={2} {...form.getInputProps('intune_notes')} />
            </Paper>
          </Grid.Col>
        </Grid>

        <Group justify="flex-end">
          <Button variant="default" onClick={onDone}>
            Abbrechen
          </Button>
          <Button type="submit" loading={save.isPending}>
            Speichern
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function DependencyModal({ versionId, appId, dep, onClose }: { versionId: string; appId: string; dep: Dependency | null; onClose: () => void }) {
  const qc = useQueryClient();
  const apps = useQuery({ queryKey: ['applications', 'all-short'], queryFn: () => api.get<Page<ApplicationListItem>>('/applications', { limit: 500 }) });
  const form = useForm({
    initialValues: {
      mode: dep?.external_name ? 'external' : 'app',
      depends_on_application_id: dep?.depends_on_application_id ?? null,
      external_name: dep?.external_name ?? '',
      min_version: dep?.min_version ?? '',
      dependency_type: dep?.dependency_type ?? 'requires',
      auto_install: dep?.auto_install ?? true,
      notes: dep?.notes ?? '',
    },
  });
  const save = useMutation({
    mutationFn: (v: typeof form.values) => {
      const { mode, ...rest } = v;
      const body = nullify({
        ...rest,
        depends_on_application_id: mode === 'app' ? rest.depends_on_application_id : null,
        external_name: mode === 'external' ? rest.external_name : null,
      });
      return dep ? api.put(`/dependencies/${dep.id}`, body) : api.post(`/versions/${versionId}/dependencies`, body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dependencies', versionId] });
      notifySuccess('Abhängigkeit gespeichert');
      onClose();
    },
    onError: notifyError,
  });
  return (
    <Modal opened onClose={onClose} title={dep ? 'Abhängigkeit bearbeiten' : 'Abhängigkeit hinzufügen'} size="lg">
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack>
          <Select label="Art" data={[{ value: 'app', label: 'Applikation aus diesem Mandanten' }, { value: 'external', label: 'Externe Komponente' }]} allowDeselect={false} {...form.getInputProps('mode')} />
          {form.values.mode === 'app' ? (
            <Select
              label="Applikation"
              searchable
              data={(apps.data?.items ?? []).filter((a) => a.id !== appId).map((a) => ({ value: a.id, label: `${a.vendor} ${a.name}` }))}
              {...form.getInputProps('depends_on_application_id')}
            />
          ) : (
            <TextInput label="Name" placeholder="z. B. Microsoft Visual C++ 2015-2022 x64" {...form.getInputProps('external_name')} />
          )}
          <SimpleGrid cols={2}>
            <TextInput label="Mindestversion" {...form.getInputProps('min_version')} />
            <Select label="Typ" data={options(DEPENDENCY_TYPE)} allowDeselect={false} {...form.getInputProps('dependency_type')} />
          </SimpleGrid>
          <Checkbox label="Automatisch installieren" {...form.getInputProps('auto_install', { type: 'checkbox' })} />
          <Textarea label="Hinweise" autosize {...form.getInputProps('notes')} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Abbrechen
            </Button>
            <Button type="submit" loading={save.isPending}>
              Speichern
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function Dependencies({ versionId, appId }: { versionId: string; appId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [edit, setEdit] = useState<Dependency | null | 'new'>(null);
  const q = useQuery({ queryKey: ['dependencies', versionId], queryFn: () => api.get<Dependency[]>(`/versions/${versionId}/dependencies`) });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/dependencies/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dependencies', versionId] }),
    onError: notifyError,
  });
  return (
    <Section
      title="Dependencies / Abhängigkeiten"
      actions={
        can.write && (
          <Button size="xs" variant="light" leftSection={<IconPlus size={14} />} onClick={() => setEdit('new')}>
            Hinzufügen
          </Button>
        )
      }
    >
      {q.data && q.data.length === 0 && (
        <Text c="dimmed" size="sm">
          Keine Abhängigkeiten.
        </Text>
      )}
      {q.data && q.data.length > 0 && (
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Komponente</Table.Th>
              <Table.Th>Mindestversion</Table.Th>
              <Table.Th>Typ</Table.Th>
              <Table.Th>Auto-Installation</Table.Th>
              <Table.Th>Hinweise</Table.Th>
              {can.write && <Table.Th />}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {q.data.map((d) => (
              <Table.Tr key={d.id}>
                <Table.Td>{d.depends_on_application_name ?? d.external_name}</Table.Td>
                <Table.Td>{d.min_version ?? '–'}</Table.Td>
                <Table.Td>{label(DEPENDENCY_TYPE, d.dependency_type)}</Table.Td>
                <Table.Td>{d.auto_install ? 'Ja' : 'Nein'}</Table.Td>
                <Table.Td>{d.notes ?? ''}</Table.Td>
                {can.write && (
                  <Table.Td>
                    <Group gap={4} justify="flex-end" wrap="nowrap">
                      <ActionIcon variant="subtle" onClick={() => setEdit(d)} aria-label="Bearbeiten">
                        <IconEdit size={16} />
                      </ActionIcon>
                      <ActionIcon variant="subtle" color="red" onClick={() => confirmDelete('Abhängigkeit', () => del.mutate(d.id))} aria-label="Löschen">
                        <IconTrash size={16} />
                      </ActionIcon>
                    </Group>
                  </Table.Td>
                )}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {edit && <DependencyModal versionId={versionId} appId={appId} dep={edit === 'new' ? null : edit} onClose={() => setEdit(null)} />}
    </Section>
  );
}

export default function PackagingTab({ app, versionId }: { app: Application; versionId: string }) {
  const { can } = useAuth();
  const [editing, setEditing] = useState(false);
  const q = useQuery({ queryKey: ['packaging', versionId], queryFn: () => api.get<Packaging>(`/versions/${versionId}/packaging`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const p = q.data!;

  if (editing) return <PackagingForm initial={p} versionId={versionId} onDone={() => setEditing(false)} />;

  const req = p.requirements ?? ({} as Packaging['requirements']);
  return (
    <Stack>
      {can.write && (
        <Group justify="flex-end">
          <Button leftSection={<IconEdit size={16} />} onClick={() => setEditing(true)}>
            Paketierung bearbeiten
          </Button>
        </Group>
      )}
      <Section title="Paketierungsinformationen">
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <Field label="Verfahren">{label(PACKAGING_METHOD, p.packaging_method)}</Field>
          <Field label="PSADT-Version">{p.psadt_version}</Field>
          <Field label="Tools">{p.packaging_tools}</Field>
        </SimpleGrid>
        <SimpleGrid cols={{ base: 1, md: 2 }}>
          <CommandBlock label="Paket-Installationsbefehl" value={p.package_install_command} />
          <CommandBlock label="Paket-Deinstallationsbefehl" value={p.package_uninstall_command} />
        </SimpleGrid>
        <CommandBlock label="Installationsskript" value={p.install_script} />
        <CommandBlock label="Deinstallationsskript" value={p.uninstall_script} />
      </Section>

      <Grid>
        <Grid.Col span={{ base: 12, md: 7 }}>
          <Section title="Detection">
            <Field label="Detection Method">{label(DETECTION_METHOD, p.detection_method)}</Field>
            <Field label="Detection Rules">
              {p.detection_rules.length === 0 ? (
                <Text c="dimmed" size="sm">
                  Keine Regeln dokumentiert.
                </Text>
              ) : (
                <Stack gap={6}>
                  {p.detection_rules.map((r, i) =>
                    r.type === 'script' ? (
                      <CommandBlock key={i} label={describeRule(r)} value={r.script as string} />
                    ) : (
                      <CommandBlock key={i} value={describeRule(r)} />
                    ),
                  )}
                </Stack>
              )}
            </Field>
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 5 }}>
          <Section title="Requirements">
            <SimpleGrid cols={2}>
              <Field label="Mindest-OS">{req.os_min_version}</Field>
              <Field label="Architekturen">{req.architectures?.join(', ')}</Field>
              <Field label="Speicherplatz">{req.min_disk_space_mb ? `${req.min_disk_space_mb} MB` : null}</Field>
              <Field label="Arbeitsspeicher">{req.min_memory_mb ? `${req.min_memory_mb} MB` : null}</Field>
            </SimpleGrid>
            {req.additional?.length > 0 && <Field label="Weitere">{req.additional.join(' · ')}</Field>}
          </Section>
        </Grid.Col>
      </Grid>

      <Dependencies versionId={versionId} appId={app.id} />

      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section title="Configuration Manager (MECM)">
            <SimpleGrid cols={2}>
              <Field label="Deployment Type">{label(MECM_DEPLOYMENT_TYPE, p.mecm_deployment_type)}</Field>
              <Field label="Installationsverhalten">{label(MECM_INSTALL_BEHAVIOR, p.mecm_install_behavior)}</Field>
              <Field label="Anmeldeanforderung">{label(MECM_LOGON, p.mecm_logon_requirement)}</Field>
              <Field label="Benutzerinteraktion">{label(MECM_INTERACTION, p.mecm_user_interaction)}</Field>
              <Field label="Max. Laufzeit">{p.mecm_max_runtime_minutes ? `${p.mecm_max_runtime_minutes} Min.` : null}</Field>
              <Field label="Geschätzte Laufzeit">{p.mecm_estimated_runtime_minutes ? `${p.mecm_estimated_runtime_minutes} Min.` : null}</Field>
            </SimpleGrid>
            <Text size="xs" c="dimmed">
              Installations-/Deinstallationsbefehl, Detection, Requirements, Dependencies und Neustartverhalten siehe oben bzw. Tab „Installation“.
            </Text>
            {p.mecm_notes && <Field label="Hinweise">{p.mecm_notes}</Field>}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section title="Microsoft Intune (Win32)">
            <SimpleGrid cols={2}>
              <Field label="Installationskontext">{label(INSTALL_CONTEXT, p.intune_install_context)}</Field>
              <Field label="Neustartverhalten">{label(INTUNE_RESTART, p.intune_restart_behavior)}</Field>
            </SimpleGrid>
            <Field label="Installationsprofile">
              {p.intune_assignment_profiles.length > 0 && (
                <Group gap={4}>
                  {p.intune_assignment_profiles.map((x) => (
                    <Badge key={x} variant="light">
                      {x}
                    </Badge>
                  ))}
                </Group>
              )}
            </Field>
            <Text size="xs" c="dimmed">
              Return Codes werden aus den Exitcodes der Version übernommen.
            </Text>
            {p.intune_notes && <Field label="Hinweise">{p.intune_notes}</Field>}
          </Section>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
