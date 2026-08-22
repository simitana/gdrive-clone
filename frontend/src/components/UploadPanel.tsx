import type { UploadTask } from '../types'
import { formatBytes } from '../utils/format'

interface Props {
  tasks: UploadTask[]
  onDismiss: (id: string) => void
}

export function UploadPanel({ tasks, onDismiss }: Props) {
  if (tasks.length === 0) return null

  return (
    <div className="upload-panel">
      <h3>Uploads</h3>
      <ul>
        {tasks.map((task) => {
          const percent = task.size_bytes > 0 ? (task.uploaded_bytes / task.size_bytes) * 100 : 0
          return (
            <li key={task.id} className={`upload-task upload-task--${task.phase}`}>
              <div className="upload-task-header">
                <span className="upload-task-name">{task.name}</span>
                {(task.phase === 'done' || task.phase === 'error') && (
                  <button className="upload-task-dismiss" onClick={() => onDismiss(task.id)}>
                    ×
                  </button>
                )}
              </div>
              <div className="upload-task-bar">
                <div className="upload-task-bar-fill" style={{ width: `${percent}%` }} />
              </div>
              <div className="upload-task-footer">
                {task.phase === 'error' ? (
                  <span>{task.error}</span>
                ) : task.phase === 'done' ? (
                  <span>concluído</span>
                ) : task.phase === 'completing' ? (
                  <span>finalizando...</span>
                ) : (
                  <span>
                    {formatBytes(task.uploaded_bytes)} / {formatBytes(task.size_bytes)}
                  </span>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
