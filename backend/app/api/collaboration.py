from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.core.database import get_db
from app.models.document import CollaborationSession, Review
from app.websocket.handlers import get_active_users

router = APIRouter()

@router.get("/documents/{document_id}/users")
def get_collaborators(document_id: str, db: Session = Depends(get_db)):
    active_users = get_active_users(document_id)
    
    sessions = db.query(CollaborationSession).filter(
        CollaborationSession.document_id == document_id,
        CollaborationSession.is_active == True
    ).all()
    
    return {
        "active": active_users,
        "sessions": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "user_name": s.user_name,
                "connected_at": s.connected_at
            }
            for s in sessions
        ]
    }

@router.get("/documents/{document_id}/comments")
def get_comments(document_id: str, db: Session = Depends(get_db)):
    reviews = db.query(Review).filter(
        Review.document_id == document_id
    ).order_by(Review.created_at.desc()).all()
    
    return [
        {
            "id": r.id,
            "author": r.author,
            "content": r.content,
            "page": r.page,
            "position": {"x": r.position_x, "y": r.position_y},
            "resolved": r.resolved,
            "created_at": r.created_at
        }
        for r in reviews
    ]

@router.post("/documents/{document_id}/comments")
def add_comment(
    document_id: str,
    comment_data: dict,
    db: Session = Depends(get_db)
):
    review = Review(
        document_id=document_id,
        author=comment_data.get('author', 'Anonymous'),
        content=comment_data.get('content', ''),
        page=comment_data.get('page'),
        position_x=comment_data.get('position', {}).get('x'),
        position_y=comment_data.get('position', {}).get('y')
    )
    
    db.add(review)
    db.commit()
    db.refresh(review)
    
    return {
        "id": review.id,
        "author": review.author,
        "content": review.content,
        "page": review.page,
        "resolved": review.resolved,
        "created_at": review.created_at
    }

@router.patch("/comments/{comment_id}/resolve")
def resolve_comment(comment_id: str, db: Session = Depends(get_db)):
    review = db.query(Review).filter(Review.id == comment_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Comment not found")
    
    review.resolved = True
    db.commit()
    
    return {"message": "Comment resolved"}
