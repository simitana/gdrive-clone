import { apiFetch } from './client'
import type { FileItem, FolderContents, FolderItem, PartUrl, UploadInitResponse } from '../types'

export function listRootContents(): Promise<FolderContents> {
  return apiFetch<FolderContents>('/folders/root/contents')
}

export function listFolderContents(folderId: string): Promise<FolderContents> {
  return apiFetch<FolderContents>(`/folders/${folderId}/contents`)
}

export function createFolder(name: string, parentId: string | null): Promise<FolderItem> {
  return apiFetch<FolderItem>('/folders', {
    method: 'POST',
    body: JSON.stringify({ name, parent_id: parentId }),
  })
}

export function renameFolder(folderId: string, name: string): Promise<FolderItem> {
  return apiFetch<FolderItem>(`/folders/${folderId}`, {
    method: 'PATCH',
    body: JSON.stringify({ name }),
  })
}

export function trashFolder(folderId: string): Promise<void> {
  return apiFetch<void>(`/folders/${folderId}`, { method: 'DELETE' })
}

export function deleteFolderPermanently(folderId: string): Promise<void> {
  return apiFetch<void>(`/folders/${folderId}/permanent`, { method: 'DELETE' })
}

export function renameFile(fileId: string, name: string): Promise<FileItem> {
  return apiFetch<FileItem>(`/files/${fileId}`, {
    method: 'PATCH',
    body: JSON.stringify({ name }),
  })
}

export function trashFile(fileId: string): Promise<void> {
  return apiFetch<void>(`/files/${fileId}`, { method: 'DELETE' })
}

export function deleteFilePermanently(fileId: string): Promise<void> {
  return apiFetch<void>(`/files/${fileId}/permanent`, { method: 'DELETE' })
}

export function getDownloadUrl(fileId: string): Promise<{ url: string; expires_in: number }> {
  return apiFetch(`/files/${fileId}/download`)
}

export function initUpload(
  name: string,
  sizeBytes: number,
  mimeType: string,
  folderId: string | null,
): Promise<UploadInitResponse> {
  return apiFetch<UploadInitResponse>('/uploads/init', {
    method: 'POST',
    body: JSON.stringify({
      name,
      size_bytes: sizeBytes,
      mime_type: mimeType,
      folder_id: folderId,
    }),
  })
}

export function moreUploadParts(sessionId: string, partNumbers: number[]): Promise<PartUrl[]> {
  return apiFetch<PartUrl[]>(`/uploads/${sessionId}/parts`, {
    method: 'POST',
    body: JSON.stringify({ part_numbers: partNumbers }),
  })
}

export function completeUpload(
  sessionId: string,
  parts: { part_number: number; etag: string }[],
): Promise<FileItem> {
  return apiFetch<FileItem>(`/uploads/${sessionId}/complete`, {
    method: 'POST',
    body: JSON.stringify({ parts }),
  })
}

export function abortUpload(sessionId: string): Promise<void> {
  return apiFetch<void>(`/uploads/${sessionId}/abort`, { method: 'POST' })
}
