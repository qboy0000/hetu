import type { EnumerableAttribute, ILabel, TextAttribute } from '@labelu/interface';

export interface AttachmentDeleteCommand {
  /** Attachment Ids description: attachment file id */
  attachment_ids: number[];
}

export interface AttachmentResponse {
  /** Id description: upload file id */
  id?: number;
  filename?: string;
  /** Url description: upload file url */
  url?: string;
  thumbnail_url?: string | null;
  stream_url?: string | null;
  storage_backend?: string | null;
}

export interface GetUsersApiV1UsersGetParams {
  page?: number;
  size?: number;
  username?: string;
}

export interface UserResponse {
  /** Id */
  id?: number;
  /** Username */
  username?: string;
  email?: string | null;
}

export type CreateUserCommand = SignupCommand;

export interface ResetPasswordCommand {
  /** New password */
  password: string;
}

export interface PreAnnotationFileResponse extends AttachmentResponse {
  sample_names: string[];
}

export interface BasicConfigCommand {
  /** Name description: task name */
  name: string;
  /** Description description: task description */
  description?: string;
  /** Tips description: task tips */
  tips?: string;
}

export interface BodyCreateApiV1TasksTaskIdAttachmentsPost {
  /** File */
  file: string;
}

export interface CommonDataResp {
  /** Ok */
  ok: boolean;
}

export interface CreateApiV1TasksTaskIdAttachmentsPostParams {
  task_id: number;
}

export interface CreateApiV1TasksTaskIdSamplesPostParams {
  task_id: number;
}

export interface SampleData {
  id?: number;
  state?: SampleState;
  result: string;
}

export interface CreateSampleCommand {
  /** Data description: sample data, include filename, file url, or result */
  data?: SampleData;
}

export interface CreateSampleResponse {
  /** Ids description: attachment ids */
  ids?: number[];
}

export interface DeleteApiV1TasksTaskIdAttachmentsDeleteParams {
  task_id: number;
}

export interface DeleteApiV1TasksTaskIdDeleteParams {
  task_id: number;
}

export interface DeletePreAnnotationFileParams {
  task_id: number;
  file_id: number;
}

export interface DeleteSampleCommand {
  /** Sample Ids description: attachment file id */
  sample_ids: number[];
}

export interface DownloadAttachmentApiV1TasksAttachmentFilePathGetParams {
  file_path: string;
}

export interface ExportApiV1TasksTaskIdSamplesExportPostParams {
  task_id: number;
  export_type: ExportType;
}

export interface AutoLabelCommand {
  overwrite?: boolean;
  template_id?: number | null;
  prompt?: string | null;
  filter_by_labels?: boolean;
}

export interface AutoLabelResponse {
  status: string;
  task_id: number;
  sample_id: number;
  media_type: MediaType;
  provider: string;
  model?: string | null;
  latency_ms?: number | null;
  pre_annotation_id?: number | null;
  warning_message?: string | null;
}

export interface BatchAutoLabelCommand {
  filter_by_labels?: boolean;
  sample_id?: number;
  detector?: 'yolo' | 'sam3';
  model_id?: number;
  stride?: number;
  labels?: string;
}

export interface AutoLabelJobResponse {
  id: number;
  task_id: number;
  status: 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
  sample_count: number;
  processed_count: number;
  success_count: number;
  failed_count: number;
  error_message?: string | null;
  created_at?: string | null;
}

export interface ExportSampleCommand {
  /** Sample Ids description: sample id */
  sample_ids?: number[];
}

export enum ExportType {
  JSON = 'JSON',
  MASK = 'MASK',
  COCO = 'COCO',
  YOLO = 'YOLO',
  CSV = 'CSV',
  XML = 'XML',
  LABEL_ME = 'LABEL_ME',
  TF_RECORD = 'TF_RECORD',
  PASCAL_VOC = 'PASCAL_VOC',
}

export interface GetApiV1TasksTaskIdGetParams {
  task_id: number;
}

export interface GetApiV1TasksTaskIdSamplesSampleIdGetParams {
  task_id: number;
  sample_id: number;
}

export interface GetPreApiV1TasksTaskIdSamplesSampleIdPreGetParams {
  task_id: number;
  sample_id: number;
}

export interface HTTPValidationError {
  /** Detail */
  detail?: ValidationError[];
}

export interface ListByApiV1TasksGetParams {
  page?: number;
  size?: number;
}

export interface ListByApiV1TasksTaskIdSamplesGetParams {
  task_id: number;
  filename?: string;
  after?: number;
  before?: number;
  page?: number;
  size?: number;
  sort?: string;
  search?: string;
  state?: SampleState;
}

