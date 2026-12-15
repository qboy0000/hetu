import type { ListYoloModelsParams } from '../types';

export const yoloModelKey = {
  all: ['yoloModelKey'] as const,
  lists: () => [...yoloModelKey.all, 'list'] as const,
  list: (filter: ListYoloModelsParams) => [...yoloModelKey.lists(), filter] as const,
  details: () => [...yoloModelKey.all, 'details'] as const,
  detail: (id: number) => [...yoloModelKey.details(), id] as const,
};
