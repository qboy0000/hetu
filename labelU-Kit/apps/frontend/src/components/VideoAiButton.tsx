import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Form, Input, InputNumber, Modal, Select } from 'antd';
import { useTranslation } from '@labelu/i18n';
import { useQuery } from '@tanstack/react-query';

import { createAutoLabelJob, getAutoLabelJobStatus } from '@/api/services/samples';
import { getYoloModels } from '@/api/services/yoloModel';
import { yoloModelKey } from '@/api/queryKeyFactories/yoloModel';
import { message } from '@/StaticAnt';

interface Props {
  taskId: number;
  sampleId?: number;
  disabled?: boolean;
  onComplete: () => Promise<void> | void;
}

export default function VideoAiButton({ taskId, sampleId, disabled, onComplete }: Props) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [selection, setSelection] = useState<'yolo' | 'sam3' | number>('yolo');
  const detector = selection === 'sam3' ? 'sam3' : 'yolo';
  const models = useQuery({
    queryKey: [...yoloModelKey.lists(), 'video-tracking'],
    enabled: open,
    queryFn: async () => {
      const options: { value: number; label: string }[] = [];
      for (let page = 1; ; page++) {
        const { data, meta_data } = await getYoloModels({ page, size: 500 });
        for (const model of data) {
          if (model.id && ['.pt', '.onnx'].includes(model.format?.toLowerCase() ?? '')) {
            options.push({ value: model.id, label: `YOLO · ${model.name || model.filename} (#${model.id})` });
          }
        }
        if (!data.length || page * 500 >= (meta_data?.total ?? 0)) return options;
      }
    },
  });
  const [stride, setStride] = useState(5);
  const [labels, setLabels] = useState('');
  const [pending, setPending] = useState(false);
  const key = `video-ai:${taskId}:${sampleId ?? 'batch'}`;
  const [jobId, setJobId] = useState(() => Number(sessionStorage.getItem(key)));
  const [progress, setProgress] = useState('');
  const complete = useRef(onComplete);
  complete.current = onComplete;

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const { data } = await getAutoLabelJobStatus(taskId, jobId);
        if (cancelled) return;
        if (data.status === 'PROCESSING' || data.status === 'PENDING') {
          setProgress(`${data.processed_count}/${data.sample_count}`);
          timer = setTimeout(poll, 2500);
          return;
        }
        if (data.failed_count || data.status === 'FAILED') {
          message.warning(
            data.error_message === 'No objects detected'
              ? t('videoNoObjects')
              : data.error_message || t('aiAutoLabelFailed'),
          );
        }
        if (data.success_count) {
          await complete.current();
          message.success(
            sampleId
              ? t('aiAutoLabelSuccess')
              : t('batchAutoLabelCompleted', {
                  success: data.success_count,
                  failed: data.failed_count,
                }),
          );
        }
      } catch {
        if (!cancelled) message.error(t('aiAutoLabelFailed'));
      }
      if (!cancelled) {
        sessionStorage.removeItem(key);
        setJobId(0);
        setProgress('');
      }
    };
    timer = setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [jobId, key, sampleId, t, taskId]);

  const start = async () => {
    setPending(true);
    try {
      const { data } = await createAutoLabelJob(taskId, {
        sample_id: sampleId,
        stride,
        detector,
        model_id: typeof selection === 'number' ? selection : undefined,
        labels: labels.trim(),
      });
      sessionStorage.setItem(key, String(data.id));
      setJobId(data.id);
      setOpen(false);
    } catch {
      message.error(t('aiAutoLabelFailed'));
    } finally {
      setPending(false);
    }
  };

  return (
    <>
      <Button type={sampleId ? 'text' : 'link'} disabled={disabled} loading={!!jobId} onClick={() => setOpen(true)}>
        {jobId ? `${t('aiAutoLabeling')} ${progress}` : sampleId ? t('videoObjectAi') : t('batchAutoLabel')}
      </Button>
      <Modal
        open={open}
        title={t('videoObjectAi')}
        okText={t('aiAutoLabel')}
        confirmLoading={pending}
        onCancel={() => setOpen(false)}
        onOk={start}
        okButtonProps={{ disabled: disabled || (detector === 'sam3' && !labels.trim()) }}
      >
        <Form layout="vertical">
          <Form.Item label={t('videoDetector')}>
            <Select
              showSearch
              optionFilterProp="label"
              loading={models.isFetching}
              value={selection}
              onChange={(value) => {
                setSelection(value);
                setLabels('');
              }}
              options={[
                { value: 'yolo', label: t('videoBuiltinYolo') },
                ...(models.data ?? []),
                { value: 'sam3', label: 'SAM3 + ByteTrack' },
              ]}
            />
          </Form.Item>
          <Form.Item label={t('videoObjects')} extra={t(detector === 'yolo' ? 'videoYoloHelp' : 'videoSamHelp')}>
            <Input
              value={labels}
              maxLength={256}
              onChange={(event) => setLabels(event.target.value)}
              placeholder="person, car"
            />
          </Form.Item>
          <Form.Item label={t('videoStride')}>
            <InputNumber min={1} max={300} precision={0} value={stride} onChange={(n) => setStride(n || 1)} />
          </Form.Item>
          <Alert type="info" showIcon message={t(sampleId ? 'videoReplaceHelp' : 'videoBatchHelp')} />
        </Form>
      </Modal>
    </>
  );
}
