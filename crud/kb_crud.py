from crud.base import BaseCRUD
from models.kb import KB
from schemas.kb_schemas import KBCreate
from sqlmodel import Session, select
from models.document import Document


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

    def get_documents(self, db: Session, kb_id: int) -> list[Document]:
        """按知识库拉取文档列表（按创建时间倒序）"""
        return (
            db.query(Document)
            .filter(Document.kb_id == kb_id)
            .order_by(Document.create_time.desc())
            .all()
        )

    def get_document(self, db: Session, doc_id: int) -> Document | None:
        """按主键查单个文档"""
        return db.get(Document, doc_id)

    def get_by_filename(self, db: Session, kb_id: int, filename: str):
        """按 (库 + 文件名) 精确定位，用于上传覆盖判定"""
        return db.query(Document).filter(
            Document.kb_id == kb_id, Document.filename == filename
        ).first()

# 实例化，把具体的模型类传进去
kb_crud = KBCRUD(KB)
