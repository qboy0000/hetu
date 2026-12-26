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

## 视频 AI 物品标注

在已配置标注工具的视频任务中，打开单个样本点击「AI 物品标注」，或在任务列表页点击「AI 批量标注」处理未标注样本。默认每 5 帧检测一次，设为 1 可逐帧检测。

- **YOLO**：可选择内置 YOLO11n 或模型库中的检测、分割模型（`.pt`、`.onnx`）。类别留空时检测所选模型的所有类别，也可按模型中的名称筛选，用英文逗号分隔。自动匹配任务标签的保存值和显示名，实际检测到的新类别追加到视频片段标签；仅配置了时间点工具时追加到时间点标签。内置模型使用 COCO 类别。
- **SAM3**：输入 1 到 10 个英文名称，例如 `food, plate`。处理速度取决于帧数和类别数，建议先用短视频测试。
- 两种模式使用 ByteTrack 跟踪。选择轨迹可跳到首次出现的位置，拖动框或右下角可调整当前帧，删除会移除整条轨迹。未检测到目标时保留原结果。确认后随样本保存。
- 双击物品框，或选中物品后点击「编辑属性」，可修改整条轨迹的标签、单选/多选属性、文本和备注。属性来自任务的视频片段、时间点和通用标签配置。切换标签时加载新标签的默认属性。确认并保存样本后，轨迹的 `attributes` 和 `note` 会随 JSON 一起保存。

JSON 导出中的 `videoObjectTool` 保存 `fps`、采样间隔 `stride` 和轨迹 `result`。轨迹包含 `id`、`label`、`boxes`。每个框为 `[从 0 开始的帧号, 左上角 x, 左上角 y, 宽, 高, 置信度]`，坐标和尺寸按画面宽高归一化。播放器按固定帧率定位，在相邻采样点间插值；可变帧率视频建议先转为固定帧率。

部署需更新前端、`labelu`、`yolo-train` 和 `sam3` 镜像，开启 `AI_AUTO_LABEL_ENABLED=true`。`YOLO_TRAIN_ENDPOINT` 指向跟踪服务，`VIDEO_SAM3_ENDPOINT` 指向 SAM3 的 `/video-frame`。MySQL 首次升级会将两张样本相关表的 `data` 列扩展为 `LONGTEXT`，建议提前备份并安排维护窗口。

### YOLO CUDA 多架构部署

GitHub Actions 在两个架构都构建成功后，将 `yolo-train-cuda:main` 发布到 `ghcr.io/qboy0000/hetu` 和 `docker.cnb.cool/qboy0/hetu`。Docker 按宿主机架构选择镜像。

| Linux 平台 | PyTorch | CUDA | ONNX Runtime GPU |
| --- | --- | --- | --- |
| amd64（含 Tesla V100） | 2.8.0 | 12.8 | 1.22.0 |
| arm64（NVIDIA 服务器） | 2.12.0 | 13.0 | 1.29.0 |

ARM64 需支持 CUDA 13 的 GPU 和 R580 或更新的驱动。`compose/compose.cuda.yaml` 使用 x86_64 驱动路径，ARM64 服务器请使用 NVIDIA Container Toolkit 透传 GPU，设置 `YOLO_TRAIN_DEVICE=0`。Jetson 需要匹配 JetPack 的运行环境。可用以下命令验证容器能否实际在 GPU 上执行计算：

```bash
docker run --rm --gpus all docker.cnb.cool/qboy0/hetu/yolo-train-cuda:main \
  python -c "import torch; print(torch.cuda.get_device_name(0), torch.ones(1, device='cuda') + 1)"
```

## 创建用户
```
docker exec -it labelu create_user
```

## License

本项目为基于 [labelU](https://github.com/opendatalab/labelU) 与 [labelU-Kit](https://github.com/opendatalab/labelU-Kit) 的衍生作品，沿用其 **Apache License 2.0** 授权，完整条款见根目录 [LICENSE](./LICENSE)。
上游版权归 OpenMMLab 所有（Copyright 2018-2023 OpenMMLab），原 LICENSE 分别保留在 `labelu/LICENSE` 与 `labelU-Kit/LICENSE`，修改/新增部分以本文件为准。
