import { useState } from 'react';
import { Alert, Button, Center, Paper, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core';
import { useForm } from '@mantine/form';
import { useAuth } from '../lib/auth';

export default function LoginPage() {
  const { login } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useForm({ initialValues: { email: '', password: '' } });

  const submit = form.onSubmit(async (v) => {
    setBusy(true);
    setError(null);
    try {
      await login(v.email, v.password);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Anmeldung fehlgeschlagen');
    } finally {
      setBusy(false);
    }
  });

  return (
    <Center mih="100vh" p="md">
      <Paper withBorder shadow="sm" p="xl" radius="md" w={400} maw="100%">
        <Stack>
          <Center>
            <img src="/favicon.svg" width={48} height={48} alt="" />
          </Center>
          <div>
            <Title order={2} ta="center">
              AppRepo
            </Title>
            <Text c="dimmed" size="sm" ta="center">
              Application Packaging Repository
            </Text>
          </div>
          {error && <Alert color="red">{error}</Alert>}
          <form onSubmit={submit}>
            <Stack>
              <TextInput label="E-Mail" autoComplete="username" required {...form.getInputProps('email')} />
              <PasswordInput label="Passwort" autoComplete="current-password" required {...form.getInputProps('password')} />
              <Button type="submit" loading={busy} fullWidth>
                Anmelden
              </Button>
            </Stack>
          </form>
        </Stack>
      </Paper>
    </Center>
  );
}
