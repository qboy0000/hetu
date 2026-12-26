import * as storage from '@/utils/storage';

import request from '../request';
import type {
  GetUsersApiV1UsersGetParams,
  ListResponseWithMeta,
  LoginCommand,
  OkRespLoginResponse,
  OkRespLogoutResponse,
  OkRespUserInfo,
  CreateUserCommand,
  ResetPasswordCommand,
  OkResponse,
  OkRespCommonDataResp,
  UserResponse,
} from '../types';

export async function login(params: LoginCommand): Promise<OkRespLoginResponse> {
  const result = await request.post('/v1/users/login', params);

  storage.set('token', result.data.token);

  return result;
}

export async function ssoLogin(code: string) {
  const result = await request.post(`/v1/users/token?code=${code}`);

  storage.set('token', result.data.token);

  return result;
}

export async function getUserInfo(): Promise<OkRespUserInfo> {
  return await request.get('/v1/users/me');
}

export async function getUsers(params: GetUsersApiV1UsersGetParams): Promise<ListResponseWithMeta<UserResponse>> {
  return await request.get('/v1/users', {
    params,
  });
}

export async function createUser(params: CreateUserCommand): Promise<OkResponse<UserResponse>> {
  return await request.post('/v1/users/signup', params);
}

export async function deleteUser(userId: number): Promise<OkRespCommonDataResp> {
  return await request.delete(`/v1/users/${userId}`);
}

export async function resetPassword(userId: number, params: ResetPasswordCommand): Promise<OkResponse<UserResponse>> {
  return await request.patch(`/v1/users/${userId}/password`, params);
}

export async function logout(): Promise<OkRespLogoutResponse> {
  localStorage.removeItem('token');
  localStorage.removeItem('username');
  localStorage.removeItem('userid');

  return await request.post('/v1/users/logout');
}
