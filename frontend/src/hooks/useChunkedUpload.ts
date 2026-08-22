import { abortUpload, completeUpload, initUpload, moreUploadParts } from '../api/drive'
import type { FileItem, PartUrl } from '../types'

const MAX_CONCURRENT_PARTS = 4
const PART_URL_BATCH = 50

function xhrUpload(
  url: string,
  blob: Blob,
  onProgress: (loaded: number) => void,
  signal: AbortSignal,
): Promise<string> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', url)

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded)
    }

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.getResponseHeader('ETag') ?? '')
      } else {
        reject(new Error(`upload falhou com status ${xhr.status}`))
      }
    }

    xhr.onerror = () => reject(new Error('erro de rede durante o upload'))
    xhr.onabort = () => reject(new Error('upload cancelado'))

    signal.addEventListener('abort', () => xhr.abort())

    xhr.send(blob)
  })
}

export interface ChunkedUploadHandle {
  promise: Promise<FileItem>
  cancel: () => void
}

export function uploadFileChunked(
  file: File,
  folderId: string | null,
  onProgress: (uploadedBytes: number) => void,
): ChunkedUploadHandle {
  const controller = new AbortController()

  const promise = (async (): Promise<FileItem> => {
    const init = await initUpload(file.name, file.size, file.type || 'application/octet-stream', folderId)
    const progressByPart = new Map<number, number>()

    function reportProgress() {
      let total = 0
      for (const value of progressByPart.values()) total += value
      onProgress(total)
    }

    if (!init.is_multipart) {
      if (!init.single_upload_url) throw new Error('URL de upload ausente')
      await xhrUpload(init.single_upload_url, file, (loaded) => {
        progressByPart.set(1, loaded)
        reportProgress()
      }, controller.signal)
      return completeUpload(init.upload_session_id, [])
    }

    let partUrls = init.parts
    const chunkSize = init.chunk_size_bytes
    const results = new Map<number, string>()
    let nextPartIndex = 0
    const allPartNumbers = Array.from({ length: init.total_parts }, (_, i) => i + 1)

    async function resolvePartUrl(partNumber: number): Promise<string> {
      const existing = partUrls.find((p) => p.part_number === partNumber)
      if (existing) return existing.url
      const batchStart = allPartNumbers.indexOf(partNumber)
      const batch = allPartNumbers.slice(batchStart, batchStart + PART_URL_BATCH)
      const fresh: PartUrl[] = await moreUploadParts(init.upload_session_id, batch)
      partUrls = [...partUrls, ...fresh]
      const found = fresh.find((p) => p.part_number === partNumber)
      if (!found) throw new Error(`não foi possível obter URL para a parte ${partNumber}`)
      return found.url
    }

    async function worker() {
      while (true) {
        if (controller.signal.aborted) throw new Error('upload cancelado')
        const index = nextPartIndex
        nextPartIndex += 1
        if (index >= allPartNumbers.length) return

        const partNumber = allPartNumbers[index]
        const start = index * chunkSize
        const end = Math.min(start + chunkSize, file.size)
        const blob = file.slice(start, end)
        const url = await resolvePartUrl(partNumber)

        const etag = await xhrUpload(url, blob, (loaded) => {
          progressByPart.set(partNumber, loaded)
          reportProgress()
        }, controller.signal)

        results.set(partNumber, etag)
      }
    }

    const workers = Array.from(
      { length: Math.min(MAX_CONCURRENT_PARTS, allPartNumbers.length) },
      () => worker(),
    )
    await Promise.all(workers)

    const parts = allPartNumbers.map((partNumber) => ({
      part_number: partNumber,
      etag: results.get(partNumber) ?? '',
    }))
    return completeUpload(init.upload_session_id, parts)
  })()

  return {
    promise,
    cancel: () => controller.abort(),
  }
}

export async function abortUploadSession(sessionId: string): Promise<void> {
  await abortUpload(sessionId)
}
