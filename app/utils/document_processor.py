"""Document processing utilities for RAG knowledge base."""
import logging
from typing import List, Dict, Any, Optional
from io import BytesIO
import re

logger = logging.getLogger(__name__)


class DocumentChunk:
    """Represents a chunk of a document with metadata."""
    
    def __init__(
        self,
        content: str,
        chunk_index: int,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.content = content
        self.chunk_index = chunk_index
        self.metadata = metadata or {}


async def extract_text_from_pdf(file_content: bytes) -> List[DocumentChunk]:
    """
    Extract and chunk text from PDF using semantic chunking with overlap.
    
    Strategy: Extract text per page, then chunk semantically with overlap
    for context preservation.
    
    Args:
        file_content: PDF file bytes
    
    Returns:
        List of DocumentChunk objects with page numbers
    """
    try:
        from pypdf import PdfReader
        
        pdf_file = BytesIO(file_content)
        reader = PdfReader(pdf_file)
        
        chunks = []
        full_text = ""
        page_texts = []
        
        # Extract text with page numbers
        for page_num, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text()
                if text.strip():
                    full_text += f"\n\n[Page {page_num}]\n{text}"
                    page_texts.append({"page": page_num, "text": text})
            except Exception as e:
                logger.warning(f"Error extracting text from page {page_num}: {str(e)}")
                continue
        
        if not full_text.strip():
            raise ValueError("No text content found in PDF")
        
        # Semantic chunking with overlap
        text_chunks = semantic_chunk_with_overlap(
            full_text,
            chunk_size=1000,  # ~1000 chars per chunk
            overlap=200  # 200 char overlap for context
        )
        
        for idx, chunk_text in enumerate(text_chunks):
            # Determine page number (approximate)
            page_num = determine_page_for_chunk(chunk_text, page_texts)
            
            chunks.append(DocumentChunk(
                content=chunk_text.strip(),
                chunk_index=idx,
                metadata={"page_number": page_num, "source": "pdf"}
            ))
        
        logger.info(f"Extracted {len(chunks)} chunks from PDF ({len(reader.pages)} pages)")
        return chunks
        
    except ImportError:
        raise Exception("pypdf package is required for PDF processing. Install with: pip install pypdf")
    except Exception as e:
        logger.error(f"Error extracting PDF: {str(e)}", exc_info=True)
        raise Exception(f"Failed to process PDF: {str(e)}")


async def extract_text_from_docx(file_content: bytes) -> List[DocumentChunk]:
    """
    Extract and chunk text from DOCX file.
    
    Args:
        file_content: DOCX file bytes
    
    Returns:
        List of DocumentChunk objects
    """
    try:
        from docx import Document
        
        doc_file = BytesIO(file_content)
        doc = Document(doc_file)
        
        # Extract all paragraphs
        paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
        full_text = "\n\n".join(paragraphs)
        
        if not full_text.strip():
            raise ValueError("No text content found in DOCX")
        
        # Semantic chunking with overlap
        text_chunks = semantic_chunk_with_overlap(
            full_text,
            chunk_size=1000,
            overlap=200
        )
        
        chunks = []
        for idx, chunk_text in enumerate(text_chunks):
            chunks.append(DocumentChunk(
                content=chunk_text.strip(),
                chunk_index=idx,
                metadata={"source": "docx"}
            ))
        
        logger.info(f"Extracted {len(chunks)} chunks from DOCX")
        return chunks
        
    except ImportError:
        raise Exception("python-docx package is required for DOCX processing. Install with: pip install python-docx")
    except Exception as e:
        logger.error(f"Error extracting DOCX: {str(e)}", exc_info=True)
        raise Exception(f"Failed to process DOCX: {str(e)}")


def extract_text_from_txt(content: str) -> List[DocumentChunk]:
    """
    Extract and chunk text from plain text content.
    
    Args:
        content: Plain text content
    
    Returns:
        List of DocumentChunk objects
    """
    if not content.strip():
        raise ValueError("No text content provided")
    
    text_chunks = semantic_chunk_with_overlap(
        content,
        chunk_size=1000,
        overlap=200
    )
    
    chunks = []
    for idx, chunk_text in enumerate(text_chunks):
        chunks.append(DocumentChunk(
            content=chunk_text.strip(),
            chunk_index=idx,
            metadata={"source": "txt"}
        ))
    
    logger.info(f"Created {len(chunks)} chunks from text")
    return chunks


def semantic_chunk_with_overlap(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 200
) -> List[str]:
    """
    Chunk text semantically with overlap to preserve context.
    
    Strategy:
    1. Split by paragraphs first (preserves semantic meaning)
    2. Combine paragraphs into chunks with size limit
    3. Add overlap between chunks to maintain context
    4. Fallback to sentence-level splitting if no paragraphs
    
    Args:
        text: Text to chunk
        chunk_size: Target chunk size in characters
        overlap: Overlap size in characters between chunks
    
    Returns:
        List of text chunks
    """
    # Split by paragraphs first (double newline)
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
    
    chunks = []
    current_chunk = []
    current_size = 0
    
    for para in paragraphs:
        para_size = len(para)
        
        # If adding this paragraph exceeds chunk size, save current chunk
        if current_size + para_size > chunk_size and current_chunk:
            chunks.append('\n\n'.join(current_chunk))
            
            # Start new chunk with overlap (last paragraph or portion of it)
            if len(current_chunk) >= 1:
                overlap_text = current_chunk[-1]
                # If overlap text is too long, use last portion
                if len(overlap_text) > overlap:
                    overlap_text = overlap_text[-overlap:]
                current_chunk = [overlap_text] if overlap_text else []
                current_size = len(overlap_text) if current_chunk else 0
            else:
                current_chunk = []
                current_size = 0
        
        current_chunk.append(para)
        current_size += para_size
    
    # Add final chunk
    if current_chunk:
        chunks.append('\n\n'.join(current_chunk))
    
    # If no paragraphs found, split by sentences
    if not chunks or (len(chunks) == 1 and len(chunks[0]) < 100):
        sentences = re.split(r'(?<=[.!?])\s+', text)
        if len(sentences) > 1:
            current_chunk = []
            current_size = 0
            
            for sentence in sentences:
                sent_size = len(sentence)
                if current_size + sent_size > chunk_size and current_chunk:
                    chunks.append(' '.join(current_chunk))
                    # Overlap: keep last 2-3 sentences
                    overlap_sents = current_chunk[-3:] if len(current_chunk) >= 3 else current_chunk[-1:]
                    overlap_text = ' '.join(overlap_sents)
                    if len(overlap_text) > overlap:
                        overlap_text = overlap_text[-overlap:]
                    current_chunk = [overlap_text] if overlap_text else []
                    current_size = len(overlap_text) if current_chunk else 0
                
                current_chunk.append(sentence)
                current_size += sent_size
            
            if current_chunk:
                chunks.append(' '.join(current_chunk))
    
    # If still no chunks (single sentence or very short text), return as-is
    return chunks if chunks else [text]


def determine_page_for_chunk(chunk_text: str, page_texts: List[Dict[str, Any]]) -> Optional[int]:
    """
    Determine which page a chunk likely belongs to (approximate).
    
    Args:
        chunk_text: Text content of the chunk
        page_texts: List of dicts with 'page' and 'text' keys
    
    Returns:
        Page number or None if cannot determine
    """
    if not page_texts or not chunk_text:
        return None
    
    chunk_lower = chunk_text.lower()
    chunk_words = set(chunk_lower.split()[:20])  # First 20 words for matching
    
    # Try to find page with most word matches
    best_match = None
    best_score = 0
    
    for page_info in page_texts:
        page_text_lower = page_info["text"].lower()
        page_words = set(page_text_lower.split())
        
        # Count common words
        common_words = chunk_words.intersection(page_words)
        score = len(common_words)
        
        if score > best_score:
            best_score = score
            best_match = page_info["page"]
    
    return best_match if best_score > 3 else None  # Require at least 3 word matches



