"""Cache wrapper for RxNorm API - with inline fallback functions"""
import sqlite3
import requests
import os
from typing import List, Optional
import tempfile
import zipfile
from functools import lru_cache

DB_PATH = "/tmp/rxnorm.db"
RXNORM_API_BASE = "https://rxnav.nlm.nih.gov/REST"

# Cache for NDC lookups to avoid repeated API calls
_ndc_cache = {}


def init_db():
    """Initialize/download RxNorm prescribable content database."""
    if os.path.exists(DB_PATH):
        return
    
    try:
        print("Downloading RxNorm prescribable content...")
        download_rxnorm_db()
        print("RxNorm database initialized")
    except Exception as e:
        print(f"Error initializing RxNorm DB: {e}")


def download_rxnorm_db():
    """Download and extract RxNorm prescribable content."""
    try:
        url = "https://rxnav.nlm.nih.gov/zips/prescribe/current/prescribe.zip"
        response = requests.get(url, timeout=60, stream=True)
        response.raise_for_status()
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp:
            for chunk in response.iter_content(chunk_size=8192):
                tmp.write(chunk)
            tmp_path = tmp.name
        
        with zipfile.ZipFile(tmp_path, 'r') as z:
            z.extractall("/tmp/rxnorm_extract")
        
        os.unlink(tmp_path)
        _build_sqlite_db()
        
    except Exception as e:
        print(f"Failed to download RxNorm: {e}")
        _create_empty_db()


