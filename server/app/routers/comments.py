from sqlalchemy.orm import Session, selectinload
from ..database import get_db
from .. import models, oauth2, schemas
from ..badges import compute_badges_for_users
from fastapi import APIRouter, Depends, HTTPException, Query, status

router = APIRouter(prefix="/comments", tags=["Comments"])

@router.get("/{post_id}", response_model=list[schemas.CommentResponse])
def get_comments(post_id: int, db: Session = Depends(get_db), limit: int = Query(100, ge=1, le=200), skip: int = Query(0, ge=0)):
    comments = (
        db.query(models.Comment)
        .options(selectinload(models.Comment.user))
        .filter(models.Comment.post_id == post_id)
        .order_by(models.Comment.created_at.asc(), models.Comment.id.asc())
        .limit(limit)
        .offset(skip)
        .all()
    )
    authors = {comment.user for comment in comments if comment.user is not None}
    if authors:
        compute_badges_for_users(db, authors)
    return comments

@router.post("/", status_code=status.HTTP_201_CREATED, response_model=schemas.CommentResponse)
def create_comment(comment: schemas.CommentCreate, db: Session = Depends(get_db), current_user: models.User = Depends(oauth2.get_current_user)):
    post = db.query(models.Post).filter(models.Post.id == comment.post_id).first()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    new_comment = models.Comment(content=comment.content, post_id=comment.post_id, user_id=current_user.id)
    db.add(new_comment)
    db.commit()
    db.refresh(new_comment)
    
    # Create notification for post owner
    from .notifications import create_notification
    create_notification(
        db,
        user_id=post.owner_id,
        actor_id=current_user.id,
        type="comment",
        post_id=comment.post_id
    )
    
    return new_comment

@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(comment_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(oauth2.get_current_user)):
    comment = db.query(models.Comment).filter(models.Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    if comment.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")
    db.delete(comment)
    db.commit()
    return
