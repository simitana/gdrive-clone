# Agente de sincronização local

Sincroniza pastas locais com o Drive: criar, editar, renomear, mover e excluir arquivos localmente replica no servidor via inotify (`watchdog`), e o que outro cliente muda no servidor é baixado de volta via polling do feed de mudanças (`/sync/changes`). Bidirecional.

## Instalação

```bash
cd sync-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
```

Edite `config.yaml` com suas credenciais e os pares de pasta local/remota:

```yaml
api:
  base_url: http://localhost:8000
  email: voce@example.com
  password: sua-senha

poll_interval_seconds: 5

folders:
  - local: ~/DriveSync
    remote: /
  - local: ~/Projetos/relatorios
    remote: projetos/relatorios
```

`remote` é um caminho por nome (criado automaticamente se não existir, incluindo pastas intermediárias). `remote: /` sincroniza com a raiz do Drive.

## Rodando

```bash
python -m sync_agent.main --config config.yaml
```

Na primeira execução ele reconcilia o estado (compara pasta local com a remota e resolve as diferenças) e depois fica rodando: inotify cuida das mudanças locais em tempo real, e uma thread separada consulta o servidor a cada `poll_interval_seconds` por mudanças remotas.

`Ctrl+C` encerra de forma limpa.

## Como funciona

- **Local → remoto**: cada mudança de arquivo (criar/editar/apagar/renomear/mover) é debounced por ~0.8s (evita reagir a escritas parciais) e replicada usando os mesmos endpoints de upload em chunks/URL assinada que o front web usa — o conteúdo vai direto para o MinIO, não passa pelo processo do agente além de ler o arquivo local.
- **Remoto → local**: o agente guarda um cursor (`GET /sync/changes?cursor=N`) e aplica cada evento (criado/atualizado/renomeado/movido/excluído) no sistema de arquivos local.
- **Estado**: um SQLite local (`state_db_path`) guarda o mapeamento `caminho local <-> id remoto` e o checksum/versão da última sincronização, usado tanto para reconciliação quanto para decidir se um evento remoto já foi aplicado (evita "ecoar" de volta a própria mudança que acabamos de subir).
- **Edição de arquivo existente**: reenvia o conteúdo usando o mesmo `file_id` (endpoint de upload em modo atualização), o que versiona o arquivo no servidor em vez de criar um arquivo novo.

## Limitações conhecidas

- **Conflito**: se o mesmo arquivo for alterado localmente e remotamente antes de sincronizar, quem venceu foi o lado mais recente por `mtime`/`updated_at` (last-write-wins) — não existe cópia de conflito lado a lado como em algumas ferramentas comerciais.
- **Debounce por tempo, não por tamanho estável**: arquivos grandes cuja escrita local tenha uma pausa maior que ~0.8s podem ser enviados parcialmente. Para a maioria dos casos (editor de texto, cópia local) não é um problema.
- **Detecção remota por polling**: não há push em tempo real do servidor; a latência de propagação remoto→local é de até `poll_interval_seconds`.
- Nomes de arquivo/pasta que começam com `.` ou terminam em `~`, `.tmp`, `.swp`, `.part` são ignorados (arquivos temporários de editores).
