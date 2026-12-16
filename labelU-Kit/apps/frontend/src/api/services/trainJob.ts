import request from '@/api/request';

import type { CreateTrainJobCommand, OkRespListTrainJobResponse, OkRespTrainJobResponse } from '../types';

export async function listAllTrainJobs(): Promise<OkRespListTrainJobResponse> {
  return await request.get('/v1/trainings');
}

export async function getTrainJob(taskId: number, jobId: number): Promise<OkRespTrainJobResponse> {
  return await request.get(`/v1/tasks/${taskId}/trainings/${jobId}`);
}

export async function listTrainJobs(taskId: number): Promise<OkRespListTrainJobResponse> {
  return await request.get(`/v1/tasks/${taskId}/trainings`);
}

export async function createTrainJob(taskId: number, body: CreateTrainJobCommand): Promise<OkRespTrainJobResponse> {
  return await request.post(`/v1/tasks/${taskId}/trainings`, body);
}

export async function cancelTrainJob(taskId: number, jobId: number): Promise<OkRespTrainJobResponse> {
  return await request.post(`/v1/tasks/${taskId}/trainings/${jobId}/cancel`);
}
