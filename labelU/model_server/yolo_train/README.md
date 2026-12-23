# YOLO 训练服务（yolo-train）

hetu 的模型训练后端。hetu 后端把任务里标注完成的样本导出成 YOLO 数据集，提交给本服务训练，训练完成后取回 `best.pt` 存入模型库。

训练基于 [ultralytics](https://docs.ultralytics.com/)，支持目标检测（矩形框）和实例分割（多边形）。

## 部署

### Compose 共享 SAM3 的 NVIDIA GPU

在 Linux x86_64 主机上，`compose.cuda.yaml` 将 GPU 0 和宿主机驱动库映射到两个服务。
在 `compose/.env` 中设置 `COMPOSE_FILE=compose.yaml:compose.cuda.yaml`、`SAM3_DEVICE=cuda` 和
`YOLO_TRAIN_DEVICE=0`。训练设备仅由服务端环境变量指定，修改后需重建容器。

```bash
cd compose
docker compose build yolo-train
docker compose up -d --no-deps yolo-train
docker compose exec yolo-train python -c "import torch; print(torch.cuda.get_device_name(0))"
```

`Dockerfile.cuda` 复用同一 `TAG` 下 SAM3 镜像的 CUDA 版 PyTorch 和 YOLO 镜像的预训练权重。
如果 Docker 未安装 Buildx，可在 `compose` 目录改用以下命令构建默认 `main` 镜像：

```bash
docker build -f ../labelU/model_server/yolo_train/Dockerfile.cuda -t hetu-yolo-train-cuda:main ../labelU/model_server/yolo_train
```

### Docker

```bash
cd model_server/yolo_train

# CPU（默认）
docker build -t hetu-yolo-train .

# NVIDIA GPU：改用 CUDA 版 torch 镜像源
docker build --build-arg TORCH_INDEX_URL=https://download.pytorch.org/whl/cu124 -t hetu-yolo-train .

docker run -d --name hetu-yolo-train \
  --gpus all \
  -p 8080:8080 \
  -v hetu-yolo-train-data:/data \
  hetu-yolo-train
```

说明：

- 镜像默认使用 CPU 版 torch。PyPI 上的 Linux 版 torch 自带 CUDA，会额外下载数 GB 的 NVIDIA 库，所以这里单独指定 torch 的下载源，按需选择 CPU 或 CUDA 版本。
- 默认的 torch 下载源是 PyTorch 官方源，国内访问可能较慢。可以给 `TORCH_INDEX_URL` 换成可访问的镜像地址，要求该地址提供 torch 和 torchvision 两种包。
- `/data` 存放数据集和训练出的权重，建议挂载卷。

### 构建时网络很慢或经常中断

构建过程中要下载约 300 MB 的依赖，Docker Desktop 内的网络如果很慢（下载反复卡住），可以先在宿主机把依赖下载好，构建时就不再联网：

```bash
cd labelu/model_server/yolo_train
sh download_wheels.sh            # 下载到 ./wheels，按网络情况可能需要几分钟
docker compose build yolo-train  # 或 docker build -t hetu-yolo-train .
```

- 脚本默认按 `linux/arm64 + Python 3.11` 下载，对应 Apple Silicon 上的 `python:3.11-slim`；在 x86_64 服务器上构建时用 `PLATFORM=manylinux_2_28_x86_64 sh download_wheels.sh`。
- 脚本默认下载 CPU 版 torch；用 CUDA 时把 CUDA 版 torch 源作为第一个参数，并用 `TORCH_VERSION`、`TORCHVISION_VERSION` 指定该源里配套的版本号。
- `wheels/` 目录存在时镜像构建走离线安装，目录不存在时恢复为构建时联网下载。
- `wheels/` 约 580 MB，已加入 `.gitignore`，镜像构建完成后可以删除。
- 网络不稳定时 `pip download` 可能长时间卡在大文件（torch、opencv）上。中断后重新执行脚本即可，已下载的文件会跳过；单个文件也可以手动续传到 `wheels/`：`curl -L -C - -o wheels/<文件名> <下载地址>`。

### 直接运行

```bash
python -m venv .venv && source .venv/bin/activate

# torch 请按运行环境选择 CPU 或 CUDA 版本，例如：
# pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

python server.py --host 0.0.0.0 --port 8080
```

### 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `YOLO_TRAIN_DATA_DIR` | `/data` | 数据集和权重的存放目录 |
| `YOLO_TRAIN_DEVICE` | 自动选择 | 训练设备，如 `cpu`、`0`、`0,1`。Compose 默认 `cpu`，CUDA 配置默认 `0` |
| `YOLO_TRAIN_MAX_UPLOAD_MB` | `20480` | 单个上传文件（数据集压缩包、基础模型）的大小上限 |

## 接入 hetu

在 hetu 的 `.env` 中配置：

```env
YOLO_TRAIN_ENABLED=true
YOLO_TRAIN_ENDPOINT=http://yolo-train:8080
```

`yolo-train` 是 compose 中的服务名；如果训练服务部署在别处，改成相应地址。

使用 compose 部署时，训练服务已包含在 `compose/compose.yaml` 中，服务名为 `yolo-train`。

## 使用流程

1. 在 hetu 的任务页点击「模型训练」，填写训练参数并开始。
2. hetu 后端导出该任务中**已完成标注**的样本：
   - 任务中有多边形标注时按实例分割训练，否则按目标检测训练；
   - 按验证集比例随机划分训练集和验证集；
   - 类别名称来自任务配置中矩形框工具和多边形工具的属性。
3. 训练在后台进行，hetu 页面会显示进度和评估指标。
4. 训练完成后，效果最好的权重（`best.pt`）自动出现在「模型库」中，名称为「训练名称-best」。

同一时间每个任务只能有一个进行中的训练；训练服务按提交顺序依次执行。

## API

### `GET /health`

返回 torch 版本、CUDA 是否可用，以及当前排队或运行中的任务数。

### `POST /train`

提交训练任务。请求类型为 `multipart/form-data`。

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `dataset` | 文件 | 是 | | 数据集压缩包，结构见下文 |
| `job_id` | 字符串 | 是 | | 任务编号，由调用方生成，`[A-Za-z0-9_-]{1,64}` |
| `base_model` | 文件 | 否 | | 作为起点的 `.pt` 权重；不传则使用 `model` 对应的官方预训练权重 |
| `model` | 字符串 | 否 | `yolo11n` | 模型名称，如 `yolov8n`、`yolo11s`；分割任务自动使用 `-seg` 版本 |
| `task` | 字符串 | 否 | `detect` | `detect`（目标检测）或 `segment`（实例分割） |
| `epochs` | 整数 | 否 | `50` | 训练轮数 |
| `imgsz` | 整数 | 否 | `640` | 输入图片尺寸 |
| `batch` | 整数 | 否 | `16` | 批次大小 |
| `patience` | 整数 | 否 | `20` | 早停耐心值，`0` 表示不早停 |
| `workers` | 整数 | 否 | `2` | 数据加载进程数 |
| `name` | 字符串 | 否 | 空 | 任务名称，仅用于记录 |

返回 `202`，内容为任务状态（见 `GET /train/{job_id}`）。

### `GET /train/{job_id}`

返回任务状态：

```json
{
  "job_id": "12",
  "status": "RUNNING",
  "epoch": 3,
  "epochs": 50,
  "progress": 6,
  "metrics": {
    "box_loss": 1.02,
    "cls_loss": 2.53,
    "dfl_loss": 1.21,
    "precision": 0.0,
    "recall": 0.0,
    "map50": 0.0,
    "map50_95": 0.0
  },
  "history": [{ "epoch": 1, "box_loss": 1.5 }],
  "log_tail": "[10:20:30] epoch 3/50  box_loss=1.0200 ...",
  "error": null,
  "weights": {},
  "created_at": "2026-12-15T08:00:00+00:00",
  "started_at": "2026-12-15T08:00:01+00:00",
  "finished_at": null,
  "elapsed_seconds": 120.5
}
```

- `status`：`QUEUED`（排队中）、`RUNNING`（训练中）、`COMPLETED`、`FAILED`、`CANCELLED`。
- `metrics`：最近一轮的指标。名称由 ultralytics 的指标名整理而来，例如 `metrics/mAP50(B)` 记为 `map50`；验证集上的损失以 `val_` 开头，如 `val_box_loss`。无法计算的指标（NaN）记为 `null`。
- `history`：每一轮的指标。
- `weights`：训练完成后包含 `best` 和 `last` 两个文件名。

### `GET /train/{job_id}/weights/{kind}`

下载权重，`kind` 为 `best` 或 `last`。权重未生成时返回 `404`。

### `DELETE /train/{job_id}`

- 任务在排队或训练中：请求取消，返回 `cancelled: true`。
- 任务已结束：删除该任务在磁盘上的文件（数据集和权重）。

### `GET /train`

列出所有任务及其状态。

## 数据集压缩包结构

```text
data.yaml
images/train/   images/val/
labels/train/   labels/val/
```

`data.yaml` 示例：

```yaml
train: images/train
val: images/val
names:
  0: car
  1: person
```

`path` 可以不写，服务解压后会自动填入解压目录。

## 预训练权重

未上传基础模型时，使用所选模型的官方预训练权重：

- 镜像内置了 `yolo11n`、`yolo11s`、`yolov8n` 及对应的 `-seg` 版本（构建时经 gh-proxy.com 镜像下载，直接用 GitHub 兜底），这几个开箱即用；
- 其他模型（如 `yolo11m`、`yolov8s`）首次使用时由 ultralytics 从 GitHub 下载，需要能访问 GitHub，下载后的文件保存在 `/data/config/weights`，只需下载一次。

离线环境有三种办法：

- 在 hetu 模型库中上传 `.pt` 权重，训练时选择它作为基础模型；
- 把权重文件（如 `yolo11m.pt`）放到数据卷的 `config/weights/` 目录下；
- 构建镜像前在 `fetch_weights.py` 的 `WEIGHTS` 中加上需要的文件。
