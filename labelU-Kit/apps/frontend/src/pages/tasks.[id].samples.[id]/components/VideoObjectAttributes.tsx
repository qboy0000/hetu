import { useMemo, useRef, useState } from 'react';
import { Input, Modal, Select } from 'antd';
import { AttributeForm } from '@labelu/components-react';
import type { ValidationContextType } from '@labelu/components-react';
import type { ILabel } from '@labelu/interface';
import { useTranslation } from '@labelu/i18n';

import type { Attribute, VideoObjects } from '@/api/types';

type Track = VideoObjects['result'][number];

interface Props {
  track: Track;
  labels: Map<string, ILabel>;
  onApply: (changes: Pick<Track, 'label' | 'attributes' | 'note'>) => void;
  onCancel: () => void;
}

export default function VideoObjectAttributes({ track, labels, onApply, onCancel }: Props) {
  const { t } = useTranslation();
  const form = useRef<ValidationContextType>(null);
  const [label, setLabel] = useState(track.label);
  const [note, setNote] = useState(track.note ?? '');
  const current = labels.get(label);
  const options = Array.from(labels.values(), (item) => ({ value: item.value, label: item.key }));
  // Older tracks and SAM3 prompts can have labels outside the task configuration.
  if (!labels.has(track.label)) options.unshift({ value: track.label, label: track.label });

  const initialValues = useMemo(() => {
    const attributes: Attribute = {};
    for (const field of current?.attributes ?? []) {
      attributes[field.value] =
        field.type === 'string'
          ? field.defaultValue ?? ''
          : field.options.filter((item) => item.isDefault).map((item) => item.value);
    }
    if (label === track.label) Object.assign(attributes, track.attributes);
    return { attributes };
  }, [current, label, track]);

  return (
    <Modal
      open
      modalRender={(content) => (
        <div onKeyDown={(event) => event.stopPropagation()} onKeyUp={(event) => event.stopPropagation()}>
          {content}
        </div>
      )}
      title={`${t('editAttribute')} · #${track.id}`}
      onCancel={onCancel}
      onOk={() => form.current?.submit().catch(() => undefined)}
    >
      <p>{t('videoTrackAttributeHelp')}</p>
      <label htmlFor="video-track-label">{t('label')}</label>
      <Select
        id="video-track-label"
        showSearch
        optionFilterProp="label"
        style={{ width: '100%', marginBottom: 16 }}
        value={label}
        options={options}
        onChange={setLabel}
      />
      <AttributeForm
        key={label}
        ref={form}
        labelChangeable={false}
        currentAttribute={current}
        initialValues={initialValues}
        onAttributeChange={({ attributes }) =>
          onApply({ label, attributes: { ...initialValues.attributes, ...attributes }, note: note || undefined })
        }
      />
      <label htmlFor="video-track-note">{t('videoTrackNote')}</label>
      <Input.TextArea id="video-track-note" rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
    </Modal>
  );
}
