import { useMutation, useQueryClient } from '@tanstack/react-query';

import { deleteYoloModel, updateYoloModel, uploadYoloModel } from '@/api/services/yoloModel';
import { yoloModelKey } from '@/api/queryKeyFactories/yoloModel';

import type { UpdateYoloModelCommand } from '../types';
import type { UploadYoloModelParams } from '../services/yoloModel';

export function useUpdateYoloModelMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ modelId, data }: { modelId: number; data: UpdateYoloModelCommand }) =>
      updateYoloModel(modelId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: yoloModelKey.lists() });
    },
  });
}

export function useUploadYoloModelMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: UploadYoloModelParams) => uploadYoloModel(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: yoloModelKey.lists() });
    },
  });
}

export function useDeleteYoloModelMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (modelId: number) => deleteYoloModel(modelId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: yoloModelKey.lists() });
    },
  });
}
