"""RxNorm API - Clean medication search using RXCUI"""
import requests
import re
from typing import List, Optional

RXNORM_API_BASE = "https://rxnav.nlm.nih.gov/REST"


def init_db():
    """Initialize function (no-op with RxNorm API)."""
    pass


def search_drugs(query: str, limit: int = 10) -> list:
    """Search for drugs by generic name, return unique drugs by RXCUI."""
    if not query or len(query.strip()) < 2:
        return []
    
    try:
        query = query.strip()
        url = f"{RXNORM_API_BASE}/approximateTerm.json"
        params = {"term": query, "maxEntries": 100}
        
        response = requests.get(url, params=params, timeout=5)
        response.raise_for_status()
        data = response.json()
        
        if "approximateGroup" not in data or "candidate" not in data["approximateGroup"]:
            return []
        
        candidates = data["approximateGroup"]["candidate"]
        if not isinstance(candidates, list):
            candidates = [candidates]
        
        drugs = []
        seen_rxcuis = set()
        
        for candidate in candidates:
            rxcui = candidate.get("rxcui")
            if not rxcui or rxcui in seen_rxcuis:
                continue
            
            seen_rxcuis.add(rxcui)
            
            name = candidate.get("name", "")
            base_name = _extract_generic_name(name)
            
            drug_info = {
                "rxcui": rxcui,
                "generic_name": base_name,
                "brand_name": "",
                "strength": "",
                "form": "",
                "drug_id": rxcui
            }
            
            drugs.append(drug_info)
            
            if len(drugs) >= limit:
                break
        
        return drugs
        
    except requests.exceptions.Timeout:
        return []
    except Exception:
        return []


def _extract_generic_name(full_name: str) -> str:
    """Extract the generic drug name without strength/form."""
    base = full_name.split('[')[0].strip()
    
    base = re.sub(r'\s+\d+(\.\d+)?\s*(mg|mcg|g|units?|%|meq)\b.*', '', base, flags=re.IGNORECASE)
    
    base = re.sub(r'\s*(tablet|capsule|injection|inhaler|patch|cream|ointment|gel|suspension|solution|spray|drops|powder|liquid|syrup)\b.*', '', base, flags=re.IGNORECASE)
    
    return base.strip()


def _fetch_ndc_for_rxcui(rxcui: str) -> str:
    """Fetch NDC code for a specific RXCUI."""
    if not rxcui:
        return ""
    
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/ndcs.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        if "ndcList" in data and "ndc" in data["ndcList"] and data["ndcList"]["ndc"]:
            ndcs = data["ndcList"]["ndc"]
            if isinstance(ndcs, list):
                return ndcs[0]
            return ndcs
        
        return ""
    except Exception:
        return ""


def get_strengths_for_drug(rxcui: str) -> List[dict]:
    """Get all available strengths for a drug using its RXCUI. Includes RXCUI and NDC."""
    if not rxcui:
        return []
    
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/allrelated.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        print(f"DEBUG: allrelated response for RXCUI {rxcui}: {data}")
        
        strengths = []
        
        if "allRelatedGroup" not in data:
            print(f"DEBUG: No allRelatedGroup in response, trying related.json instead")
            return _get_strengths_from_related(rxcui)
        
        if "conceptGroup" not in data["allRelatedGroup"]:
            print(f"DEBUG: No conceptGroup in allRelatedGroup")
            return []
        
        seen_strengths = set()
        
        for group in data["allRelatedGroup"]["conceptGroup"]:
            if "concept" not in group:
                continue
            
            for concept in group["concept"]:
                name = concept.get("name", "")
                strength = _extract_strength(name)
                concept_rxcui = concept.get("rxcui", "")
                
                if strength and concept_rxcui:
                    form = _extract_form(name)
                    strength_key = f"{strength}|{form}"
                    
                    if strength_key not in seen_strengths:
                        seen_strengths.add(strength_key)
                        
                        ndc = _fetch_ndc_for_rxcui(concept_rxcui)
                        
                        strengths.append({
                            "strength": strength,
                            "form": form,
                            "name": name,
                            "rxcui": concept_rxcui,
                            "ndc": ndc
                        })
        
        print(f"DEBUG: Found {len(strengths)} strengths for RXCUI {rxcui}")
        return strengths[:20] if strengths else []
    except Exception as e:
        print(f"DEBUG: Exception in get_strengths_for_drug: {e}")
        return []


def _get_strengths_from_related(rxcui: str) -> List[dict]:
    """Fallback: Try /related.json endpoint."""
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/related.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        print(f"DEBUG: related response for RXCUI {rxcui}: {data}")
        
        strengths = []
        
        if "relatedGroup" not in data or "conceptGroup" not in data["relatedGroup"]:
            print(f"DEBUG: No relatedGroup or conceptGroup")
            return []
        
        seen_strengths = set()
        
        for group in data["relatedGroup"]["conceptGroup"]:
            if "concept" not in group:
                continue
            
            for concept in group["concept"]:
                name = concept.get("name", "")
                strength = _extract_strength(name)
                concept_rxcui = concept.get("rxcui", "")
                
                if strength and concept_rxcui:
                    form = _extract_form(name)
                    strength_key = f"{strength}|{form}"
                    
                    if strength_key not in seen_strengths:
                        seen_strengths.add(strength_key)
                        
                        ndc = _fetch_ndc_for_rxcui(concept_rxcui)
                        
                        strengths.append({
                            "strength": strength,
                            "form": form,
                            "name": name,
                            "rxcui": concept_rxcui,
                            "ndc": ndc
                        })
        
        print(f"DEBUG: Found {len(strengths)} strengths via related endpoint")
        return strengths[:20] if strengths else []
    except Exception as e:
        print(f"DEBUG: Exception in _get_strengths_from_related: {e}")
        return []


def _extract_strength(full_name: str) -> str:
    """Extract strength from drug name."""
    name_lower = full_name.lower()
    strength_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|units?|%|meq)', name_lower)
    if strength_match:
        return full_name[strength_match.start():strength_match.end()].strip()
    return ""


def _extract_form(full_name: str) -> str:
    """Extract form from drug name."""
    form_keywords = [
        "tablet", "capsule", "injection", "inhaler", "patch", "cream",
        "ointment", "gel", "suspension", "solution", "spray", "drops",
        "powder", "liquid", "syrup"
    ]
    
    name_lower = full_name.lower()
    for keyword in form_keywords:
        if keyword in name_lower:
            return keyword.capitalize()
    return ""


def get_drug_by_name(generic_name: str) -> Optional[dict]:
    """Get a specific drug by generic name."""
    if not generic_name or len(generic_name.strip()) < 2:
        return None
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui.json",
            params={"name": generic_name, "search": 0},
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        if "idGroup" not in data or "rxnormId" not in data["idGroup"]:
            return None
        
        rxcui = data["idGroup"]["rxnormId"][0]
        return {
            "rxcui": rxcui,
            "generic_name": generic_name,
            "drug_id": rxcui
        }
    except Exception:
        return None


def get_all_drugs() -> list:
    """Get all drugs (not supported)."""
    return []