export interface LoginCommand {
  /** Username */
  username: string;
  /** Password */
  password: string;
}

export interface LoginResponse {
  /** Token description: user credential */
  token: string;
}

export interface LogoutResponse {
  /** Msg */
  msg: string;
}

export enum MediaType {
  IMAGE = 'IMAGE',
  VIDEO = 'VIDEO',
  AUDIO = 'AUDIO',
  // TODO: 后续支持
  // POINT_CLOUD = 'POINT_CLOUD',
}

export interface MetaData {
  /** Total */
  total: number;
  /** Page */
  page?: number;
  /** Size */
  size: number;
}

export interface OkRespAttachmentResponse {
  data: AttachmentResponse;
}

export interface OkRespCommonDataResp {
  data: CommonDataResp;
}

export interface OkRespCreateSampleResponse {
  data: CreateSampleResponse;
}

export interface OkRespLoginResponse {
  data: LoginResponse;
}

export interface OkRespUserInfo {
  data: SignupResponse;
}

export interface OkRespLogoutResponse {
  data: LogoutResponse;
}

export interface OkRespSampleResponse {
  data: SampleResponse;
}

export interface OkRespAutoLabelResponse {
  data: AutoLabelResponse;
}

export interface OkRespSignupResponse {
  data: SignupResponse;
}

export interface OkRespTaskResponse {
  data: TaskResponse;
}

export interface OkRespTaskResponseWithStatics {
  data: TaskResponseWithStatics;
}

export interface PatchSampleCommand {
  /** Data description: sample data, include filename, file url, or result */
  data?: SampleData;
  /** Annotated Count description: annotate result count */
  annotated_count?: number;
  /** description: sample file state, must be 'SKIPPED', 'NEW', or None */
  state?: SampleState;
}

export interface SampleResponse {
  /** Id description: annotation id */
  id?: number;
  inner_id: number;
  is_pre_annotated: boolean;

  /** State description: sample file state, NEW is has not start yet, DONE is completed, SKIPPED is skipped */
  state?: SampleState;
  /** Data description: sample data, include filename, file url, or result */
  data?: SampleData;
  file: {
    id: number;
    url: string;
    filename: string;
    thumbnail_url?: string | null;
    stream_url?: string | null;
    storage_backend?: string | null;
  };
  /** Annotated Count description: annotate result count */
  annotated_count?: number;
  /** Created At description: task created at time */
  created_at?: string;
  /** Created By description: task created by */
  created_by?: UserResp;
  /** Updated At description: task updated at time */
  updated_at?: string;
  /** Updated By description: task updated by */
  updated_by?: UserResp;
}

export interface PreAnnotationResponse {
  /** Id description: annotation id */
  id?: number;
  /** Data description: sample data, include filename, file url, or result */
  data?: PreAnnotationType[];
  file?: {
    id: string;
    url: string;
    filename: string;
    thumbnail_url?: string | null;
    stream_url?: string | null;
    storage_backend?: string | null;
  } | null;
  /** Created At description: task created at time */
  created_at?: string;
  /** Created By description: task created by */
  created_by?: UserResp;
  /** Updated At description: task updated at time */
  updated_at?: string;
  /** Updated By description: task updated by */
  updated_by?: UserResp;
}

export interface SampleListResponse {
  meta_data?: MetaData;
  /** Data */
  data: SampleResponse[];
}

export interface AttachmentListResponse {
  meta_data?: MetaData;
  /** Data */
  data: AttachmentResponse[];
}

export interface PreAnnotationListResponse {
  meta_data?: MetaData;
  /** Data */
  data: PreAnnotationResponse[];
}

export interface OkResponse<T> {
  data: T;
}

export interface ListResponseWithMeta<T> {
  meta_data?: MetaData;
  data: T[];
}

export enum SampleState {
  NEW = 'NEW',
  SKIPPED = 'SKIPPED',
  DONE = 'DONE',
}

export interface SignupCommand {
  /** Username */
  username: string;
  email?: string;
  /** Password */
  password: string;
}

export interface SignupResponse {
  /** Id */
  id: number;
  /** Username */
  username: string;
  email?: string | null;
}

export interface TaskResponse {
  /** Id description: task id */
  id?: number;
  /** Name description: task name */
  name?: string;
  /** Description description: task description */
  description?: string;
  /** Tips description: task tips */
  tips?: string;
  /** Config description: task config content */
  config?: string;
  /** Media Type description: task media type: IMAGE, VIDEO, AUDIO */
  media_type?: MediaType;
  /** Status description: task status: DRAFT, IMPORTED, CONFIGURED, INPROGRESS, FINISHED */
  status?: TaskStatus;

