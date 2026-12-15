import { Descriptions, Drawer } from 'antd';
import MDEditor from '@uiw/react-md-editor';
import { useTranslation } from '@labelu/i18n';
import formatter from '@labelu/formatter';

import type { YoloModelResponse } from '@/api/types';

import { formatBytes } from './utils';

interface ModelDetailDrawerProps {
  open: boolean;
  model?: YoloModelResponse | null;
  onClose: () => void;
}

const ModelDetailDrawer = ({ open, model, onClose }: ModelDetailDrawerProps) => {
  const { t } = useTranslation();

  const items = [
    { key: 'name', label: t('modelName'), children: model?.name || '-' },
    { key: 'filename', label: t('modelFile'), children: model?.filename || '-' },
    { key: 'format', label: t('modelFormat'), children: model?.format || '-' },
    { key: 'size', label: t('fileSize'), children: formatBytes(model?.size) },
    {
      key: 'created_at',
      label: t('createdAt'),
      children: model?.created_at
        ? formatter.format('dateTime', model.created_at, { style: 'YYYY-MM-DD HH:mm' })
        : '-',
    },
  ];

  return (
    <Drawer open={open} title={t('modelDetail')} width={640} onClose={onClose} destroyOnClose>
      <Descriptions column={1} bordered size="small" items={items} />
      <h4 style={{ marginTop: 20 }}>{t('modelDescription')}</h4>
      {model?.description ? (
        <div data-color-mode="light">
          <MDEditor.Markdown source={model.description} />
        </div>
      ) : (
        <span style={{ color: 'var(--color-text-secondary)' }}>{t('noDescription')}</span>
      )}
    </Drawer>
  );
};

export default ModelDetailDrawer;
