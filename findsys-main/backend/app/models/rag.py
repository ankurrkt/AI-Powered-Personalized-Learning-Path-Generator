"""Persisted, public learning-source documents and their embedded chunks."""

from datetime import datetime, timezone

from ..extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class RagSource(db.Model):
    __tablename__ = "rag_sources"

    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(1000), nullable=False, unique=True)
    title = db.Column(db.String(300), nullable=False)
    source_domain = db.Column(db.String(255), nullable=False)
    skill_tags = db.Column(db.JSON, nullable=False, default=list)
    license_name = db.Column(db.String(120), nullable=False)
    license_url = db.Column(db.String(1000), nullable=False)
    content_hash = db.Column(db.String(64), nullable=True)
    last_synced_at = db.Column(db.DateTime(timezone=True), nullable=True)
    sync_error = db.Column(db.String(500), nullable=True)

    chunks = db.relationship(
        "RagChunk", back_populates="source", cascade="all, delete-orphan",
        order_by="RagChunk.chunk_index",
    )


class RagChunk(db.Model):
    __tablename__ = "rag_chunks"
    __table_args__ = (
        db.UniqueConstraint("source_id", "chunk_index", name="uq_rag_chunk_source_position"),
        db.Index("ix_rag_chunk_embedding_model", "embedding_model"),
    )

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("rag_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = db.Column(db.Integer, nullable=False)
    content = db.Column(db.Text, nullable=False)
    content_hash = db.Column(db.String(64), nullable=False)
    embedding = db.Column(db.JSON, nullable=False)
    embedding_model = db.Column(db.String(160), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    source = db.relationship("RagSource", back_populates="chunks")
