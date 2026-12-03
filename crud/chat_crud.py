from sqlalchemy.orm import Session
from models import ChatMessage

def get_recent_messages(db: Session, kb_id: int, user_id: int, limit: int = 20):
    """取某用户在某知识库下最近 limit 条消息，返回时间正序"""
    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.kb_id == kb_id,
            ChatMessage.user_id == user_id
        )
        # 同秒消息用 id 兜底排序
        .order_by(ChatMessage.create_time.desc(), ChatMessage.id.desc())
        .limit(limit)
        .all()
    )
    return rows[::-1] # 内存反转，变回正序（旧的在前面）