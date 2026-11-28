import uuid

from sqlmodel import Session, col, select

from app.models import KnowledgeDocument, WorkspaceAnalysis


def get_analysis(
    *, session: Session, analysis_id: uuid.UUID
) -> WorkspaceAnalysis | None:
    """按主键读取一条分析记录。"""
    return session.get(WorkspaceAnalysis, analysis_id)


def list_analyses(
    *, session: Session, workspace_id: uuid.UUID
) -> list[WorkspaceAnalysis]:
    """按时间倒序读取 Workspace 的全部分析记录。"""
    return list(
        session.exec(
            select(WorkspaceAnalysis)
            .where(WorkspaceAnalysis.workspace_id == workspace_id)
            .order_by(col(WorkspaceAnalysis.created_at).desc())
        ).all()
    )


def save_analysis(
    *, session: Session, analysis: WorkspaceAnalysis
) -> WorkspaceAnalysis:
    """持久化分析结果并刷新数据库生成的字段。"""
    session.add(analysis)
    session.commit()
    session.refresh(analysis)
    return analysis


def get_document(
    *, session: Session, document_id: uuid.UUID
) -> KnowledgeDocument | None:
    """按主键读取共享资料。"""
    return session.get(KnowledgeDocument, document_id)


def get_document_by_hash(*, session: Session, sha256: str) -> KnowledgeDocument | None:
    """根据文件哈希判断资料是否已经导入。"""
    return session.exec(
        select(KnowledgeDocument).where(KnowledgeDocument.sha256 == sha256)
    ).first()


def list_documents(
    *, session: Session, kind: str | None, jurisdiction: str | None, query: str | None
) -> list[KnowledgeDocument]:
    """按类型、法域和标题关键词检索共享资料目录。"""
    statement = select(KnowledgeDocument)
    if kind:
        statement = statement.where(KnowledgeDocument.kind == kind)
    if jurisdiction:
        statement = statement.where(KnowledgeDocument.jurisdiction == jurisdiction)
    if query:
        statement = statement.where(col(KnowledgeDocument.title).ilike(f"%{query}%"))
    return list(
        session.exec(statement.order_by(col(KnowledgeDocument.title)).limit(200)).all()
    )


def save_document(
    *, session: Session, document: KnowledgeDocument
) -> KnowledgeDocument:
    """保存一份去重后的共享资料。"""
    session.add(document)
    session.commit()
    session.refresh(document)
    return document
