<div align="center">
<article style="display: flex; flex-direction: column; align-items: center; justify-content: center;">
    <p align="center"><img width="300" src="https://raw.githubusercontent.com/qboy0000/hetu/refs/heads/main/hetu.svg" /></p>
    <h1 style="width: 100%; text-align: center;"></h1>
</article>
</div>

基于 opendatalab 的 labelU 标注功能，补充对 YOLO 的训练功能实现，以及一体化的 compose.yaml。

> 注：此名词由 AI 帮忙取，源自《周易·系辞》"河出图，洛出书，圣人则之"。
> 开发过程基本采用 vibe coding，虽然我是一个程序员，但也不采用非遗编程了。

## LabelU

当前使用 1.5.8 分支：[LabelU](https://github.com/opendatalab/labelU)

## labelU-Kit

当前使用 v5.12.0 分支：[labelU-Kit](https://github.com/opendatalab/labelU-Kit)

## 运行

### 前提

需要部署 `docker`，如何安装使用请参考互联网。容器镜像源此处使用的是以下配置。
```
sudo mkdir -p /etc/docker
sudo tee /etc/docker/daemon.json >/dev/null <<'EOF'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.xuanyuan.me",
    "https://dockerproxy.net",
    "https://hub.rat.dev",
    "https://docker.1ms.run"
  ]
}
EOF
sudo systemctl daemon-reload && sudo systemctl restart docker
docker info | grep -A6 "Registry Mirrors"
```

### Docker

```bash
cd compose
docker compose build
docker compose up -d
```

浏览器打开 `http://localhost:8080`。

> 自己打包太慢了，转为交给 github 的 workflows 进行 自动打包。

## 创建用户
```
docker exec -it labelu create_user
```

## License

本项目为基于 [labelU](https://github.com/opendatalab/labelU) 与 [labelU-Kit](https://github.com/opendatalab/labelU-Kit) 的衍生作品，沿用其 **Apache License 2.0** 授权，完整条款见根目录 [LICENSE](./LICENSE)。
上游版权归 OpenMMLab 所有（Copyright 2018-2023 OpenMMLab），原 LICENSE 分别保留在 `labelu/LICENSE` 与 `labelU-Kit/LICENSE`，修改/新增部分以本文件为准。