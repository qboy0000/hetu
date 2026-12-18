#!/bin/bash
# 使用当前 Git 分支名作为版本号
VERSION=$(git rev-parse --abbrev-ref HEAD)
# pushd labelU
# docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/labelu:$VERSION .
# popd

# pushd labelU-Kit
# docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/frontend:$VERSION .
# popd

pushd labelU/model_server/sam3
docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/sam3:$VERSION .
popd

pushd labelU/model_server/florence2
docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/florence2:$VERSION .
popd

pushd labelU/model_server/grounding_dino_sam
docker buildx build --platform linux/amd64,linux/arm64 --push -t docker.cnb.cool/qboy0/hetu/grounding_dino_sam:$VERSION .
popd