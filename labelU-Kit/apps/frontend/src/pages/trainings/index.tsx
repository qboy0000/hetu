import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Alert, Button, Card, Popconfirm, Progress, Space, Table, Tag, Typography, message } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { FlexLayout } from '@labelu/components-react';
import { useTranslation } from '@labelu/i18n';
import formatter from '@labelu/formatter';

import { trainJobKey } from '@/api/queryKeyFactories/trainJob';
import { cancelTrainJob, getTrainJob, listAllTrainJobs } from '@/api/services/trainJob';
import type { TrainJobResponse, TrainJobStatus } from '@/api/types';

import { Header, Wrapper } from '../datasources/style';

const POLL_INTERVAL = 2000;
const ACTIVE_STATUSES: TrainJobStatus[] = ['PENDING', 'RUNNING'];

const STATUS_COLORS: Record<TrainJobStatus, string> = {
  PENDING: 'default',
  RUNNING: 'processing',
  COMPLETED: 'success',
  FAILED: 'error',
  CANCELLED: 'warning',
};

const STATUS_LABEL_KEYS: Record<TrainJobStatus, string> = {
  PENDING: 'trainStatusPending',
  RUNNING: 'trainStatusRunning',
  COMPLETED: 'trainStatusCompleted',
  FAILED: 'trainStatusFailed',
  CANCELLED: 'trainStatusCancelled',
};

const formatPercent = (value: number | null | undefined) =>
  typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '-';

const formatDuration = (seconds: number | null | undefined) => {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) {
    return '-';
  }
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const clock = [Math.floor((total % 3600) / 60), total % 60].map((part) => String(part).padStart(2, '0')).join(':');
  return hours > 0 ? `${hours}:${clock}` : clock;
};

const downloadText = (filename: string, text: string) => {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
};

