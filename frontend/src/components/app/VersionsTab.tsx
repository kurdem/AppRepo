import { useNavigate } from 'react-router';
import { Badge, Button, Group, Paper, Table, Text } from '@mantine/core';
import { IconPlus } from '@tabler/icons-react';
import type { Application, VersionListItem } from '../../api/types';
import { useAuth } from '../../lib/auth';
import { INSTALLER_TYPE, VERSION_STATUS, formatDate, label } from '../../lib/labels';
import { EmptyState, StatusBadge } from '../common';

export default function VersionsTab({ app, versions, onSelect }: { app: Application; versions: VersionListItem[]; onSelect: (id: string) => void }) {
  const { can } = useAuth();
  const navigate = useNavigate();
  const today = new Date().toISOString().slice(0, 10);

  return (
    <>
      {can.write && (
        <Group justify="flex-end" mb="sm">
          <Button leftSection={<IconPlus size={16} />} onClick={() => navigate(`/applications/${app.id}/versions/new`)}>
            Version erstellen
          </Button>
        </Group>
      )}
      {versions.length === 0 ? (
        <EmptyState>Für diese Applikation sind noch keine Versionen dokumentiert.</EmptyState>
      ) : (
        <Paper withBorder radius="md">
          <Table.ScrollContainer minWidth={800}>
            <Table highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Version</Table.Th>
                  <Table.Th>Build</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Installer</Table.Th>
                  <Table.Th>Veröffentlicht</Table.Th>
                  <Table.Th>Paketiert</Table.Th>
                  <Table.Th>Support-Ende</Table.Th>
                  <Table.Th>Probleme</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {versions.map((v) => (
                  <Table.Tr key={v.id} className="clickable-row" onClick={() => onSelect(v.id)}>
                    <Table.Td fw={600}>{v.version}</Table.Td>
                    <Table.Td>{v.vendor_build ?? '–'}</Table.Td>
                    <Table.Td>
                      <StatusBadge value={v.status} labels={VERSION_STATUS} />
                    </Table.Td>
                    <Table.Td>{label(INSTALLER_TYPE, v.installer_type)}</Table.Td>
                    <Table.Td>{formatDate(v.release_date)}</Table.Td>
                    <Table.Td>{formatDate(v.packaging_date)}</Table.Td>
                    <Table.Td>
                      <Text size="sm" c={v.end_of_support_date && v.end_of_support_date < today ? 'red' : undefined}>
                        {formatDate(v.end_of_support_date)}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      {v.open_issue_count > 0 ? (
                        <Badge color="red" variant="light">
                          {v.open_issue_count} offen
                        </Badge>
                      ) : (
                        '–'
                      )}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Paper>
      )}
    </>
  );
}