  stats: TaskStatics;
  /** Created At description: task created at time */
  created_at?: string;
  /** Created By description: task created at time */
  created_by?: UserResp;
}

export interface TaskResponseWithStatics {
  /** Id description: task id */
  id?: number;
  /** Name description: task name */
  name?: string;
  /** Description description: task description */
  description?: string;
  /** Tips description: task tips */
  tips?: string;
  /** Config description: task config content */
  config?: string;
  /** Media Type description: task media type: IMAGE, VIDEO, AUDIO */
  media_type?: MediaType;
  /** Status description: task status: DRAFT, IMPORTED, CONFIGURED, INPROGRESS, FINISHED */
  status?: TaskStatus;
  /** Created At description: task created at time */
  created_at?: string;
  /** Created By description: task created at time */
  created_by?: UserResp;
  updaters?: UserResp[];
  stats?: TaskStatics;
}

export enum TaskStatus {
  DRAFT = 'DRAFT',
  IMPORTED = 'IMPORTED',
  CONFIGURED = 'CONFIGURED',
  INPROGRESS = 'INPROGRESS',
  FINISHED = 'FINISHED',
}

export interface TaskListResponseWithStatics {
  meta_data?: MetaData;
  /** Data */
  data: TaskResponseWithStatics[];
}

export interface TaskStatics {
  /** New description: count for task data have not labeled yet */
  new?: number;
  /** Done description: count for task data already labeled */
  done?: number;
  /** Skipped description: count for task data skipped */
  skipped?: number;
}

export interface UpdateApiV1TasksTaskIdPatchParams {
  task_id: number;
}

export interface UpdateApiV1TasksTaskIdSamplesSampleIdPatchParams {
  task_id: number;
  sample_id: number;
}

export interface UpdateCommand {
  /** Name description: task name */
  name?: string;
  /** Description description: task description */
  description?: string;
  /** Tips description: task tips */
  tips?: string;
  /** description: task config content */
  media_type?: MediaType;
  /** Config description: task config content */
  config?: string;
}

export interface UserResp {
  /** Id */
  id?: number;
  /** Username */
  username?: string;
}

export interface ValidationError {
  /** Location */
  loc: any[];
  /** Message */
  msg: string;
  /** Error Type */
  type: string;
}

interface TextTool {
  /**
   * 唯一标识
   */
  id?: string;
  /**
   * 文本类型: text（文本）
   */
  type?: 'text';
  /**
   * 文本内容
   */
  value?: Record<string, string>;
}

interface TagTool {
  /**
   * 唯一标识
   */
  id?: string;
  type?: 'tag';
  value?: Record<string, string[]>;
}

// Frame number, normalized x/y/width/height and confidence.
export type VideoBox = [number, number, number, number, number, number];

export interface VideoObjects {
  toolName: 'videoObjectTool';
  model_id?: number;
  fps: number;
  stride: number;
  result: { id: number; label: string; attributes?: Attribute; note?: string; boxes: VideoBox[] }[];
}

export interface ParsedResult {
  videoObjectTool?: VideoObjects;
  pointTool?: PointResult;
  rectTool?: RectResult;
  polygonTool?: PolygonResult;
  lineTool?: LineResult;
  cuboidTool?: CuboidResult;
  videoSegmentTool?: VideoSegmentResult;
  videoFrameTool?: VideoFrameResult;
  audioSegmentTool?: AudioSegmentResult;
  audioFrameTool?: AudioFrameResult;
  textTool?: TextResult;
  tagTool?: TagResult;
}

export interface PointResult {
  toolName?: 'pointTool';
  result?: PointTool[];
}

export interface RectResult {
  toolName?: 'rectTool';
  result?: RectTool[];
}

export interface PolygonResult {
  toolName?: 'polygonTool';
  result?: PolygonTool[];
}

export interface LineResult {
  toolName?: 'lineTool';
  result?: GeneratedSchemaForRoot[];
}

export interface CuboidResult {
  toolName?: 'cuboidTool';
  result?: CuboidTool[];
}

export interface VideoSegmentResult {
  toolName?: 'videoSegmentTool';
  result?: SegmentTool[];
}

export interface VideoFrameResult {
  toolName?: 'videoFrameTool';
  result?: FrameTool[];
}

export interface AudioSegmentResult {
  toolName?: 'audioSegmentTool';
  result?: SegmentTool[];
}

export interface AudioFrameResult {
  toolName?: 'audioFrameTool';
  result?: FrameTool[];
}

export interface TextResult {
  toolName?: 'textTool';
  result?: TextTool[];
}

