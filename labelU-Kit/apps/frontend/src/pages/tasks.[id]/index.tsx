import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams, useRevalidator, useRouteLoaderData, useSearchParams } from 'react-router-dom';
import type { ColumnsType, TableProps } from 'antd/es/table';
import { Table, Pagination, Button, Popconfirm, Tag, Tooltip, Avatar, Popover, Progress, Input, Select, message } from 'antd';
import { VideoCard, FlexLayout } from '@labelu/components-react';
import _ from 'lodash-es';
import formatter from '@labelu/formatter';
import styled from 'styled-components';
import { CheckCircleFilled, CloseCircleFilled, DownOutlined, QuestionCircleOutlined } from '@ant-design/icons';
import { useTranslation } from '@labelu/i18n';

import type { PreAnnotationFileResponse, SampleResponse } from '@/api/types';
import { MediaType, SampleState, TaskStatus } from '@/api/types';
import ExportPortal from '@/components/ExportPortal';
import type { TaskLoaderResult } from '@/loaders/task.loader';
import BlockContainer from '@/layouts/BlockContainer';
import { downloadFromUrl } from '@/utils';
import { deletePreAnnotationFile } from '@/api/services/preAnnotations';
import {
  acceptPreAnnotations,
  deleteSamples,
  createAutoLabelJob,
  getAutoLabelJobStatus,
  resetSampleToNew,
} from '@/api/services/samples';
import VideoAiButton from '@/components/VideoAiButton';
import { UserAvatar } from '@/components/UserAvatar';
import useMe from '@/hooks/useMe';

import type { TaskStatusProps } from './components/Statistical';
import Statistical, { TaskStatus as TaskStatusComponent } from './components/Statistical';
import GoToEditTask from './components/GoToEditTask';
import TrainDrawer from './components/TrainDrawer';
import type { TaskSampleUser } from '../../hooks/useSampleWs';

const HeaderWrapper = styled(FlexLayout.Header)`
  background-color: #fff;
  height: 3.5rem;
`;

