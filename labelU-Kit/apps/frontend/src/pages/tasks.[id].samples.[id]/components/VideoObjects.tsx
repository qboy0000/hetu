import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Button, Popconfirm, Select, Space } from 'antd';
import { useTranslation } from '@labelu/i18n';
import { useRevalidator } from 'react-router-dom';
import { sortedIndexBy } from 'lodash-es';

import type { ToolsConfigState } from '@/types/toolConfig';
import { convertAudioAndVideoConfig } from '@/utils/convertAudioAndVideoConfig';
import type { VideoBox, VideoObjects } from '@/api/types';
import VideoAiButton from '@/components/VideoAiButton';
import { getPreAnnotations } from '@/api/services/preAnnotations';

import VideoObjectAttributes from './VideoObjectAttributes';

export interface VideoObjectRef {
  sampleId: number;
  data?: VideoObjects;
}

interface Props {
  taskId: number;
  sampleId: number;
  filename: string;
  initial?: VideoObjects;
  config?: ToolsConfigState;
  disabled: boolean;
}

export function frameBox(boxes: VideoBox[], frame: number, stride: number): VideoBox | undefined {
  const index = sortedIndexBy(boxes, [frame, 0, 0, 0, 0, 0], (box) => box[0]);
  const next = boxes[index];
  if (next?.[0] === frame) return next;
  const previous = boxes[index - 1];
  if (!previous || frame - previous[0] >= stride) return;
  if (!next || next[0] - previous[0] > stride) return [frame, ...previous.slice(1)] as VideoBox;
  const ratio = (frame - previous[0]) / (next[0] - previous[0]);
  return previous.map((value, i) => (i === 0 ? frame : value + ratio * (next[i] - value))) as VideoBox;
}

export function readVideoObjects(entries: { data?: unknown }[] = []): VideoObjects | undefined {
  for (const { data } of [...entries].reverse()) {
    const payload = typeof data === 'string' ? JSON.parse(data) : data;
    const tool = payload?.annotations?.videoObjectTool;
    if (tool?.result?.length) return tool;
  }
}

