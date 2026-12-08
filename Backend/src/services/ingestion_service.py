"""Developer Knowledge Vault CRUD, PDF text extraction, chunking, and async rule ingestion."""

from __future__ import annotations

import asyncio
import hashlib
import io
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from src.integrations.gemini_client import (
    EmbeddingProvider,
    ExtractedRuleCandidate,
    RuleExtractor,
)
from src.models.ai_knowledge import (
    ASTRO_DOMAINS,
    ASTRO_SYSTEMS,
    RULE_STATUSES,
    AstrologicalRule,
    IngestionJob,
)
from src.repositories.rag_repo import AstrologicalRuleRepository, IngestionJobRepository
from src.services.rag_service import format_rule_for_embedding

MAX_PDF_UPLOAD_BYTES: Final[int] = 10 * 1024 * 1024
MAX_PDF_PAGES: Final[int] = 150
MAX_RAW_TEXT_CHARS: Final[int] = 500_000
CHUNK_TARGET_CHARS: Final[int] = 7000
CHUNK_OVERLAP_CHARS: Final[int] = 350
EXTRACTION_CHUNK_CONCURRENCY: Final[int] = 2


def sanitize_extracted_text(raw: str) -> str:
    """Remove null bytes and normalize line endings while preserving paragraph breaks."""
    no_null = raw.replace("\x00", "")
    normalized = no_null.replace("\r\n", "\n").replace("\r", "\n")
    collapsed = re.sub(r"\n{3,}", "\n\n", normalized)
    return collapsed.strip()


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> tuple[str, int]:
    """Validate PDF bounds (<= 10 MB, <= 150 pages) and extract sanitized text."""
    if not pdf_bytes:
        raise ValidationDomainError("Uploaded PDF file is empty.", code="EMPTY_PDF_UPLOAD")
    if len(pdf_bytes) > MAX_PDF_UPLOAD_BYTES:
        raise ValidationDomainError(
            f"PDF exceeds maximum allowed size of {MAX_PDF_UPLOAD_BYTES // (1024 * 1024)} MB.",
            code="PDF_TOO_LARGE",
            details={"max_bytes": MAX_PDF_UPLOAD_BYTES, "actual_bytes": len(pdf_bytes)},
        )

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)
    except PdfReadError as exc:
        raise ValidationDomainError(
            "Uploaded file could not be parsed as a valid PDF.",
            code="INVALID_PDF_FILE",
        ) from exc
    except Exception as exc:
        raise ValidationDomainError(
            "Unable to open uploaded PDF document.",
            code="INVALID_PDF_FILE",
        ) from exc

    if reader.is_encrypted:
        try:
            decrypt_ok = reader.decrypt("")
        except Exception as exc:
            raise ValidationDomainError(
                "Encrypted PDFs are not supported without unlocking first.",
                code="ENCRYPTED_PDF_UNSUPPORTED",
            ) from exc
        if decrypt_ok == 0:
            raise ValidationDomainError(
                "Password-protected PDFs cannot be ingested.",
                code="ENCRYPTED_PDF_UNSUPPORTED",
            )

    page_count = len(reader.pages)
    if page_count == 0:
        raise ValidationDomainError("Uploaded PDF contains no pages.", code="EMPTY_PDF_PAGES")
    if page_count > MAX_PDF_PAGES:
        raise ValidationDomainError(
            f"PDF exceeds maximum supported page count of {MAX_PDF_PAGES} pages.",
            code="PDF_PAGE_LIMIT_EXCEEDED",
            details={"max_pages": MAX_PDF_PAGES, "actual_pages": page_count},
        )

    extracted_pages: list[str] = []
    for page_idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        cleaned = sanitize_extracted_text(text)
        if cleaned:
            extracted_pages.append(f"[Page {page_idx}]\n{cleaned}")

    combined = sanitize_extracted_text("\n\n".join(extracted_pages))
    if not combined:
        raise ValidationDomainError(
            "No extractable text found in PDF (scanned image-only PDFs require OCR first).",
            code="PDF_NO_EXTRACTABLE_TEXT",
        )
    if len(combined) > MAX_RAW_TEXT_CHARS:
        combined = combined[:MAX_RAW_TEXT_CHARS].strip()

    return combined, page_count


