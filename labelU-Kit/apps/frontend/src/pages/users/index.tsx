import { useState } from 'react';
import { Button, Pagination, Popconfirm, Table, message } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { FlexLayout } from '@labelu/components-react';
import { useTranslation } from '@labelu/i18n';

import CustomEmpty from '@/components/CustomEmpty';
import type { UserResponse } from '@/api/types';
import { getUsers } from '@/api/services/user';
import { userKey } from '@/api/queryKeyFactories/user';
import {
  useCreateUserMutation,
  useDeleteUserMutation,
  useResetPasswordMutation,
} from '@/api/mutations/user';
import useMe from '@/hooks/useMe';

import UserFormModal from './UserFormModal';
import type { UserFormValues } from './UserFormModal';
import { Wrapper, Header, Footer } from './style';

const Users = () => {
  const { t } = useTranslation();
  const [searchParams, setSearchParams] = useSearchParams();
  const page = searchParams.get('page') ? +searchParams.get('page')! : 1;
  const pageSize = searchParams.get('size') ? +searchParams.get('size')! : 20;
  const username = searchParams.get('username') ?? '';

  const me = useMe();
  const [modalOpen, setModalOpen] = useState(false);
  const [mode, setMode] = useState<'create' | 'reset'>('create');
  const [editingUser, setEditingUser] = useState<UserResponse | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: userKey.list({ page: page - 1, size: pageSize, username: username || undefined }),
    queryFn: () =>
      getUsers({ page: page - 1, size: pageSize, username: username || undefined }),
  });

  const createMutation = useCreateUserMutation();
  const deleteMutation = useDeleteUserMutation();
  const resetMutation = useResetPasswordMutation();

  const handleCreate = () => {
    setMode('create');
    setEditingUser(null);
    setModalOpen(true);
  };

  const handleReset = (record: UserResponse) => {
    setMode('reset');
    setEditingUser(record);
    setModalOpen(true);
  };

  const handleDelete = (userId: number) => {
    deleteMutation.mutate(userId, {
      onSuccess: () => {
        message.success(t('userDeleted'));
      },
    });
  };

  const handleSubmit = (values: UserFormValues) => {
    if (mode === 'reset' && editingUser) {
      resetMutation.mutate(
        { userId: editingUser.id!, data: { password: values.password } },
        {
          onSuccess: () => {
            message.success(t('userPasswordReset'));
            setModalOpen(false);
          },
        },
      );
    } else {
      createMutation.mutate(
        { username: values.username, email: values.email || undefined, password: values.password },
        {
          onSuccess: () => {
            message.success(t('userCreated'));
            setModalOpen(false);
          },
        },
      );
    }
  };

  const columns = [
    {
      title: t('account'),
      dataIndex: 'username',
      key: 'username',
    },
    {
      title: t('email'),
      dataIndex: 'email',
      key: 'email',
      render: (email?: string | null) => email || '—',
    },
    {
      title: t('actions'),
      key: 'actions',
      width: 220,
      render: (_: unknown, record: UserResponse) => (
        <FlexLayout.Item flex gap=".5rem">
          <Button type="link" size="small" onClick={() => handleReset(record)}>
            {t('resetPassword')}
          </Button>
          <Popconfirm
            title={t('deleteUserConfirm')}
            disabled={record.id === me.data?.id}
            onConfirm={() => handleDelete(record.id!)}
          >
            <Button type="link" size="small" danger disabled={record.id === me.data?.id}>
              {t('delete')}
            </Button>
          </Popconfirm>
        </FlexLayout.Item>
      ),
    },
  ];

  const total = data?.meta_data?.total ?? 0;

  return (
    <Wrapper flex="column">
      <Header>
        <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>
          {t('createUser')}
        </Button>
      </Header>
      <FlexLayout.Content scroll flex="column">
        <Table
          dataSource={data?.data ?? []}
          columns={columns}
          rowKey="id"
          loading={isLoading}
          pagination={false}
          locale={{ emptyText: <CustomEmpty description={t('noUsers')} /> }}
        />
      </FlexLayout.Content>
      {total > pageSize && (
        <Footer flex="row" justify="flex-end">
          <Pagination
            current={page}
            total={total}
            pageSize={pageSize}
            onChange={(value, _pageSize) => {
              searchParams.set('page', String(value));
              searchParams.set('size', String(_pageSize));
              setSearchParams(searchParams);
            }}
          />
        </Footer>
      )}
      <UserFormModal
        open={modalOpen}
        mode={mode}
        user={editingUser}
        onCancel={() => setModalOpen(false)}
        onSubmit={handleSubmit}
        loading={createMutation.isPending || resetMutation.isPending}
      />
    </Wrapper>
  );
};

export default Users;
