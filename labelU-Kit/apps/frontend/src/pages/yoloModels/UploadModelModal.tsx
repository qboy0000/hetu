import { useState } from 'react';
import { Form, Input, Modal, Progress, Upload } from 'antd';
import MDEditor from '@uiw/react-md-editor';
import { UploadOutlined } from '@ant-design/icons';
import { useTranslation } from '@labelu/i18n';
import type { RcFile } from 'antd/lib/upload/interface';

import type { UploadYoloModelParams } from '@/api/services/yoloModel';

// 与后端 YOLO_MODEL_FORMATS 默认值一致
const ACCEPT_FORMATS = '.pt,.onnx,.pth,.engine';

interface UploadModelModalProps {
  open: boolean;
  onCancel: () => void;
  onSubmit: (params: UploadYoloModelParams) => void;
  loading?: boolean;
  uploading?: boolean;
  percent?: number;
}

const UploadModelModal = ({
  open,
  onCancel,
  onSubmit,
  loading,
  uploading,
  percent,
}: UploadModelModalProps) => {
  const [form] = Form.useForm();
  const { t } = useTranslation();
  const [file, setFile] = useState<RcFile | null>(null);
  const [fileError, setFileError] = useState<string>('');

  const handleOk = async () => {
    if (!file) {
      setFileError(t('modelFileRequired') as string);
      return;
    }
    const values = await form.validateFields();
    const description = (values.description ?? '').trim();
    onSubmit({
      file,
      name: values.name?.trim() || undefined,
      description: description || undefined,
    });
  };

  const handleClose = () => {
    form.resetFields();
    setFile(null);
    setFileError('');
    onCancel();
  };

  return (
    <Modal
      open={open}
      title={t('uploadModel')}
      onCancel={handleClose}
      onOk={handleOk}
      confirmLoading={loading || uploading}
      okButtonProps={{ disabled: uploading }}
      cancelButtonProps={{ disabled: uploading }}
      destroyOnClose
      width={760}
    >
      {/* 编辑器样式按该属性切换明暗，固定为浅色与系统主题一致 */}
      <div data-color-mode="light">
      <Form form={form} layout="vertical">
        <Form.Item label={t('modelFile')} required extra={t('modelFormatHint')} validateStatus={fileError ? 'error' : undefined} help={fileError || undefined}>
          <Upload
            accept={ACCEPT_FORMATS}
            maxCount={1}
            beforeUpload={(rawFile) => {
              setFile(rawFile as RcFile);
              setFileError('');
              return false;
            }}
            onRemove={() => {
              setFile(null);
            }}
            disabled={uploading}
          >
            <UploadOutlined /> {t('selectModelFile')}
          </Upload>
        </Form.Item>
        {uploading && typeof percent === 'number' && <Progress percent={percent} status="active" />}
        <Form.Item name="name" label={t('modelName')}>
          <Input placeholder={t('modelNamePlaceholder')} />
        </Form.Item>
        <Form.Item name="description" label={t('modelDescription')} extra={t('markdownSupported')}>
          <MDEditor height={240} preview="live" />
        </Form.Item>
      </Form>
      </div>
    </Modal>
  );
};

export default UploadModelModal;
