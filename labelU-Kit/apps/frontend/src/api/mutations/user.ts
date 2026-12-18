import { useMutation, useQueryClient } from '@tanstack/react-query';

import { createUser, deleteUser, resetPassword } from '@/api/services/user';
import { userKey } from '@/api/queryKeyFactories/user';

import type { CreateUserCommand, ResetPasswordCommand } from '../types';

export function useCreateUserMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateUserCommand) => createUser(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: userKey.lists() });
    },
  });
}

export function useDeleteUserMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (userId: number) => deleteUser(userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: userKey.lists() });
      queryClient.invalidateQueries({ queryKey: userKey.me() });
    },
  });
}

export function useResetPasswordMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ userId, data }: { userId: number; data: ResetPasswordCommand }) =>
      resetPassword(userId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: userKey.lists() });
    },
  });
}
