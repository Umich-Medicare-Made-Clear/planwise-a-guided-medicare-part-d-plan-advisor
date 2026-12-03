"""Cache wrapper for RxNorm API"""
import streamlit as st
from .drug_database_clean import (
    search_drugs,
    get_strengths_for_drug,
    init_db
)


@st.cache_data(ttl=3600)
def search_drugs_cached(query: str, limit: int = 10) -> list:
    """Cached wrapper for drug search (1-hour TTL)."""
    return search_drugs(query, limit)


@st.cache_data(ttl=3600)
def get_strengths_for_drug_cached(rxcui: str) -> list:
    """Cached wrapper for getting drug strengths."""
    return get_strengths_for_drug(rxcui)