const VideoObjectEditor = forwardRef<VideoObjectRef, Props>(function VideoObjectEditor(
  { taskId, sampleId, filename, initial, config, disabled },
  ref,
) {
  const { t } = useTranslation();
  const revalidator = useRevalidator();
  const [data, setData] = useState(initial);
  const [video, setVideo] = useState<HTMLVideoElement>();
  const [frame, setFrame] = useState(0);
  const [selected, select] = useState<number>();
  const [editing, setEditing] = useState(false);
  const track = data?.result.find((item) => item.id === selected);
  const labels = useMemo(() => {
    const { segment, frame } = convertAudioAndVideoConfig(config);
    const items = [...(frame ?? []), ...(segment ?? []), ...(config?.attributes ?? [])];
    return new Map(items.map((item) => [item.value, item]));
  }, [config]);
  const [bounds, setBounds] = useState({ width: 0, height: 0 });
  const drag = useRef<{ box: VideoBox; x: number; y: number; resize: boolean }>();
  useImperativeHandle(ref, () => ({ sampleId, data }), [sampleId, data]);

  const hasTracks = !!data?.result.length;
  useEffect(() => {
    if (!hasTracks) return;
    const find = () => setVideo(document.querySelector<HTMLVideoElement>('.video-player__wrap video') ?? undefined);
    find();
    const observer = new MutationObserver(find);
    observer.observe(document.querySelector('.video-player__wrap') ?? document.body, {
      childList: true,
      subtree: true,
    });
    return () => observer.disconnect();
  }, [hasTracks]);

  const fps = hasTracks ? data?.fps : undefined;
  useEffect(() => {
    if (!video || !fps) return;
    const measure = () => {
      if (!video.videoWidth) return;
      const scale = Math.min(video.clientWidth / video.videoWidth, video.clientHeight / video.videoHeight);
      setBounds({ width: video.videoWidth * scale, height: video.videoHeight * scale });
    };
    let raf = 0;
    const sync = () => {
      cancelAnimationFrame(raf);
      setFrame(Math.floor(video.currentTime * fps + 0.0001));
      if (!video.paused) raf = requestAnimationFrame(sync);
    };
    const resize = new ResizeObserver(measure);
    resize.observe(video);
    measure();
    sync();
    video.addEventListener('loadedmetadata', measure);
    video.addEventListener('seeked', sync);
    video.addEventListener('play', sync);
    return () => {
      resize.disconnect();
      cancelAnimationFrame(raf);
      video.removeEventListener('loadedmetadata', measure);
      video.removeEventListener('seeked', sync);
      video.removeEventListener('play', sync);
    };
  }, [video, fps]);

  const load = async () => {
    const response = await getPreAnnotations({ task_id: taskId, sample_name: filename, size: 100 });
    const objects = readVideoObjects(response.data);
    if (!objects) throw new Error('Missing video tracks');
    setData(objects);
    setEditing(false);
    select(undefined);
    revalidator.revalidate();
  };

  const move = (event: React.PointerEvent, id: number) => {
    if (!drag.current || !data || disabled) return;
    const { box, x, y, resize } = drag.current;
    const dx = (event.clientX - x) / bounds.width;
    const dy = (event.clientY - y) / bounds.height;
    const updated: VideoBox = [...box];
    if (resize) {
      updated[3] = Math.min(1 - box[1], Math.max(0.005, box[3] + dx));
      updated[4] = Math.min(1 - box[2], Math.max(0.005, box[4] + dy));
    } else {
      updated[1] = Math.min(1 - box[3], Math.max(0, box[1] + dx));
      updated[2] = Math.min(1 - box[4], Math.max(0, box[2] + dy));
    }
    const result = data.result.map((track) => {
      if (track.id !== id) return track;
      const boxes = [...track.boxes];
      const index = sortedIndexBy(boxes, updated, (item) => item[0]);
      boxes.splice(index, boxes[index]?.[0] === updated[0] ? 1 : 0, updated);
      return { ...track, boxes };
    });
    setData({ ...data, result });
  };

  return (
    <>
      <VideoAiButton taskId={taskId} sampleId={sampleId} disabled={disabled} onComplete={load} />
      {data && data.result.length > 0 && (
        <Space size={4}>
          <Select
            placeholder={`${t('videoObjects')} (${data.result.length})`}
            style={{ width: 144 }}
            value={selected}
            options={data.result.map(({ id, label }) => ({
              value: id,
              label: `#${id} ${labels.get(label)?.key ?? label}`,
            }))}
            onChange={(id) => {
              select(id);
              const track = data.result.find((item) => item.id === id);
              if (video && track) {
                video.pause();
                video.currentTime = track.boxes[0][0] / data.fps;
              }
            }}
          />
          {track && !disabled && (
            <Button
              type="text"
              onClick={() => {
                video?.pause();
                setEditing(true);
              }}
            >
              {t('editAttribute')}
            </Button>
          )}
          {track && !disabled && (
            <Popconfirm
              title={t('videoDeleteTrack')}
              onConfirm={() => {
                setData({ ...data, result: data.result.filter((item) => item.id !== selected) });
                select(undefined);
              }}
            >
              <Button danger type="text">
                {t('delete')}
              </Button>
            </Popconfirm>
          )}
        </Space>
      )}
      {editing && track && data && !disabled && (
        <VideoObjectAttributes
          key={track.id}
          track={track}
          labels={labels}
          onCancel={() => setEditing(false)}
          onApply={(changes) => {
            setData({
              ...data,
              result: data.result.map((item) => (item.id === track.id ? { ...item, ...changes } : item)),
            });
            setEditing(false);
          }}
        />
      )}
      {video?.parentElement &&
        data &&
        bounds.width > 0 &&
        createPortal(
          <div
            style={{
              position: 'absolute',
              top: '50%',
              left: '50%',
              transform: 'translate(-50%, -50%)',
              ...bounds,
              pointerEvents: 'none',
              zIndex: 2,
            }}
          >
            {data.result.map(({ id, label, boxes }) => {
              const box = frameBox(boxes, frame, data.stride);
              if (!box) return null;
              const color = selected === id ? '#ffcf33' : '#12e5ad';
              return (
                <div
                  key={id}
                  style={{
                    position: 'absolute',
                    border: `2px solid ${color}`,
                    boxSizing: 'border-box',
                    left: `${box[1] * 100}%`,
                    top: `${box[2] * 100}%`,
                    width: `${box[3] * 100}%`,
                    height: `${box[4] * 100}%`,
                    pointerEvents: disabled ? 'none' : 'auto',
                    touchAction: 'none',
                    cursor: 'move',
                  }}
                  onClick={(event) => event.stopPropagation()}
                  onDoubleClick={(event) => {
                    event.stopPropagation();
                    if (!disabled) {
                      video.pause();
                      select(id);
                      setEditing(true);
                    }
                  }}
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    video.pause();
                    select(id);
                    event.currentTarget.setPointerCapture(event.pointerId);
                    drag.current = {
                      box,
                      x: event.clientX,
                      y: event.clientY,
                      resize: event.target instanceof HTMLElement && event.target.hasAttribute('data-resize'),
                    };
                  }}
                  onPointerMove={(event) => move(event, id)}
                  onLostPointerCapture={() => {
                    drag.current = undefined;
                  }}
                >
                  <span
                    style={{
                      position: 'absolute',
                      top: 0,
                      left: 0,
                      background: color,
                      color: '#111',
                      padding: '2px 4px',
                      fontSize: 12,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    #{id} {labels.get(label)?.key ?? label}
                  </span>
                  {!disabled && (
                    <span
                      data-resize
                      style={{
                        position: 'absolute',
                        bottom: -4,
                        right: -4,
                        background: color,
                        width: 12,
                        height: 12,
                        cursor: 'nwse-resize',
                      }}
                    />
                  )}
                </div>
              );
            })}
          </div>,
          video.parentElement,
        )}
    </>
  );
});

export default VideoObjectEditor;
