# ============================================================
# labelU-Kit 静态前端镜像（构建产物由 nginx 托管）
#
# 构建：docker build -t labelu-frontend .
# ============================================================

# ---------- Stage 1: 构建前端 ----------
FROM  docker.1ms.run/library/node:22.24.0-alpine3.24 AS builder

# 显式使用国内源：构建不依赖宿主机 .npmrc 是否被正确 COPY 进镜像
RUN corepack enable && corepack prepare pnpm@9 --activate && \
    pnpm config set registry https://registry.npmmirror.com --global

WORKDIR /app

COPY . .

# 先装依赖 → 再构建 packages（产出各包 dist/index.mjs）→ 最后构建 frontend
# frontend 通过 workspace 链接本地 @labelu/* 包，没有 packages 的 dist 会构建失败
RUN pnpm install --no-frozen-lockfile && \
    pnpm build && \
    pnpm build:frontend

# ---------- Stage 2: nginx 托管静态文件 ----------
FROM docker.1ms.run/library/nginx:1.27-alpine

COPY --from=builder /app/apps/frontend/dist /usr/share/nginx/html
# COPY ./nginx/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
