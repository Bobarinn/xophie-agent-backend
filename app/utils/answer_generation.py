"""Answer generation utilities for RAG."""
import logging
from typing import List, Dict, Any
from openai import AsyncOpenAI
from app.config import settings

logger = logging.getLogger(__name__)


async def generate_augmented_answer(
    query: str,
    retrieved_documents: List[Dict[str, Any]],
    model: str = "gpt-4o-mini"
) -> str:
    """
    Generate an augmented answer from retrieved documents using LLM.
    
    Instead of returning raw chunks, this synthesizes the retrieved information
    into a coherent, comprehensive answer that directly addresses the user's query.
    
    Args:
        query: Original user query
        retrieved_documents: List of retrieved document chunks with metadata
        model: OpenAI model to use for answer generation
    
    Returns:
        Generated answer text
    """
    if not settings.openai_api_key:
        raise ValueError("OpenAI API key not configured")
    
    if not retrieved_documents:
        return "I couldn't find any relevant information to answer your question."
    
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    
    # Prepare context from retrieved documents
    context_parts = []
    for idx, doc in enumerate(retrieved_documents, 1):
        content = doc.get("content", "")
        file_name = doc.get("file_name", "Unknown")
        page_number = doc.get("page_number")
        topic = doc.get("topic")
        
        # Build source citation
        source_info = f"[Source: {file_name}"
        if page_number:
            source_info += f", page {page_number}"
        if topic:
            source_info += f", topic: {topic}"
        source_info += "]"
        
        context_parts.append(f"Document {idx} {source_info}:\n{content}\n")
    
    context = "\n---\n".join(context_parts)
    
    # Limit context length to avoid token limits (rough estimate: 1 token ≈ 4 chars)
    max_context_chars = 8000  # ~2000 tokens
    if len(context) > max_context_chars:
        context = context[:max_context_chars] + "\n... (additional context truncated)"
    
    system_prompt = """You are a helpful assistant that answers questions based on provided documentation.
Your goal is to synthesize information from the retrieved documents into a clear, comprehensive answer.

Guidelines:
- Answer the question directly and accurately based ONLY on the provided documents
- If the documents don't contain enough information, say so clearly
- Cite specific sources when referencing information (e.g., "According to [Source: filename]...")
- If information is found in multiple documents, synthesize it coherently
- Be concise but thorough
- If the question can't be fully answered from the documents, state what information is available
- Use a professional, informative tone suitable for documentation/knowledge base"""
    
    user_prompt = f"""Question: {query}

Context from knowledge base:
{context}

Based on the context above, provide a comprehensive answer to the question. If the context doesn't contain enough information to fully answer the question, explain what information is available and what is missing."""
    
    try:
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.3,  # Lower temperature for more factual, consistent answers
        )
        
        answer = response.choices[0].message.content.strip()
        logger.info(f"Generated augmented answer for query: {query[:50]}")
        return answer
        
    except Exception as e:
        logger.error(f"Failed to generate augmented answer: {str(e)}", exc_info=True)
        # Fallback: return a summary of retrieved documents
        return f"I found {len(retrieved_documents)} relevant document(s), but encountered an error generating a synthesized answer. Here are the key excerpts:\n\n" + "\n\n".join([doc.get("content", "")[:200] + "..." for doc in retrieved_documents[:3]])



