from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text

from app.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)

    filename = Column(String, nullable=False)
    # Name of the copy saved in UPLOAD_DIR (a UUID, so uploads never collide).
    stored_filename = Column(String, nullable=True)
    file_type = Column(String, nullable=False)

    language = Column(String, nullable=True)

    content = Column(Text, nullable=True)
    chunk_count = Column(Integer, nullable=False, default=0, server_default="0")

    created_at = Column(DateTime, default=datetime.utcnow)
