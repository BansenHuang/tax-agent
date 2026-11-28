import argparse
import json
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlmodel import Session

from app.core.db import engine
from app.services.knowledge import import_document


def _load_bytes(entry: dict, root: Path) -> tuple[str, bytes]:
    """从官方 URL、普通文件或 ZIP 成员读取资料字节。"""
    if "url" in entry:
        response = httpx.get(
            entry["url"],
            follow_redirects=True,
            timeout=60,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        return entry.get("filename", "source.html"), response.content
    if "archive" in entry:
        with zipfile.ZipFile(root / entry["archive"]) as archive:
            member = entry["member"]
            return Path(member).name, archive.read(member)
    filename = root / entry["file"]
    return filename.name, filename.read_bytes()


def _date(value: str | None) -> datetime | None:
    """将可选的 ISO 日期转换成有时区的数据库时间。"""
    return datetime.fromisoformat(value).replace(tzinfo=UTC) if value else None


def main() -> None:
    """按清单导入真实资料；重复运行时按 SHA256 去重。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    entries = json.loads(args.manifest.read_text(encoding="utf-8"))
    expanded = []
    for entry in entries:
        if "archive_all" not in entry:
            expanded.append(entry)
            continue
        with zipfile.ZipFile(root / entry["archive_all"]) as archive:
            for member in archive.namelist():
                if not member.lower().endswith(".pdf"):
                    continue
                parts = Path(member).parts
                jurisdiction = (
                    parts[1].split("-", 1)[-1] if len(parts) > 2 else "待核验"
                )
                expanded.append(
                    {
                        "kind": "case",
                        "title": Path(member).stem,
                        "jurisdiction": jurisdiction,
                        "archive": entry["archive_all"],
                        "member": member,
                    }
                )
    with Session(engine) as session:
        for entry in expanded:
            filename, data = _load_bytes(entry, root)
            document = import_document(
                session=session,
                kind=entry["kind"],
                title=entry["title"],
                jurisdiction=entry["jurisdiction"],
                filename=filename,
                data=data,
                source_url=entry.get("source_url", entry.get("url")),
                effective_from=_date(entry.get("effective_from")),
                effective_to=_date(entry.get("effective_to")),
            )
            sys.stdout.write(f"{document.kind}: {document.title} ({document.id})\n")


if __name__ == "__main__":
    main()
