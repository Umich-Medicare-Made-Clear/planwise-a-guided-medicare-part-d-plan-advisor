"""RxNorm API - Medication Search (Clean Final Version)"""
import requests
import re
from typing import Optional, List
import logging
import sys

RXNORM_API_BASE = "https://rxnav.nlm.nih.gov/REST"
logger = logging.getLogger(__name__)

# Set up console logging for debugging
logging.basicConfig(
    stream=sys.stdout,
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


def init_db():
    """Initialize function (no-op with RxNorm API)."""
    pass


def search_drugs(query: str, limit: int = 10) -> list:
    """Search for drugs using RxNorm API."""
    print(f"\n🔍 search_drugs called with query='{query}', limit={limit}")
    
    if not query or len(query.strip()) < 2:
        print(f"❌ Query too short or empty: '{query}'")
        return []
    
    try:
        params = {"name": query, "search": 1}
        url = f"{RXNORM_API_BASE}/drugs.json"
        
        print(f"📡 Making request to {url}")
        print(f"   Params: {params}")
        
        response = requests.get(url, params=params, timeout=5)
        
        print(f"✅ Response status: {response.status_code}")
        
        response.raise_for_status()
        data = response.json()
        
        print(f"📊 Response keys: {list(data.keys())}")
        
        drugs = []
        
        # RxNorm API returns drugGroup -> conceptGroup -> concept
        if "drugGroup" not in data:
            print(f"❌ No 'drugGroup' in response")
            print(f"   Full response: {data}")
            return []
        
        drug_group = data["drugGroup"]
        print(f"✅ Found drugGroup")
        
        if "conceptGroup" not in drug_group:
            print(f"❌ No 'conceptGroup' in drugGroup")
            print(f"   Keys in drugGroup: {list(drug_group.keys())}")
            return []
        
        concept_groups = drug_group["conceptGroup"]
        print(f"✅ Found conceptGroup with {len(concept_groups)} groups")
            
        for group_idx, group in enumerate(concept_groups):
            print(f"   Group {group_idx}: keys={list(group.keys())}")
            
            if "concept" not in group:
                print(f"      No 'concept' key in this group")
                continue
            
            concepts = group["concept"]
            print(f"      Found {len(concepts)} concepts")
            
            for concept_idx, concept in enumerate(concepts):
                rxcui = concept.get("rxcui")
                name = concept.get("name", "")
                print(f"        Concept {concept_idx}: {name} (RXCUI: {rxcui})")
                
                drug_info = {
                    "rxcui": rxcui,
                    "generic_name": name,
                    "brand_name": "",
                    "strength": "",
                    "form": "",
                    "drug_id": rxcui
                }
                
                details = _get_drug_details(rxcui)
                if details:
                    drug_info.update(details)
                    print(f"          Added details: {details}")
                
                drugs.append(drug_info)
                if len(drugs) >= limit:
                    print(f"✅ Reached limit of {limit} drugs")
                    return drugs
        
        print(f"✅ Returning {len(drugs)} drugs")
        return drugs
        
    except requests.exceptions.Timeout:
        print(f"❌ RxNorm timeout for query: {query}")
        logger.warning(f"RxNorm timeout: {query}")
        return []
    except Exception as e:
        print(f"❌ RxNorm search error: {e}")
        logger.error(f"RxNorm search error: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return []


def _get_drug_details(rxcui: str) -> dict:
    """Fetch additional drug details."""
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
        
        return {
            "full_name": full_name,
            "strength": strength,
            "form": form,
            "synonym": props.get("synonym", "")
        }
    except Exception as e:
        logger.debug(f"Error getting details: {e}")
        return {}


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
        logger.error(f"Drug lookup error: {e}")
        return None


def get_all_drugs() -> list:
    """Get all drugs (not supported)."""
    return []


def get_strengths_for_drug(rxcui: str) -> List[dict]:
    """
    Get all available strengths/formulations for a specific drug.
    
    Args:
        rxcui: RxNorm Concept Unique Identifier
        
    Returns:
        List of dicts with 'strength' and 'form' for each formulation
    """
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
        
        # Get all related branded drugs which include different strengths
        if "allRelatedGroup" not in data or "conceptGroup" not in data["allRelatedGroup"]:
            return []
        
        seen_strengths = set()
        
        for group in data["allRelatedGroup"]["conceptGroup"]:
            if "concept" not in group:
                continue
            
            for concept in group["concept"]:
                name = concept.get("name", "")
                details = _parse_strength_and_form(name)
                
                # Create unique key to avoid duplicates
                strength_key = f"{details[0]}|{details[1]}"
                if strength_key not in seen_strengths and details[0]:
                    seen_strengths.add(strength_key)
                    strengths.append({
                        "strength": details[0],
                        "form": details[1],
                        "name": name
                    })
        
        return strengths[:20]  # Limit to 20 options
    except Exception as e:
        logger.debug(f"Error getting strengths: {e}")
        return []

