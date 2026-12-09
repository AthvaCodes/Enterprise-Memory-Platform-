"""User-owned notification inbox endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import User, UserNotification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _notification_to_dict(item: UserNotification) -> dict:
    scheduled = item.scheduled_at
    if scheduled and scheduled.tzinfo is None:
        scheduled = scheduled.replace(tzinfo=timezone.utc)
    return {
        "id": item.id,
        "kind": item.kind,
        "meeting_id": item.meeting_id,
        "title": item.title,
        "body": item.body,
        "scheduled_at": scheduled.isoformat() if scheduled else None,
        "read_at": item.read_at.isoformat() if item.read_at else None,
        "created_at": item.created_at.isoformat(),
    }


@router.get("")
def list_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(UserNotification).filter_by(user_id=current_user.id).order_by(UserNotification.created_at.desc()).limit(50).all()
    return [_notification_to_dict(item) for item in items]


@router.patch("/{notification_id}/read")
def mark_notification_read(notification_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.query(UserNotification).filter_by(id=notification_id, user_id=current_user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found")
    item.read_at = datetime.now(timezone.utc)
    db.commit()
    return _notification_to_dict(item)


@router.post("/read-all")
def mark_all_read(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(UserNotification).filter_by(user_id=current_user.id, read_at=None).update(
        {"read_at": datetime.now(timezone.utc)}, synchronize_session=False
    )
    db.commit()
    return {"updated": True}


@router.delete("/{notification_id}")
def delete_notification(notification_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.query(UserNotification).filter_by(id=notification_id, user_id=current_user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found")
    db.delete(item)
    db.commit()
    return {"deleted": True}
