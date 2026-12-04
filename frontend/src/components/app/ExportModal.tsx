import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { SegmentedControl, Stack, Text } from '@mantine/core';
import { modals } from '@mantine/modals';
import { api } from '../../api/client';
import { CommandBlock, ErrorBox, Loading } from '../common';

function ExportContent({ versionId }: { versionId: string }) {
  const [format, setFormat] = useState('yaml');
  const q = useQuery({
    queryKey: ['export', versionId, format],
    queryFn: () => api.text(`/automation/versions/${versionId}`, { format }),
  });
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        Strukturierte Daten dieser Version im Austauschformat (Schema v1) – so liest Ansible sie später über
        <code> GET /api/v1/automation/versions/{'{id}'}</code>.
      </Text>
      <SegmentedControl value={format} onChange={setFormat} data={[{ value: 'yaml', label: 'YAML' }, { value: 'json', label: 'JSON' }]} w={200} />
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && <CommandBlock value={q.data} />}
    </Stack>
  );
}

export function openExport(versionId: string, title: string) {
  modals.open({ title: `Ansible-Export: ${title}`, size: 'xl', children: <ExportContent versionId={versionId} /> });
}
