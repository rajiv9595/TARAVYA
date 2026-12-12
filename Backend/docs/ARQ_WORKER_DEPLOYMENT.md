# TARAVYA ARQ Worker Deployment

## Architecture

- The FastAPI API and ARQ worker must use the same Redis DSN, database number, and queue.
- The queue name is `arq:queue`; ARQ job payload serialization remains the ARQ default.
- `generate_kundli_pdf_task` and `ingest_knowledge_source_task` use the background-job UUID as
  `_job_id`, so API idempotency and worker execution share the same ledger identifier.
- Worker startup verifies Swiss Ephemeris files, PostgreSQL, and Redis before accepting jobs.
- Worker heartbeat is stored in Redis at `taravya:worker:heartbeat:v1` with a short TTL.
- `GET /health/worker` reports only `up` or `down`; it does not expose credentials or admin actions.

## Redis TLS

Set `REDIS_URL` or `TARAVYA_REDIS_URL` to the complete managed Redis DSN, for example
`rediss://...`. Do not place credentials in Git or this document.

The FastAPI service and worker must point at the same Redis database number. The worker's
`RedisSettings.from_dsn()` conversion supports `rediss://`.

## Minimum Worker Environment

- `PYTHON_VERSION=3.12.6`
- `TARAVYA_ENV=production`
- `DATABASE_URL`
- `REDIS_URL`
- `TARAVYA_JWT_SECRET_KEY`
- `TARAVYA_EPHE_DIR=./ephe`
- `TARAVYA_LOG_LEVEL=INFO`
- `TARAVYA_LOG_JSON=true`

Knowledge ingestion additionally requires `GEMINI_API_KEY` or the configured
`TARAVYA_FALLBACK_LLM_*` variables.

## Render Configuration

`render.yaml` includes a proposed `taravya-worker` background service. It is configuration only:
do not apply a blueprint or start a worker until a separate worker service is explicitly approved.

Recommended command:

```text
uv run arq src.workers.worker.WorkerSettings
```

Use the same Supabase `DATABASE_URL` and external Redis `REDIS_URL` as the web service.

## Artifact Storage Risk

Generated Kundli PDFs currently use `LocalArtifactStorage`. Render web and worker instances have
separate local filesystems, so a worker that writes `/artifacts` on its own instance cannot make
that file available to the web instance.

Do not use Render local disk as a cross-service shared PDF store unless the Render storage topology
guarantees both services can read it. This remains a release blocker for reliable report downloads.

### Preferred Supabase Storage Migration

1. Create a private Supabase Storage bucket, for example `taravya-artifacts`, with no public access.
2. Add explicit configuration names: `TARAVYA_ARTIFACT_STORE=supabase`,
   `TARAVYA_SUPABASE_URL`, `TARAVYA_SUPABASE_SERVICE_ROLE_KEY`, and
   `TARAVYA_ARTIFACT_BUCKET=taravya-artifacts`.
   Keep the service-role key server-side only; never add it to `EXPO_PUBLIC_*`, Frontend, or Git.
3. Implement `SupabaseArtifactStorage` behind the existing `ArtifactStorage` protocol. It must support
   atomic-enough upload, read, exists, delete, and private signed download operations.
4. Initialize the same storage implementation in both the FastAPI app and ARQ worker using the same
   bucket and server-only credentials.
5. Keep the report download API authenticated and owner-scoped. Generate short-lived signed URLs or
   proxy bytes through the existing FastAPI endpoint; do not make the bucket public.
6. Migrate with dual-write: retain local writes during rollout, write each new PDF to object storage,
   and backfill or lazy-migrate existing jobs before removing local read fallback.
7. Store only the object key and SHA-256 metadata in `background_jobs.result_metadata`; do not store
   PDF bytes in PostgreSQL.

S3/R2 remains a valid alternative, but Supabase Storage is preferred because the repository already
uses Supabase PostgreSQL and the private bucket can be governed alongside the existing backend.

## Resource Guidance

- Start with a worker instance having at least 1 GB RAM and one CPU.
- PDF and ephemeris tasks are CPU/memory heavier than Redis cron jobs.
- Ingestion PDF/text jobs may need the 900-second dedicated timeout.
- Use one worker initially, then scale only after queue-depth and job-duration metrics are reviewed.
- Supabase and managed Redis connection limits should include both web and worker pools.
