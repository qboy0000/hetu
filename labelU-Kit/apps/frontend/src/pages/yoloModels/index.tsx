import { useCallback, useState } from 'react';
import { Button, Pagination, Popconfirm, Table, Tag, message } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { FlexLayout } from '@labelu/components-react';
import { useTranslation } from '@labelu/i18n';
import formatter from '@labelu/formatter';
import '@uiw/react-md-editor/markdown-editor.css';
import '@uiw/react-markdown-preview/markdown.css';

import CustomEmpty from '@/components/CustomEmpty';
import useMe from '@/hooks/useMe';
import type { YoloModelResponse, UpdateYoloModelCommand } from '@/api/types';
import { getYoloModels, downloadYoloModel } from '@/api/services/yoloModel';
import { yoloModelKey } from '@/api/queryKeyFactories/yoloModel';
import {
  useUploadYoloModelMutation,
  useUpdateYoloModelMutation,
  useDeleteYoloModelMutation,
} from '@/api/mutations/yoloModel';
import type { UploadYoloModelParams } from '@/api/services/yoloModel';

import ModelDetailDrawer from './ModelDetailDrawer';
import ModelEditModal from './ModelEditModal';
import UploadModelModal from './UploadModelModal';
import { formatBytes, truncate } from './utils';
import { Wrapper, Header, Footer } from '../datasources/style';

const YoloModels = () => {
  const { t } = useTranslation();
  const me = useMe();
  const [searchParams, setSearchParams] = useSearchParams();
  const page = searchParams.get('page') ? +searchParams.get('page')! : 1;
  const pageSize = searchParams.get('size') ? +searchParams.get('size')! : 20;

  const [modalOpen, setModalOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [percent, setPercent] = useState<number>(0);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [detailModel, setDetailModel] = useState<YoloModelResponse | null>(null);
  const [editingModel, setEditingModel] = useState<YoloModelResponse | null>(null);
  const [editOpen, setEditOpen] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: yoloModelKey.list({ page, size: pageSize }),
    queryFn: () => getYoloModels({ page, size: pageSize }),
  });

  const uploadMutation = useUploadYoloModelMutation();
  const updateMutation = useUpdateYoloModelMutation();
  const deleteMutation = useDeleteYoloModelMutation();

  // 与后端一致：只有上传者可以编辑和删除
  const isOwner = useCallback(
    (record: YoloModelResponse) => typeof me?.id === 'number' && record.created_by === me.id,
    [me?.id],
  );

  const handleUpload = (params: UploadYoloModelParams) => {
    setUploading(true);
    setPercent(0);
    uploadMutation.mutate(
      {
        ...params,
        onUploadProgress: (event) => {
          if (event.total) {
            setPercent(Math.round((event.loaded * 100) / event.total));
          }
        },
      },
      {
        onSuccess: () => {
          message.success(t('modelUploaded'));
          setModalOpen(false);
          setUploading(false);
          setPercent(0);
        },
        onError: () => {
          setUploading(false);
          setPercent(0);
        },
      },
    );
  };

  const handleEdit = (model: YoloModelResponse) => {
    setEditingModel(model);
    setEditOpen(true);
  };

  const handleUpdate = (values: UpdateYoloModelCommand) => {
    if (!editingModel?.id) {
      return;
    }
    updateMutation.mutate(
      { modelId: editingModel.id, data: values },
      {
        onSuccess: () => {
          message.success(t('modelUpdated'));
          setEditOpen(false);
          // 详情抽屉若正开着，同步刷新其中展示的内容
          if (detailModel?.id === editingModel.id) {
            setDetailModel({ ...detailModel, ...values });
          }
        },
      },
    );
  };

  const handleDelete = (modelId: number) => {
    deleteMutation.mutate(modelId, {
      onSuccess: () => {
        message.success(t('modelDeleted'));
        setDetailModel((current) => (current?.id === modelId ? null : current));
      },
    });
  };

  const handleDownload = useCallback(async (model: YoloModelResponse) => {
    if (!model.id) {
      return;
    }
    setDownloadingId(model.id);
    try {
      await downloadYoloModel(model.id, model.filename || model.name || `model-${model.id}`);
    } finally {
      setDownloadingId(null);
    }
  }, []);

  const columns = [
    {
      title: t('order'),
      key: 'index',
      width: 72,
      // 序号跨页连续：第 2 页第一条接着第 1 页最后一条往下排
      render: (_: unknown, __: YoloModelResponse, index: number) => (page - 1) * pageSize + index + 1,
    },
    {
      title: t('modelName'),
      dataIndex: 'name',
      key: 'name',
      render: (v: string, record: YoloModelResponse) => (
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => setDetailModel(record)}>
          {v || record.filename || '-'}
        </Button>
      ),
    },
    {
      title: t('modelFile'),
      dataIndex: 'filename',
      key: 'filename',
    },
    {
      title: t('modelFormat'),
      dataIndex: 'format',
      key: 'format',
      render: (v: string) => (v ? <Tag>{v}</Tag> : '-'),
    },
    {
      title: t('fileSize'),
      dataIndex: 'size',
      key: 'size',
      width: 120,
      render: (v: number) => formatBytes(v),
    },
    {
      title: t('modelDescription'),
      dataIndex: 'description',
      key: 'description',
      render: (v: string) => truncate(v),
    },
    {
      title: t('createdAt'),
      dataIndex: 'created_at',
      key: 'created_at',
      width: 180,
      render: (v: string) => (v ? formatter.format('dateTime', v, { style: 'YYYY-MM-DD HH:mm' }) : '-'),
    },
    {
      title: t('actions'),
      key: 'actions',
      width: 260,
      render: (_: unknown, record: YoloModelResponse) => (
        <FlexLayout.Item flex gap=".5rem">
          <Button type="link" size="small" onClick={() => setDetailModel(record)}>
            {t('modelDetail')}
          </Button>
          <Button type="link" size="small" loading={downloadingId === record.id} onClick={() => handleDownload(record)}>
            {t('download')}
          </Button>
          {isOwner(record) && (
            <>
              <Button type="link" size="small" onClick={() => handleEdit(record)}>
                {t('editModel')}
              </Button>
              <Popconfirm title={t('deleteModelConfirm')} onConfirm={() => handleDelete(record.id!)}>
                <Button type="link" size="small" danger>
                  {t('delete')}
                </Button>
              </Popconfirm>
            </>
          )}
        </FlexLayout.Item>
      ),
    },
  ];

  const total = data?.meta_data?.total ?? 0;

  return (
    <Wrapper flex="column">
      <Header>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
          {t('uploadModel')}
        </Button>
      </Header>
      <FlexLayout.Content scroll flex="column">
        <Table
          dataSource={data?.data ?? []}
          columns={columns}
          rowKey="id"
          loading={isLoading}
          pagination={false}
          locale={{ emptyText: <CustomEmpty description={t('noModels')} /> }}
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
      <UploadModelModal
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onSubmit={handleUpload}
        loading={uploadMutation.isPending}
        uploading={uploading}
        percent={percent}
      />
      <ModelEditModal
        open={editOpen}
        editingModel={editingModel}
        onCancel={() => setEditOpen(false)}
        onSubmit={handleUpdate}
        loading={updateMutation.isPending}
      />
      <ModelDetailDrawer
        open={!!detailModel}
        model={detailModel}
        onClose={() => setDetailModel(null)}
        onEdit={detailModel && isOwner(detailModel) ? (model) => handleEdit(model) : undefined}
        onDelete={detailModel && isOwner(detailModel) ? (model) => handleDelete(model.id!) : undefined}
      />
    </Wrapper>
  );
};

export default YoloModels;
