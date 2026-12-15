export const formatBytes = (bytes?: number | null): string => {
  if (!bytes || bytes <= 0) {
    return '-';
  }
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / Math.pow(1024, i);
  return `${value.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
};

/** 纯文本截断，用于表格里的快速浏览；完整内容由详情抽屉渲染 */
export const truncate = (text?: string | null, max = 40): string => {
  if (!text) {
    return '-';
  }
  return text.length > max ? `${text.slice(0, max)}…` : text;
};
