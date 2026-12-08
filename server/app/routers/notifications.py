import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, selectinload
from starlette.concurrency import run_in_threadpool

from .. import models, oauth2
from ..database import get_db, SessionLocal

router = APIRouter(prefix="/notifications", tags=["Notifications"])
logger = logging.getLogger(__name__)


# ── Helper ──────────────────────────────────────────────────────────────────

def _serialize(n: models.Notification) -> dict:
    actor_name = (
        n.actor.full_name
        or n.actor.username
        or n.actor.email.split("@")[0]
    )
    return {
        "id":         n.id,
        "type":       n.type,
        "read":       n.read,
        "created_at": n.created_at.isoformat(),
        "actor": {
            "id":         n.actor_id,
            "name":       actor_name,
            "avatar_url": n.actor.avatar_url,
        },
        "post": {
            "id":    n.post_id,
            "title": n.post.title if n.post else None,
        } if n.post_id else None,
    }


def _latest_notification_id(user_id: int) -> int:
    db_session = SessionLocal()
    try:
        last = (
            db_session.query(models.Notification)
            .filter(models.Notification.user_id == user_id)
            .order_by(models.Notification.id.desc())
            .first()
        )
        return last.id if last else 0
    finally:
        db_session.close()


def _fetch_notification_batch(user_id: int, last_id: int):
    """Return (new_last_id, payload); payload is None when nothing is new.

    The session is opened and closed inside the worker thread so it is never
    held across an SSE yield.
    """
    db_session = SessionLocal()
    try:
        new = (
            db_session.query(models.Notification)
            .options(
                selectinload(models.Notification.actor),
                selectinload(models.Notification.post),
            )
            .filter(
                models.Notification.user_id == user_id,
                models.Notification.id > last_id,
            )
            .order_by(models.Notification.id.asc())
            .all()
        )
        if not new:
            return last_id, None
        return new[-1].id, json.dumps([_serialize(n) for n in new])
    finally:
        db_session.close()


def _resolve_notification_stream_user(actual_token: str):
    """Validate the SSE token and return the user id, or None if invalid."""
    from ..oauth2 import verify_access_token

    try:
        token_data = verify_access_token(
            actual_token, HTTPException(status_code=401)
        )
    except (HTTPException, ValueError):
        return None

    auth_db = SessionLocal()
    try:
        user = (
            auth_db.query(models.User)
            .filter(models.User.id == token_data.id)
            .first()
        )
        return user.id if user else None
    finally:
        auth_db.close()


def create_notification(
    db: Session,
    *,
    user_id: int,   # recipient
    actor_id: int,  # who did the action
    type: str,      # 'like' | 'follow' | 'comment' | 'repost'
    post_id: int | None = None,
):
    """
    Insert a notification row and commit.
    Silently no-ops if actor == recipient (no self-notifications).
    """
    if user_id == actor_id:
        return
    notif = models.Notification(
        user_id=user_id,
        actor_id=actor_id,
        type=type,
        post_id=post_id,
    )
    db.add(notif)
    db.commit()


# ── Routes ───────────────────────────────────────────────────────────────────

@router.get("/")
def list_notifications(
    limit: int = Query(20, ge=1, le=100),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(oauth2.get_current_user),
):
    """Return the most-recent notifications for the current user."""
    notifs = (
        db.query(models.Notification)
        .options(
            selectinload(models.Notification.actor),
            selectinload(models.Notification.post),
        )
        .filter(models.Notification.user_id == current_user.id)
        .order_by(models.Notification.created_at.desc(), models.Notification.id.desc())
        .limit(limit)
        .offset(skip)
        .all()
    )
    return [_serialize(n) for n in notifs]


@router.put("/read")
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(oauth2.get_current_user),
):
    """Mark every unread notification as read for the current user."""
    db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id,
        models.Notification.read == False,  # noqa: E712
    ).update({"read": True}, synchronize_session=False)
    db.commit()
    return {"ok": True}


@router.get("/unread-count")
def unread_count(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(oauth2.get_current_user),
):
    count = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id,
        models.Notification.read == False,  # noqa: E712
    ).count()
    return {"count": count}


@router.get("/stream")
async def notification_stream(
    request: Request,
    token: str = Query(None),
):
    """
    Server-Sent Events stream — pushes new notifications to the client
    in real time without WebSocket handshake overhead.

    Handles EventSource authentication by falling back to the `token` query
    parameter if the standard 'Authorization' header is absent (since native
    EventSource does not support custom headers).
    """
    actual_token = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        actual_token = auth_header.split(" ")[1]
    elif token:
        actual_token = token

    if not actual_token:
        raise HTTPException(status_code=401, detail="Not authorized")

    uid = await run_in_threadpool(_resolve_notification_stream_user, actual_token)
    if uid is None:
        raise HTTPException(status_code=401, detail="Not authorized")

    async def event_generator():
        # Seed last_id so we only stream NEW notifications, not history
        last_id = await run_in_threadpool(_latest_notification_id, uid)

        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(4)
            try:
                last_id, payload = await run_in_threadpool(
                    _fetch_notification_batch, uid, last_id
                )
            except Exception:
                logger.exception(
                    "Notification stream poll failed for user_id=%s", uid
                )
                yield ": error\n\n"
                continue
            if payload is not None:
                yield f"data: {payload}\n\n"
            else:
                # Keepalive comment — prevents proxy/browser timeout
                yield ": keepalive\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no",   # disables nginx response buffering
            "Connection":       "keep-alive",
        },
    )
