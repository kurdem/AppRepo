import { useState } from 'react';
import { Alert, Button, Center, Paper, PasswordInput, Stack, Text, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { api } from '../api/client';
import { useAuth } from '../lib/auth';
import { notifySuccess } from '../components/common';

export default function PasswordPage({ forced = false }: { forced?: boolean }) {
  const { reload, logout } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const form = useForm({
    initialValues: { current_password: '', new_password: '', repeat: '' },
    validate: {
      new_password: (v) => (v.length < 12 ? 'Mindestens 12 Zeichen' : null),
      repeat: (v, all) => (v !== all.new_password ? 'Passwörter stimmen nicht überein' : null),
    },
  });

  const submit = form.onSubmit(async (v) => {
    setError(null);
    try {
      await api.post('/auth/password', { current_password: v.current_password, new_password: v.new_password });
      notifySuccess('Passwort geändert');
      form.reset();
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Fehler');
    }
  });

  return (
    <Center mih={forced ? '100vh' : undefined} p="md">
      <Paper withBorder p="xl" radius="md" w={440} maw="100%">
        <Stack>
          <Title order={3}>Passwort ändern</Title>
          {forced && (
            <Text size="sm" c="dimmed">
              Bitte vergeben Sie vor der ersten Nutzung ein eigenes Passwort.
            </Text>
          )}
          {error && <Alert color="red">{error}</Alert>}
          <form onSubmit={submit}>
            <Stack>
              <PasswordInput label="Aktuelles Passwort" autoComplete="current-password" required {...form.getInputProps('current_password')} />
              <PasswordInput label="Neues Passwort" description="Mindestens 12 Zeichen" autoComplete="new-password" required {...form.getInputProps('new_password')} />
              <PasswordInput label="Neues Passwort wiederholen" autoComplete="new-password" required {...form.getInputProps('repeat')} />
              <Button type="submit">Speichern</Button>
              {forced && (
                <Button variant="subtle" color="gray" onClick={() => logout()}>
                  Abmelden
                </Button>
              )}
            </Stack>
          </form>
        </Stack>
      </Paper>
    </Center>
  );
}
