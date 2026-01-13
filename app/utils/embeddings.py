"""Embedding generation utilities for RAG."""
import logging
from typing import List
import openai
from app.config import settings

logger = logging.getLogger(__name__)


async def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for texts using OpenAI API.
    
    Uses text-embedding-3-small (1536 dimensions) for cost-effectiveness.
    For better quality, use text-embedding-3-large (3072 dimensions) but
    it's more expensive.
    
    Args:
        texts: List of text strings to embed
    
    Returns:
        List of embedding vectors (each is a list of floats)
    
    Raises:
        ValueError: If OpenAI API key is not configured
        Exception: If embedding generation fails
    """
    if not settings.openai_api_key:
        raise ValueError("OpenAI API key not configured. Set OPENAI_API_KEY in environment variables.")
    
    try:
        from openai import AsyncOpenAI
        
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        
        # Use batch API for efficiency (OpenAI handles batching)
        response = await client.embeddings.create(
            model="text-embedding-3-small",  # 1536 dimensions, cost-effective
            # Alternative: "text-embedding-3-large" for 3072 dimensions (better quality, more expensive)
            input=texts
        )
        
        embeddings = [item.embedding for item in response.data]
        logger.info(f"Generated {len(embeddings)} embeddings using text-embedding-3-small")
        return embeddings
        
    except Exception as e:
        if hasattr(e, 'status_code'):
            logger.error(f"OpenAI API error generating embeddings: {str(e)}", exc_info=True)
            raise Exception(f"OpenAI API error: {str(e)}")
        else:
            logger.error(f"Error generating embeddings: {str(e)}", exc_info=True)
            raise Exception(f"Failed to generate embeddings: {str(e)}")


async def generate_query_embedding(query: str) -> List[float]:
    """
    Generate embedding for a single query string.
    
    Args:
        query: Query text to embed
    
    Returns:
        Embedding vector as list of floats
    """
    embeddings = await generate_embeddings([query])
    return embeddings[0]