def chunk_source_text(
    text: str,
    *,
    chunk_size: int = CHUNK_TARGET_CHARS,
    overlap: int = CHUNK_OVERLAP_CHARS,
) -> list[str]:
    """Split sanitized prose into overlapping chunks along paragraph boundaries."""
    cleaned = sanitize_extracted_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for para in paragraphs:
        # Handle unusually dense single paragraphs cleanly without infinite splits.
        if len(para) > chunk_size:
            if current_parts:
                chunks.append("\n\n".join(current_parts))
                current_parts = []
                current_len = 0
            step = max(chunk_size - overlap, 200)
            for start in range(0, len(para), step):
                part = para[start : start + chunk_size].strip()
                if part:
                    chunks.append(part)
            continue

        sep = 2 if current_parts else 0
        if current_len + sep + len(para) <= chunk_size:
            current_parts.append(para)
            current_len += sep + len(para)
        else:
            joined = "\n\n".join(current_parts)
            chunks.append(joined)
            tail = joined[-overlap:].strip() if overlap > 0 and len(joined) > overlap else ""
            current_parts = [tail, para] if tail else [para]
            current_len = sum(len(item) for item in current_parts) + (2 if tail else 0)

    if current_parts:
        chunks.append("\n\n".join(current_parts))
    return chunks


def _validate_system(system: str) -> str:
    norm = system.strip().lower()
    if norm not in ASTRO_SYSTEMS:
        raise ValidationDomainError(
            f"Unsupported astrological system: {system!r}.",
            code="INVALID_RULE_SYSTEM",
        )
    return norm


def _validate_domain(domain: str) -> str:
    norm = domain.strip().lower()
    if norm not in ASTRO_DOMAINS:
        raise ValidationDomainError(
            f"Unsupported astrological domain: {domain!r}.",
            code="INVALID_RULE_DOMAIN",
        )
    return norm


def _validate_status(status: str) -> str:
    norm = status.strip().lower()
    if norm not in RULE_STATUSES:
        raise ValidationDomainError(
            f"Unsupported rule status: {status!r}.",
            code="INVALID_RULE_STATUS",
        )
    return norm


