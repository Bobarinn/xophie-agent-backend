"""Knowledge base schemas with comprehensive validation for RAG system."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from app.utils.validation_constants import FieldLimits, AllowedValues
from app.utils.validators import (
    sanitize_string,
    validate_no_html,
    validate_length,
    validate_allowed_values,
)


class KnowledgeBaseBase(BaseModel):
    """
    Base knowledge base schema with validation.
    
    Field Limits:
    - topic: 1-200 characters (optional)
    - content: 10-50000 characters (required)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    topic: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.KB_TOPIC_MIN,
        max_length=FieldLimits.KB_TOPIC_MAX,
        description="Topic or category for this knowledge base entry",
        examples=["dental procedures", "office policies", "insurance info"],
    )
    content: str = Field(
        min_length=FieldLimits.KB_CONTENT_MIN,
        max_length=FieldLimits.KB_CONTENT_MAX,
        description="The knowledge base content text",
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Optional location ID (null = org-wide)",
    )

    @field_validator('topic', mode='before')
    @classmethod
    def validate_topic(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate topic if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Topic")
        if len(v) > FieldLimits.KB_TOPIC_MAX:
            raise ValueError(f'topic must be no more than {FieldLimits.KB_TOPIC_MAX} characters')
        return v

    @field_validator('content', mode='before')
    @classmethod
    def validate_content(cls, v: str) -> str:
        """Sanitize and validate content."""
        if v is None:
            raise ValueError('content is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('content cannot be empty')
        v = validate_length(v, FieldLimits.KB_CONTENT_MIN, FieldLimits.KB_CONTENT_MAX, "content")
        return v


class KnowledgeBaseCreate(KnowledgeBaseBase):
    """Schema for creating knowledge base entry (text only, manual entry)."""
    pass


class FileUploadResponse(BaseModel):
    """Response after file upload with chunking information."""
    model_config = ConfigDict(from_attributes=True)
    
    document_id: UUID
    file_name: str
    file_type: str
    chunks_created: int
    organization_id: UUID
    status: str
    created_at: datetime


class KnowledgeBaseUpdate(BaseModel):
    """
    Schema for updating knowledge base entry.
    
    All fields are optional. Same validation rules apply.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    topic: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.KB_TOPIC_MIN,
        max_length=FieldLimits.KB_TOPIC_MAX,
    )
    content: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.KB_CONTENT_MIN,
        max_length=FieldLimits.KB_CONTENT_MAX,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Optional location ID (null = org-wide)",
    )

    @field_validator('topic', mode='before')
    @classmethod
    def validate_topic(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate topic if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Topic")
        return v

    @field_validator('content', mode='before')
    @classmethod
    def validate_content(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate content if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_length(v, FieldLimits.KB_CONTENT_MIN, FieldLimits.KB_CONTENT_MAX, "content")
        return v


class KnowledgeBase(KnowledgeBaseBase):
    """Knowledge base response schema with file and chunking metadata."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    file_size: Optional[int] = None
    chunk_index: Optional[int] = None
    chunk_count: Optional[int] = None
    page_number: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None
    location_id: Optional[UUID] = None
    created_at: datetime


class KnowledgeBaseDocument(BaseModel):
    """Knowledge base document (parent of chunks)."""
    model_config = ConfigDict(from_attributes=True)
    
    document_id: UUID
    organization_id: UUID
    document_type: str  # 'file' or 'text'
    file_name: Optional[str] = None
    file_type: Optional[str] = None  # 'pdf', 'docx', 'txt'
    file_size: Optional[int] = None
    file_storage_url: Optional[str] = None
    original_text: Optional[str] = None
    topic: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    location_id: Optional[UUID] = None
    chunk_count: int
    status: str  # 'active', 'archived', 'processing', 'failed'
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None


class KnowledgeBaseDocumentUpdate(BaseModel):
    """
    Schema for updating a document.
    
    Field Limits:
    - topic: 1-200 characters (optional)
    - original_text: for text entries only, will trigger re-chunking
    - metadata: JSON object (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)
    
    topic: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.KB_TOPIC_MIN,
        max_length=FieldLimits.KB_TOPIC_MAX,
    )
    original_text: Optional[str] = Field(
        default=None,
        description="For text entries only - updates will trigger re-chunking",
    )
    metadata: Optional[Dict[str, Any]] = Field(
        default=None,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Optional location ID (null = org-wide)",
    )

    @field_validator('topic', mode='before')
    @classmethod
    def validate_topic(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate topic if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Topic")
        return v

    @field_validator('original_text', mode='before')
    @classmethod
    def validate_original_text(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize original_text if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        # Large text limit for documents
        if len(v) > FieldLimits.DOCUMENT_MAX:
            raise ValueError(f'original_text must be no more than {FieldLimits.DOCUMENT_MAX} characters')
        return v


class KnowledgeBaseFileInfo(BaseModel):
    """Information about a document in the knowledge base (for listing)."""
    model_config = ConfigDict(from_attributes=True)
    
    document_id: UUID
    document_type: str  # 'file' or 'text'
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    file_size: Optional[int] = None
    file_storage_url: Optional[str] = None
    original_text_preview: Optional[str] = None
    topic: Optional[str] = None
    location_id: Optional[UUID] = None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class KnowledgeBaseSearchRequest(BaseModel):
    """
    Schema for advanced RAG search request with validation.
    
    Field Limits:
    - query: 2-1000 characters (required)
    - limit: 1-100 (default: 10)
    - alpha: 0-1 (default: 0.7)
    - expansion_method: "multi_query" or "hyde"
    - answer_model: valid OpenAI model name
    """
    model_config = ConfigDict(str_strip_whitespace=True)
    
    query: str = Field(
        min_length=FieldLimits.KB_SEARCH_QUERY_MIN,
        max_length=FieldLimits.KB_SEARCH_QUERY_MAX,
        description="Search query text",
        examples=["What are your office hours?", "Do you accept insurance?"],
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum number of results to return",
    )
    use_hybrid_search: bool = Field(
        default=True,
        description="Enable hybrid search (vector + BM25)",
    )
    use_reranking: bool = Field(
        default=True,
        description="Enable cross-encoder reranking",
    )
    alpha: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Vector search weight in hybrid search (0-1), 1-alpha for BM25",
    )
    use_query_expansion: bool = Field(
        default=True,
        description="Enable query expansion (multi-query or HyDE)",
    )
    expansion_method: str = Field(
        default="multi_query",
        description="Query expansion method",
        examples=["multi_query", "hyde"],
    )
    generate_answer: bool = Field(
        default=True,
        description="Generate LLM-synthesized answer from retrieved documents",
    )
    answer_model: str = Field(
        default="gpt-4o-mini",
        description="Model to use for answer generation",
        examples=["gpt-4o-mini", "gpt-4o"],
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Optional location filter (null = org-wide)",
    )

    @field_validator('query', mode='before')
    @classmethod
    def validate_query(cls, v: str) -> str:
        """Sanitize and validate search query."""
        if v is None:
            raise ValueError('query is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('query cannot be empty')
        v = validate_length(
            v,
            FieldLimits.KB_SEARCH_QUERY_MIN,
            FieldLimits.KB_SEARCH_QUERY_MAX,
            "query"
        )
        return v

    @field_validator('expansion_method', mode='before')
    @classmethod
    def validate_expansion_method(cls, v: str) -> str:
        """Validate expansion method is allowed."""
        if v is None:
            return "multi_query"
        v = sanitize_string(v).lower()
        return validate_allowed_values(v, AllowedValues.QUERY_EXPANSION_METHODS, "expansion_method")

    @field_validator('answer_model', mode='before')
    @classmethod
    def validate_answer_model(cls, v: str) -> str:
        """Validate answer model is allowed."""
        if v is None:
            return "gpt-4o-mini"
        v = sanitize_string(v)
        return validate_allowed_values(v, AllowedValues.ANSWER_MODELS, "answer_model")


class KnowledgeBaseSearchResult(BaseModel):
    """Search result with similarity scores."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    content: str
    topic: Optional[str] = None
    file_name: Optional[str] = None
    page_number: Optional[int] = None
    chunk_index: Optional[int] = None
    similarity_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Final similarity score (0-1, higher is better)",
    )
    vector_score: Optional[float] = None
    bm25_score: Optional[float] = None
    rerank_score: Optional[float] = None


class KnowledgeBaseSearchResponse(BaseModel):
    """Complete search response with generated answer and source documents."""
    model_config = ConfigDict(from_attributes=True)
    
    answer: Optional[str] = None
    sources: List[KnowledgeBaseSearchResult]
    expanded_queries: Optional[List[str]] = None
    query_method: str
