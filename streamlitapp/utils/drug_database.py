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


def get_strengths_for_drug(rxcui: str) -> List[dict]:
    """Get all available strengths for a drug using its RXCUI."""
    if not rxcui:
        return []
    
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/allrelated.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        strengths = []
        
        if "allRelatedGroup" not in data or "conceptGroup" not in data["allRelatedGroup"]:
            return []
        
        seen_strengths = set()
        
        for group in data["allRelatedGroup"]["conceptGroup"]:
            if "concept" not in group:
                continue
            
            for concept in group["concept"]:
                name = concept.get("name", "")
                strength = _extract_strength(name)
                
                if strength:
                    form = _extract_form(name)
                    strength_key = f"{strength}|{form}"
                    
                    if strength_key not in seen_strengths:
                        seen_strengths.add(strength_key)
                        strengths.append({
                            "strength": strength,
                            "form": form,
                            "name": name,
                            "rxcui": concept.get("rxcui", "")
                        })
        
        return strengths[:20] if strengths else []
    except Exception:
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



def init_db():
    """Initialize function (no-op with RxNorm API)."""
    pass


def search_drugs(query: str, limit: int = 10) -> list:
    """Search for drugs using RxNorm API."""
    if not query or len(query.strip()) < 2:
        return []
    
    try:
        query = query.strip()
        url = f"{RXNORM_API_BASE}/approximateTerm.json"
        params = {"term": query, "maxEntries": limit * 3}
        
        response = requests.get(url, params=params, timeout=5)
        response.raise_for_status()
        data = response.json()
        
        drugs = []
        seen_names = set()
        
        if "approximateGroup" not in data:
            return []
        
        approx_group = data["approximateGroup"]
        if "candidate" not in approx_group:
            return []
        
        candidates = approx_group["candidate"]
        if not isinstance(candidates, list):
            candidates = [candidates]
        
        for candidate in candidates:
            rxcui = candidate.get("rxcui")
            name = candidate.get("name", "")
            
            if not rxcui:
                continue
            
            base_name = _extract_base_drug_name(name)
            
            if base_name in seen_names:
                continue
            seen_names.add(base_name)
            
            drug_info = {
                "rxcui": rxcui,
                "generic_name": base_name,
                "brand_name": "",
                "strength": "",
                "form": "",
                "drug_id": rxcui
            }
            
            details = _get_drug_details(rxcui)
            if details:
                drug_info.update(details)
            
            drugs.append(drug_info)
            
            if len(drugs) >= limit:
                break
        
        return drugs
        
    except requests.exceptions.Timeout:
        return []
    except Exception as e:
        return []


def _extract_base_drug_name(full_name: str) -> str:
    """Extract base drug name without strength/form info."""
    base = full_name.split('[')[0].strip()
    
    base = re.sub(r'\s+\d+(\.\d+)?\s*(mg|mcg|g|units?|%|meq)\b.*', '', base, flags=re.IGNORECASE)
    
    base = re.sub(r'\s*(tablet|capsule|injection|inhaler|patch|cream|ointment|gel|suspension|solution|spray|drops|powder|liquid|syrup)\b.*', '', base, flags=re.IGNORECASE)
    
    return base.strip()


def _get_drug_details(rxcui: str) -> dict:
    """Fetch additional drug details including NDC."""
    if not rxcui:
        return {}
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/properties.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        if "properties" not in data:
            return {}
        
        props = data["properties"]
        full_name = props.get("name", "")
        strength, form = _parse_strength_and_form(full_name)
        
        details = {
            "full_name": full_name,
            "strength": strength,
            "form": form,
            "synonym": props.get("synonym", "")
        }
        
        ndc = _get_ndc_for_rxcui(rxcui)
        if ndc:
            details["ndc"] = ndc
        
        return details
    except Exception as e:
        return {}


def _get_ndc_for_rxcui(rxcui: str) -> str:
    """Fetch NDC code for an RxCUI."""
    if not rxcui:
        return ""
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/ndcs.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        if "ndcList" in data and "ndc" in data["ndcList"]:
            ndcs = data["ndcList"]["ndc"]
            if isinstance(ndcs, list) and len(ndcs) > 0:
                return ndcs[0]
            elif isinstance(ndcs, str):
                return ndcs
        return ""
    except Exception as e:
        return ""


def _parse_strength_and_form(full_name: str) -> tuple:
    """Parse strength and form from drug name."""
    strength = ""
    form = ""
    
    form_keywords = [
        "tablet", "capsule", "injection", "inhaler", "patch", "cream",
        "ointment", "gel", "suspension", "solution", "spray", "drops",
        "powder", "liquid", "syrup"
    ]
    
    name_lower = full_name.lower()
    for keyword in form_keywords:
        if keyword in name_lower:
            form = keyword.capitalize()
            break
    
    strength_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|units?|%|meq)', name_lower)
    if strength_match:
        strength = full_name[strength_match.start():strength_match.end()].strip()
    
    return strength, form


def get_drug_by_name(generic_name: str) -> Optional[dict]:
    """Get a specific drug by name."""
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
        details = _get_drug_details(rxcui)
        
        if details:
            details["rxcui"] = rxcui
            details["drug_id"] = rxcui
            details["generic_name"] = generic_name
            return details
        return None
    except Exception as e:
        return None


def get_all_drugs() -> list:
    """Get all drugs (not supported)."""
    return []


def get_strengths_for_drug(rxcui: str) -> List[dict]:
    """Get all available strengths/formulations for a specific drug."""
    if not rxcui:
        return []
    
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/allrelatedbranded.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        strengths = []
        
        if "allRelatedGroup" not in data or "conceptGroup" not in data["allRelatedGroup"]:
            return []
        
        seen_strengths = set()
        
        for group in data["allRelatedGroup"]["conceptGroup"]:
            if "concept" not in group:
                continue
            
            for concept in group["concept"]:
                name = concept.get("name", "")
                details = _parse_strength_and_form(name)
                
                strength_key = f"{details[0]}|{details[1]}"
                if strength_key not in seen_strengths and details[0]:
                    seen_strengths.add(strength_key)
                    strengths.append({
                        "strength": details[0],
                        "form": details[1],
                        "name": name
                    })
        
        return strengths[:20]
    except Exception as e:
        return []


