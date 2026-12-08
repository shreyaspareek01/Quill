from fastapi import APIRouter, Depends, HTTPException, status
from .. import schemas, database, models, oauth2
from sqlalchemy.orm import Session, selectinload
from typing import Optional
from sqlalchemy import func

router = APIRouter(
    prefix="/reactions",
    tags=['Reactions']
)

# Detail rows feed a hover tooltip; capping them keeps the payload bounded
# while the aggregate counts above remain exact.
_REACTION_DETAILS_LIMIT = 100

@router.post("/", status_code=status.HTTP_201_CREATED)
def react(reaction: schemas.ReactionCreate, db: Session = Depends(database.get_db), user: models.User = Depends(oauth2.get_current_user)):
    post = db.query(models.Post).filter(models.Post.id == reaction.post_id).first()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Post with id:{reaction.post_id} not found!")
    
    if reaction.reaction_type not in ['like', 'love', 'celebrate', 'funny', 'sad']:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reaction type!")

    reaction_query = db.query(models.Reaction).filter(
        models.Reaction.post_id == reaction.post_id,
        models.Reaction.user_id == user.id
    )
    found_reaction = reaction_query.first()
    
    if found_reaction:
        found_reaction.reaction_type = reaction.reaction_type
        db.commit()
        return {"message": "Successfully updated reaction!"}
    else:
        new_reaction = models.Reaction(
            post_id=reaction.post_id,
            user_id=user.id,
            reaction_type=reaction.reaction_type
        )
        db.add(new_reaction)
        db.commit()
        
        # Create notification for post owner
        from .notifications import create_notification
        create_notification(
            db,
            user_id=post.owner_id,
            actor_id=user.id,
            type="like",
            post_id=reaction.post_id
        )
        return {"message": "Successfully added reaction!"}

@router.delete("/{post_id}", status_code=status.HTTP_200_OK)
def delete_reaction(post_id: int, db: Session = Depends(database.get_db), user: models.User = Depends(oauth2.get_current_user)):
    reaction_query = db.query(models.Reaction).filter(
        models.Reaction.post_id == post_id,
        models.Reaction.user_id == user.id
    )
    found_reaction = reaction_query.first()
    if not found_reaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reaction does not exist!")
    
    reaction_query.delete(synchronize_session=False)
    db.commit()
    return {"message": "Successfully deleted reaction!"}

@router.get("/{post_id}", response_model=schemas.ReactionCountsResponse)
def get_reactions(post_id: int, db: Session = Depends(database.get_db), user: Optional[models.User] = Depends(oauth2.get_optional_user)):
    counts = db.query(
        models.Reaction.reaction_type,
        func.count(models.Reaction.reaction_type)
    ).filter(models.Reaction.post_id == post_id).group_by(models.Reaction.reaction_type).all()
    
    res = {
        "like": 0,
        "love": 0,
        "celebrate": 0,
        "funny": 0,
        "sad": 0,
        "user_reaction": None
    }
    
    legacy_map = {
        'insightful': 'celebrate',
        'agreed': 'like',
        'debatable': 'sad'
    }
    
    for r_type, count in counts:
        mapped_type = legacy_map.get(r_type, r_type)
        if mapped_type in res:
            res[mapped_type] += count
            
    if user:
        user_reaction = db.query(models.Reaction.reaction_type).filter(
            models.Reaction.post_id == post_id,
            models.Reaction.user_id == user.id
        ).scalar()
        if user_reaction:
            res["user_reaction"] = legacy_map.get(user_reaction, user_reaction)

    # Fetch reaction details (user profile info + reaction type)
    reactions = (
        db.query(models.Reaction)
        .options(selectinload(models.Reaction.user))
        .filter(models.Reaction.post_id == post_id)
        .order_by(models.Reaction.created_at.desc(), models.Reaction.user_id.desc())
        .limit(_REACTION_DETAILS_LIMIT)
        .all()
    )
    details = []
    for r in reactions:
        mapped_type = legacy_map.get(r.reaction_type, r.reaction_type)
        details.append({
            "user_id": r.user_id,
            "username": r.user.username if r.user else None,
            "full_name": r.user.full_name if r.user else None,
            "avatar_url": r.user.avatar_url if r.user else None,
            "reaction_type": mapped_type
        })
    res["details"] = details
        
    return res
