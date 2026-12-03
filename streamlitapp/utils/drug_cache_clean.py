"""Cache wrapper for RxNorm API"""
from .drug_database import (
    search_drugs,
    get_strengths_for_drug,
    init_db
)


def search_drugs_cached(query: str, limit: int = 10) -> list:
    """Wrapper for drug search."""
    return search_drugs(query, limit)


def get_strengths_for_drug_cached(rxcui: str) -> list:
    """Wrapper for getting drug strengths."""
    return get_strengths_for_drug(rxcui)


