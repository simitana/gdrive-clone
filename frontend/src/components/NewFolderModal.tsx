import { useState } from 'react'
import type { FormEvent } from 'react'

interface Props {
  onClose: () => void
  onCreate: (name: string) => Promise<void>
}

export function NewFolderModal({ onClose, onCreate }: Props) {
  const [name, setName] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) return
    setSubmitting(true)
    await onCreate(name.trim())
    setSubmitting(false)
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleSubmit}>
        <h2>Nova pasta</h2>
        <input
          autoFocus
          placeholder="Nome da pasta"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <div className="modal-actions">
          <button type="button" onClick={onClose}>
            Cancelar
          </button>
          <button type="submit" disabled={submitting}>
            Criar
          </button>
        </div>
      </form>
    </div>
  )
}
