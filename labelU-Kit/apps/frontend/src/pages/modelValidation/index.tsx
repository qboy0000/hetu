import { useCallback, useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button, Card, Empty, InputNumber, Select, Slider, Space, Table, Tag, Typography, Upload, message } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { UploadFile } from 'antd/es/upload/interface';
import { InboxOutlined } from '@ant-design/icons';
import { FlexLayout } from '@labelu/components-react';
import { useTranslation } from '@labelu/i18n';

import { yoloModelKey } from '@/api/queryKeyFactories/yoloModel';
import { getYoloModels, validateYoloModel } from '@/api/services/yoloModel';
import type { ModelDetection, ModelValidationResponse } from '@/api/types';

import { Header, Wrapper } from '../datasources/style';

const VALID_FORMATS = ['.pt', '.onnx'];
const COLORS = ['#ff4d4f', '#1677ff', '#52c41a', '#fa8c16', '#722ed1', '#13c2c2', '#eb2f96', '#a0d911'];

const colorOf = (classId: number) => COLORS[Math.abs(classId) % COLORS.length];

const boxText = (bbox: number[]) =>
  bbox.length === 4
    ? `(${Math.round(bbox[0])}, ${Math.round(bbox[1])}) – (${Math.round(bbox[2])}, ${Math.round(bbox[3])})`
    : '-';

