import hashlib
import io
import re
import uuid
from datetime import datetime
from html import unescape
from html.parser import HTMLParser

from pypdf import PdfReader
from sqlmodel import Session

from app.models import KnowledgeDocument
from app.repositories import analysis as repository
from app.schemas.analysis import KnowledgeDocumentPublic


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        """收集 HTML 正文文本，排除脚本和样式内容。"""
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """进入脚本、样式或换行标签。"""
        if tag in {"script", "style"}:
            self.skip += 1
        elif tag in {"p", "br", "div", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        """离开脚本或样式标签。"""
        if tag in {"script", "style"}:
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data: str) -> None:
        """只收集可见文字。"""
        if not self.skip:
            self.parts.append(data)


def extract_pages(data: bytes, filename: str) -> list[str]:
    """提取 PDF、HTML、TXT 或 Markdown 正文，并保留 PDF 页码。"""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > 256:
            raise ValueError("PDF exceeds 256 pages")
        return [
            (page.extract_text() or "").replace("\x00", "").strip()
            for page in reader.pages
        ]
    if lower.endswith((".html", ".htm")):
        parser = _TextParser()
        try:
            decoded = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = data.decode("gb18030")
        parser.feed(decoded)
        return [
            re.sub(r"\n{3,}", "\n\n", unescape("".join(parser.parts)))
            .replace("\x00", "")
            .strip()
        ]
    if lower.endswith((".txt", ".md")):
        return [data.decode("utf-8-sig").strip()]
    raise ValueError("Only PDF, HTML, UTF-8 TXT and Markdown are supported")


def import_document(
    *,
    session: Session,
    kind: str,
    title: str,
    jurisdiction: str,
    filename: str,
    data: bytes,
    source_url: str | None = None,
    effective_from: datetime | None = None,
    effective_to: datetime | None = None,
) -> KnowledgeDocument:
    """校验并导入共享资料；相同文件哈希只保存一次。"""
    if kind not in {"law", "case"}:
        raise ValueError("kind must be law or case")
    if not data or len(data) > 20 * 1024 * 1024:
        raise ValueError("Document must be between 1 byte and 20 MB")
    digest = hashlib.sha256(data).hexdigest()
    existing = repository.get_document_by_hash(session=session, sha256=digest)
    if existing:
        return existing
    pages = extract_pages(data, filename)
    return repository.save_document(
        session=session,
        document=KnowledgeDocument(
            kind=kind,
            title=title.strip(),
            jurisdiction=jurisdiction.strip(),
            source_url=source_url,
            effective_from=effective_from,
            effective_to=effective_to,
            sha256=digest,
            pages=pages,
        ),
    )


def list_documents(
    *,
    session: Session,
    kind: str | None = None,
    jurisdiction: str | None = None,
    query: str | None = None,
) -> list[KnowledgeDocumentPublic]:
    """返回共享资料目录，不向客户端发送整份正文。"""
    return [
        KnowledgeDocumentPublic(
            id=item.id,
            kind=item.kind,
            title=item.title,
            jurisdiction=item.jurisdiction,
            source_url=item.source_url,
            effective_from=item.effective_from,
            effective_to=item.effective_to,
            sha256=item.sha256,
            page_count=len(item.pages),
        )
        for item in repository.list_documents(
            session=session, kind=kind, jurisdiction=jurisdiction, query=query
        )
    ]


def get_document(*, session: Session, document_id: uuid.UUID) -> KnowledgeDocument:
    """读取共享资料；找不到时抛出业务异常。"""
    item = repository.get_document(session=session, document_id=document_id)
    if item is None:
        raise ValueError("Knowledge document not found")
    return item
