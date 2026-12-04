import { useState, type FormEvent } from 'react';
import { NavLink as RouterNavLink, Outlet, useLocation, useNavigate } from 'react-router';
import {
  AppShell,
  Avatar,
  Badge,
  Burger,
  Divider,
  Group,
  Menu,
  NavLink,
  ScrollArea,
  Select,
  Text,
  TextInput,
  UnstyledButton,
} from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import {
  IconAdjustments,
  IconAlertCircle,
  IconApps,
  IconBuilding,
  IconDashboard,
  IconKey,
  IconLogout,
  IconSearch,
  IconStack2,
  IconUsers,
  IconUserShield,
} from '@tabler/icons-react';
import { useAuth } from '../lib/auth';
import { ROLE } from '../lib/labels';
import { EmptyState } from './common';

export default function Layout() {
  const [opened, { toggle, close }] = useDisclosure();
  const { me, tenantId, tenants, selectTenant, role, can, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [q, setQ] = useState('');

  const onSearch = (e: FormEvent) => {
    e.preventDefault();
    if (q.trim().length >= 2) navigate(`/search?q=${encodeURIComponent(q.trim())}`);
  };

  const link = (to: string, labelText: string, icon: React.ReactNode, end = false) => (
    <NavLink
      key={to}
      component={RouterNavLink}
      to={to}
      end={end}
      label={labelText}
      leftSection={icon}
      onClick={close}
      active={end ? location.pathname === to : location.pathname.startsWith(to)}
    />
  );

  const adminOnlyPaths = location.pathname.startsWith('/admin') || location.pathname === '/password';

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{ width: 250, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <UnstyledButton onClick={() => navigate('/')}>
              <Group gap={8} wrap="nowrap">
                <img src="/favicon.svg" width={28} height={28} alt="" />
                <Text fw={700} size="lg" visibleFrom="xs">
                  AppRepo
                </Text>
              </Group>
            </UnstyledButton>
            {tenants.length > 0 && (
              <Select
                aria-label="Mandant"
                data={tenants.map((t) => ({ value: t.id, label: `${t.name} (${t.code})` }))}
                value={tenantId}
                onChange={(v) => v && selectTenant(v)}
                allowDeselect={false}
                searchable={tenants.length > 8}
                w={{ base: 180, sm: 260 }}
                leftSection={<IconBuilding size={16} />}
              />
            )}
          </Group>
          <Group gap="sm" wrap="nowrap">
            {tenantId && (
              <form onSubmit={onSearch}>
                <TextInput
                  placeholder="Suche (auch in Befehlen, Skripten, Problemen)…"
                  leftSection={<IconSearch size={16} />}
                  value={q}
                  onChange={(e) => setQ(e.currentTarget.value)}
                  w={{ sm: 220, md: 360 }}
                  visibleFrom="sm"
                  aria-label="Suche"
                />
              </form>
            )}
            <Menu position="bottom-end" width={240}>
              <Menu.Target>
                <UnstyledButton aria-label="Benutzermenü">
                  <Avatar color="blue" radius="xl" size={34}>
                    {me?.display_name.slice(0, 2).toUpperCase()}
                  </Avatar>
                </UnstyledButton>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>
                  <Text size="sm" fw={600} c="var(--mantine-color-text)">
                    {me?.display_name}
                  </Text>
                  <Text size="xs">{me?.email}</Text>
                  {me?.is_platform_admin ? (
                    <Badge size="xs" mt={4} color="grape">
                      Platform Administrator
                    </Badge>
                  ) : (
                    role && (
                      <Badge size="xs" mt={4}>
                        {ROLE[role]}
                      </Badge>
                    )
                  )}
                </Menu.Label>
                <Menu.Divider />
                <Menu.Item leftSection={<IconKey size={16} />} onClick={() => navigate('/password')}>
                  Passwort ändern
                </Menu.Item>
                <Menu.Item leftSection={<IconLogout size={16} />} color="red" onClick={() => logout().then(() => navigate('/'))}>
                  Abmelden
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <AppShell.Section grow component={ScrollArea}>
          {tenantId && (
            <form onSubmit={(e) => { onSearch(e); close(); }}>
              <TextInput hiddenFrom="sm" mb="xs" placeholder="Suche…" leftSection={<IconSearch size={16} />} value={q} onChange={(e) => setQ(e.currentTarget.value)} aria-label="Suche mobil" />
            </form>
          )}
          {tenantId && (
            <>
              {link('/', 'Dashboard', <IconDashboard size={18} />, true)}
              {link('/applications', 'Applikationen', <IconApps size={18} />)}
              {link('/versions', 'Versionen', <IconStack2 size={18} />)}
              {link('/issues', 'Probleme & Workarounds', <IconAlertCircle size={18} />)}
              {can.manageUsers && link('/users', 'Benutzer', <IconUsers size={18} />)}
              {can.manageTenant && link('/settings', 'Einstellungen', <IconAdjustments size={18} />)}
            </>
          )}
          {me?.is_platform_admin && (
            <>
              <Divider my="sm" label="Plattform" labelPosition="left" />
              {link('/admin/tenants', 'Mandanten', <IconBuilding size={18} />)}
              {link('/admin/users', 'Alle Benutzer', <IconUserShield size={18} />)}
            </>
          )}
        </AppShell.Section>
      </AppShell.Navbar>

      <AppShell.Main>
        {!tenantId && !adminOnlyPaths ? (
          <EmptyState>
            {me?.is_platform_admin
              ? 'Noch kein Mandant vorhanden. Legen Sie unter „Mandanten“ den ersten Mandanten an.'
              : 'Ihrem Konto ist noch kein Mandant zugeordnet. Bitte wenden Sie sich an Ihren Administrator.'}
          </EmptyState>
        ) : (
          <Outlet key={tenantId ?? 'none'} />
        )}
      </AppShell.Main>
    </AppShell>
  );
}
