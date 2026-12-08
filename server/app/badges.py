"""Batch badge computation.

`User.badges` used to run three aggregate queries every time a user was
serialized. A feed of N posts therefore issued up to 3N extra queries. This
module computes badges for a whole set of users with three grouped queries and
stores the result on each instance so the `badges` property returns it without
touching the database.
"""

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import models

BADGES_CACHE_KEY = "_badges_cache"

PROLIFIC_WRITER_THRESHOLD = 5
THOUGHT_LEADER_THRESHOLD = 5
FREQUENT_DEBATER_THRESHOLD = 5
EARLY_ADOPTER_MAX_ID = 10


def compute_badges_for_users(db: Session, users) -> None:
    """Populate the badge cache for every user in `users` (deduplicated)."""
    unique_users = {
        user.id: user
        for user in users
        if user is not None and user.id is not None
    }
    if not unique_users:
        return

    user_ids = list(unique_users)

    post_counts = dict(
        db.query(models.Post.owner_id, func.count(models.Post.id))
        .filter(models.Post.owner_id.in_(user_ids))
        .group_by(models.Post.owner_id)
        .all()
    )
    reaction_counts = dict(
        db.query(models.Post.owner_id, func.count(models.Reaction.user_id))
        .select_from(models.Post)
        .join(models.Reaction, models.Reaction.post_id == models.Post.id)
        .filter(models.Post.owner_id.in_(user_ids))
        .group_by(models.Post.owner_id)
        .all()
    )
    comment_counts = dict(
        db.query(models.Comment.user_id, func.count(models.Comment.id))
        .filter(models.Comment.user_id.in_(user_ids))
        .group_by(models.Comment.user_id)
        .all()
    )

    for user_id, user in unique_users.items():
        badges = []
        if post_counts.get(user_id, 0) >= PROLIFIC_WRITER_THRESHOLD:
            badges.append("prolific_writer")
        if reaction_counts.get(user_id, 0) >= THOUGHT_LEADER_THRESHOLD:
            badges.append("thought_leader")
        if comment_counts.get(user_id, 0) >= FREQUENT_DEBATER_THRESHOLD:
            badges.append("frequent_debater")
        if user_id <= EARLY_ADOPTER_MAX_ID:
            badges.append("early_adopter")
        user.__dict__[BADGES_CACHE_KEY] = badges
