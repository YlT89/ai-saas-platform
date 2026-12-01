from crud.base import BaseCRUD
from models.kb import KB
from schemas.kb_schemas import KBCreate
from sqlmodel import Session, select


# 继承 BaseCRUD，并把 [KB, KBCreate] 传进去
class KBCRUD(BaseCRUD[KB, KBCreate]):

    def get_by_name_and_user(self, db: Session, name: str, user_id: int):
        return db.exec(
            select(KB)
            .where(KB.name == name)
            .where(KB.user_id == user_id)
        ).first()

    # 按用户查列表
    def list_by_user(self, db: Session, user_id: int) -> list[KB]:
        return db.exec(
            select(KB)
            .where(KB.user_id == user_id)
            .order_by(KB.id.desc())  # 加上倒序，最新建的库排前面
        ).all()

    # 删库
    def get_by_id_and_user(self, db: Session, kb_id: int, user_id: int) -> KB | None:
        return db.exec(
            select(KB).where(KB.id == kb_id).where(KB.user_id == user_id)
        ).first()

# 实例化，把具体的模型类传进去
kb_crud = KBCRUD(KB)
