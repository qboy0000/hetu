import type { AxiosProgressEvent } from 'axios';

import request from '../request';
import type {
  ListYoloModelsParams,
  UpdateYoloModelCommand,
  YoloModelListResponse,
  OkRespYoloModelResponse,
  OkRespCommonDataResp,
  OkRespModelValidationResponse,
} from '../types';

export async function getYoloModels({ page, ...params }: ListYoloModelsParams): Promise<YoloModelListResponse> {
  return await request.get('/v1/models', {
    params: {
      ...params,
      page: typeof page === 'undefined' ? 0 : page - 1,
      size: typeof params.size === 'undefined' ? 100 : params.size,
    },
  });
}

export async function getYoloModel(modelId: number): Promise<OkRespYoloModelResponse> {
  return await request.get(`/v1/models/${modelId}`);
}

export interface UploadYoloModelParams {
  file: File;
  name?: string;
  description?: string;
  onUploadProgress?: (event: AxiosProgressEvent) => void;
}

export async function uploadYoloModel(params: UploadYoloModelParams): Promise<OkRespYoloModelResponse> {
  const data = new FormData();
  data.append('file', params.file);
  if (params.name) {
    data.append('name', params.name);
  }
  if (params.description) {
    data.append('description', params.description);
  }

  return await request.post('/v1/models', data, {
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    // 权重文件可达 2GB，不套用全局 60s 超时
    timeout: 0,
    onUploadProgress: params.onUploadProgress,
  });
}

export async function deleteYoloModel(modelId: number): Promise<OkRespCommonDataResp> {
  return await request.delete(`/v1/models/${modelId}`);
}

export async function updateYoloModel(
  modelId: number,
  data: UpdateYoloModelCommand,
): Promise<OkRespYoloModelResponse> {
  return await request.patch(`/v1/models/${modelId}`, data);
}

/**
 * 下载模型：后端 local 存储返回文件流，S3 返回 307 跳转（axios 自动跟随）。
 * 必须走带 token 的 axios，原生 a[download] 不会带 Authorization 头会被 401。
 */
export async function downloadYoloModel(modelId: number, filename: string): Promise<void> {
  const blob = await request.get(`/v1/models/${modelId}/download`, {
    responseType: 'blob',
    timeout: 0,
  });

  const url = window.URL.createObjectURL(blob as Blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.URL.revokeObjectURL(url);
}


/** Run a library model on one image and return its detections. */
export async function validateYoloModel(
  modelId: number,
  file: File,
  conf: number,
): Promise<OkRespModelValidationResponse> {
  const data = new FormData();
  data.append('image', file);
  data.append('conf', String(conf));

  return await request.post(`/v1/models/${modelId}/predict`, data, {
    // Weights have to be read and loaded by the inference service first.
    timeout: 0,
  });
}