export interface TagResult {
  toolName?: 'tagTool';
  result?: TagTool[];
}

export interface PreAnnotationType {
  /**
   * The name of the sample file.
   */
  sample_name: string;
  config: {
    pointTool?: ILabel[];
    rectTool?: ILabel[];
    polygonTool?: ILabel[];
    lineTool?: ILabel[];
    cuboidTool?: ILabel[];
    videoSegmentTool?: ILabel[];
    videoFrameTool?: ILabel[];
    audioSegmentTool?: ILabel[];
    audioFrameTool?: ILabel[];
    textTool?: TextAttribute[];
    tagTool?: EnumerableAttribute[];
  };
  meta_data?: {
    width?: number;
    height?: number;
    rotate?: number;
    duration?: number;
  };
  annotations: {
    pointTool?: PointResult;
    rectTool?: RectResult;
    polygonTool?: PolygonResult;
    lineTool?: LineResult;
    cuboidTool?: CuboidResult;
    videoSegmentTool?: VideoSegmentResult;
    videoFrameTool?: VideoFrameResult;
    audioSegmentTool?: AudioSegmentResult;
    audioFrameTool?: AudioFrameResult;
    textTool?: TextResult;
    tagTool?: TagResult;
  };
}

interface PointTool {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * x坐标
   */
  x: number;
  /**
   * y坐标
   */
  y: number;
  /**
   * 是否可见
   */
  visible?: boolean;
  attributes?: Attribute;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
}
/**
 * 类别属性，键值对
 */
export type Attribute = Record<string, string | string[]>;
export interface RectTool {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * 拉框左上角x坐标
   */
  x: number;
  /**
   * 拉框左上角y坐标
   */
  y: number;
  /**
   * 拉框宽度
   */
  width: number;
  /**
   * 拉框高度
   */
  height: number;
  /**
   * 是否可见
   */
  visible?: boolean;
  attributes?: Attribute;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
}
export interface PolygonTool {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * 线条类型: line（直线），spline（曲线）
   */
  lineType: 'line' | 'spline';
  /**
   * 控制点列表
   */
  controlPoints?: Point[];
  /**
   * 线条点列表
   */
  points: Point[];
  /**
   * 是否可见
   */
  visible?: boolean;
  attributes?: Attribute;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
}
export interface Point {
  /**
   * x坐标
   */
  x: number;
  /**
   * y坐标
   */
  y: number;
}
export interface GeneratedSchemaForRoot {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * 线条类型: line（直线），spline（曲线）
   */
  lineType: 'line' | 'spline';
  /**
   * 控制点列表
   */
  controlPoints?: Point[];
  /**
   * 线条点列表
   */
  points: Point[];
  /**
   * 是否可见
   */
  visible?: boolean;
  attributes?: Attribute;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
}
export interface CuboidTool {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * 正面方向: front（前面），back（后面），left（左侧面），right（右侧面）
   */
  direction: string;
  /**
   * 正面四个点坐标
   */
  front: {
    /**
     * 左上角坐标
     */
    tl: {
      x: number;
      y: number;
    };
    /**
     * 右上角坐标
     */
    tr: {
      x: number;
      y: number;
    };
    /**
     * 右下角坐标
     */
    br: {
      x: number;
      y: number;
    };
    /**
     * 左下角坐标
     */
    bl: {
      x: number;
      y: number;
    };
  };
  /**
   * 背面四个点坐标
   */
  back: {
    /**
     * 左上角坐标
     */
    tl: {
      x: number;
      y: number;
    };
    /**
     * 右上角坐标
     */
    tr: {
      x: number;
      y: number;
    };
    /**
     * 右下角坐标
     */
    br: {
      x: number;
      y: number;
    };
    /**
     * 左下角坐标
     */
    bl: {
      x: number;
      y: number;
    };
  };
  /**
   * 是否可见
   */
  visible?: boolean;
  attributes?: Attribute;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
}
export interface SegmentTool {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * 时间点
   */
  time?: number;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
  attributes?: Attribute;
}
export interface FrameTool {
  /**
   * 唯一标识
   */
  id: string;
  /**
   * 时间点
   */
  time?: number;
  /**
   * 标注顺序
   */
  order: number;
  /**
   * 标注类别
   */
  label: string;
  attributes?: Attribute;
}

// ── Data Source (S3) ────────────────────────────────────────────────

export interface DataSourceResponse {
  id: number;
  name: string;
  type: string;
  endpoint?: string;
  region?: string;
  bucket: string;
  prefix?: string;
  path_style?: boolean;
  use_ssl?: boolean;
  presign_expire_secs?: number;
  created_by?: number;
  created_at?: string;
  updated_at?: string;
}

