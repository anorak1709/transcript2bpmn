import asyncio
import logging
import tempfile
import time
from pathlib import Path
from typing import Any

from app import storage
from app.alerts import alert
from app.db.models import Job, Project, Transcript
from app.db.tenancy import bind, system_session
from app.live import process_chunk, transcript_map
from app.llm import usage
from app.llm.provider import LiteLLMProvider, LLMProvider
from app.maps import commit_version, create_map, current_positions
from app.metrics import JOB_STAGE, JOBS
from app.models.transcript import Segment
from app.pipeline import ingest
from app.pipeline.run import model_from_segments, prepare_segments
from app.pipeline.transcribe import AUDIO_EXTENSIONS, Transcriber, get_transcriber
from app.policy import check_policy
from app.projects import merge_into_project, purge_expired

log = logging.getLogger(__name__)


def run_job(job_id: str, llm: LLMProvider | None = None, transcriber: Transcriber | None = None) -> None:
    """Run the full pipeline for one job, recording each stage on the Job row: the transcript
    gets its own map, then is merged into its project's map. What its AI calls cost is saved too."""
    with usage.track() as ledger:
        _run_job(job_id, llm, transcriber, ledger)


def _run_job(job_id: str, llm: LLMProvider | None, transcriber: Transcriber | None, ledger: usage.Ledger) -> None:
    with system_session() as db:
        org_id = db.get_one(Job, job_id).organization_id
        bind(db, org_id)  # the job id is trusted (we enqueued it); everything after is org-scoped
        job = db.get_one(Job, job_id)
        transcript = db.get_one(Transcript, job.transcript_id)
        llm = llm or LiteLLMProvider()

        current, started = "queued", time.perf_counter()

        def stage(name: str) -> None:
            nonlocal current, started
            now = time.perf_counter()
            JOB_STAGE.labels(current).observe(now - started)  # time spent in the stage that just ended
            current, started = name, now
            job.status = name
            db.commit()

        try:
            suffix = Path(transcript.filename).suffix.lower()
            # Lines already here: a live interview, or a recording transcribed on an earlier run that
            # then failed. Reuse them instead of paying to transcribe the audio again.
            reuse = transcript.live_status == "finished" or (suffix in AUDIO_EXTENSIONS and bool(transcript.segments))
            if reuse:
                stage("normalizing")
                raw = [Segment.model_validate(s) for s in transcript.segments or []]
            elif suffix in AUDIO_EXTENSIONS:
                stage("transcribing")
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / f"audio{suffix}"
                    storage.download(transcript.storage_key, path)
                    result = (transcriber or get_transcriber()).transcribe(path)
                raw = result.segments
                transcript.diarization_available = result.diarization_available
                stage("normalizing")
            else:
                stage("normalizing")
                raw = ingest.parse(transcript.filename, storage.get(transcript.storage_key))
            segments = raw if reuse else prepare_segments(raw, llm)
            transcript.segments = [s.model_dump() for s in segments]
            db.commit()  # keep the (paid-for) transcription even if a later stage fails

            stage("extracting")
            model = model_from_segments(segments, llm).model  # extract + validate/repair

            stage("converting")
            existing = transcript_map(db, transcript.id)  # e.g. a live interview's draft
            if existing is None:
                pmap = create_map(db, transcript.project_id, transcript.id, model)
            else:
                pmap = existing
                commit_version(db, pmap, model, "extract", current_positions(pmap))
            job.map_id = pmap.id

            project = db.get_one(Project, transcript.project_id)
            if transcript.purpose == "policy":  # a reference: compared with the map, never merged in
                stage("comparing")
            else:
                stage("merging")
                merge_into_project(db, project, transcript, model, llm)
            check_policy(db, project, llm)  # the map or the policy changed: refresh the differences
            job.llm_cost_usd, job.llm_usage = round(ledger.total_usd, 6), ledger.by_role()
            stage("done")
            JOBS.labels("done").inc()
        except Exception as e:
            log.exception("job %s failed", job_id)
            db.rollback()
            job.status, job.error = "failed", f"{type(e).__name__}: {e}"
            job.llm_cost_usd, job.llm_usage = round(ledger.total_usd, 6), ledger.by_role()  # failures cost too
            db.commit()
            JOBS.labels("failed").inc()
            alert(f"Transcript to BPMN: job {job_id} failed at '{current}': {job.error[:300]}")


async def process_transcript(ctx: dict[str, Any], job_id: str) -> None:
    # Pipeline is sync (DB + LLM calls); keep the worker's event loop free.
    await asyncio.to_thread(run_job, job_id)


async def retention(ctx: dict[str, Any]) -> int:
    return await asyncio.to_thread(purge_expired)


async def purge_demo_sandboxes(ctx: dict[str, Any]) -> int:
    from app.demo import purge_sandboxes

    return await asyncio.to_thread(purge_sandboxes)


async def live_chunk(ctx: dict[str, Any], transcript_id: str, index: int, offset_s: float) -> int:
    return await asyncio.to_thread(process_chunk, transcript_id, index, offset_s)
