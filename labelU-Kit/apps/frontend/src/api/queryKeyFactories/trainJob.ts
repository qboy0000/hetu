export const trainJobKey = {
  all: ['trainJobKey'] as const,
  lists: () => [...trainJobKey.all, 'list'] as const,
  list: (taskId: number) => [...trainJobKey.lists(), taskId] as const,
  all: () => [...trainJobKey.lists(), 'all'] as const,
  details: () => [...trainJobKey.all(), 'detail'] as const,
  detail: (taskId: number, jobId: number) => [...trainJobKey.details(), taskId, jobId] as const,
};
