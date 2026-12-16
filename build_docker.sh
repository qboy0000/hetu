#!/bin/bash
# 使用当前 Git 分支名作为版本号
pushd Admin
VERSION=$(git rev-parse --abbrev-ref HEAD)
docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/labelu:$VERSION .
popd

pushd admin-web
VERSION=$(git rev-parse --abbrev-ref HEAD)
docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/frontend:$VERSION .
popd