/** Every training job of the user's tasks, with the log of the selected one. */
const Trainings = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const logRef = useRef<HTMLPreElement>(null);

  const jobsQuery = useQuery({
    queryKey: trainJobKey.all(),
    queryFn: listAllTrainJobs,
    // Poll the list only while some job is queued or running.
    refetchInterval: (query) =>
      query.state.data?.data?.some((job) => ACTIVE_STATUSES.includes(job.status)) ? POLL_INTERVAL : false,
  });

  const jobs = jobsQuery.data?.data ?? [];

  // Keep a job selected: the one the user picked, else the running one, else the newest.
  useEffect(() => {
    if (jobs.length === 0) {
      setSelectedId(null);
      return;
    }
    if (jobs.some((job) => job.id === selectedId)) {
      return;
    }
    const active = jobs.find((job) => ACTIVE_STATUSES.includes(job.status));
    setSelectedId((active ?? jobs[0]).id);
  }, [jobs, selectedId]);

  const selected = jobs.find((job) => job.id === selectedId) ?? null;

  // The list comes without logs, so the selected job is loaded on its own.
  const detailQuery = useQuery({
    queryKey: trainJobKey.detail(selected?.task_id ?? 0, selected?.id ?? 0),
    queryFn: () => getTrainJob(selected!.task_id, selected!.id),
    enabled: Boolean(selected),
    refetchInterval: (query) =>
      query.state.data?.data && ACTIVE_STATUSES.includes(query.state.data.data.status) ? POLL_INTERVAL : false,
  });
  const detail = detailQuery.data?.data;
  const job = detail && detail.id === selected?.id ? detail : selected;

  // Show the end of the log, where the newest lines and the result are.
  useEffect(() => {
    if (logRef.current && job) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [job?.id, job?.log_tail]);

  const invalidate = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: trainJobKey.all() });
    queryClient.invalidateQueries({ queryKey: trainJobKey.details() });
  }, [queryClient]);

  const handleCancel = useCallback(
    async (record: TrainJobResponse) => {
      try {
        await cancelTrainJob(record.task_id, record.id);
        await invalidate();
      } catch (error: any) {
        message.error(error?.response?.data?.msg || t('trainingSubmitFailed'));
      }
    },
    [invalidate, t],
  );

  const renderStatus = (status: TrainJobStatus) => <Tag color={STATUS_COLORS[status]}>{t(STATUS_LABEL_KEYS[status])}</Tag>;

  const columns: ColumnsType<TrainJobResponse> = [
    {
      title: t('taskName'),
      dataIndex: 'task_name',
      width: 180,
      ellipsis: true,
      render: (value: string | undefined, record) => (
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => navigate(`/tasks/${record.task_id}`)}>
          {value || `#${record.task_id}`}
        </Button>
      ),
    },
    {
      title: t('trainingName'),
      dataIndex: 'name',
      ellipsis: true,
    },
    {
      title: t('status'),
      dataIndex: 'status',
      width: 110,
      render: (status: TrainJobStatus) => renderStatus(status),
    },
    {
      title: t('progress'),
      dataIndex: 'progress',
      width: 180,
      render: (progress: number, record) => (
        <Progress
          percent={progress}
          size="small"
          status={record.status === 'FAILED' ? 'exception' : record.status === 'COMPLETED' ? 'success' : 'active'}
          format={() => `${record.epoch}/${record.total_epochs}`}
        />
      ),
    },
    {
      title: 'mAP50',
      dataIndex: ['metrics', 'map50'],
      width: 90,
      render: (value: number | null) => formatPercent(value),
    },
    {
      title: t('elapsed'),
      dataIndex: 'elapsed_seconds',
      width: 100,
      render: (value: number | null) => formatDuration(value),
    },
    {
      title: t('createdAt'),
      dataIndex: 'created_at',
      width: 160,
      render: (value: string) => (value ? formatter.format('dateTime', value, { style: 'YYYY-MM-DD HH:mm' }) : '-'),
    },
    {
      title: t('actions'),
      key: 'actions',
      width: 160,
      render: (_, record) => (
        <Space>
          {ACTIVE_STATUSES.includes(record.status) && (
            <Popconfirm title={t('cancelTrainingConfirm')} onConfirm={() => handleCancel(record)}>
              <Button type="link" size="small" danger>
                {t('cancel')}
              </Button>
            </Popconfirm>
          )}
          {record.status === 'COMPLETED' && record.output_model_id && (
            <Button type="link" size="small" onClick={() => navigate('/models')}>
              {t('viewModel')}
            </Button>
          )}
        </Space>
      ),
    },
  ];

  const logText = job?.log_tail ?? '';
  const isActive = Boolean(job && ACTIVE_STATUSES.includes(job.status));

  return (
    <Wrapper flex="column">
      <Header>
        <Typography.Title level={5} style={{ margin: 0 }}>
          {t('modelTraining')}
        </Typography.Title>
      </Header>
      <FlexLayout.Content scroll flex="column" gap="1rem">
        <Table<TrainJobResponse>
          rowKey="id"
          size="small"
          columns={columns}
          dataSource={jobs}
          loading={jobsQuery.isLoading}
          pagination={false}
          locale={{ emptyText: t('noTrainingJobs') }}
          rowClassName={(record) => (record.id === selectedId ? 'ant-table-row-selected' : '')}
          onRow={(record) => ({ onClick: () => setSelectedId(record.id) })}
        />

        <Card
          size="small"
          title={
            <Space>
              <Typography.Text strong>{t('trainingLog')}</Typography.Text>
              {job && (
                <Typography.Text type="secondary">
                  {job.task_name || `#${job.task_id}`} / {job.name}
                </Typography.Text>
              )}
            </Space>
          }
          extra={
            job && (
              <Space>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {t('logTailTip')}
                </Typography.Text>
                <Typography.Text copyable={{ text: logText }} style={{ fontSize: 12 }} />
                <Button size="small" onClick={() => downloadText(`${job.name}-train.log`, logText)}>
                  {t('downloadLog')}
                </Button>
              </Space>
            )
          }
        >
          {!job ? (
            <Typography.Text type="secondary">{t('selectJobHint')}</Typography.Text>
          ) : (
            <Space direction="vertical" size={12} style={{ width: '100%' }}>
              <Space wrap>
                {renderStatus(job.status)}
                <Typography.Text type="secondary">
                  {t('epochProgress')} {job.epoch}/{job.total_epochs}
                </Typography.Text>
                <Typography.Text type="secondary">
                  {t('elapsed')} {formatDuration(job.elapsed_seconds)}
                </Typography.Text>
                <Typography.Text type="secondary">mAP50 {formatPercent(job.metrics?.map50)}</Typography.Text>
                <Typography.Text type="secondary">mAP50-95 {formatPercent(job.metrics?.map50_95)}</Typography.Text>
                {isActive && <Typography.Text type="secondary">{t('logLiveTip')}</Typography.Text>}
              </Space>

              <Progress
                percent={job.progress}
                status={job.status === 'FAILED' ? 'exception' : job.status === 'COMPLETED' ? 'success' : 'active'}
              />

              {job.error_message && <Alert type="error" showIcon message={job.error_message} />}

              <pre
                ref={logRef}
                style={{
                  margin: 0,
                  padding: 12,
                  height: 360,
                  overflow: 'auto',
                  fontSize: 12,
                  lineHeight: 1.6,
                  whiteSpace: 'pre',
                  background: '#1f1f1f',
                  color: '#d9d9d9',
                  borderRadius: 6,
                }}
              >
                {logText || t('noLogYet')}
              </pre>
            </Space>
          )}
        </Card>
      </FlexLayout.Content>
    </Wrapper>
  );
};

export default Trainings;
