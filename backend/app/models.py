from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, default="NORMAL_USER", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    conversations = relationship("Conversation", back_populates="user")


class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    title = Column(String, default="New conversation")
    is_pinned = Column(Boolean, default=False, nullable=False)
    closed_at = Column(DateTime, nullable=True)
    is_locked = Column(Boolean, default=False, nullable=False)
    lock_password_hash = Column(String, nullable=True)
    lock_version = Column(Integer, default=0, nullable=False)
    share_token_hash = Column(String, nullable=True, unique=True)
    context_summary = Column(Text, nullable=True)
    summary_through_message_id = Column(Integer, nullable=True)
    summary_updated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = relationship("User", back_populates="conversations")
    project = relationship("Project", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    conversations = relationship("Conversation", back_populates="project")


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    workflow = Column(String, nullable=True)
    citations_json = Column(Text, nullable=True)
    response_language = Column(String, nullable=True)
    response_language_label = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    conversation = relationship("Conversation", back_populates="messages")


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    original_name = Column(String, nullable=False)
    document_key = Column(String, default="", nullable=False)
    content_hash = Column(String, default="", nullable=False)
    document_type = Column(String, nullable=False)
    classification = Column(String, nullable=True)
    classification_confidence = Column(Float, nullable=True)
    classification_method = Column(String, nullable=True)
    version = Column(String, default="1")
    status = Column(String, default="pending")
    active = Column(Boolean, default=False, nullable=False)
    published = Column(Boolean, default=False, nullable=False)
    is_current = Column(Boolean, default=False, nullable=False)
    file_path = Column(String, nullable=False)
    page_count = Column(Integer, default=0)
    error = Column(Text, nullable=True)
    embedding_model = Column(String, nullable=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    published_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    indexed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    evidence = relationship("Evidence", back_populates="document", cascade="all, delete-orphan")


class Evidence(Base):
    __tablename__ = "evidence"
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    page_number = Column(Integer, nullable=True)
    heading = Column(String, nullable=True)
    section = Column(String, nullable=True)
    subsection = Column(String, nullable=True)
    parent_section = Column(String, nullable=True)
    text = Column(Text, nullable=False)
    embedding = Column(Text, nullable=True)
    embedding_model = Column(String, nullable=True)
    ordinal = Column(Integer, default=0)
    document = relationship("Document", back_populates="evidence")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor = Column(String, nullable=True)
    action = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
