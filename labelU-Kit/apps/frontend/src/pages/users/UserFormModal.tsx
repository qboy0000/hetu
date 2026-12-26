import { useEffect } from 'react';
import { Form, Input, Modal } from 'antd';
import { useTranslation } from '@labelu/i18n';

import type { UserResponse } from '@/api/types';

export interface UserFormValues {
  username: string;
  email?: string;
  password: string;
  confirmPassword: string;
}

interface UserFormModalProps {
  open: boolean;
  mode: 'create' | 'reset';
  user?: UserResponse | null;
  onCancel: () => void;
  onSubmit: (values: UserFormValues) => void;
  loading?: boolean;
}

const UserFormModal = ({ open, mode, user, onCancel, onSubmit, loading }: UserFormModalProps) => {
  const [form] = Form.useForm<UserFormValues>();
  const { t } = useTranslation();
  const isCreate = mode === 'create';

  useEffect(() => {
    if (open) {
      form.resetFields();
      if (!isCreate && user?.username) {
        form.setFieldsValue({ username: user.username });
      }
    }
  }, [open, isCreate, user, form]);

  const handleOk = async () => {
    const values = await form.validateFields();
    onSubmit(values);
  };

  return (
    <Modal
      open={open}
      title={isCreate ? t('createUser') : t('resetPassword')}
      onCancel={onCancel}
      onOk={handleOk}
      confirmLoading={loading}
      destroyOnClose
      width={480}
    >
      <Form form={form} layout="vertical" autoComplete="off">
        <Form.Item
          name="username"
          label={t('account')}
          rules={[{ required: true, whitespace: true, message: t('accountPlease') }]}
        >
          <Input placeholder={t('account')} disabled={!isCreate} maxLength={50} />
        </Form.Item>
        {isCreate && (
          <Form.Item name="email" label={t('email')} rules={[{ type: 'email', message: t('emailFormatPlease') }]}>
            <Input placeholder={t('email')} maxLength={254} />
          </Form.Item>
        )}
        <Form.Item
          name="password"
          label={t('password')}
          rules={[
            { required: true, message: t('passwordPlease') },
            { pattern: /^\S+$/, message: t('passwordCannotContainsWhitespace') },
            { min: 6, max: 18, message: t('passwordLengthError') },
          ]}
        >
          <Input.Password placeholder={t('password')} visibilityToggle={false} />
        </Form.Item>
        <Form.Item
          name="confirmPassword"
          label={t('passwordConfirm')}
          dependencies={['password']}
          rules={[
            { required: true, message: t('passwordConfirmPlease') },
            ({ getFieldValue }) => ({
              validator(_unused, value) {
                if (!value || getFieldValue('password') === value) {
                  return Promise.resolve();
                }
                return Promise.reject(new Error(t('passwordRepeatedUnMatch')));
              },
            }),
          ]}
        >
          <Input.Password placeholder={t('passwordConfirm')} visibilityToggle={false} />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default UserFormModal;