def _build_sqlite_db():
    """Build SQLite database from RxNorm data files."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rxn_drugs (
            rxcui TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tty TEXT,
            ndc TEXT
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_name ON rxn_drugs(name)')
    
    try:
        with open("/tmp/rxnorm_extract/RXNCONSO.RRF", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                parts = line.strip().split("|")
                if len(parts) >= 15:
                    rxcui = parts[0]
                    name = parts[14]
                    tty = parts[12]
                    
                    if tty in ['IN', 'BN', 'SBD', 'SCD']:
                        cursor.execute(
                            "INSERT OR IGNORE INTO rxn_drugs VALUES (?, ?, ?, ?)",
                            (rxcui, name, tty, None)
                        )
    except FileNotFoundError:
        print("RxNorm data files not found, creating empty database")
    
    conn.commit()
    conn.close()


def _create_empty_db():
    """Create empty database schema as fallback."""
    if os.path.exists(DB_PATH):
        return
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rxn_drugs (
            rxcui TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tty TEXT,
            ndc TEXT
        )
    ''')
    
    conn.commit()
    conn.close()


def search_drugs(query: str, limit: int = 10) -> list:
    """Search for prescribable drugs by name."""
    if not query or len(query.strip()) < 2:
        return []
    
    try:
        if not os.path.exists(DB_PATH):
            init_db()
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT rxcui, name FROM rxn_drugs WHERE name LIKE ? LIMIT ?",
            (f"%{query}%", limit)
        )
        
        drugs = []
        for rxcui, name in cursor.fetchall():
            drugs.append({
                "rxcui": rxcui,
                "generic_name": name,
                "drug_id": rxcui
            })
        
        conn.close()
        
        if not drugs:
            return _search_drugs_api(query, limit)
        
        return drugs
        
    except Exception as e:
        print(f"Error searching drugs: {e}")
        return _search_drugs_api(query, limit)


def _search_drugs_api(query: str, limit: int = 10) -> list:
    """Fallback: Search using RxNorm API."""
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/approximateTerm.json",
            params={"term": query, "maxEntries": limit},
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        if "approximateGroup" not in data or "candidate" not in data["approximateGroup"]:
            return []
        
        candidates = data["approximateGroup"]["candidate"]
        if not isinstance(candidates, list):
            candidates = [candidates]
        
        drugs = []
        seen = set()
        
        for candidate in candidates:
            rxcui = candidate.get("rxcui")
            if rxcui and rxcui not in seen:
                seen.add(rxcui)
                drugs.append({
                    "rxcui": rxcui,
                    "generic_name": candidate.get("name", ""),
                    "drug_id": rxcui
                })
            if len(drugs) >= limit:
                break
        
        return drugs
        
    except Exception:
        return []


def get_strengths_for_drug(rxcui: str) -> List[dict]:
    """Get available strengths/forms for a drug using RxNorm API."""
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
        
        if "allRelatedGroup" in data and "conceptGroup" in data["allRelatedGroup"]:
            seen = set()
            
            for group in data["allRelatedGroup"]["conceptGroup"]:
                # Use conceptProperties instead of concept
                props = group.get("conceptProperties", [])
                
                for prop in props:
                    name = prop.get("name", "")
                    prop_rxcui = prop.get("rxcui", "")
                    
                    # Only include items with a number (actual dosages like "10 MG")
                    has_number = any(char.isdigit() for char in name)
                    
                    if prop_rxcui and name not in seen and has_number:
                        seen.add(name)
                        ndc = _fetch_ndc_for_rxcui(prop_rxcui)
                        
                        strengths.append({
                            "strength": name,
                            "form": "",
                            "name": name,
                            "rxcui": prop_rxcui,
                            "ndc": ndc
                        })
            
            return strengths[:20] if strengths else []
        
        return []
        
    except Exception as e:
        print(f"Error getting strengths: {e}")
        return []


def _get_strengths_related(rxcui: str) -> List[dict]:
    """Fallback: Get strengths using /related.json."""
    try:
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/related.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        print(f"DEBUG: related for {rxcui}: {data}")
        
        strengths = []
        
        if "relatedGroup" not in data or "conceptGroup" not in data["relatedGroup"]:
            return []
        
        seen = set()
        
        for group in data["relatedGroup"]["conceptGroup"]:
            if "concept" not in group:
                continue
            
            for concept in group["concept"]:
                name = concept.get("name", "")
                concept_rxcui = concept.get("rxcui", "")
                
                if concept_rxcui and name not in seen:
                    seen.add(name)
                    ndc = _fetch_ndc_for_rxcui(concept_rxcui)
                    
                    strengths.append({
                        "strength": name,
                        "form": "",
                        "name": name,
                        "rxcui": concept_rxcui,
                        "ndc": ndc
                    })
        
        print(f"DEBUG: Found {len(strengths)} strengths via related")
        return strengths[:20] if strengths else []
        
    except Exception as e:
        print(f"Error in _get_strengths_related: {e}")
        return []


def _fetch_ndc_for_rxcui(rxcui: str) -> str:
    """Fetch NDC code for a specific RXCUI with caching."""
    if not rxcui:
        return ""
    
    # Check cache first
    if rxcui in _ndc_cache:
        cached = _ndc_cache[rxcui]
        if cached:
            print(f"DEBUG NDC: Cache hit for RXCUI {rxcui}: {cached}")
        return cached
    
    try:
        print(f"DEBUG NDC: Fetching NDC for RXCUI {rxcui}...")
        
        # Try /ndcs.json endpoint
        url = f"{RXNORM_API_BASE}/rxcui/{rxcui}/ndcs.json"
        print(f"DEBUG NDC: Calling {url}")
        
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        print(f"DEBUG NDC: Response keys: {data.keys()}")
        print(f"DEBUG NDC: Full response: {data}")
        
        ndc = ""
        if "ndcList" in data:
            print(f"DEBUG NDC: Found ndcList: {data['ndcList']}")
            if "ndc" in data["ndcList"] and data["ndcList"]["ndc"]:
                ndcs = data["ndcList"]["ndc"]
                print(f"DEBUG NDC: NDC value: {ndcs}, type: {type(ndcs)}")
                if isinstance(ndcs, list) and len(ndcs) > 0:
                    ndc = ndcs[0]
                    print(f"DEBUG NDC: Extracted NDC from list: {ndc}")
                elif isinstance(ndcs, str):
                    ndc = ndcs
                    print(f"DEBUG NDC: Extracted NDC string: {ndc}")
            else:
                print(f"DEBUG NDC: ndcList has no 'ndc' key or is empty")
        else:
            print(f"DEBUG NDC: No ndcList found in response")
        
        # Cache the result
        _ndc_cache[rxcui] = ndc
        print(f"DEBUG NDC: Final result for RXCUI {rxcui}: '{ndc}'")
        return ndc
        
    except requests.exceptions.RequestException as e:
        print(f"ERROR NDC: Request error for RXCUI {rxcui}: {e}")
        # Cache empty result to avoid repeated failed requests
        _ndc_cache[rxcui] = ""
        return ""
    except Exception as e:
        print(f"ERROR NDC: Unexpected error for RXCUI {rxcui}: {e}")
        import traceback
        traceback.print_exc()
        _ndc_cache[rxcui] = ""
        return ""


def search_drugs_cached(query: str, limit: int = 10) -> list:
    """Wrapper for drug search."""
    return search_drugs(query, limit)


def get_strengths_for_drug_cached(rxcui: str) -> list:
    """Wrapper for getting drug strengths."""
    return get_strengths_for_drug(rxcui)

