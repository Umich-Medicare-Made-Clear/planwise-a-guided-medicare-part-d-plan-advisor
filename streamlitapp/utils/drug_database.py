"""RxNorm prescribable content database using local data"""
import sqlite3
import requests
import os
from typing import List, Optional
import tempfile
import zipfile
import shutil

DB_PATH = "/tmp/rxnorm.db"
RXNORM_API_BASE = "https://rxnav.nlm.nih.gov/REST"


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
        response = requests.get(
            "https://rxnav.nlm.nih.gov/APIs/downloads/rx_downloads.php",
            timeout=30
        )
        
        # Try alternative: download from NLMRXNAVAPI direct link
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
    
    # Create tables for prescribable content
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rxn_drugs (
            rxcui TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            tty TEXT,
            ndc TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rxn_strengths (
            id INTEGER PRIMARY KEY,
            rxcui TEXT NOT NULL,
            strength_rxcui TEXT,
            strength TEXT,
            form TEXT,
            ndc TEXT,
            FOREIGN KEY(rxcui) REFERENCES rxn_drugs(rxcui)
        )
    ''')
    
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_name ON rxn_drugs(name)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_strength_rxcui ON rxn_strengths(strength_rxcui)')
    
    # Try to load from extracted files
    try:
        with open("/tmp/rxnorm_extract/RXNCONSO.RRF", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                parts = line.strip().split("|")
                if len(parts) >= 15:
                    rxcui = parts[0]
                    name = parts[14]
                    tty = parts[12]
                    
                    # Only prescribable drugs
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
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rxn_strengths (
            id INTEGER PRIMARY KEY,
            rxcui TEXT NOT NULL,
            strength_rxcui TEXT,
            strength TEXT,
            form TEXT,
            ndc TEXT,
            FOREIGN KEY(rxcui) REFERENCES rxn_drugs(rxcui)
        )
    ''')
    
    conn.commit()
    conn.close()
    """Search for prescribable drugs by name."""
    if not query or len(query.strip()) < 2:
        return []
    
    try:
        if not os.path.exists(DB_PATH):
            init_db()
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Search local database first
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
        
        # Fallback to API if no local results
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
        # Try allrelated endpoint first
        response = requests.get(
            f"{RXNORM_API_BASE}/rxcui/{rxcui}/allrelated.json",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        print(f"DEBUG: allrelated for {rxcui}: {data}")
        
        strengths = []
        
        if "allRelatedGroup" not in data or "conceptGroup" not in data["allRelatedGroup"]:
            return _get_strengths_related(rxcui)
        
        seen = set()
        
        for group in data["allRelatedGroup"]["conceptGroup"]:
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
        
        print(f"DEBUG: Found {len(strengths)} strengths for {rxcui}")
        return strengths[:20] if strengths else []
        
    except Exception as e:
        print(f"Error getting strengths: {e}")
        return _get_strengths_related(rxcui)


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