export interface CreateDataSourceCommand {
  name: string;
  type?: string;
  endpoint?: string;
  region?: string;
  bucket: string;
  prefix?: string;
  access_key_id: string;
  secret_access_key: string;
  path_style?: boolean;
  use_ssl?: boolean;
  presign_expire_secs?: number;
}

export interface UpdateDataSourceCommand {
  name?: string;
  endpoint?: string;
  region?: string;
  bucket?: string;
  prefix?: string;
  access_key_id?: string;
  secret_access_key?: string;
  path_style?: boolean;
  use_ssl?: boolean;
  presign_expire_secs?: number;
}

export interface ListDataSourcesParams {
  page?: number;
  size?: number;
}

export interface DataSourceListResponse {
  meta_data?: MetaData;
  data: DataSourceResponse[];
}

export interface S3ObjectItem {
  key: string;
  size: number;
  last_modified?: string | null;
}

export interface S3ObjectListResponse {
  objects: S3ObjectItem[];
  next_page_token?: string | null;
  truncated: boolean;
}

export interface ListS3ObjectsParams {
  ds_id: number;
  prefix?: string;
  extension?: string;
  page_token?: string | null;
  size?: number;
}

export interface ImportS3SamplesCommand {
  data_source_id: number;
  object_keys?: string[];
  prefix?: string;
  extension?: string;
}

// ── YOLO Model Management ──────────────────────────────────────────

export interface YoloModelResponse {
  id?: number | null;
  name?: string | null;
  filename?: string | null;
  format?: string | null;
  /** File size in bytes */
  size?: number | null;
  description?: string | null;
  url?: string | null;
  /** local or s3 */
  storage_backend?: string | null;
  created_by?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ListYoloModelsParams {
  page?: number;
  size?: number;
}

export interface YoloModelListResponse {
  meta_data?: MetaData;
  data: YoloModelResponse[];
}

export interface OkRespYoloModelResponse {
  data: YoloModelResponse;
}

/** Partial update; omitted fields are left unchanged, description supports Markdown. */
export interface UpdateYoloModelCommand {
  name?: string | null;
  description?: string | null;
}

export interface ModelDetection {
  class_id: number;
  label: string;
  confidence: number;
  /** [x1, y1, x2, y2] in image pixels. */
  bbox: number[];
  polygon?: number[][] | null;
}

/** One-image inference result of a library model. */
export interface ModelValidationResponse {
  model_id: number;
  model: string;
  width: number;
  height: number;
  conf: number;
  task: string;
  detections: ModelDetection[];
  elapsed_ms: number;
}

export interface OkRespModelValidationResponse {
  data: ModelValidationResponse;
}

export type TrainJobStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export type TrainTaskMode = 'detect' | 'segment';

/** Request to train a YOLO model on the completed samples of a task. */
export interface CreateTrainJobCommand {
  /** Defaults to the task name. */
  name?: string | null;
  /** Library model to start from; must be a .pt file. Omit for official pretrained weights. */
  base_model_id?: number | null;
  /** Base model name, e.g. yolo11n, yolov8s */
  model?: string;
  epochs?: number;
  imgsz?: number;
  batch?: number;
  /** Early stopping patience, 0 disables. */
  patience?: number;
  /** Share of samples held out for validation. */
  val_ratio?: number | null;
}

export interface TrainJobResponse {
  id: number;
  task_id: number;
  /** Name of the task; only filled in by the cross-task listing. */
  task_name?: string | null;
  name: string;
  base_model_id: number | null;
  task_mode: TrainTaskMode;
  status: TrainJobStatus;
  /** Hyper-parameters sent to the training service. */
  params?: Record<string, unknown>;
  /** Class names in class-id order. */
  classes?: string[];
  sample_count: number;
  train_count: number;
  val_count: number;
  epoch: number;
  total_epochs: number;
  /** 0-100 */
  progress: number;
  /** Latest metrics reported by the training service. */
  metrics?: Record<string, number | null>;
  history?: Record<string, number | null>[];
  log_tail?: string | null;
  /** Local time when the training service started training. */
  started_at?: string | null;
  /** Local time when the job reached a terminal state. */
  finished_at?: string | null;
  /** Seconds between started_at and finished_at (or now, while still running). */
  elapsed_seconds?: number | null;
  /** Library model created from the trained weights. */
  output_model_id: number | null;
  error_message?: string | null;
  created_by?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface OkRespTrainJobResponse {
  data: TrainJobResponse;
}

export interface OkRespListTrainJobResponse {
  data: TrainJobResponse[];
}