const Samples = () => {
  const routerData = useRouteLoaderData('task') as TaskLoaderResult;
  const samples = _.get(routerData, 'samples.data');
  const revalidator = useRevalidator();
  const preAnnotations = _.get(routerData, 'preAnnotations.data') as any;
  const task = routerData.task;
  const metaData = routerData?.samples?.meta_data;
  const routeParams = useParams();
  const taskId = +routeParams.taskId!;
  const { t, i18n } = useTranslation();
  const me = useMe();
  const isMeTheCreator = task?.created_by?.id === me?.data?.id;

  // 查询参数
  const [searchParams, setSearchParams] = useSearchParams(
    new URLSearchParams({
      // 默认按照最后更新时间倒序
      page: '1',
      size: '10',
    }),
  );

  const keyword = searchParams.get('search')?.trim() ?? '';
  const stateFilter = searchParams.get('state') ?? '';
  const sortParam = searchParams.get('sort') ?? '';
  const [searchValue, setSearchValue] = useState(keyword);

  useEffect(() => {
    setSearchValue(keyword);
  }, [keyword]);

  const getSortOrder = (columnKey: string) => {
    const [sortColumn, direction] = sortParam.split(':');
    if (sortColumn !== columnKey) {
      return undefined;
    }
    return direction === 'asc' ? ('ascend' as const) : ('descend' as const);
  };

  const updateFilters = (nextFilters: { search?: string; state?: string }) => {
    const nextParams = new URLSearchParams(searchParams);
    const nextSearch = nextFilters.search?.trim() ?? '';
    const nextState = nextFilters.state ?? '';

    if (nextSearch) {
      nextParams.set('search', nextSearch);
    } else {
      nextParams.delete('search');
    }

    if (nextState) {
      nextParams.set('state', nextState);
    } else {
      nextParams.delete('state');
    }

    nextParams.set('page', '1');
    setSearchParams(nextParams);
  };

  const taskStatus = _.get(task, 'status');
  const isTaskReadyToAnnotate =
    ![TaskStatus.DRAFT, TaskStatus.IMPORTED].includes(taskStatus!) &&
    task?.config &&
    Object.keys(task?.config).length > 0;
  const [selectedSampleIds, setSelectedSampleIds] = useState<any>([]);
  const [accepting, setAccepting] = useState(false);
  const [trainDrawerOpen, setTrainDrawerOpen] = useState(false);

  // Batch auto-label state
  const [batchProgress, setBatchProgress] = useState<{
    processed: number;
    total: number;
    success: number;
    failed: number;
  } | null>(null);
  const [isBatchLabeling, setIsBatchLabeling] = useState(false);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const handleBatchAutoLabel = useCallback(async () => {
    if (!taskId) return;
    setIsBatchLabeling(true);
    try {
      const filterByLabels = localStorage.getItem('ai_filter_by_labels') !== 'false';
      const response = await createAutoLabelJob(taskId, { filter_by_labels: filterByLabels });
      const job = response.data;
      setBatchProgress({ processed: 0, total: job.sample_count, success: 0, failed: 0 });
      message.success(t('batchAutoLabelStarted'));

      // Start polling
      pollTimerRef.current = setInterval(async () => {
        try {
          const statusResp = await getAutoLabelJobStatus(taskId, job.id);
          const s = statusResp.data;
          setBatchProgress({
            processed: s.processed_count,
            total: s.sample_count,
            success: s.success_count,
            failed: s.failed_count,
          });

          if (s.status === 'COMPLETED' || s.status === 'FAILED') {
            stopPolling();
            setIsBatchLabeling(false);
            message.success(t('batchAutoLabelCompleted', { success: s.success_count, failed: s.failed_count }));
            revalidator.revalidate();
            setTimeout(() => setBatchProgress(null), 3000);
          }
        } catch {
          stopPolling();
          setIsBatchLabeling(false);
          setBatchProgress(null);
        }
      }, 2500);
    } catch (error: any) {
      setIsBatchLabeling(false);
      const msg = error?.response?.data?.msg;
      message.error(msg || t('aiAutoLabelFailed'));
    }
  }, [taskId, t, revalidator, stopPolling]);

  useEffect(() => {
    return () => stopPolling();
  }, [stopPolling]);

  const handleDeleteJsonl = async (id: number) => {
    await deletePreAnnotationFile({
      task_id: taskId,
      file_id: id,
    });

    revalidator.revalidate();
  };

  const handleDeleteSample = async (ids: number[]) => {
    await deleteSamples({ task_id: taskId }, { sample_ids: ids });
    revalidator.revalidate();
  };

  const handleResetSampleToNew = async (id: number) => {
    await resetSampleToNew(taskId, id);
    message.success(t('resetToNewSuccess'));
    revalidator.revalidate();
  };

  const handleAccept = async (ids: number[] | null) => {
    setAccepting(true);
    try {
      const { data } = await acceptPreAnnotations(taskId, ids);
      message.info(t('acceptPreResult', { accepted: data.accepted, skipped: data.skipped }));
      setSelectedSampleIds([]);
      revalidator.revalidate();
    } catch (error: any) {
      message.error(error?.response?.data?.msg || t('acceptPreFailed'));
    } finally {
      setAccepting(false);
    }
  };

  const columns: ColumnsType<SampleResponse | PreAnnotationFileResponse> = [
    {
      title: t('innerId'),
      dataIndex: 'inner_id',
      key: 'inner_id',
      align: 'left',
      sorter: true,
    },
    {
      title: t('filename'),
      dataIndex: ['file', 'filename'],
      key: 'filename',
      align: 'left',
      sorter: true,
      sortOrder: getSortOrder('filename'),
      render: (filename, record) => {
        const _filename = (record as SampleResponse).file?.filename ?? '';

        if ((record as PreAnnotationFileResponse).sample_names) {
          return (
            <span>
              {formatter.format('ellipsis', _.get(record, 'filename'), { maxWidth: 160, type: 'tooltip' })}
              &nbsp;
              <Tag color="processing">{t('preAnnotation')}</Tag>
            </span>
          );
        }
        return formatter.format('ellipsis', _filename, { maxWidth: 160, type: 'tooltip' });
      },
    },
    {
      title: t('dataPreview'),
      dataIndex: 'file',
      key: 'file',
      align: 'left',
      render: (data, record) => {
        if ((record as PreAnnotationFileResponse).sample_names) {
          return '-';
        }

        if (task!.media_type === MediaType.IMAGE) {
          const thumbnailUrl = data.thumbnail_url || data.url;
          return <img src={thumbnailUrl} style={{ width: '116px', height: '70px', objectFit: 'cover' }} />;
        } else if (task!.media_type === MediaType.AUDIO) {
          return <audio src={data?.url} controls />;
        } else {
          return <VideoCard size={{ width: 116, height: 70 }} src={data?.url} showPlayIcon showDuration />;
        }
      },
    },
    {
      title: (
        <>
          {t('preAnnotation')} &nbsp;
          <Tooltip
            title={
              <>
                {t('preAnnotationDescription')}{' '}
                <a
                  href={`https://opendatalab.github.io/labelU/${
                    i18n.language.startsWith('en') ? 'en/' : ''
                  }schema/pre-annotation/json`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {t('example')}
                </a>
              </>
            }
          >
            <QuestionCircleOutlined />
          </Tooltip>
        </>
      ),
      dataIndex: 'is_pre_annotated',
      key: 'is_pre_annotated',
      align: 'left',
      render: (value: boolean, record) => {
        const sampleNames = _.get(record, 'sample_names');

        if (sampleNames) {
          return '';
        }

        return value ? t('yes') : '';
      },
    },
    {
      title: t('annotationState'),
      dataIndex: 'state',
      key: 'state',
      align: 'left',
      width: 90,
      render: (text, record) => {
        if (record.file?.filename?.endsWith('.jsonl')) {
          return '-';
        }

        if (!isTaskReadyToAnnotate) {
          return '-';
        }

        return <TaskStatusComponent status={_.lowerCase(text) as TaskStatusProps['status']} />;
      },
      sorter: true,
    },
    {
      title: t('annotationCount'),
      dataIndex: 'annotated_count',
      key: 'annotated_count',
      align: 'left',
      render: (_unused, record) => {
        const sampleNames = _.get(record, 'sample_names');

        if (sampleNames) {
          return '';
        }

        let result = 0;
        const resultJson = record?.data?.result ? JSON.parse(record?.data?.result) : {};
        for (const key in resultJson) {
          if (key.indexOf('Tool') > -1 && key !== 'textTool' && key !== 'tagTool') {
            const tool = resultJson[key];
            if (!tool.result) {
              let _temp = 0;
              if (tool.length) {
                _temp = tool.length;
              }
              result = result + _temp;
            } else {
              result = result + tool.result.length;
            }
          }
        }
        return result;
      },
      sorter: true,
      width: 90,
    },
    {
      title: t('updaters'),
      dataIndex: 'updaters',
      key: 'updaters',
      align: 'center',
      render: (updaters: TaskSampleUser[], record) => {
        const sampleNames = _.get(record, 'sample_names');

        if (sampleNames) {
          return '-';
        }

        if (!isTaskReadyToAnnotate) {
          return '-';
        }

        if (!updaters || updaters.length === 0) {
          return '-';
        }

        if (updaters.length === 1) {
          return <UserAvatar user={updaters[0]} />;
        }

        return (
          <Button type="text" style={{ padding: '0.25rem', cursor: 'default' }}>
            <FlexLayout items="center" gap=".5rem">
              <Avatar.Group>
                {updaters?.slice(0, 3).map((updater, index) => (
                  <UserAvatar key={index} user={updater} />
                ))}
              </Avatar.Group>
              {updaters.length > 3 && <span>{updaters.length}</span>}
              <Popover
                title={null}
                arrow={false}
                placement="bottom"
                content={
                  <FlexLayout flex="column" gap="1rem">
                    {updaters.map((updater) => (
                      <UserAvatar
                        key={updater.user_id}
                        user={updater}
                        showTooltip={false}
                        shortName={false}
                        style={{ backgroundColor: 'var(--color-primary)', color: '#fff' }}
                      />
                    ))}
                  </FlexLayout>
                }
              >
                <DownOutlined />
              </Popover>
            </FlexLayout>
          </Button>
        );
      },
    },
    {
      title: t('updatedAt'),
      dataIndex: 'updated_at',
      key: 'updated_at',
      align: 'left',
      sorter: true,
      sortOrder: getSortOrder('updated_at'),
      render: (updated_at, record) => {
        const sampleNames = _.get(record, 'sample_names');

        if (sampleNames) {
          return '-';
        }

        if (!isTaskReadyToAnnotate || !updated_at) {
          return '-';
        }

        return formatter.format('dateTime', new Date(updated_at), { style: 'YYYY-MM-DD HH:mm' });
      },
    },
    {
      title: t('actions'),
      dataIndex: 'option',
      key: 'option',
      width: 300,
      align: 'center',
      fixed: 'right',
      render: (x, record) => {
        const sampleNames = _.get(record, 'sample_names');

        if (sampleNames) {
          return (
            <FlexLayout items="center">
              <Button type="link" onClick={() => downloadFromUrl(record.url, record?.filename)}>
                {t('download')}
              </Button>
              {isMeTheCreator && (
                <Popconfirm title={t('deleteConfirm')} onConfirm={() => handleDeleteJsonl(record.id!)}>
                  <Button type="link" danger>
                    {t('delete')}
                  </Button>
                </Popconfirm>
              )}
            </FlexLayout>
          );
        }

        return (
          <FlexLayout items="center" gap="0.5rem">
            {isTaskReadyToAnnotate && (
              <Link to={`/tasks/${taskId}/samples/${record.id}`}>
                <Button type="link">{t('startAnnotate')}</Button>
              </Link>
            )}
            {isMeTheCreator && isTaskReadyToAnnotate && 'is_pre_annotated' in record &&
              record.is_pre_annotated && record.state === SampleState.NEW && (
                <Popconfirm
                  title={t('acceptPreConfirm')}
                  description={t('acceptPreHint')}
                  onConfirm={() => handleAccept([record.id!])}
                >
                  <Button type="link" disabled={accepting || isBatchLabeling}>{t('acceptPre')}</Button>
                </Popconfirm>
              )}
            {isMeTheCreator && (record as SampleResponse).state === SampleState.DONE && (
              <Popconfirm title={t('resetToNewConfirm')} onConfirm={() => handleResetSampleToNew(record.id!)}>
                <Button type="link">{t('resetToNew')}</Button>
              </Popconfirm>
            )}
            {isMeTheCreator && (
              <Popconfirm title={t('deleteConfirm')} onConfirm={() => handleDeleteSample([record.id!])}>
                <Button type="link" danger>
                  {t('delete')}
                </Button>
              </Popconfirm>
            )}
          </FlexLayout>
        );
      },
    },
  ];

  const rowSelection: TableProps<SampleResponse | PreAnnotationFileResponse>['rowSelection'] = {
    columnWidth: 58,
    getCheckboxProps: (record) => ({ disabled: 'sample_names' in record }),
    selectedRowKeys: selectedSampleIds,
    onChange: (selectedKeys) => {
      setSelectedSampleIds(selectedKeys);
    },
  };

  const handleTableChange: TableProps<SampleResponse>['onChange'] = (pagination, filters, sorter) => {
    const nextParams = new URLSearchParams(searchParams);

    if (!_.isEmpty(pagination)) {
      nextParams.set('page', `${pagination.current}`);
      nextParams.set('size', `${pagination.pageSize}`);
    }

    if (!Array.isArray(sorter) && sorter.order) {
      nextParams.set('sort', `${sorter.columnKey}:${sorter.order === 'ascend' ? 'asc' : 'desc'}`);
    } else {
      nextParams.delete('sort');
    }

    setSearchParams(nextParams);
  };
  const handlePaginationChange = (page: number, pageSize: number) => {
    const nextParams = new URLSearchParams(searchParams);
    nextParams.set('page', `${page}`);
    nextParams.set('size', `${pageSize}`);
    setSearchParams(nextParams);
  };

  useLayoutEffect(() => {
    if (task?.media_type !== MediaType.AUDIO) {
      return;
    }

    const handleOnPlay = (e: Event) => {
      const audios = document.getElementsByTagName('audio');
      // 使当前只有一条音频在播放
      for (let i = 0, len = audios.length; i < len; i++) {
        if (audios[i] !== e.target) {
          (audios[i] as HTMLAudioElement).pause();
        }
      }
    };

    document.addEventListener('play', handleOnPlay, true);

    return () => {
      document.removeEventListener('play', handleOnPlay, true);
    };
  }, [task?.media_type]);

  const filename = searchParams.get('filename') ?? '';
  const handleSearch = (value: string) => {
    const params = new URLSearchParams(searchParams);
    const keyword = value.trim();
    if (keyword) {
      params.set('filename', keyword);
    } else {
      params.delete('filename');
    }
    params.set('page', '1');
    setSearchParams(params);
  };

  useEffect(() => {
    setSelectedSampleIds([]);
  }, [filename, taskId]);

  const data = useMemo(() => {
    const normalizedKeyword = keyword.toLowerCase();
    const visiblePreAnnotations = (preAnnotations ?? []).filter((item) => {
      if (stateFilter) {
        return false;
      }
      return !normalizedKeyword || item.filename?.toLowerCase().includes(normalizedKeyword);
    });
    const result: (SampleResponse | PreAnnotationFileResponse)[] = [...visiblePreAnnotations, ...(samples ?? [])];
    const [sortColumn, sortDirection] = sortParam.split(':');

    if (sortColumn === 'filename' || sortColumn === 'updated_at') {
      const direction = sortDirection === 'asc' ? 1 : -1;
      result.sort((a, b) => {
        const aFilename = 'file' in a ? a.file?.filename ?? '' : a.filename ?? '';
        const bFilename = 'file' in b ? b.file?.filename ?? '' : b.filename ?? '';
        const aValue = sortColumn === 'filename' ? aFilename : 'updated_at' in a ? a.updated_at ?? '' : '';
        const bValue = sortColumn === 'filename' ? bFilename : 'updated_at' in b ? b.updated_at ?? '' : '';
        return String(aValue).localeCompare(String(bValue), undefined, { numeric: true }) * direction;
      });
    }

    return result;
  }, [preAnnotations, samples, keyword, stateFilter, sortParam]);

  return (
    <FlexLayout flex="column" full gap="2rem">
      <HeaderWrapper flex items="center">
        <FlexLayout.Content full>
          <BlockContainer>
            {isTaskReadyToAnnotate ? <Statistical /> : <GoToEditTask taskStatus={taskStatus} />}
          </BlockContainer>
        </FlexLayout.Content>
      </HeaderWrapper>

      <FlexLayout.Content scroll>
        <FlexLayout justify="space-between" flex="column" gap="1rem" padding="0 1.5rem 1.5rem">
          <FlexLayout items="center" gap="0.75rem">
            <Input.Search
              allowClear
              value={searchValue}
              placeholder={t('searchFilename')}
              onChange={(event) => {
                const value = event.target.value;
                setSearchValue(value);
                if (!value && keyword) {
                  updateFilters({ search: '', state: stateFilter });
                }
              }}
              onSearch={(value) => updateFilters({ search: value, state: stateFilter })}
              style={{ width: 280 }}
            />
            <Select
              allowClear
              value={stateFilter || undefined}
              placeholder={t('annotationState')}
              onChange={(value) => updateFilters({ search: keyword, state: value })}
              options={[
                { value: SampleState.DONE, label: t('annotated') },
                { value: SampleState.NEW, label: t('new') },
                { value: SampleState.SKIPPED, label: t('skipped') },
              ]}
              style={{ width: 160 }}
            />
            {(keyword || stateFilter) && (
              <Button
                onClick={() => {
                  setSearchValue('');
                  updateFilters({ search: '', state: '' });
                }}
              >
                {t('resetFilter')}
              </Button>
            )}
          </FlexLayout>
          <Table
            columns={columns}
            dataSource={data}
            pagination={false}
            rowKey={(record) => 'sample_names' in record ? `pre-${record.id}` : record.id!}
            rowSelection={rowSelection}
            onChange={handleTableChange}
          />
          <FlexLayout justify="space-between">
            <FlexLayout.Item gap="0.5rem" flex items="center">
              <ExportPortal
                taskId={+taskId!}
                sampleIds={selectedSampleIds}
                mediaType={task!.media_type!}
                tools={task?.config?.tools}
              >
                <Button type="link" disabled={selectedSampleIds.length === 0}>
                  {t('batchExport')}
                </Button>
              </ExportPortal>
              {isMeTheCreator && isTaskReadyToAnnotate && (
                <Popconfirm
                  title={selectedSampleIds.length
                    ? t('acceptPreSelected', { count: selectedSampleIds.length })
                    : t('acceptPreAllConfirm')}
                  description={t('acceptPreHint')}
                  onConfirm={() => handleAccept(selectedSampleIds.length ? selectedSampleIds : null)}
                >
                  <Button type="link" loading={accepting} disabled={isBatchLabeling}>
                    {selectedSampleIds.length ? t('acceptPreBatch') : t('acceptPreAll')}
                  </Button>
                </Popconfirm>
              )}
              {task?.media_type === MediaType.VIDEO && (
                <VideoAiButton key={taskId} taskId={taskId} onComplete={revalidator.revalidate} />
              )}
              {task?.media_type === MediaType.IMAGE && (
                <Button type="link" onClick={handleBatchAutoLabel} disabled={isBatchLabeling} loading={isBatchLabeling}>
                  {t('batchAutoLabel')}
                </Button>
              )}
              {task?.media_type === MediaType.IMAGE && (
                <Button type="link" onClick={() => setTrainDrawerOpen(true)}>
                  {t('modelTraining')}
                </Button>
              )}
              {batchProgress && (
                <Progress
                  percent={Math.round((batchProgress.processed / batchProgress.total) * 100)}
                  size="small"
                  status={batchProgress.failed > 0 ? 'exception' : 'active'}
                  style={{ width: 200, display: 'inline-flex' }}
                  format={() => (
                    <FlexLayout items="center" gap="0.5rem">
                      <span>
                        {batchProgress.success} <CheckCircleFilled style={{ color: 'var(--color-success)' }} />
                      </span>
                      <span>
                        {batchProgress.failed} <CloseCircleFilled style={{ color: 'var(--color-error)' }} />
                      </span>
                      <span>/ {batchProgress.total}</span>
                    </FlexLayout>
                  )}
                />
              )}
            </FlexLayout.Item>
            <Pagination
              current={parseInt(searchParams.get('page') || '1')}
              pageSize={parseInt(searchParams.get('size') || '10')}
              total={metaData?.total}
              showSizeChanger
              showQuickJumper
              onChange={handlePaginationChange}
            />
          </FlexLayout>
        </FlexLayout>
      </FlexLayout.Content>
      <TrainDrawer
        open={trainDrawerOpen}
        taskId={+taskId!}
        taskName={task?.name}
        onClose={() => setTrainDrawerOpen(false)}
      />
    </FlexLayout>
  );
};

export default Samples;
