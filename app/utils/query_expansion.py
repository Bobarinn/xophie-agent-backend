"""Query expansion utilities for improved RAG retrieval."""
import logging
from typing import List
from openai import AsyncOpenAI
from app.config import settings

logger = logging.getLogger(__name__)


async def generate_multi_queries(
    query: str,
    model: str = "gpt-4o-mini",
    num_queries: int = 3
) -> List[str]:
    """
    Generate multiple related queries from a single query (multi-query expansion).
    
    This technique improves retrieval by searching with multiple related queries,
    which helps capture different aspects and phrasings of the user's intent.
    
    Args:
        query: Original user query
        model: OpenAI model to use for query generation
        num_queries: Number of related queries to generate (default: 3)
    
    Returns:
        List of expanded queries (includes original query)
    """
    if not settings.openai_api_key:
        raise ValueError("OpenAI API key not configured")
    
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    
    prompt = f"""You are a knowledgeable research assistant.
Your users are asking questions about a knowledge base that may contain procedures, policies, documentation, or other information.
For the given question, generate {num_queries} related questions that would help retrieve relevant information.

Guidelines:
- Each question should cover a different aspect or phrasing of the topic
- Questions should be concise and single-topic (avoid compound sentences)
- Focus on different keywords, synonyms, or perspectives
- Ensure each question is complete and directly related to the original inquiry
- Each question should be on a separate line without numbering or bullets

Original question: {query}

Generate {num_queries} related questions:"""
    
    try:
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a helpful research assistant that generates related search queries."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
        )
        
        content = response.choices[0].message.content.strip()
        # Split by newlines and clean up
        expanded_queries = [q.strip() for q in content.split("\n") if q.strip()]
        
        # Remove numbering if present (e.g., "1. ", "- ", etc.)
        cleaned_queries = []
        for q in expanded_queries:
            # Remove common prefixes
            q = q.lstrip("1234567890.-) ")
            if q:
                cleaned_queries.append(q)
        
        # Limit to requested number
        cleaned_queries = cleaned_queries[:num_queries]
        
        logger.info(f"Generated {len(cleaned_queries)} expanded queries from: {query[:50]}")
        return cleaned_queries
        
    except Exception as e:
        logger.warning(f"Failed to generate multi-queries, using original query: {str(e)}")
        return []


async def generate_hypothetical_answer(
    query: str,
    model: str = "gpt-4o-mini"
) -> str:
    """
    Generate a hypothetical answer to the query (HyDE - Hypothetical Document Embeddings).
    
    This technique improves retrieval by generating what an ideal answer might look like,
    then using that hypothetical answer to find similar documents in the vector space.
    
    Args:
        query: User query
        model: OpenAI model to use for answer generation
    
    Returns:
        Hypothetical answer text
    """
    if not settings.openai_api_key:
        raise ValueError("OpenAI API key not configured")
    
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    
    prompt = f"""You are a helpful expert assistant.
Based on the given question, provide an example answer that might be found in a knowledge base, 
documentation, or procedure manual.

The answer should:
- Be factual and specific
- Match the style and format of documentation
- Include relevant details that would appear in a comprehensive answer
- Be concise (2-3 sentences max)

Question: {query}

Provide an example answer:"""
    
    try:
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a helpful assistant that generates example answers for search queries."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
        )
        
        hypothetical_answer = response.choices[0].message.content.strip()
        logger.info(f"Generated hypothetical answer for query: {query[:50]}")
        return hypothetical_answer
        
    except Exception as e:
        logger.warning(f"Failed to generate hypothetical answer: {str(e)}")
        return ""



