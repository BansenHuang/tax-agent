import uuid
from datetime import UTC, datetime

from pydantic import EmailStr, field_validator
from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    items: list[Item] = Relationship(back_populates="owner", cascade_delete=True)
    workspaces: list[Workspace] = Relationship(
        back_populates="owner", cascade_delete=True
    )


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Database model, database table inferred from class name
class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


# 业务底座 1：Workspace
class WorkspaceBase(SQLModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        # 名称去掉首尾空格后必须有内容。
        value = value.strip()
        if not value:
            raise ValueError("Workspace name cannot be empty")
        return value


class Workspace(WorkspaceBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    updated_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner: User | None = Relationship(back_populates="workspaces")
    inputs: list[WorkspaceInput] = Relationship(
        back_populates="workspace", cascade_delete=True
    )
    group_portraits: list[GroupPortrait] = Relationship(
        back_populates="workspace", cascade_delete=True
    )
    analyses: list[WorkspaceAnalysis] = Relationship(
        back_populates="workspace", cascade_delete=True
    )


class WorkspaceCreate(WorkspaceBase):
    pass


class WorkspaceUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str:
        # 未传名称时保留原值；显式传 null 或空白名称时拒绝更新。
        if value is None or not value.strip():
            raise ValueError("Workspace name cannot be empty")
        return value.strip()


class WorkspacePublic(WorkspaceBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class WorkspacesPublic(SQLModel):
    data: list[WorkspacePublic]
    count: int


# Workspace 输入资料：文字保存在数据库，文件保存在本地目录。
class WorkspaceInput(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    kind: str = Field(max_length=10)
    content: str | None = None
    filename: str | None = Field(default=None, max_length=255)
    content_type: str | None = Field(default=None, max_length=255)
    storage_key: str | None = Field(default=None, max_length=255)
    size_bytes: int | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    active: bool = Field(default=True, index=True)
    archived_at: datetime | None = None
    extracted_with: str | None = Field(default=None, max_length=100)
    workspace: Workspace | None = Relationship(back_populates="inputs")


class WorkspaceTextCreate(SQLModel):
    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Text content cannot be empty")
        return value


class WorkspaceInputPublic(SQLModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    kind: str
    content: str | None
    filename: str | None
    content_type: str | None
    size_bytes: int | None
    created_at: datetime
    active: bool
    archived_at: datetime | None


class WorkspaceInputsPublic(SQLModel):
    data: list[WorkspaceInputPublic]
    count: int


# 集团画像正式结果；Agent 的运行状态由 LangGraph 检查点单独保存。
class GroupPortrait(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("workspace_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    status: str = Field(default="draft", max_length=20)
    content: dict = Field(default_factory=dict, sa_type=JSONB)
    source_input_ids: list[str] = Field(default_factory=list, sa_type=JSONB)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
    confirmed_at: datetime | None = None
    workspace: Workspace | None = Relationship(back_populates="group_portraits")


# 每类业务分析在 Workspace 内保存一份当前结果，来源和依赖用于识别过期结果。
class WorkspaceAnalysis(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    kind: str = Field(max_length=32)
    status: str = Field(default="draft", max_length=20)
    content: dict = Field(default_factory=dict, sa_type=JSONB)
    source_input_ids: list[str] = Field(default_factory=list, sa_type=JSONB)
    dependencies: dict = Field(default_factory=dict, sa_type=JSONB)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
    confirmed_at: datetime | None = None
    workspace: Workspace | None = Relationship(back_populates="analyses")


# 共享的真实法律和判例资料；按文件哈希去重，正文按页保存以便核对引用。
class KnowledgeDocument(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    kind: str = Field(max_length=16, index=True)
    title: str = Field(max_length=500)
    jurisdiction: str = Field(max_length=100, index=True)
    source_url: str | None = Field(default=None, max_length=2000)
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    sha256: str = Field(max_length=64, unique=True, index=True)
    pages: list[str] = Field(default_factory=list, sa_type=JSONB)
    created_at: datetime = Field(default_factory=get_datetime_utc)


# 每个字段的值单独版本化；历史值保留但不能再次进入当前推理。
class WorkspaceFact(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    fact_key: str = Field(max_length=500, index=True)
    version: int
    value: dict = Field(default_factory=dict, sa_type=JSONB)
    status: str = Field(max_length=20)
    active: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    confirmed_at: datetime | None = None
    superseded_at: datetime | None = None


# 来源与值版本分开，增加同值来源时无需创建新的值版本。
class FactProvenance(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    fact_id: uuid.UUID = Field(
        foreign_key="workspacefact.id", nullable=False, ondelete="CASCADE", index=True
    )
    source_type: str = Field(max_length=20)
    source_id: uuid.UUID
    page: int | None = None
    quote: str
    active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    archived_at: datetime | None = None


class FactConflict(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    candidate: dict = Field(default_factory=dict, sa_type=JSONB)
    possible_fact_keys: list[str] = Field(default_factory=list, sa_type=JSONB)
    status: str = Field(default="conflict", max_length=20)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    resolved_at: datetime | None = None
    resolved_id: str | None = Field(default=None, max_length=100)


class WorkspaceChatMessage(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    role: str = Field(max_length=10)
    content: str
    created_at: datetime = Field(default_factory=get_datetime_utc)


class WorkspaceChatAction(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", nullable=False, ondelete="CASCADE", index=True
    )
    message_id: uuid.UUID = Field(
        foreign_key="workspacechatmessage.id", nullable=False, ondelete="CASCADE"
    )
    kind: str = Field(max_length=30)
    status: str = Field(default="proposed", max_length=20)
    payload: dict = Field(default_factory=dict, sa_type=JSONB)
    preview: dict = Field(default_factory=dict, sa_type=JSONB)
    base_version: str | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    completed_at: datetime | None = None