class DevKnowledgeService:
    """Handles developer vault moderation, atomic approval embeddings, and ingestion jobs."""

    def __init__(
        self,
        *,
        embedding_provider: EmbeddingProvider,
        rule_extractor: RuleExtractor | None = None,
    ) -> None:
        self._embedding_provider = embedding_provider
        self._rule_extractor = rule_extractor

    async def list_rules(
        self,
        session: AsyncSession,
        *,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AstrologicalRule], int, dict[str, int]]:
        """List curated & pending rules with vault status summary counts."""
        norm_status = _validate_status(status) if status and status.strip() else None
        norm_system = _validate_system(system) if system and system.strip() else None
        norm_domain = _validate_domain(domain) if domain and domain.strip() else None
        repo = AstrologicalRuleRepository(session)
        rows, total = await repo.list_rules(
            status=norm_status,
            system=norm_system,
            domain=norm_domain,
            search=search,
            limit=limit,
            offset=offset,
        )
        counts = await repo.count_status_breakdown()
        return rows, total, counts

    async def create_rule(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None,
        rule_code: str,
        system: str,
        domain: str,
        title: str,
        condition_json: dict[str, Any],
        effect_text: str,
        source_book: str,
        source_reference: str = "",
        confidence: float = 0.85,
        status: str = "pending_review",
    ) -> AstrologicalRule:
        """Create a manual knowledge rule, immediately indexing vector if approved."""
        norm_code = rule_code.strip()
        if not norm_code:
            raise ValidationDomainError("rule_code cannot be blank.", code="INVALID_RULE_CODE")
        norm_system = _validate_system(system)
        norm_domain = _validate_domain(domain)
        norm_status = _validate_status(status)
        clean_title = sanitize_extracted_text(title)
        clean_effect = sanitize_extracted_text(effect_text)
        clean_book = sanitize_extracted_text(source_book)
        clean_ref = sanitize_extracted_text(source_reference)

        repo = AstrologicalRuleRepository(session)
        existing = await repo.get_by_rule_code(norm_code)
        if existing is not None:
            raise ConflictError(
                f"A rule with rule_code '{norm_code}' already exists.",
                code="RULE_CODE_CONFLICT",
                details={"rule_code": norm_code},
            )

        embedding: list[float] | None = None
        embedding_model: str | None = None
        approved_by: UUID | None = None
        approved_at: datetime | None = None

        if norm_status == "approved":
            doc_text = format_rule_for_embedding(
                system=norm_system,
                domain=norm_domain,
                title=clean_title,
                condition_json=condition_json,
                effect_text=clean_effect,
                source_book=clean_book,
                source_reference=clean_ref,
            )
            embedding = await self._embedding_provider.embed_text(
                doc_text,
                task_type="RETRIEVAL_DOCUMENT",
            )
            embedding_model = self._embedding_provider.model_name
            approved_by = actor_user_id
            approved_at = datetime.now(UTC)

        return await repo.create(
            rule_code=norm_code,
            system=norm_system,
            domain=norm_domain,
            title=clean_title[:240],
            condition_json=condition_json,
            effect_text=clean_effect,
            source_book=clean_book[:180],
            source_reference=clean_ref[:180],
            confidence=confidence,
            status=norm_status,
            embedding=embedding,
            embedding_model=embedding_model,
            approved_by_user_id=approved_by,
            approved_at=approved_at,
        )

    async def update_rule(
        self,
        session: AsyncSession,
        *,
        rule_id: UUID,
        actor_user_id: UUID | None,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        title: str | None = None,
        condition_json: dict[str, Any] | None = None,
        effect_text: str | None = None,
        source_book: str | None = None,
        source_reference: str | None = None,
        confidence: float | None = None,
    ) -> AstrologicalRule:
        """Update a rule and atomically embed it before commit when approved."""
        repo = AstrologicalRuleRepository(session)
        rule = await repo.get_by_id(rule_id)
        if rule is None:
            raise NotFoundError(
                "Astrological rule not found.",
                code="RULE_NOT_FOUND",
                details={"rule_id": str(rule_id)},
            )

        previous_status = rule.status
        semantic_changed = False

        if system is not None:
            new_system = _validate_system(system)
            if new_system != rule.system:
                rule.system = new_system
                semantic_changed = True
        if domain is not None:
            new_domain = _validate_domain(domain)
            if new_domain != rule.domain:
                rule.domain = new_domain
                semantic_changed = True
        if title is not None:
            new_title = sanitize_extracted_text(title)[:240]
            if not new_title:
                raise ValidationDomainError(
                    "Rule title cannot be blank.", code="INVALID_RULE_TITLE"
                )
            if new_title != rule.title:
                rule.title = new_title
                semantic_changed = True
        if condition_json is not None and condition_json != rule.condition_json:
            rule.condition_json = condition_json
            semantic_changed = True
        if effect_text is not None:
            new_effect = sanitize_extracted_text(effect_text)
            if not new_effect:
                raise ValidationDomainError(
                    "Rule effect_text cannot be blank.", code="INVALID_RULE_EFFECT"
                )
            if new_effect != rule.effect_text:
                rule.effect_text = new_effect
                semantic_changed = True
        if source_book is not None:
            new_book = sanitize_extracted_text(source_book)[:180]
            if not new_book:
                raise ValidationDomainError(
                    "Rule source_book cannot be blank.", code="INVALID_RULE_SOURCE"
                )
            if new_book != rule.source_book:
                rule.source_book = new_book
                semantic_changed = True
        if source_reference is not None:
            new_ref = sanitize_extracted_text(source_reference)[:180]
            if new_ref != rule.source_reference:
                rule.source_reference = new_ref
                semantic_changed = True
        if confidence is not None:
            rule.confidence = confidence

        if status is not None:
            rule.status = _validate_status(status)

        should_embed = rule.status == "approved" and (
            previous_status != "approved" or semantic_changed or rule.embedding is None
        )
        if should_embed:
            doc_text = format_rule_for_embedding(
                system=rule.system,
                domain=rule.domain,
                title=rule.title,
                condition_json=rule.condition_json,
                effect_text=rule.effect_text,
                source_book=rule.source_book,
                source_reference=rule.source_reference,
            )
            rule.embedding = await self._embedding_provider.embed_text(
                doc_text,
                task_type="RETRIEVAL_DOCUMENT",
            )
            rule.embedding_model = self._embedding_provider.model_name
            if previous_status != "approved":
                rule.approved_by_user_id = actor_user_id
                rule.approved_at = datetime.now(UTC)
        elif rule.status == "rejected":
            rule.embedding = None
            rule.embedding_model = None

        return await repo.save(rule)

    async def bulk_moderate_or_delete_rules(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None,
        action: str,
        rule_ids: Sequence[UUID] | None = None,
        apply_to_filter: bool = False,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        search: str | None = None,
    ) -> tuple[int, int, dict[str, int]]:
        """Bulk approve (with bounded concurrent embedding), reject, or delete Knowledge Vault rules."""
        if action not in {"approve", "reject", "delete"}:
            raise ValidationDomainError(
                "Invalid bulk rule action.",
                code="INVALID_BULK_ACTION",
            )
        norm_status = _validate_status(status) if status else None
        norm_system = _validate_system(system) if system else None
        norm_domain = _validate_domain(domain) if domain else None

        repo = AstrologicalRuleRepository(session)
        rows = await repo.list_rules_for_bulk(
            rule_ids=rule_ids if rule_ids else None,
            status=norm_status if apply_to_filter and not rule_ids else None,
            system=norm_system if apply_to_filter and not rule_ids else None,
            domain=norm_domain if apply_to_filter and not rule_ids else None,
            search=search if apply_to_filter and not rule_ids else None,
            limit=1000,
        )

        if action == "delete":
            deleted = await repo.delete_rules_by_ids([r.id for r in rows]) if rows else 0
            counts = await repo.count_status_breakdown()
            return deleted, 0, counts

        if action == "reject":
            for row in rows:
                row.status = "rejected"
                row.embedding = None
                row.embedding_model = None
            if rows:
                await session.flush()
            counts = await repo.count_status_breakdown()
            return len(rows), 0, counts

        # action == "approve": compute missing/pending embeddings concurrently outside DB session.
        to_embed = [r for r in rows if r.status != "approved" or r.embedding is None]
        sem = asyncio.Semaphore(5)

        async def _embed_one(rule: AstrologicalRule) -> list[float]:
            async with sem:
                doc_text = format_rule_for_embedding(
                    system=rule.system,
                    domain=rule.domain,
                    title=rule.title,
                    condition_json=rule.condition_json,
                    effect_text=rule.effect_text,
                    source_book=rule.source_book,
                    source_reference=rule.source_reference,
                )
                return await self._embedding_provider.embed_text(
                    doc_text,
                    task_type="RETRIEVAL_DOCUMENT",
                )

        vectors = await asyncio.gather(*[_embed_one(r) for r in to_embed]) if to_embed else []
        now_utc = datetime.now(UTC)
        for rule, vec in zip(to_embed, vectors, strict=True):
            prev_status = rule.status
            rule.embedding = vec
            rule.embedding_model = self._embedding_provider.model_name
            rule.status = "approved"
            if prev_status != "approved":
                rule.approved_by_user_id = actor_user_id
                rule.approved_at = now_utc
        for rule in rows:
            if rule.status != "approved":
                rule.status = "approved"
                rule.approved_by_user_id = actor_user_id
                rule.approved_at = now_utc
        if rows:
            await session.flush()
        counts = await repo.count_status_breakdown()
        return len(rows), len(to_embed), counts

    async def create_text_or_pdf_ingestion(
        self,
        session: AsyncSession,
        *,
        ingestion_job_id: UUID | None = None,
        created_by_user_id: UUID | None,
        source_type: str,
        source_title: str,
        source_book: str,
        system: str,
        default_domain: str,
        raw_text: str | None = None,
        pdf_bytes: bytes | None = None,
        filename: str | None = None,
        background_job_id: UUID | None = None,
    ) -> IngestionJob:
        """Validate source material and persist a queued ``ai_ingestion_jobs`` record."""
        norm_system = _validate_system(system)
        norm_domain = _validate_domain(default_domain)
        clean_title = sanitize_extracted_text(source_title)[:240]
        clean_book = sanitize_extracted_text(source_book)[:180]
        if not clean_title or not clean_book:
            raise ValidationDomainError(
                "source_title and source_book are required.",
                code="INVALID_INGESTION_METADATA",
            )

        meta: dict[str, Any] = {}
        if source_type == "pdf":
            if pdf_bytes is None:
                raise ValidationDomainError("PDF payload is required.", code="MISSING_PDF_PAYLOAD")
            extracted_text, page_count = extract_text_from_pdf_bytes(pdf_bytes)
            meta["page_count"] = page_count
            meta["byte_size"] = len(pdf_bytes)
            if filename:
                meta["filename"] = sanitize_extracted_text(filename)[:200]
        elif source_type == "text":
            if not raw_text:
                raise ValidationDomainError(
                    "raw_text is required for text ingestion.", code="EMPTY_TEXT_INPUT"
                )
            extracted_text = sanitize_extracted_text(raw_text)
            if not extracted_text:
                raise ValidationDomainError("raw_text cannot be blank.", code="EMPTY_TEXT_INPUT")
            if len(extracted_text) > MAX_RAW_TEXT_CHARS:
                raise ValidationDomainError(
                    f"Text input exceeds maximum allowed length of {MAX_RAW_TEXT_CHARS} characters.",
                    code="TEXT_TOO_LARGE",
                )
            meta["char_count"] = len(extracted_text)
        else:
            raise ValidationDomainError(
                f"Unsupported source_type: {source_type!r}.",
                code="INVALID_SOURCE_TYPE",
            )

        repo = IngestionJobRepository(session)
        return await repo.create(
            job_id=ingestion_job_id,
            background_job_id=background_job_id,
            created_by_user_id=created_by_user_id,
            source_type=source_type,
            source_title=clean_title,
            source_book=clean_book,
            system=norm_system,
            default_domain=norm_domain,
            raw_text=extracted_text,
            metadata_json=meta,
        )

    async def process_ingestion_job(
        self,
        session: AsyncSession,
        *,
        ingestion_job_id: UUID,
    ) -> IngestionJob:
        """Execute extraction across chunks and persist pending-review candidate rules."""
        if self._rule_extractor is None:
            raise RuntimeError("RuleExtractor must be configured to process ingestion jobs.")

        job_repo = IngestionJobRepository(session)
        rule_repo = AstrologicalRuleRepository(session)
        job = await job_repo.get_by_id(ingestion_job_id)
        if job is None:
            raise NotFoundError(
                "Ingestion job not found.",
                code="INGESTION_JOB_NOT_FOUND",
                details={"ingestion_job_id": str(ingestion_job_id)},
            )

        await job_repo.mark_running(ingestion_job_id)
        await session.flush()

        chunks = chunk_source_text(job.raw_text)
        created_count = 0
        seen_codes: set[str] = set()
        short_job = str(job.id).split("-")[0]

        try:
            extractor = self._rule_extractor
            sem = asyncio.Semaphore(EXTRACTION_CHUNK_CONCURRENCY)

            async def _extract_chunk(
                chunk_idx: int,
                chunk_text: str,
            ) -> tuple[int, list[ExtractedRuleCandidate]]:
                async with sem:
                    extracted = await extractor.extract_rules(
                        text=chunk_text,
                        system=job.system,
                        default_domain=job.default_domain,
                        source_book=job.source_book,
                        source_title=f"{job.source_title} (Part {chunk_idx}/{len(chunks)})",
                    )
                    return chunk_idx, extracted

            chunk_results = await asyncio.gather(
                *[_extract_chunk(idx, chunk) for idx, chunk in enumerate(chunks, start=1)]
            )

            # Persist staged rules strictly sequentially on SQLAlchemy AsyncSession.
            for chunk_idx, extracted in sorted(chunk_results, key=lambda pair: pair[0]):
                for cand_idx, cand in enumerate(extracted, start=1):
                    suffix_hash = hashlib.sha1(
                        f"{short_job}:{chunk_idx}:{cand_idx}:{cand.title}".encode(),
                        usedforsecurity=False,
                    ).hexdigest()[:6]
                    candidate_code = f"ing_{short_job}_{chunk_idx}_{cand_idx}_{suffix_hash}"
                    if candidate_code in seen_codes:
                        continue
                    existing = await rule_repo.get_by_rule_code(candidate_code)
                    if existing is not None:
                        candidate_code = f"{candidate_code}_{created_count}"
                    seen_codes.add(candidate_code)

                    await rule_repo.create(
                        rule_code=candidate_code[:96],
                        system=cand.system,
                        domain=cand.domain,
                        title=cand.title[:240],
                        condition_json=cand.condition_json,
                        effect_text=cand.effect_text,
                        source_book=job.source_book,
                        source_reference=cand.source_reference[:180],
                        confidence=cand.confidence,
                        status="pending_review",
                        ingestion_job_id=job.id,
                        embedding=None,
                        embedding_model=None,
                    )
                    created_count += 1

            await job_repo.mark_completed(
                ingestion_job_id,
                chunk_count=len(chunks),
                extracted_rules_count=created_count,
                metadata_patch={"extractor": self._rule_extractor.extractor_name},
            )
            await session.flush()
        except Exception as exc:
            await job_repo.mark_failed(
                ingestion_job_id,
                error_message=f"Ingestion failed: {type(exc).__name__}: {exc}",
            )
            await session.flush()
            raise

        updated = await job_repo.get_by_id(ingestion_job_id)
        if updated is None:
            raise NotFoundError(
                "Ingestion job disappeared after processing.",
                code="INGESTION_JOB_NOT_FOUND",
            )
        return updated
