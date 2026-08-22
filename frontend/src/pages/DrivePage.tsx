import { useCallback, useEffect, useState } from 'react'
import type { DragEvent } from 'react'
import { useAuth } from '../context/AuthContext'
import * as drive from '../api/drive'
import { uploadFileChunked } from '../hooks/useChunkedUpload'
import { NewFolderModal } from '../components/NewFolderModal'
import { UploadPanel } from '../components/UploadPanel'
import type { FileItem, FolderContents, FolderItem, UploadTask } from '../types'
import { formatBytes, formatDate } from '../utils/format'

interface Crumb {
  id: string | null
  name: string
}

export function DrivePage() {
  const { user, signOut, refreshUser } = useAuth()
  const [crumbs, setCrumbs] = useState<Crumb[]>([{ id: null, name: 'Meu Drive' }])
  const [contents, setContents] = useState<FolderContents | null>(null)
  const [loading, setLoading] = useState(true)
  const [showNewFolder, setShowNewFolder] = useState(false)
  const [uploadTasks, setUploadTasks] = useState<UploadTask[]>([])
  const [dragOver, setDragOver] = useState(false)

  const currentFolderId = crumbs[crumbs.length - 1].id

  const loadContents = useCallback(async (folderId: string | null) => {
    setLoading(true)
    const data = folderId ? await drive.listFolderContents(folderId) : await drive.listRootContents()
    setContents(data)
    setLoading(false)
  }, [])

  useEffect(() => {
    loadContents(currentFolderId)
  }, [currentFolderId, loadContents])

  function openFolder(folder: FolderItem) {
    setCrumbs((prev) => [...prev, { id: folder.id, name: folder.name }])
  }

  function goToCrumb(index: number) {
    setCrumbs((prev) => prev.slice(0, index + 1))
  }

  async function handleCreateFolder(name: string) {
    await drive.createFolder(name, currentFolderId)
    setShowNewFolder(false)
    await loadContents(currentFolderId)
  }

  async function handleDeleteFolder(folder: FolderItem) {
    if (!confirm(`Excluir "${folder.name}" e todo o seu conteúdo definitivamente?`)) return
    await drive.deleteFolderPermanently(folder.id)
    await loadContents(currentFolderId)
    await refreshUser()
  }

  async function handleDeleteFile(file: FileItem) {
    if (!confirm(`Excluir "${file.name}" definitivamente?`)) return
    await drive.deleteFilePermanently(file.id)
    await loadContents(currentFolderId)
    await refreshUser()
  }

  async function handleDownload(file: FileItem) {
    const { url } = await drive.getDownloadUrl(file.id)
    window.open(url, '_blank')
  }

  function startUploads(files: File[]) {
    for (const file of files) {
      const taskId = crypto.randomUUID()
      setUploadTasks((prev) => [
        ...prev,
        { id: taskId, name: file.name, size_bytes: file.size, uploaded_bytes: 0, phase: 'uploading' },
      ])

      const handle = uploadFileChunked(file, currentFolderId, (uploaded) => {
        setUploadTasks((prev) =>
          prev.map((t) => (t.id === taskId ? { ...t, uploaded_bytes: uploaded } : t)),
        )
      })

      handle.promise
        .then(() => {
          setUploadTasks((prev) =>
            prev.map((t) => (t.id === taskId ? { ...t, phase: 'done' } : t)),
          )
          loadContents(currentFolderId)
          refreshUser()
        })
        .catch((error: Error) => {
          setUploadTasks((prev) =>
            prev.map((t) => (t.id === taskId ? { ...t, phase: 'error', error: error.message } : t)),
          )
        })
    }
  }

  function handleFileInput(event: React.ChangeEvent<HTMLInputElement>) {
    if (event.target.files) startUploads(Array.from(event.target.files))
    event.target.value = ''
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault()
    setDragOver(false)
    if (event.dataTransfer.files.length > 0) startUploads(Array.from(event.dataTransfer.files))
  }

  function dismissUploadTask(id: string) {
    setUploadTasks((prev) => prev.filter((t) => t.id !== id))
  }

  const usedPercent = user ? (user.storage_used_bytes / user.storage_quota_bytes) * 100 : 0

  return (
    <div className="drive-page">
      <header className="drive-header">
        <h1>Drive</h1>
        <div className="drive-header-user">
          <span>{user?.name}</span>
          <button onClick={signOut}>Sair</button>
        </div>
      </header>

      <div className="drive-body">
        <aside className="drive-sidebar">
          <label className="upload-button">
            Enviar arquivo
            <input type="file" multiple onChange={handleFileInput} hidden />
          </label>
          <button className="new-folder-button" onClick={() => setShowNewFolder(true)}>
            Nova pasta
          </button>
          {user && (
            <div className="storage-meter">
              <div className="storage-meter-bar">
                <div className="storage-meter-fill" style={{ width: `${Math.min(usedPercent, 100)}%` }} />
              </div>
              <span>
                {formatBytes(user.storage_used_bytes)} de {formatBytes(user.storage_quota_bytes)}
              </span>
            </div>
          )}
          <UploadPanel tasks={uploadTasks} onDismiss={dismissUploadTask} />
        </aside>

        <main
          className={`drive-main ${dragOver ? 'drive-main--dragover' : ''}`}
          onDragOver={(e) => {
            e.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
        >
          <nav className="breadcrumbs">
            {crumbs.map((crumb, index) => (
              <span key={crumb.id ?? 'root'}>
                {index > 0 && <span className="breadcrumb-sep">/</span>}
                <button className="breadcrumb-item" onClick={() => goToCrumb(index)}>
                  {crumb.name}
                </button>
              </span>
            ))}
          </nav>

          {loading ? (
            <p className="empty-state">Carregando...</p>
          ) : contents && contents.folders.length === 0 && contents.files.length === 0 ? (
            <p className="empty-state">Pasta vazia. Arraste arquivos aqui para enviar.</p>
          ) : (
            <table className="file-table">
              <thead>
                <tr>
                  <th>Nome</th>
                  <th>Tamanho</th>
                  <th>Modificado</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {contents?.folders.map((folder) => (
                  <tr key={folder.id}>
                    <td>
                      <button className="row-name" onClick={() => openFolder(folder)}>
                        📁 {folder.name}
                      </button>
                    </td>
                    <td>—</td>
                    <td>{formatDate(folder.updated_at)}</td>
                    <td>
                      <button onClick={() => handleDeleteFolder(folder)}>Excluir</button>
                    </td>
                  </tr>
                ))}
                {contents?.files.map((file) => (
                  <tr key={file.id}>
                    <td>
                      <span className="row-name">
                        📄 {file.name}
                        {file.status !== 'completed' && (
                          <em className="file-status"> ({file.status})</em>
                        )}
                      </span>
                    </td>
                    <td>{formatBytes(file.size_bytes)}</td>
                    <td>{formatDate(file.updated_at)}</td>
                    <td>
                      <button onClick={() => handleDownload(file)}>Baixar</button>
                      <button onClick={() => handleDeleteFile(file)}>Excluir</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </main>
      </div>

      {showNewFolder && (
        <NewFolderModal onClose={() => setShowNewFolder(false)} onCreate={handleCreateFolder} />
      )}
    </div>
  )
}
