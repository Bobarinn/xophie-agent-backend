"""Advanced RAG search with hybrid search and reranking."""
import logging
from typing import List, Dict, Any
import numpy as np
from app.config import settings

logger = logging.getLogger(__name__)

# Initialize cross-encoder for reranking (lazy loading)
_cross_encoder = None


def get_cross_encoder():
    """
    Get or initialize cross-encoder for reranking.
    
    Cross-encoders provide better ranking accuracy than bi-encoders
    but are slower, so they're used only on top candidates.
    """
    global _cross_encoder
    if _cross_encoder is None:
        try:
            from sentence_transformers import CrossEncoder
            # ms-marco-MiniLM-L-6-v2 is a lightweight, effective cross-encoder for reranking
            _cross_encoder = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
            logger.info("Initialized cross-encoder for reranking")
        except ImportError:
            logger.warning("sentence-transformers not available. Reranking will be disabled.")
            return None
        except Exception as e:
            logger.warning(f"Failed to initialize cross-encoder: {str(e)}. Reranking will be disabled.")
            return None
    return _cross_encoder


async def hybrid_search(
    query: str,
    vector_results: List[Dict[str, Any]],
    all_documents: List[Dict[str, Any]],
    top_k: int = 10,
    alpha: float = 0.7
) -> List[Dict[str, Any]]:
    """
    Hybrid search: Combine vector similarity with BM25 keyword search.
    
    Hybrid search improves recall by combining semantic (vector) and
    lexical (keyword) search. Alpha controls the weighting:
    - alpha=0.7: 70% vector search, 30% BM25
    - alpha=1.0: Pure vector search
    - alpha=0.0: Pure BM25 keyword search
    
    Args:
        query: Search query text
        vector_results: Results from vector similarity search (with similarity scores)
        all_documents: All documents in the organization (for BM25 indexing)
        top_k: Number of results to return
        alpha: Weight for vector search (0-1). 1-alpha is weight for BM25
    
    Returns:
        List of documents with hybrid scores
    """
    try:
        from rank_bm25 import BM25Okapi
    except ImportError:
        logger.warning("rank-bm25 not available. Falling back to vector search only.")
        return [{"doc": r, "hybrid_score": r.get("similarity", 0.0), "vector_score": r.get("similarity", 0.0), "bm25_score": 0.0} for r in vector_results[:top_k]]
    
    if not all_documents:
        return []
    
    # Prepare documents for BM25 (tokenize)
    documents_texts = [doc.get("content", "") for doc in all_documents]
    tokenized_docs = [doc.lower().split() for doc in documents_texts]
    bm25 = BM25Okapi(tokenized_docs)
    
    # Get BM25 scores for query
    query_tokens = query.lower().split()
    bm25_scores = bm25.get_scores(query_tokens)
    
    # Normalize BM25 scores to 0-1 range
    if len(bm25_scores) > 0 and max(bm25_scores) > 0:
        bm25_scores = np.array(bm25_scores) / max(bm25_scores)
    else:
        bm25_scores = np.zeros(len(all_documents))
    
    # Create score map by document ID
    doc_scores = {}
    for idx, doc in enumerate(all_documents):
        doc_id = str(doc.get("id"))
        
        # Get vector score if document is in vector results
        vector_score = 0.0
        for vec_result in vector_results:
            if str(vec_result.get("id")) == doc_id:
                vector_score = vec_result.get("similarity", 0.0)
                break
        
        # Get BM25 score
        bm25_score = float(bm25_scores[idx]) if idx < len(bm25_scores) else 0.0
        
        # Combine scores (hybrid)
        hybrid_score = alpha * vector_score + (1 - alpha) * bm25_score
        
        doc_scores[doc_id] = {
            "doc": doc,
            "vector_score": vector_score,
            "bm25_score": bm25_score,
            "hybrid_score": hybrid_score
        }
    
    # Sort by hybrid score and return top_k * 2 (for reranking)
    ranked_docs = sorted(
        doc_scores.values(),
        key=lambda x: x["hybrid_score"],
        reverse=True
    )[:top_k * 2]
    
    logger.info(f"Hybrid search: {len(ranked_docs)} candidates (alpha={alpha})")
    return ranked_docs


async def rerank_results(
    query: str,
    candidates: List[Dict[str, Any]],
    top_k: int = 10
) -> List[Dict[str, Any]]:
    """
    Rerank search results using cross-encoder.
    
    Cross-encoders are more accurate than bi-encoders for ranking
    because they process query-document pairs together, but they're
    slower. Therefore, we use them only on top candidates.
    
    Args:
        query: Search query
        candidates: Candidate documents with scores from hybrid search
        top_k: Final number of results to return
    
    Returns:
        Reranked list of documents with final scores
    """
    if not candidates:
        return []
    
    cross_encoder = get_cross_encoder()
    
    # If cross-encoder not available, return original candidates
    if cross_encoder is None:
        logger.info("Cross-encoder not available, skipping reranking")
        return candidates[:top_k]
    
    try:
        # Prepare pairs for cross-encoder (query, document_content)
        # Limit content length to 512 tokens for efficiency
        pairs = []
        for candidate in candidates:
            content = candidate["doc"].get("content", "")
            # Truncate to ~512 characters (approximate token limit)
            truncated_content = content[:512] if len(content) > 512 else content
            pairs.append([query, truncated_content])
        
        # Get reranking scores (synchronous call)
        rerank_scores = cross_encoder.predict(pairs)
        
        # Combine with original hybrid scores
        # Final score: weighted combination of hybrid and rerank scores
        for idx, candidate in enumerate(candidates):
            rerank_score = float(rerank_scores[idx])
            # Normalize rerank score (typically ranges from -10 to 10)
            normalized_rerank = (rerank_score + 10) / 20.0  # Normalize to 0-1
            
            # Final score: 60% hybrid, 40% rerank (tuned for best results)
            candidate["rerank_score"] = rerank_score
            candidate["final_score"] = (
                0.6 * candidate["hybrid_score"] +
                0.4 * normalized_rerank
            )
        
        # Sort by final score
        reranked = sorted(
            candidates,
            key=lambda x: x["final_score"],
            reverse=True
        )[:top_k]
        
        logger.info(f"Reranked {len(candidates)} candidates to top {len(reranked)}")
        return reranked
        
    except Exception as e:
        logger.warning(f"Reranking failed: {str(e)}. Using original ranking.", exc_info=True)
        # Fallback to original ranking
        return candidates[:top_k]



