export interface User {
  id: string
  email: string
  name: string
  storage_quota_bytes: number
  storage_used_bytes: number
}

export interface FolderItem {
  id: string
  name: string
  parent_id: string | null
  path: string
  created_at: string
  updated_at: string
}

export type FileStatus = 'pending' | 'uploading' | 'completed' | 'failed'

export interface FileItem {
  id: string
  name: string
  folder_id: string | null
  size_bytes: number
  mime_type: string
  version: number
  status: FileStatus
  checksum_sha256: string | null
  created_at: string
  updated_at: string
}

export interface FolderContents {
  folders: FolderItem[]
  files: FileItem[]
}

export interface PartUrl {
  part_number: number
  url: string
}

export interface UploadInitResponse {
  file_id: string
  upload_session_id: string
  is_multipart: boolean
  chunk_size_bytes: number
  total_parts: number
  parts: PartUrl[]
  single_upload_url: string | null
  expires_in: number
}

export type UploadPhase = 'uploading' | 'completing' | 'done' | 'error'

export interface UploadTask {
  id: string
  name: string
  size_bytes: number
  uploaded_bytes: number
  phase: UploadPhase
  error?: string
}
