import requests
import re
from typing import Optional
import logging

RXNORM_API_BASE = "https://rxnav.nlm.nih.gov/REST"

logger = logging.getLogger(__name__)


def init_db():
    """
    Initialize function for compatibility.
    With RxNorm API, no local database initialization is needed.
    """
    pass


def search_drugs(query: str, limit: int = 10) -> list:
    """
    Search for drugs using RxNorm API with caching.
    
    Uses the /drugs endpoint which searches for drug names and returns
    information about drugs with matching names.
    
    Args:
        query: Search query string (e.g., "Lisinopril" or "Lipitor")
        limit: Maximum number of results to return (1-100)
        
    Returns:
        List of drug dictionaries with generic_name, brand_name, strength, form
    """
    if not query or len(query.strip()) < 2:
        return []
    
    return _search_drugs_cached(query, limit)


def _search_drugs_cached(query: str, limit: int) -> list:
    """
    Internal cached version of drug search.
    Uses Streamlit caching to avoid repeated API calls.
    """
    try:
        # Use the /drugs endpoint for name-based search
        params = {
            "name": query,
            "search": 1  # Normalized search (handles abbreviations, word order, etc.)
        }
        
        response = requests.get(f"{RXNORM_API_BASE}/drugs.json", params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        drugs = []
        
        if "drugGroup" in data and "conceptGroup" in data["drugGroup"]:
            for group in data["drugGroup"]["conceptGroup"]:
                if "concept" not in group:
                    continue
                    
                for concept in group["concept"][:limit]:
                    drug_info = {
                        "rxcui": concept.get("rxcui"),
                        "generic_name": concept.get("name", ""),
                        "brand_name": "",
                        "strength": "",
                        "form": "",
                        "drug_id": concept.get("rxcui")
                    }
                    
                    # Fetch additional details for this RxCUI
                    details = _get_drug_details(concept.get("rxcui"))
                    if details:
                        drug_info.update(details)
                    
                    drugs.append(drug_info)
                    
                    if len(drugs) >= limit:
                        return drugs
        
        return drugs
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error searching RxNorm API: {e}")
        return []


def _get_drug_details(rxcui: str) -> dict:
    """
    Fetch additional drug details using the properties endpoint (cached).
    
    Args:
        rxcui: RxCUI identifier from RxNorm
        
    Returns:
        Dictionary with drug properties (strength, form, etc.)
    """
    if not rxcui:
        return {}
    
    return _get_drug_details_cached(rxcui)


def _get_drug_details_cached(rxcui: str) -> dict:
    """
    Internal cached version of drug detail fetching.
    """
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/properties.json",
            timeout=10
        )
        response.raise_for_status()
        data = response.json()
        
        details = {}
        
        if "properties" in data:
            props = data["properties"]
            
            # Extract strength and form from the name
            full_name = props.get("name", "")
            details["full_name"] = full_name
            
            # Try to extract strength and form
            strength, form = _parse_strength_and_form(full_name)
            details["strength"] = strength
            details["form"] = form
            details["synonym"] = props.get("synonym", "")
            
            # Determine if brand or generic
            tty = props.get("tty", "")
            if tty in ["BN", "BPCK"]:  # Brand Name
                details["brand_name"] = props.get("name", "")
                details["generic_name"] = details.get("generic_name", "")
        
        return details
        
    except requests.exceptions.RequestException as e:
        logger.debug(f"Error fetching drug details for {rxcui}: {e}")
        return {}


def _parse_strength_and_form(full_name: str) -> tuple:
    """
    Parse strength and form from a full drug name.
    
    Args:
        full_name: Full drug name string (e.g., "Lisinopril 10 MG Oral Tablet")
        
    Returns:
        Tuple of (strength, form)
    """
    strength = ""
    form = ""
    
    # Common form keywords
    form_keywords = [
        "tablet", "capsule", "injection", "inhaler", "patch", "cream",
        "ointment", "gel", "suspension", "solution", "spray", "drops",
        "powder", "liquid", "syrup"
    ]
    
    name_lower = full_name.lower()
    
    # Extract form
    for keyword in form_keywords:
        if keyword in name_lower:
            form = keyword.capitalize()
            break
    
    # Extract strength (look for pattern like "10 MG" or "10mg")
    strength_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|units?|%|meq)', name_lower)
    if strength_match:
        # Find the full strength string in original case
        strength_start = strength_match.start()
        strength_end = strength_match.end()
        strength = full_name[strength_start:strength_end].strip()
    
    return strength, form


def get_drug_by_name(generic_name: str) -> Optional[dict]:
    """
    Get a specific drug by name using RxNorm API (cached).
    
    Args:
        generic_name: Drug name to look up
        
    Returns:
        Drug dictionary with RxNorm data or None if not found
    """
    if not generic_name or len(generic_name.strip()) < 2:
        return None
    
    return _get_drug_by_name_cached(generic_name)


def _get_drug_by_name_cached(generic_name: str) -> Optional[dict]:
    """
    Internal cached version of drug lookup.
    """
    try:
        # Use findRxcuiByString endpoint for direct name lookup
        params = {
            "name": generic_name,
            "search": 0  # Exact match
        }
        
        response = requests.get(f"{RXNORM_API_BASE}/rxcui.json", params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if "idGroup" in data and "rxnormId" in data["idGroup"]:
            rxcui = data["idGroup"]["rxnormId"][0]
            
            # Fetch full details
            details = _get_drug_details(rxcui)
            if details:
                details["rxcui"] = rxcui
                details["drug_id"] = rxcui
                details["generic_name"] = generic_name
                return details
        
        return None
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error looking up drug {generic_name}: {e}")
        return None


def get_all_drugs() -> list:
    """
    Get all drugs is not supported with RxNorm API.
    Returns empty list as the API doesn't provide bulk dumps.
    For this use case, users should search for specific medications instead.
    
    Returns:
        Empty list
    """
    logger.warning("get_all_drugs() is not supported with RxNorm API. Use search_drugs() instead.")
    return []
