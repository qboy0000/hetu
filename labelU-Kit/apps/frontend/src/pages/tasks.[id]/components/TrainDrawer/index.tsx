import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Alert,
  Button,
  Card,
  Collapse,
  Drawer,
  Form,
  Input,
  InputNumber,
  Popconfirm,
  Progress,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import formatter from '@labelu/formatter';
import { useTranslation } from '@labelu/i18n';

import { trainJobKey } from '@/api/queryKeyFactories/trainJob';
import { yoloModelKey } from '@/api/queryKeyFactories/yoloModel';
import { getYoloModels } from '@/api/services/yoloModel';
import { cancelTrainJob, createTrainJob, listTrainJobs } from '@/api/services/trainJob';
import type { CreateTrainJobCommand, TrainJobResponse, TrainJobStatus } from '@/api/types';

// Training always starts from a model of the library. The API still asks for
// this name; the training service ignores it when a base model is uploaded.
const DEFAULT_MODEL_NAME = 'yolo11n';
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

interface TrainFormValues {
  name?: string;
  base_model_id: number;
  epochs: number;
  imgsz: number;
  batch: number;
  patience: number;
  val_ratio_percent: number;
  device?: string;
}

interface TrainDrawerProps {
  open: boolean;
  taskId: number;
  taskName?: string;
  onClose: () => void;
}

const formatPercent = (value: number | null | undefined) =>
  typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '-';

const formatDuration = (seconds: number | null | undefined) => {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) {
    return '-';
  }
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const clock = [minutes, secs].map((part) => String(part).padStart(2, '0')).join(':');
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

/** Small dependency-free line chart of one metric per epoch. */
const MetricTrend = ({ history, metric }: { history: Record<string, number | null>[]; metric: string }) => {
  const { t } = useTranslation();
  const points = useMemo(
    () =>
      history
        .map((item) => ({ epoch: Number(item.epoch), value: item[metric] }))
        .filter((item): item is { epoch: number; value: number } => typeof item.value === 'number' && Number.isFinite(item.value)),
    [history, metric],
  );
  if (points.length < 2) {
    return null;
  }

  const width = 640;
  const height = 150;
  const padding = { top: 12, right: 48, bottom: 24, left: 48 };
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const maxValue = Math.max(...points.map((point) => point.value), 0);
  const minX = points[0].epoch;
  const maxX = points[points.length - 1].epoch;
  const x = (epoch: number) => padding.left + ((epoch - minX) / Math.max(maxX - minX, 1)) * plotWidth;
  const y = (value: number) => padding.top + plotHeight - (value / Math.max(maxValue, 1e-9)) * plotHeight;
  const path = points.map((point, index) => `${index === 0 ? 'M' : 'L'}${x(point.epoch).toFixed(1)} ${y(point.value).toFixed(1)}`).join(' ');
  const last = points[points.length - 1];
  const step = Math.max(1, Math.ceil((maxX - minX) / 6));

  return (
    <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 150 }} role="img" aria-label={t('mapTrend')}>
      {[0, 0.5, 1].map((ratio) => (
        <g key={ratio}>
          <line
            x1={padding.left}
            x2={width - padding.right}
            y1={padding.top + plotHeight * ratio}
            y2={padding.top + plotHeight * ratio}
            stroke="#f0f0f0"
          />
          <text x={padding.left - 8} y={padding.top + plotHeight * ratio + 4} textAnchor="end" fontSize="11" fill="#8c8c8c">
            {(maxValue * (1 - ratio)).toFixed(3)}
          </text>
        </g>
      ))}
      {points
        .filter((point) => (point.epoch - minX) % step === 0)
        .map((point) => (
          <text key={point.epoch} x={x(point.epoch)} y={height - 6} textAnchor="middle" fontSize="11" fill="#8c8c8c">
            {point.epoch}
          </text>
        ))}
      <path d={path} fill="none" stroke="#1677ff" strokeWidth="2" />
      <circle cx={x(last.epoch)} cy={y(last.value)} r="3.5" fill="#1677ff" />
    </svg>
  );
};

