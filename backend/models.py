from datetime import datetime
from sqlalchemy import (Column, Integer, String, Float, Boolean, DateTime, Date, Text,
                        ForeignKey, JSON)
from sqlalchemy.orm import relationship
from database import Base


def now():
    return datetime.utcnow()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(120), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=now)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    doc_type = Column(String(20), nullable=False)  # syllabus | study_material | past_paper
    size_bytes = Column(Integer, default=0)
    status = Column(String(20), default="pending")  # pending|processing|ready|failed
    error = Column(Text)
    page_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)
    questions = relationship("PastPaperQuestion", cascade="all, delete-orphan", back_populates="document")


class Topic(Base):
    """Hierarchy: unit -> topic -> subtopic. Quizzes/diagnostics run at the 'topic' level."""
    __tablename__ = "topics"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    parent_id = Column(Integer, ForeignKey("topics.id"), nullable=True)
    kind = Column(String(10), nullable=False)  # unit | topic | subtopic
    name = Column(String(255), nullable=False)
    description = Column(Text)  # comma separated subtopics, used as retrieval context
    position = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now)


class PastPaperQuestion(Base):
    __tablename__ = "past_paper_questions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    question_text = Column(Text, nullable=False)
    marks = Column(Float)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=True)
    similarity = Column(Float)
    status = Column(String(15), default="mapped")  # mapped | unclassified
    document = relationship("Document", back_populates="questions")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    mode = Column(String(15), default="topic")  # topic | full
    status = Column(String(15), default="in_progress")  # in_progress | submitted
    score = Column(Float, default=0)
    total = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)
    submitted_at = Column(DateTime)
    questions = relationship("QuizQuestion", cascade="all, delete-orphan", order_by="QuizQuestion.id")


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    id = Column(Integer, primary_key=True)
    attempt_id = Column(Integer, ForeignKey("quiz_attempts.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    question = Column(Text, nullable=False)
    question_type = Column(String(20), nullable=False)  # multiple_choice | short_answer
    options = Column(JSON)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text)
    citation = Column(JSON)
    source_context = Column(JSON)
    topic = relationship("Topic")


class StudentAnswer(Base):
    __tablename__ = "student_answers"
    id = Column(Integer, primary_key=True)
    attempt_id = Column(Integer, ForeignKey("quiz_attempts.id"), index=True, nullable=False)
    question_id = Column(Integer, ForeignKey("quiz_questions.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), index=True, nullable=False)
    answer = Column(Text)
    is_correct = Column(Boolean, default=False)
    feedback = Column(Text)
    created_at = Column(DateTime, default=now)
    question = relationship("QuizQuestion")


class RevisionPlan(Base):
    __tablename__ = "revision_plans"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    days = Column(Integer, nullable=False)
    hours_per_day = Column(Float, nullable=False)
    start_date = Column(Date, nullable=False)
    plan = Column(JSON, nullable=False)
    summary = Column(Text)
    generated_by = Column(String(30))  # gemini | algorithm_fallback
    trigger = Column(String(20), default="manual")  # manual | quiz_update
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now)


class ChatMessage(Base):
    __tablename__ = "chat_history"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    role = Column(String(10), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    citations = Column(JSON)
    grounded = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now)
