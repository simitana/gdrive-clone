# Drive Clone

Clone do Google Drive: FastAPI (async) + PostgreSQL + MinIO (S3-compatible) + React. Upload feito diretamente do navegador para o MinIO via URLs assinadas, em chunks (multipart), sem o arquivo passar pelo backend.

## Stack

- **Backend**: FastAPI, SQLAlchemy 2.0 async (asyncpg), Alembic, JWT, arq (fila em Redis)
- **Storage de objetos**: MinIO, falado via API S3 (boto3)
- **Banco**: PostgreSQL 16
- **Fila/cache**: Redis
- **Frontend**: React 19 + Vite + TypeScript, react-router

## Como o upload funciona

1. `POST /uploads/init` — o backend cria o registro do arquivo, decide se o upload é single-part (arquivo pequeno) ou multipart (acima de `MULTIPART_THRESHOLD_BYTES`, padrão 8 MiB), abre o multipart upload no MinIO e devolve uma URL assinada por parte (chunk).
2. O **cliente envia os bytes diretamente para o MinIO**, em paralelo (várias partes ao mesmo tempo), sem o back-end intermediar o tráfego de dados.
3. `POST /uploads/{id}/complete` — o cliente envia os ETags de cada parte; o backend fecha o multipart upload no MinIO, confirma o tamanho real (`HEAD`) e credita a cota do usuário.
4. Um worker assíncrono (arq) processa o pós-upload (versionamento, e no futuro: thumbnail, verificação de vírus, indexação de busca).
5. Download segue o mesmo princípio: `GET /files/{id}/download` devolve uma URL assinada; o navegador baixa direto do MinIO.

A API nunca fica no caminho dos bytes — apenas emite/valida URLs assinadas e mantém os metadados. Isso é o que permite a API escalar independente do volume de dados transferido.

## Rodando localmente

```bash
cp .env.example .env
docker compose up -d postgres redis minio minio-init
docker compose run --rm backend alembic upgrade head
docker compose up -d backend worker frontend
```

- Frontend: http://localhost:5173
- API: http://localhost:8000/docs
- Console MinIO: http://localhost:9001 (usuário/senha em `.env`)

## Escalabilidade (1 a 10 milhões de usuários)

O desenho já nasce para escalar horizontalmente, mas alcançar 10M de usuários reais depende também de operação de infraestrutura (não só código). O que este repositório já garante:

- **API stateless**: nenhum estado em memória do processo; qualquer réplica atrás de um load balancer atende qualquer request. Escala horizontal = subir mais réplicas.
- **Dados não passam pela API**: upload e download são diretos cliente↔MinIO via URL assinada. O throughput de dados escala com o storage, não com a API.
- **Pool de conexões assíncrono** (SQLAlchemy async + asyncpg) e todos os índices compostos já começam com `owner_id` como primeira coluna — isso é o que permite migrar depois para particionamento por `owner_id` (hash) ou para Citus/tabelas particionadas do Postgres sem reescrever a camada de aplicação.
- **Trabalho pesado fora do request/response**: um worker separado (arq/Redis) processa pós-upload; a fila desacopla o pico de uploads do tempo de resposta da API.
- **MinIO em modo distribuído/erasure-coded** é o caminho natural para crescer a capacidade de storage sem tocar no código — a aplicação já fala apenas a API S3 (via boto3), então funciona tanto com um único nó MinIO quanto com um cluster.

Próximos passos de infraestrutura para os patamares mais altos de escala (fora do escopo de código de uma aplicação nova):

- PgBouncer (pooling em modo transação) na frente do Postgres, réplicas de leitura para listagens.
- Particionamento/sharding do Postgres por `owner_id` quando o volume de linhas em `files`/`folders` justificar.
- CDN na frente do MinIO para download em escala global.
- Rate limiting por usuário nos endpoints de `uploads/init` para conter abuso.

## Limitações conhecidas (fora do escopo desta primeira versão)

- Sem geração de thumbnails/preview de arquivos.
- Sem edição colaborativa em tempo real.
- Sem índice de busca full-text dedicado (hoje as buscas seriam por `LIKE` no Postgres).
- Sem verificação antivírus no pipeline de upload.