/** Pick a library model and check what it detects on a single uploaded image. */
const ModelValidation = () => {
  const { t } = useTranslation();
  const [modelId, setModelId] = useState<number | null>(null);
  const [confidence, setConfidence] = useState(0.25);
  const [fileList, setFileList] = useState<UploadFile[]>([]);
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<ModelValidationResponse | null>(null);
  const [running, setRunning] = useState(false);

  const modelsQuery = useQuery({
    queryKey: yoloModelKey.list({ page: 1 }),
    queryFn: () => getYoloModels({ page: 1 }),
  });
  const models = (modelsQuery.data?.data ?? []).filter((model) => VALID_FORMATS.includes(model.format ?? ''));
  const modelOptions = models.map((model) => ({
    value: model.id!,
    label: `${model.name || model.filename} (${model.format})`,
  }));

  // Object URLs must be released, otherwise repeated uploads leak memory.
  useEffect(() => () => {
    if (preview) {
      URL.revokeObjectURL(preview);
    }
  }, [preview]);

  const handleRun = useCallback(async () => {
    const file = fileList[0]?.originFileObj;
    if (!modelId || !file) {
      message.warning(t('validationPickImage'));
      return;
    }
    setResult(null);
    setRunning(true);
    try {
      const response = await validateYoloModel(modelId, file as File, confidence);
      setResult(response.data);
    } catch (error: any) {
      message.error(error?.response?.data?.msg || t('validationFailed'));
    } finally {
      setRunning(false);
    }
  }, [confidence, fileList, modelId, t]);

  const columns: ColumnsType<ModelDetection> = [
    { title: '#', width: 50, render: (_, __, index) => index + 1 },
    {
      title: t('validationClass'),
      dataIndex: 'label',
      render: (label: string, record) => <Tag color={colorOf(record.class_id)}>{label}</Tag>,
    },
    {
      title: t('validationScore'),
      dataIndex: 'confidence',
      width: 120,
      render: (value: number) => `${(value * 100).toFixed(1)}%`,
    },
    {
      title: t('validationBox'),
      dataIndex: 'bbox',
      render: (value: number[]) => <Typography.Text code>{boxText(value)}</Typography.Text>,
    },
  ];

  const detections = result?.detections ?? [];

  return (
    <Wrapper flex="column">
      <Header>
        <Typography.Title level={5} style={{ margin: 0 }}>
          {t('modelValidation')}
        </Typography.Title>
        <Typography.Text type="secondary" style={{ marginLeft: 12 }}>
          {t('validationHint')}
        </Typography.Text>
      </Header>
      <FlexLayout.Content scroll flex="column" gap="1rem">
        <Card size="small">
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Space wrap align="start">
              <Space direction="vertical" size={4}>
                <Typography.Text strong>{t('validationSelectModel')}</Typography.Text>
                <Select
                  style={{ width: 320 }}
                  disabled={running}
                  value={modelId}
                  onChange={(value) => {
                    setModelId(value);
                    setResult(null);
                  }}
                  options={modelOptions}
                  loading={modelsQuery.isLoading}
                  placeholder={t('validationSelectModelPlaceholder')}
                  showSearch
                  optionFilterProp="label"
                />
              </Space>
              <Space direction="vertical" size={4}>
                <Typography.Text strong>{t('validationConfidence')}</Typography.Text>
                <Space>
                  <Slider
                    style={{ width: 180 }}
                    min={0}
                    max={1}
                    step={0.05}
                    value={confidence}
                    onChange={setConfidence}
                  />
                  <InputNumber
                    size="small"
                    min={0}
                    max={1}
                    step={0.05}
                    value={confidence}
                    onChange={(value) => setConfidence(value ?? 0.25)}
                  />
                </Space>
              </Space>
            </Space>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {t('validationSelectModelTip')}
            </Typography.Text>
            <Upload.Dragger
              disabled={running}
              accept="image/*"
              maxCount={1}
              fileList={fileList}
              beforeUpload={(file) => {
                const next = URL.createObjectURL(file);
                setPreview((previous) => {
                  if (previous) {
                    URL.revokeObjectURL(previous);
                  }
                  return next;
                });
                // antd UploadFile expects originFileObj; handleRun reads it to build FormData.
                setFileList([
                  Object.assign(file as unknown as UploadFile, {
                    originFileObj: file,
                    status: 'done',
                  }),
                ]);
                setResult(null);
                return false;
              }}
              onRemove={() => {
                setFileList([]);
                setPreview((previous) => {
                  if (previous) {
                    URL.revokeObjectURL(previous);
                  }
                  return null;
                });
                setResult(null);
              }}
            >
              <p className="ant-upload-drag-icon">
                <InboxOutlined />
              </p>
              <p className="ant-upload-text">{t('validationUploadImage')}</p>
              <p className="ant-upload-hint">{t('validationUploadTip')}</p>
            </Upload.Dragger>
            <Button type="primary" loading={running} disabled={!modelId || !fileList.length} onClick={handleRun}>
              {running ? t('validationRunning') : t('validationRun')}
            </Button>
          </Space>
        </Card>

        {preview && (
          <div
            style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 360px), 1fr))', gap: 16 }}
          >
            <Card size="small" title={t('validationOriginalImage')}>
              <img src={preview} alt={t('validationOriginalImage')} style={{ display: 'block', width: '100%' }} />
            </Card>
            <Card size="small" title={t('validationAnnotatedImage')}>
              {!result ? (
                <Empty description={running ? t('validationRunning') : t('validationResultEmpty')} />
              ) : (
                <div style={{ position: 'relative' }}>
                  <img src={preview} alt={t('validationAnnotatedImage')} style={{ display: 'block', width: '100%' }} />
                  <svg
                    viewBox={`0 0 ${result.width} ${result.height}`}
                    style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}
                  >
                    {detections.map((detection, index) => {
                      const color = colorOf(detection.class_id);
                      const [x1, y1, x2, y2] = detection.bbox;
                      if (detection.polygon && detection.polygon.length > 2) {
                        const points = detection.polygon.map(([x, y]) => `${x},${y}`).join(' ');
                        return (
                          <polygon
                            key={index}
                            points={points}
                            fill={color}
                            fillOpacity={0.2}
                            stroke={color}
                            strokeWidth={Math.max(result.width, result.height) / 400}
                          />
                        );
                      }
                      return (
                        <rect
                          key={index}
                          x={x1}
                          y={y1}
                          width={Math.max(0, x2 - x1)}
                          height={Math.max(0, y2 - y1)}
                          fill={color}
                          fillOpacity={0.12}
                          stroke={color}
                          strokeWidth={Math.max(result.width, result.height) / 400}
                        />
                      );
                    })}
                  </svg>
                </div>
              )}
            </Card>
          </div>
        )}

        {result && (
          <Card size="small" title={t('validationResult')}>
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              <Space wrap>
                <Tag color="blue">{result.model}</Tag>
                <Tag>{result.task === 'segment' ? t('validationTaskSegment') : t('validationTaskDetect')}</Tag>
                <Typography.Text type="secondary">
                  {t('validationDetections')}: {detections.length}
                </Typography.Text>
                <Typography.Text type="secondary">
                  {t('validationElapsed')}: {result.elapsed_ms} ms
                </Typography.Text>
                <Typography.Text type="secondary">
                  {result.width} × {result.height}
                </Typography.Text>
              </Space>
              {detections.length ? (
                <Table<ModelDetection>
                  rowKey={(_, index) => String(index)}
                  size="small"
                  pagination={false}
                  columns={columns}
                  dataSource={detections}
                />
              ) : (
                <Empty description={t('validationNoDetections')} image={Empty.PRESENTED_IMAGE_SIMPLE} />
              )}
            </Space>
          </Card>
        )}
      </FlexLayout.Content>
    </Wrapper>
  );
};

export default ModelValidation;
