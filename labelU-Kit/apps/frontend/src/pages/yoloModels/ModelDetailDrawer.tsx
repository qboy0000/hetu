import { Button, Descriptions, Drawer, Popconfirm, Space } from 'antd';
import MDEditor from '@uiw/react-md-editor';
import { useTranslation } from '@labelu/i18n';
import formatter from '@labelu/formatter';

import type { YoloModelResponse } from '@/api/types';

import { formatBytes } from './utils';

interface ModelDetailDrawerProps {
  open: boolean;
  model?: YoloModelResponse | null;
  onClose: () => void;
  // Only passed for the uploader of the model; nobody else may change or remove it.
  onEdit?: (model: YoloModelResponse) => void;
  onDelete?: (model: YoloModelResponse) => void;
}

const ModelDetailDrawer = ({ open, model, onClose, onEdit, onDelete }: ModelDetailDrawerProps) => {
  const { t } = useTranslation();

  const canManage = Boolean(model && onEdit && onDelete);
  const extra = canManage ? (
    <Space>
      <Button type="primary" onClick={() => onEdit(model!)}>
        {t('editModel')}
      </Button>
      <Popconfirm title={t('deleteModelConfirm')} onConfirm={() => onDelete!(model!)}>
        <Button danger>{t('delete')}</Button>
      </Popconfirm>
    </Space>
  ) : null;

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
    <Drawer open={open} title={t('modelDetail')} width={640} onClose={onClose} extra={extra} destroyOnClose>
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
