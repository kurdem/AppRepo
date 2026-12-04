import { type ReactNode } from 'react';
import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Box,
  Center,
  Code,
  CopyButton,
  Group,
  Loader,
  Paper,
  Stack,
  Text,
  Title,
  Tooltip,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { modals } from '@mantine/modals';
import { IconAlertTriangle, IconCheck, IconCopy } from '@tabler/icons-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { ApiError } from '../api/client';
import { STATUS_COLOR, label } from '../lib/labels';

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <Group justify="space-between" align="flex-start" mb="lg" wrap="wrap" gap="sm">
      <Box>
        <Title order={2}>{title}</Title>
        {subtitle && (
          <Text c="dimmed" size="sm" mt={4}>
            {subtitle}
          </Text>
        )}
      </Box>
      {actions && <Group gap="xs">{actions}</Group>}
    </Group>
  );
}

export function StatusBadge({ value, labels }: { value: string | null | undefined; labels: Record<string, string> }) {
  if (!value) return <Text c="dimmed">–</Text>;
  return (
    <Badge color={STATUS_COLOR[value] ?? 'gray'} variant="light" radius="sm">
      {label(labels, value)}
    </Badge>
  );
}

export function Loading() {
  return (
    <Center py="xl">
      <Loader />
    </Center>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : 'Unbekannter Fehler';
  return (
    <Alert color="red" icon={<IconAlertTriangle size={18} />} title="Fehler">
      <Text style={{ whiteSpace: 'pre-line' }}>{msg}</Text>
    </Alert>
  );
}

/** Formatierter, kopierbarer Codeblock für Befehle und Skripte. */
export function CommandBlock({ value, label: title }: { value: string | null | undefined; label?: string }) {
  if (!value) {
    return (
      <Box>
        {title && (
          <Text size="xs" fw={600} c="dimmed" mb={4}>
            {title}
          </Text>
        )}
        <Text c="dimmed" size="sm">
          –
        </Text>
      </Box>
    );
  }
  return (
    <Box>
      {title && (
        <Text size="xs" fw={600} c="dimmed" mb={4}>
          {title}
        </Text>
      )}
      <Box pos="relative">
        <Code block style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-all', paddingRight: 40 }}>
          {value}
        </Code>
        <CopyButton value={value} timeout={1500}>
          {({ copied, copy }) => (
            <Tooltip label={copied ? 'Kopiert' : 'Kopieren'} withArrow position="left">
              <ActionIcon
                pos="absolute"
                top={6}
                right={6}
                variant="subtle"
                color={copied ? 'teal' : 'gray'}
                onClick={copy}
                aria-label="Kopieren"
              >
                {copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
              </ActionIcon>
            </Tooltip>
          )}
        </CopyButton>
      </Box>
    </Box>
  );
}

/** Label/Wert-Paar in Detailansichten. */
export function Field({ label: title, children }: { label: string; children: ReactNode }) {
  return (
    <Box>
      <Text size="xs" fw={600} c="dimmed" tt="uppercase">
        {title}
      </Text>
      <Box mt={2} style={{ wordBreak: 'break-word' }}>
        {children === null || children === undefined || children === '' ? <Text c="dimmed">–</Text> : children}
      </Box>
    </Box>
  );
}

/** Externer Link: nur http(s) wird verlinkt, alles andere (UNC-Pfade) als kopierbarer Text. */
export function LinkValue({ value }: { value: string | null | undefined }) {
  if (!value) return <Text c="dimmed">–</Text>;
  if (/^https?:\/\//i.test(value)) {
    return (
      <Anchor href={value} target="_blank" rel="noopener noreferrer" style={{ wordBreak: 'break-all' }}>
        {value}
      </Anchor>
    );
  }
  return (
    <Group gap={4} wrap="nowrap">
      <Code style={{ wordBreak: 'break-all' }}>{value}</Code>
      <CopyButton value={value}>
        {({ copied, copy }) => (
          <ActionIcon size="sm" variant="subtle" color={copied ? 'teal' : 'gray'} onClick={copy} aria-label="Kopieren">
            {copied ? <IconCheck size={14} /> : <IconCopy size={14} />}
          </ActionIcon>
        )}
      </CopyButton>
    </Group>
  );
}

/** Markdown ohne Roh-HTML (XSS-sicher); Links nur http(s)/mailto. */
export function Markdown({ children }: { children: string | null | undefined }) {
  if (!children) return <Text c="dimmed">Keine Inhalte hinterlegt.</Text>;
  return (
    <Box className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        urlTransform={(url) => (/^(https?:|mailto:|#|\/)/i.test(url) ? url : '')}
        components={{
          a: ({ href, children: c }) => (
            <Anchor href={href} target="_blank" rel="noopener noreferrer">
              {c}
            </Anchor>
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </Box>
  );
}

export function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <Paper withBorder p="md" radius="md">
      <Group justify="space-between" mb="sm">
        <Title order={4}>{title}</Title>
        {actions}
      </Group>
      <Stack gap="sm">{children}</Stack>
    </Paper>
  );
}

export function notifySuccess(message: string) {
  notifications.show({ color: 'teal', message, icon: <IconCheck size={16} /> });
}

export function notifyError(error: unknown) {
  const msg = error instanceof ApiError || error instanceof Error ? error.message : 'Unbekannter Fehler';
  notifications.show({ color: 'red', title: 'Fehler', message: <span style={{ whiteSpace: 'pre-line' }}>{msg}</span> });
}

export function confirmDelete(what: string, onConfirm: () => void) {
  modals.openConfirmModal({
    title: 'Löschen bestätigen',
    children: <Text size="sm">{what} wirklich löschen? Dieser Vorgang kann nicht rückgängig gemacht werden.</Text>,
    labels: { confirm: 'Löschen', cancel: 'Abbrechen' },
    confirmProps: { color: 'red' },
    onConfirm,
  });
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <Paper withBorder p="xl" radius="md">
      <Text c="dimmed" ta="center">
        {children}
      </Text>
    </Paper>
  );
}

/** Leere Strings → null (Backend speichert fehlende Werte als NULL). */
export function nullify<T extends object>(obj: T): T {
  const out: Record<string, unknown> = {};
  Object.entries(obj).forEach(([k, v]) => {
    out[k] = typeof v === 'string' && v.trim() === '' ? null : v;
  });
  return out as T;
}

/** null → '' (für kontrollierte Eingabefelder); verschachtelte Objekte werden mit behandelt. */
export function blankNulls<T extends object>(obj: T): T {
  const out: Record<string, unknown> = {};
  Object.entries(obj).forEach(([k, v]) => {
    if (v === null || v === undefined) out[k] = '';
    else if (typeof v === 'object' && !Array.isArray(v)) out[k] = blankNulls(v as object);
    else out[k] = v;
  });
  return out as T;
}
