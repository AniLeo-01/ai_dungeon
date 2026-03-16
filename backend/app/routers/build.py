"""
routers/build.py
POST /api/build          — start a build session, returns session_id
GET  /api/build/{id}/stream — SSE stream of build progress
GET  /api/build/{id}/status — poll current status
GET  /api/build/{id}/assets — return generated code assets
"""

from __future__ import annotations
import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database   import get_db
from app.models     import GameSession, BuildLog, GeneratedAsset, LiveGameState, BuildStatus, AssetType, LogLevel
from app.schemas    import BuildRequest, SessionOut, BuildLogOut, AssetOut
from app.agents     import GameOrchestrator, ProgressEvent
from app.agents.fallback_mapgen import (
    roll_player_damage, roll_ability_damage, roll_enemy_damage,
    apply_victory_rewards, apply_potion, respawn_hero, open_chest,
)

router = APIRouter(prefix="/api/build", tags=["build"])

# ── Active SSE queues (session_id → asyncio.Queue) ─────
_queues: dict[str, asyncio.Queue] = {}


# ═══════════════════════════════════════════════════════
# POST /api/build  — kick off a new build
# ═══════════════════════════════════════════════════════

@router.post("", response_model=SessionOut)
async def start_build(
    body: BuildRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    session = GameSession(
        status=BuildStatus.pending,
        config=body.model_dump(),
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    sid = session.id

    queue: asyncio.Queue[ProgressEvent | None] = asyncio.Queue()
    _queues[sid] = queue

    background.add_task(_run_build, sid, body.model_dump(), queue)
    return session


# ═══════════════════════════════════════════════════════
# GET /api/build/{id}/stream  — SSE progress
# ═══════════════════════════════════════════════════════

@router.get("/{session_id}/stream")
async def stream_build(session_id: str):
    queue = _queues.get(session_id)
    if queue is None:
        raise HTTPException(404, "Session not found or build already finished")

    async def event_generator():
        try:
            while True:
                try:
                    event: ProgressEvent | None = await asyncio.wait_for(
                        queue.get(), timeout=15  # short timeout for heartbeat
                    )
                except asyncio.TimeoutError:
                    # Send heartbeat comment to keep connection alive
                    yield ": heartbeat\n\n"
                    continue

                if event is None:          # sentinel — build done
                    yield _sse({"done": True})
                    break

                # Check for error sentinel (string message)
                if isinstance(event, str):
                    yield _sse({"error": event, "done": True})
                    break

                payload = {
                    "step":     event.step,
                    "message":  event.message,
                    "level":    event.level,
                    "progress": event.progress,
                }
                yield _sse(payload)
        except (asyncio.CancelledError, GeneratorExit):
            pass
        except Exception:
            yield _sse({"error": "SSE stream error", "done": True})
        finally:
            _queues.pop(session_id, None)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":               "no-cache",
            "X-Accel-Buffering":           "no",
            "Access-Control-Allow-Origin": "*",
            "Connection":                  "keep-alive",
        },
    )


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


# ═══════════════════════════════════════════════════════
# GET /api/build/{id}/status
# ═══════════════════════════════════════════════════════

@router.get("/{session_id}/status")
async def build_status(session_id: str, db: AsyncSession = Depends(get_db)):
    session = await _get_session(db, session_id)
    logs_result = await db.execute(
        select(BuildLog)
        .where(BuildLog.session_id == session_id)
        .order_by(BuildLog.id)
    )
    logs = logs_result.scalars().all()
    return {
        "id":       session.id,
        "status":   session.status,
        "progress": logs[-1].progress if logs else 0,
        "logs":     [{"step": l.step, "message": l.message, "level": l.level, "progress": l.progress} for l in logs],
    }


# ═══════════════════════════════════════════════════════
# GET /api/build/{id}/assets — generated code
# ═══════════════════════════════════════════════════════

@router.get("/{session_id}/assets")
async def get_assets(session_id: str, db: AsyncSession = Depends(get_db)):
    await _get_session(db, session_id)
    result = await db.execute(
        select(GeneratedAsset).where(GeneratedAsset.session_id == session_id)
    )
    assets = result.scalars().all()
    return [AssetOut.model_validate(a) for a in assets]


# ═══════════════════════════════════════════════════════
# Background build task
# ═══════════════════════════════════════════════════════

async def _run_build(
    session_id: str,
    config: dict,
    queue: asyncio.Queue,
):
    """Run the orchestrator and persist everything to PostgreSQL."""
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        # Mark running
        session = await _get_session(db, session_id)
        session.status = BuildStatus.running
        await db.commit()

        orchestrator = GameOrchestrator()

        try:
            compiled = await orchestrator.build_game(config, queue)

            # ── Persist assets ───────────────────────────
            game_logic_code = compiled.pop("game_logic_code", "")
            react_ui_code   = compiled.pop("react_ui_code",   "")

            db.add(GeneratedAsset(
                session_id=session_id,
                asset_type=AssetType.game_logic,
                content=game_logic_code,
                verified=True,
            ))
            db.add(GeneratedAsset(
                session_id=session_id,
                asset_type=AssetType.react_ui,
                content=react_ui_code,
                verified=True,
            ))
            db.add(GeneratedAsset(
                session_id=session_id,
                asset_type=AssetType.world_data,
                content=json.dumps(compiled.get("world", {})),
                verified=True,
            ))

            # ── Persist live state ───────────────────────
            live = LiveGameState(
                session_id=session_id,
                hero_stats=compiled["heroStats"],
                enemies=compiled["enemies"],
                npcs=compiled["npcs"],
                chests=compiled["chests"],
                player_pos=compiled["playerPos"],
                map_grid=compiled["map"],
            )
            db.add(live)

            # ── Update session ───────────────────────────
            session.status    = BuildStatus.completed
            session.game_data = compiled
            await db.commit()

            # Flush build logs from queue
            await _flush_logs(db, session_id, queue)

        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception("Build failed for session %s", session_id)
            session.status    = BuildStatus.failed
            session.error_msg = str(exc)
            await db.commit()
            # Send error event then sentinel so client knows what happened
            try:
                await queue.put(ProgressEvent(
                    step="error",
                    message=f"Build failed: {exc}",
                    level="error",
                    progress=100,
                ))
            except Exception:
                pass
        finally:
            try:
                await queue.put(None)   # close SSE
            except Exception:
                pass


async def _flush_logs(db: AsyncSession, session_id: str, queue: asyncio.Queue):
    """Drain remaining queue items and persist as BuildLog rows."""
    while not queue.empty():
        event = queue.get_nowait()
        if event is None:
            break
        db.add(BuildLog(
            session_id=session_id,
            step=event.step,
            message=event.message,
            level=LogLevel(event.level),
            progress=event.progress,
        ))
    await db.commit()


async def _get_session(db: AsyncSession, session_id: str) -> GameSession:
    result = await db.execute(
        select(GameSession).where(GameSession.id == session_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(404, f"Session {session_id} not found")
    return session
