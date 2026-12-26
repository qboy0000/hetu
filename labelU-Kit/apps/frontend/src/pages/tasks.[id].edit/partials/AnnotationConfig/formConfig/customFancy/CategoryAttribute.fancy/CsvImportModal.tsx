import { useState } from 'react';
import { Alert, Modal, Space } from 'antd';
import { useTranslation } from '@labelu/i18n';

import type { CsvMode } from './categoryCsv';
import { csvHeaders, parseCategoryCsv } from './categoryCsv';

interface Props {
  mode: CsvMode;
  existing: string[];
  onCancel: () => void;
  onImport: (data: ReturnType<typeof parseCategoryCsv>) => void;
}

export default function CsvImportModal({ mode, existing, onCancel, onImport }: Props) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const example = mode === 'categories' ? '颜色,color,红色,red\r\n颜色,color,蓝色,blue' : '红色,red\r\n蓝色,blue';
  const template = `\uFEFF${csvHeaders[mode].join(',')}\r\n${example}\r\n`;

  const handleImport = async () => {
    if (!file) {
      return;
    }
    setLoading(true);
    try {
      const data = parseCategoryCsv(await file.text(), mode, existing);
      onImport(data);
    } catch (err) {
      setError(
        err instanceof Error && err.message === 'duplicatedValueNotAllowed'
          ? t('duplicatedValueNotAllowed')
          : t('invalidCsv'),
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal
      open
      title={t('importCsv')}
      okText={t('importCsv')}
      okButtonProps={{ disabled: !file }}
      confirmLoading={loading}
      onOk={handleImport}
      onCancel={() => !loading && onCancel()}
    >
      <Space direction="vertical">
        {mode === 'categories' ? t('categoryCsvHelp') : t('optionCsvHelp')}
        <a download={`${mode}.csv`} href={`data:text/csv;charset=utf-8,${encodeURIComponent(template)}`}>
          {t('downloadCsvTemplate')}
        </a>
        <input
          type="file"
          accept=".csv"
          disabled={loading}
          onChange={(event) => {
            setError('');
            setFile(event.target.files?.[0]);
          }}
        />
        {error && <Alert type="error" message={error} showIcon />}
      </Space>
    </Modal>
  );
}
