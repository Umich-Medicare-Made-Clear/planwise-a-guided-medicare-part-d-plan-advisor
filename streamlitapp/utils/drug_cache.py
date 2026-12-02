"""
Streamlit caching wrapper for drug database functions.
Uses Streamlit's @st.cache_data decorator to avoid repeated API calls.
"""

import streamlit as st
from . import drug_database
from typing import Optional, List


@st.cache_data(ttl=3600)  # Cache for 1 hour
def search_drugs_cached(query: str, limit: int = 10) -> list:
    """
    Cached version of search_drugs using Streamlit's cache.
    Results are cached for 1 hour to avoid repeated API calls.
    
    Args:
        query: Search query string (e.g., "Lisinopril" or "Lipitor")
        limit: Maximum number of results to return (1-100)
        
    Returns:
        List of drug dictionaries from RxNorm API
    """
    return drug_database.search_drugs(query, limit)


@st.cache_data(ttl=3600)  # Cache for 1 hour
def get_drug_by_name_cached(generic_name: str) -> Optional[dict]:
    """
    Cached version of get_drug_by_name using Streamlit's cache.
    Results are cached for 1 hour.
    
    Args:
        generic_name: Drug name to look up
        
    Returns:
        Drug dictionary with RxNorm data or None if not found
    """
    return drug_database.get_drug_by_name(generic_name)


@st.cache_data(ttl=3600)  # Cache for 1 hour
def get_strengths_for_drug_cached(rxcui: str) -> List[dict]:
    """
    Cached version of get_strengths_for_drug.
    Returns all available strengths/formulations for a drug.
    Results are cached for 1 hour.
    
    Args:
        rxcui: RxNorm Concept Unique Identifier
        
    Returns:
        List of dicts with 'strength' and 'form'
    """
    return drug_database.get_strengths_for_drug(rxcui)


def init_db():
    """
    Initialize function (no-op with RxNorm API).
    """
    drug_database.init_db()


def get_all_drugs() -> list:
    """
    Get all drugs (not supported with RxNorm API).
    
    Returns:
        Empty list
    """
    return drug_database.get_all_drugs()