const TrainDrawer = ({ open, taskId, taskName, onClose }: TrainDrawerProps) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [form] = Form.useForm<TrainFormValues>();
  const [submitting, setSubmitting] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const logRef = useRef<HTMLPreElement>(null);

  const jobsQuery = useQuery({
    queryKey: trainJobKey.list(taskId),
    queryFn: () => listTrainJobs(taskId),
    enabled: open,
    // Poll only while a job is queued or running.
    refetchInterval: (query) =>
      query.state.data?.data?.some((job) => ACTIVE_STATUSES.includes(job.status)) ? POLL_INTERVAL : false,
  });

  const baseModelsQuery = useQuery({
    queryKey: yoloModelKey.list({ page: 0, page_size: 200 }),
    queryFn: () => getYoloModels({ page: 0, size: 200 }),
    enabled: open,
  });
  // Training can only start from PyTorch checkpoints, so they are the only
  // library models offered here.
  const baseModelOptions = (baseModelsQuery.data?.data ?? [])
    .filter((model) => model.format === '.pt')
    .map((model) => ({ value: model.id!, label: model.name || model.filename }));

  const jobs = jobsQuery.data?.data ?? [];

  // The form starts expanded and folds away once there are jobs to look at.
  const [formOpen, setFormOpen] = useState(true);
  const formTouched = useRef(false);
  useEffect(() => {
    if (jobs.length > 0 && !formTouched.current) {
      setFormOpen(false);
      formTouched.current = true;
    }
  }, [jobs.length]);

  // Keep a job selected: the one the user picked, else the running one, else the latest.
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

  const selectedJob = jobs.find((job) => job.id === selectedId);
  const isSelectedActive = Boolean(selectedJob && ACTIVE_STATUSES.includes(selectedJob.status));

  // Show the end of the log, where the newest lines and the result are.
  useEffect(() => {
    if (logRef.current && selectedJob) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [selectedJob?.id, selectedJob?.log_tail]);

  const handleSubmit = useCallback(
    async (values: TrainFormValues) => {
      setSubmitting(true);
      try {
        const body: CreateTrainJobCommand = {
          name: values.name?.trim() || null,
          base_model_id: values.base_model_id,
          model: DEFAULT_MODEL_NAME,
          epochs: values.epochs,
          imgsz: values.imgsz,
          batch: values.batch,
          patience: values.patience,
          val_ratio: values.val_ratio_percent / 100,
          device: values.device?.trim() || null,
        };
        await createTrainJob(taskId, body);
        message.success(t('trainingStarted'));
        // Fold the form away so the new job and its log are in view.
        setFormOpen(false);
        // Switch the detail panel to the new job once the list refreshes.
        setSelectedId(null);
        await queryClient.invalidateQueries({ queryKey: trainJobKey.list(taskId) });
      } catch (error: any) {
        message.error(error?.response?.data?.msg || t('trainingSubmitFailed'));
      } finally {
        setSubmitting(false);
      }
    },
    [queryClient, t, taskId],
  );

  const handleCancel = useCallback(
    async (job: TrainJobResponse) => {
      try {
        await cancelTrainJob(taskId, job.id);
        await queryClient.invalidateQueries({ queryKey: trainJobKey.list(taskId) });
      } catch (error: any) {
        message.error(error?.response?.data?.msg || t('trainingSubmitFailed'));
      }
    },
    [queryClient, t, taskId],
  );

  const renderStatus = (status: TrainJobStatus) => <Tag color={STATUS_COLORS[status]}>{t(STATUS_LABEL_KEYS[status])}</Tag>;

  const columns: ColumnsType<TrainJobResponse> = [
    {
      title: t('trainingName'),
      dataIndex: 'name',
      ellipsis: true,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <span>{record.name}</span>
          <Space size={4}>
            <Tag>{record.task_mode === 'segment' ? t('taskModeSegment') : t('taskModeDetect')}</Tag>
            <Tooltip title={(record.classes ?? []).join(', ')}>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {t('classes')}: {(record.classes ?? []).length}
              </Typography.Text>
            </Tooltip>
          </Space>
        </Space>
      ),
    },
    {
      title: t('status'),
      dataIndex: 'status',
      width: 130,
      render: (status: TrainJobStatus, record) => (
        <Space direction="vertical" size={0}>
          {renderStatus(status)}
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {t('elapsed')} {formatDuration(record.elapsed_seconds)}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: 'mAP50',
      dataIndex: ['metrics', 'map50'],
      width: 90,
      render: (value: number | null) => formatPercent(value),
    },
    {
      title: 'mAP50-95',
      dataIndex: ['metrics', 'map50_95'],
      width: 100,
      render: (value: number | null) => formatPercent(value),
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
      title: t('createdAt'),
      dataIndex: 'created_at',
      width: 150,
      render: (value: string) => (value ? formatter.format('dateTime', new Date(value), { style: 'YYYY-MM-DD HH:mm' }) : '-'),
    },
    {
      title: t('actions'),
      key: 'actions',
      width: 200,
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

  const logText = selectedJob?.log_tail ?? '';
  const metricStats = [
    { label: 'mAP50', value: formatPercent(selectedJob?.metrics?.map50) },
    { label: 'mAP50-95', value: formatPercent(selectedJob?.metrics?.map50_95) },
    { label: t('precision'), value: formatPercent(selectedJob?.metrics?.precision) },
    { label: t('recall'), value: formatPercent(selectedJob?.metrics?.recall) },
  ];

  return (
    <Drawer title={t('modelTraining')} open={open} onClose={onClose} width={1000} destroyOnClose>
      <Collapse
        activeKey={formOpen ? ['new'] : []}
        onChange={(keys) => {
          formTouched.current = true;
          setFormOpen((keys as string[]).includes('new'));
        }}
        items={[
          {
            key: 'new',
            label: t('newTraining'),
            children: (
              <Form<TrainFormValues>
                form={form}
                layout="vertical"
                initialValues={{
                  epochs: 50,
                  imgsz: 640,
                  batch: 16,
                  patience: 20,
                  val_ratio_percent: 20,
                }}
                onFinish={handleSubmit}
              >
                <Form.Item name="name" label={t('trainingName')}>
                  <Input maxLength={128} placeholder={taskName || t('trainingNamePlaceholder')} />
                </Form.Item>
                <Form.Item
                  name="base_model_id"
                  label={t('baseModel')}
                  extra={t('baseModelPlaceholder')}
                  rules={[{ required: true, message: t('baseModelRequired') }]}
                >
                  <Select
                    showSearch
                    optionFilterProp="label"
                    options={baseModelOptions}
                    loading={baseModelsQuery.isLoading}
                    notFoundContent={t('noBaseModels')}
                    placeholder={t('baseModelSelectPlaceholder')}
                  />
                </Form.Item>
                <Space size="large" wrap>
                  <Form.Item name="epochs" label={t('epochs')} rules={[{ required: true }]}>
                    <InputNumber min={1} max={1000} />
                  </Form.Item>
                  <Form.Item name="imgsz" label={t('imageSize')} rules={[{ required: true }]}>
                    <InputNumber min={32} max={4096} step={32} />
                  </Form.Item>
                  <Form.Item name="batch" label={t('batchSize')} rules={[{ required: true }]}>
                    <InputNumber min={1} max={1024} />
                  </Form.Item>
                  <Form.Item name="patience" label={t('patience')} tooltip={t('patienceTip')} rules={[{ required: true }]}>
                    <InputNumber min={0} max={1000} />
                  </Form.Item>
                  <Form.Item name="val_ratio_percent" label={t('validationRatio')} rules={[{ required: true }]} extra="%">
                    <InputNumber min={1} max={99} />
                  </Form.Item>
                  <Form.Item name="device" label={t('device')}>
                    <Input maxLength={16} placeholder={t('devicePlaceholder')} style={{ width: 140 }} />
                  </Form.Item>
                </Space>
                <Form.Item>
                  <Button type="primary" htmlType="submit" loading={submitting}>
                    {t('startTraining')}
                  </Button>
                </Form.Item>
              </Form>
            ),
          },
        ]}
      />

      <Typography.Title level={5}>{t('trainingJobs')}</Typography.Title>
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

      <Card size="small" title={t('trainingDetail')} style={{ marginTop: 16 }} styles={{ body: { paddingTop: 12 } }}>
        {!selectedJob ? (
          <Typography.Text type="secondary">{t('selectJobHint')}</Typography.Text>
        ) : (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Space wrap>
              <Typography.Text strong>{selectedJob.name}</Typography.Text>
              {renderStatus(selectedJob.status)}
              <Typography.Text type="secondary">
                {t('epochProgress')} {selectedJob.epoch}/{selectedJob.total_epochs}
              </Typography.Text>
              <Typography.Text type="secondary">
                {t('elapsed')} {formatDuration(selectedJob.elapsed_seconds)}
              </Typography.Text>
              {isSelectedActive && <Typography.Text type="secondary">{t('logLiveTip')}</Typography.Text>}
            </Space>

            <Progress
              percent={selectedJob.progress}
              status={selectedJob.status === 'FAILED' ? 'exception' : selectedJob.status === 'COMPLETED' ? 'success' : 'active'}
            />

            <Space size={40} wrap>
              <div>
                <Typography.Text type="secondary">{t('samplesSplit')}</Typography.Text>
                <div>
                  {selectedJob.sample_count} ({t('trainSplit')} {selectedJob.train_count} / {t('valSplit')} {selectedJob.val_count})
                </div>
              </div>
              {metricStats.map((stat) => (
                <div key={stat.label}>
                  <Typography.Text type="secondary">{stat.label}</Typography.Text>
                  <div>{stat.value}</div>
                </div>
              ))}
            </Space>

            {(selectedJob.history ?? []).length >= 2 && (
              <div>
                <Typography.Text strong>{t('mapTrend')}</Typography.Text>
                <MetricTrend history={selectedJob.history ?? []} metric="map50" />
              </div>
            )}

            {selectedJob.error_message && <Alert type="error" showIcon message={selectedJob.error_message} />}

            <div>
              <Space style={{ marginBottom: 8 }}>
                <Typography.Text strong>{t('trainingLog')}</Typography.Text>
                <Typography.Text copyable={{ text: logText }} style={{ fontSize: 12 }} />
                <Button size="small" onClick={() => downloadText(`${selectedJob.name}-train.log`, logText)}>
                  {t('downloadLog')}
                </Button>
              </Space>
              <pre
                ref={logRef}
                style={{
                  margin: 0,
                  padding: 12,
                  height: 280,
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
            </div>
          </Space>
        )}
      </Card>
    </Drawer>
  );
};

export default TrainDrawer;
