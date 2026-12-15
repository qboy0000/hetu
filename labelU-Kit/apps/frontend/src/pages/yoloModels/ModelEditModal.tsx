import { useEffect } from 'react';
import { Form, Input, Modal } from 'antd';
import MDEditor from '@uiw/react-md-editor';
import { useTranslation } from '@labelu/i18n';

import type { YoloModelResponse, UpdateYoloModelCommand } from '@/api/types';

interface ModelEditModalProps {
  open: boolean;
  editingModel?: YoloModelResponse | null;
  onCancel: () => void;
  onSubmit: (data: UpdateYoloModelCommand) => void;
  loading?: boolean;
}

const ModelEditModal = ({ open, editingModel, onCancel, onSubmit, loading }: ModelEditModalProps) => {
  const [form] = Form.useForm();
  const { t } = useTranslation();

  useEffect(() => {
    if (open && editingModel) {
      form.setFieldsValue({
        name: editingModel.name,
        description: editingModel.description ?? '',
      });
    } else if (open) {
      form.resetFields();
    }
  }, [open, editingModel, form]);

  const handleOk = async () => {
    const values = await form.validateFields();
    const description = (values.description ?? '').trim();
    onSubmit({
      name: values.name?.trim(),
      // 空描述传 null，后端据此清空
      description: description || null,
    });
  };

  return (
    <Modal
      open={open}
      title={t('editModel')}
      onCancel={onCancel}
      onOk={handleOk}
      confirmLoading={loading}
      destroyOnClose
      width={760}
    >
      {/* 编辑器样式按该属性切换明暗，固定为浅色与系统主题一致 */}
      <div data-color-mode="light">
        <Form form={form} layout="vertical">
          <Form.Item name="name" label={t('modelName')} rules={[{ required: true, whitespace: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="description" label={t('modelDescription')} extra={t('markdownSupported')}>
            <MDEditor height={320} preview="live" />
          </Form.Item>
        </Form>
      </div>
    </Modal>
  );
};

export default ModelEditModal;
