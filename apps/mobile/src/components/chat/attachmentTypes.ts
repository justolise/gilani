export const MAX_ATTACHMENTS = 5;

export interface PendingAttachmentItem {
  id: string;
  fileId?: string;
  filename: string;
  contentType?: string;
  sizeBytes?: number;
  url: string;
  previewUrl?: string;
  localUri?: string;
  status: "uploading" | "ready" | "error";
  progress: number;
  error?: string;
}

export function formatFileSize(bytes?: number): string {
  if (!bytes || !Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
