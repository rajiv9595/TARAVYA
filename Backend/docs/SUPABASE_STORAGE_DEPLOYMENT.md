# Supabase Storage Deployment

## Configuration

Set these variables only in server-side Render environment settings or local
`Backend/.env` for development:

- `TARAVYA_ARTIFACT_STORE=local|supabase`
- `TARAVYA_SUPABASE_URL=https://<project-ref>.supabase.co`
- `TARAVYA_SUPABASE_SERVICE_ROLE_KEY=<server-only secret>` or
  `TARAVYA_SUPABASE_SECRET_KEY=<server-only secret>`
- `TARAVYA_ARTIFACT_BUCKET=taravya-artifacts`
- `TARAVYA_SUPABASE_STORAGE_TIMEOUT_SECONDS=10.0`
- `TARAVYA_SUPABASE_STORAGE_MAX_RETRIES=3`
- `TARAVYA_ARTIFACT_MAX_PDF_BYTES=10485760`
- `TARAVYA_SUPABASE_SIGNED_URL_TTL_SECONDS=300`

Use a server-side Supabase secret credential, never a browser publishable key.
The legacy `service_role` key remains supported through
`TARAVYA_SUPABASE_SERVICE_ROLE_KEY`; newer server deployments may use the
secret key variable above.

## Bucket Security

The `taravya-artifacts` bucket must remain private. Configure:

- Public bucket: disabled
- MIME: `application/pdf`
- Maximum object size: 10 MB
- Server-side uploads authenticated with the service credential
- No public Storage API exposed by Frontend or Mobile

Do not commit the service credential or place it in `EXPO_PUBLIC_*`.

## Storage Keys

PDF objects use server-generated keys based on internal IDs:

`kundli/<profile_id>/<background_job_id>.pdf`

The key is derived from internal UUIDs, not user-supplied filenames. Keys are
normalized and reject traversal, absolute paths, control characters, and
oversized payloads.

## FastAPI Integration

FastAPI obtains `ArtifactStorage` through `create_artifact_storage(settings)`.
Report ownership is checked in `JobService` with `owner_user_id` before object
retrieval. The authenticated download endpoint streams bytes through FastAPI;
the private bucket is not made public.

Existing local `storage_key` database metadata remains valid for local
development. If a production report was created by local filesystem storage,
its bytes must be copied to Supabase separately before changing production
configuration.

## ARQ Worker Integration

The ARQ worker obtains the same storage factory. It must receive the same
`TARAVYA_ARTIFACT_STORE`, Supabase URL, server credential, bucket, and limits.
The worker uploads `kundli/<profile>/<job>.pdf`; FastAPI reads the same key.

Worker startup should fail if production/staging Supabase configuration is
missing or invalid.

## Local Development

Local storage remains the default when `TARAVYA_ARTIFACT_STORE` is omitted.
This preserves existing Render startup behavior during rollout. Local storage is
temporary and is not safe for independently deployed web and worker instances.
Set `TARAVYA_ARTIFACT_STORE=supabase` explicitly to enable shared Storage; once
explicitly selected, missing Supabase URL, credential, or bucket settings fail
startup rather than silently falling back.

Use:

```text
TARAVYA_ARTIFACT_STORE=local
TARAVYA_ARTIFACTS_DIR=./artifacts
```

No Supabase credential is required for local development.

## Deployment

1. Confirm the private bucket exists and has PDF MIME/10 MB limits.
2. Add server-only Supabase variables to Render web and worker environments.
3. Set `TARAVYA_ARTIFACT_STORE=supabase` on both server services.
4. Deploy the web service and worker with matching bucket configuration.
5. Upload one test PDF and verify the authenticated owner can download it.
6. Verify another user receives 404 and missing objects return 404.

Do not expose or rotate credentials in this repository.

## Rollback

If Supabase Storage becomes unavailable:

1. Keep existing Supabase objects untouched.
2. Set web/worker configuration back to `TARAVYA_ARTIFACT_STORE=local` only
   when each service can access a compatible local artifact volume.
3. Do not delete database `storage_key` metadata.
4. Investigate retryable 408/429/5xx failures and credential 401/403 errors.

## Existing Report Compatibility

There is no automatic migration or database rewrite. Existing reports retain
their `result_metadata.storage_key`. No migration claim should be made unless
the original local PDF bytes were actually copied to Supabase under the same
server-generated key. A missing object returns `ARTIFACT_NOT_FOUND`.

## Operational Risks

- Service credentials have privileged Storage access and must be rotated if
  exposed.
- Supabase availability is now part of PDF upload/download readiness.
- Eventual removal of old local files must be delayed until report ownership
  and object existence are confirmed.
- Signed URLs, if used, must remain short-lived and private.

## PR #3 ARQ Integration Boundary

PR #3 introduces standalone worker startup, Redis/heartbeat lifecycle, and worker
resource cleanup. It does not include this storage implementation. When PR #3
and this PR are both approved, integrate them without merging PR #3 automatically:

1. Preserve the ARQ worker startup context in PR #3.
2. Replace worker local `LocalArtifactStorage` initialization with
   `create_artifact_storage(settings)`.
3. Initialize the same artifact implementation in FastAPI lifespan.
4. Add `await artifact_storage.close()` to worker shutdown and web lifespan cleanup.
5. Set identical Supabase Storage variables on the web and worker services.
6. Keep the worker heartbeat and queue configuration independent of Storage.
7. Do not use separate buckets or separate credential names for web and worker.

## API Compatibility Evidence

- Upload: https://supabase.com/docs/reference/javascript/storage-from-upload
- Download: https://supabase.com/docs/reference/javascript/storage-from-download
- Existence: https://supabase.com/docs/reference/javascript/storage-from-exists
- Delete: https://supabase.com/docs/reference/javascript/storage-from-remove
- Signed URL: https://supabase.com/docs/reference/javascript/storage-from-createSignedUrl
- Official storage-js HTTP implementation:
  https://raw.githubusercontent.com/supabase/storage-js/master/src/packages/StorageFileApi.ts
