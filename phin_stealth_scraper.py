#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PHIN stealth fetcher: low-impact, cache-first, CSV and JSONL exporter with annual refresh workflow.

- Loops A-Z via:
  https://www.phin.org.uk/A-Z-consultant-index.json?letter={LETTER}
- Pulls profiles via:
  https://www.phin.org.uk/profiles/consultants/{CONSULTANT_ID}.json

Stealth features:
- Randomized delays between requests with occasional longer pauses
- Exponential backoff with jitter for 429/503 and transient errors
- Browser-like headers
- On-disk caching to avoid re-fetching across runs
- ETag/Last-Modified tracking to avoid re-downloading unchanged profiles
- Resume-safe: Skip already cached profiles when using --max-profiles

Annual Refresh Workflow:
1. Cache Update Phase (Network Operations):
   - Run --letters A-Z to refresh all index files
   - Use --stale-days N to re-fetch profiles not updated in N days
   - Cache is the source of truth; outputs are not generated

2. Export Phase (Offline Operations):
   - Run --export-cache-only to generate CSV/JSONL from cache
   - No network requests; uses existing flatten_profile() and normalize_profile_data()
   - Always overwrites output files from scratch (no duplicates)

Folder Structure:
- cache_phin/ stores index and profile JSON for all years (untouched during export)
- exports/ stores current CSV/JSONL and snapshots (optional)
- Outputs are only generated when explicitly running export mode

Usage Examples:

# Annual refresh workflow:
# 1. Update all indexes and stale profiles (network operations)
python phin_stealth_scraper.py --letters A-Z --stale-days 30

# 2. Export from cache (offline, no network)
python phin_stealth_scraper.py --export-cache-only --out consultants.csv --jsonl consultants.jsonl

# Refresh-only mode (updates cache, no output files):
python phin_stealth_scraper.py --letters A-Z --stale-days 30 --out temp_refresh.csv

# Chunked refresh for rate-limit safety:
python phin_stealth_scraper.py --letters A-C --stale-days 7
python phin_stealth_scraper.py --letters D-F --stale-days 7
# ... then export all at once

# Debug/testing:
python phin_stealth_scraper.py --letters A --max-profiles 25
python phin_stealth_scraper.py --index-file practitionerA-Z.json --max-profiles 100

# Legacy modes (still supported):
python phin_stealth_scraper.py --out phin_consultants.csv
python phin_stealth_scraper.py --refresh --index-file practitionerA-Z.json
"""

import argparse
import base64
import csv
import glob
import hashlib
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, Iterable, List, Optional, Tuple, Union
from html import unescape
from bs4 import BeautifulSoup

import requests
from requests import Response

BASE = "https://www.phin.org.uk"
INDEX_URL = BASE + "/A-Z-consultant-index.json?letter={letter}"
PROFILE_URL = BASE + "/profiles/consultants/{id}.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-GB,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Connection": "keep-alive",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

def rand_sleep(min_s: float, max_s: float, long_prob: float = 0.08,
               long_min: float = 5.0, long_max: float = 12.0) -> None:
    """Randomized short delay; sometimes take a longer pause to break patterns."""
    if random.random() < long_prob:
        delay = random.uniform(long_min, long_max)
    else:
        delay = random.uniform(min_s, max_s)
    time.sleep(delay)

def backoff_sleep(attempt: int, base: float = 1.5, cap: float = 60.0) -> None:
    """Exponential backoff with small jitter."""
    # backoff: base^(attempt-1) seconds, plus jitter up to 0.5s; capped
    delay = min((base ** max(0, attempt - 1)) + random.uniform(0, 0.5), cap)
    time.sleep(delay)

def safe_request(url: str, etag: Optional[str] = None, last_mod: Optional[str] = None,
                 max_retries: int = 6, timeout: float = 20.0) -> Response:
    """GET with retries/backoff on 429/503/timeouts and cache validators."""
    headers = {}
    if etag:
        headers["If-None-Match"] = etag
    if last_mod:
        headers["If-Modified-Since"] = last_mod

    attempt = 1
    while True:
        try:
            resp = SESSION.get(url, headers=headers, timeout=timeout)
            # If rate-limited or service unavailable, back off
            if resp.status_code in (429, 503):
                backoff_sleep(attempt)
                attempt += 1
                if attempt > max_retries:
                    resp.raise_for_status()
                continue
            # Accept 200/304; raise for other 4xx/5xx
            if resp.status_code not in (200, 304):
                resp.raise_for_status()
            return resp
        except (requests.Timeout, requests.ConnectionError) as e:
            backoff_sleep(attempt)
            attempt += 1
            if attempt > max_retries:
                raise e

def ensure_dirs(cache_dir: Path) -> None:
    """Create cache directory structure if it doesn't exist.
    
    Folder Structure:
    - cache_phin/ stores index and profile JSON for all years (untouched during export)
    - cache_phin/index/ stores practitioner index file (practitionerA-Z.json) containing all practitioners
    - cache_phin/profiles/ stores individual consultant profile JSON files
    - exports/ stores current CSV/JSONL and snapshots (optional, user-created)
    - Outputs are only generated when explicitly running export mode
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "index").mkdir(exist_ok=True)
    (cache_dir / "profiles").mkdir(exist_ok=True)

def cache_path_for_index(cache_dir: Path, letter: str) -> Path:
    return cache_dir / "index" / "practitionerA-Z.json"

def cache_path_for_profile(cache_dir: Path, cid: int) -> Path:
    return cache_dir / "profiles" / f"{cid}.json"

def load_json(path: Path) -> Optional[Dict[str, Any]]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None

def save_json(path: Path, data: Dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def fetch_index_letter(letter: str, cache_dir: Path,
                       delay_range: tuple = (1.0, 2.0)) -> Dict[str, Any]:
    """Cache-first fetch for the letter index."""
    cpath = cache_path_for_index(cache_dir, letter)
    cached = load_json(cpath)
    etag = cached.get("__etag") if cached else None
    last_mod = cached.get("__last_modified") if cached else None

    url = INDEX_URL.format(letter=letter.upper())
    resp = safe_request(url, etag=etag, last_mod=last_mod)

    if resp.status_code == 304 and cached:
        return cached  # Not modified

    data = resp.json()
    # persist validators for conditional GET
    data["__etag"] = resp.headers.get("ETag")
    data["__last_modified"] = resp.headers.get("Last-Modified")
    save_json(cpath, data)

    # stealth delay after network hit
    rand_sleep(*delay_range)
    return data

def extract_consultant_ids(index_json: Dict[str, Any]) -> List[int]:
    out: List[int] = []
    root = index_json.get("consultantIndex", {})
    for block in root.get("consultants_by_letter", []):
        for c in block.get("consultants", []):
            cid = c.get("id")
            if isinstance(cid, int):
                out.append(cid)
    return out

def fetch_profile(cid: int, cache_dir: Path,
                  delay_range: tuple = (1.2, 3.0)) -> Dict[str, Any]:
    """Cache-first fetch for a single profile by consultant id."""
    cpath = cache_path_for_profile(cache_dir, cid)
    cached = load_json(cpath)
    etag = cached.get("__etag") if cached else None
    last_mod = cached.get("__last_modified") if cached else None

    url = PROFILE_URL.format(id=cid)
    resp = safe_request(url, etag=etag, last_mod=last_mod)

    if resp.status_code == 304 and cached:
        return cached

    data = resp.json()
    data["__etag"] = resp.headers.get("ETag")
    data["__last_modified"] = resp.headers.get("Last-Modified")
    save_json(cpath, data)

    # stealth delay after network hit
    rand_sleep(*delay_range)
    return data

def normalize_text(text) -> str:
    """Normalize text: strip whitespace, collapse multiple spaces."""
    if not text:
        return ""
    # Convert to string if needed
    text = str(text)
    # Strip whitespace and collapse multiple spaces
    text = re.sub(r'\s+', ' ', text.strip())
    return text

def strip_html_and_normalize(text: str) -> str:
    """Strip HTML tags and normalize whitespace with better formatting."""
    if not text:
        return ""
    
    # Parse HTML and extract text
    soup = BeautifulSoup(text, 'html.parser')
    
    # Handle lists and paragraphs better
    for tag in soup.find_all(['li', 'p', 'br']):
        if tag.name == 'li':
            tag.insert_after('\n• ')
        elif tag.name == 'p':
            tag.insert_after('\n\n')
        elif tag.name == 'br':
            tag.replace_with('\n')
    
    text_content = soup.get_text()
    
    # Normalize whitespace while preserving paragraph breaks
    text_content = re.sub(r'\n\s*\n', '\n\n', text_content)
    text_content = re.sub(r'[ \t]+', ' ', text_content)
    text_content = re.sub(r'\n +', '\n', text_content)
    
    # Unescape HTML entities
    text_content = unescape(text_content)
    
    return text_content.strip()

def normalize_date(date_str: str) -> str:
    """Convert date from DD/MM/YYYY to YYYY-MM-DD format."""
    if not date_str:
        return ""
    
    try:
        # Parse DD/MM/YYYY format
        if re.match(r'\d{2}/\d{2}/\d{4}', date_str):
            day, month, year = date_str.split('/')
            return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
        # If already in ISO format or other format, return as is
        return date_str
    except Exception:
        return date_str

def normalize_name(name: str) -> str:
    """Normalize name: single spaces, consistent formatting."""
    if not name:
        return ""
    
    # Convert to string if needed
    name = str(name)
    
    # Remove extra spaces around parentheses and commas
    name = re.sub(r'\s*([(),])\s*', r'\1', name)
    
    # Collapse multiple spaces to single space
    name = re.sub(r'\s+', ' ', name.strip())
    
    return name

def normalize_email(email) -> str:
    """Normalize email addresses to lowercase."""
    if not email:
        return ""
    # Convert to string if it's not already
    if not isinstance(email, str):
        email = str(email)
    return email.lower().strip()

def get_image_info(image_data: str) -> Dict[str, Any]:
    """Extract image information from base64 data URL."""
    if not image_data or not image_data.startswith('data:'):
        return {"has_image": False}
    
    try:
        # Parse data URL: data:mime/type;base64,encoded_data
        header, encoded = image_data.split(',', 1)
        mime_type = header.split(':')[1].split(';')[0]
        
        # Decode base64
        image_bytes = base64.b64decode(encoded)
        image_size = len(image_bytes)
        
        # Calculate SHA256
        image_sha256 = hashlib.sha256(image_bytes).hexdigest()
        
        # Determine file extension from MIME type
        mime_to_ext = {
            'image/jpeg': '.jpg',
            'image/jpg': '.jpg',
            'image/png': '.png',
            'image/gif': '.gif',
            'image/webp': '.webp'
        }
        extension = mime_to_ext.get(mime_type, '.bin')
        
        return {
            "has_image": True,
            "mime_type": mime_type,
            "image_bytes": image_bytes,
            "image_size": image_size,
            "image_sha256": image_sha256,
            "extension": extension
        }
    except Exception as e:
        print(f"Warning: Failed to parse image data: {e}", file=sys.stderr)
        return {"has_image": False}

def save_image(image_info: Dict[str, Any], images_dir: Path, consultant_id: int) -> Optional[str]:
    """Save image to disk and return relative path."""
    if not image_info.get("has_image"):
        return None
    
    # Skip if image is too large (>5MB)
    if image_info.get("image_size", 0) > 5 * 1024 * 1024:
        print(f"Warning: Image for {consultant_id} is too large ({image_info['image_size']} bytes), skipping save")
        return None
    
    try:
        # Create images directory if it doesn't exist
        images_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate filename
        filename = f"{consultant_id}{image_info['extension']}"
        filepath = images_dir / filename
        
        # Save image
        with open(filepath, 'wb') as f:
            f.write(image_info['image_bytes'])
        
        # Return relative path from output directory
        return f"images/{filename}"
    except Exception as e:
        print(f"Warning: Failed to save image for {consultant_id}: {e}", file=sys.stderr)
        return None

def load_state(state_file: Path) -> Dict[str, Any]:
    """Load state from JSON file."""
    if state_file.exists():
        try:
            with open(state_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Warning: Failed to load state file: {e}", file=sys.stderr)
    
    return {
        "last_run_at": None,
        "profiles": {},
        "version": "1.0"
    }

def save_state(state_file: Path, state: Dict[str, Any]) -> None:
    """Save state to JSON file."""
    try:
        with open(state_file, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Warning: Failed to save state file: {e}", file=sys.stderr)

def update_profile_state(state: Dict[str, Any], consultant_id: int, 
                        profile_data: Dict[str, Any], response: Response,
                        image_path: Optional[str] = None) -> None:
    """Update state for a specific profile."""
    if "profiles" not in state:
        state["profiles"] = {}
    
    # Calculate SHA256 of profile JSON
    profile_json = json.dumps(profile_data, sort_keys=True, separators=(',', ':'))
    profile_sha256 = hashlib.sha256(profile_json.encode('utf-8')).hexdigest()
    
    # Get image info
    image_data = profile_data.get("image", "")
    image_info = get_image_info(image_data)
    
    state["profiles"][str(consultant_id)] = {
        "last_fetched_at": datetime.now(timezone.utc).isoformat(),
        "etag": response.headers.get("ETag", ""),
        "last_modified": response.headers.get("Last-Modified", ""),
        "profile_sha256": profile_sha256,
        "image_sha256": image_info.get("image_sha256", ""),
        "has_image": image_info.get("has_image", False),
        "image_path": image_path,
        "image_mime": image_info.get("mime_type", ""),
        "image_bytes": image_info.get("image_size", 0)
    }

def should_refresh_profile(consultant_id: int, state: Dict[str, Any], 
                          stale_days: Optional[int] = None) -> bool:
    """Determine if a profile should be refreshed."""
    if str(consultant_id) not in state.get("profiles", {}):
        return True
    
    profile_state = state["profiles"][str(consultant_id)]
    
    # Check if stale
    if stale_days:
        last_fetched = profile_state.get("last_fetched_at")
        if last_fetched:
            try:
                last_fetched_dt = datetime.fromisoformat(last_fetched.replace('Z', '+00:00'))
                if datetime.now(timezone.utc) - last_fetched_dt < timedelta(days=stale_days):
                    return False
            except Exception:
                pass
    
    return True

def fetch_profile_with_conditional_get(cid: int, cache_dir: Path, 
                                     state: Dict[str, Any],
                                     delay_range: Tuple[float, float]) -> Tuple[Dict[str, Any], bool, Optional[str]]:
    """Fetch profile with conditional GET using ETag/Last-Modified."""
    profile_path = cache_path_for_profile(cache_dir, cid)
    
    # Prepare headers for conditional GET
    headers = HEADERS.copy()
    profile_state = state.get("profiles", {}).get(str(cid), {})
    
    if profile_state.get("etag"):
        headers["If-None-Match"] = profile_state["etag"]
    
    if profile_state.get("last_modified"):
        headers["If-Modified-Since"] = profile_state["last_modified"]
    
    # Make request
    url = f"https://www.phin.org.uk/profiles/consultants/{cid}.json"
    rand_sleep(*delay_range)
    
    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        
        # Check if unchanged (304 Not Modified)
        if response.status_code == 304:
            # Load from cache
            if profile_path.exists():
                cached_data = load_json(profile_path)
                if cached_data:
                    return cached_data, False, None
        
        # Profile has changed or is new
        profile_data = response.json()
        
        # Save to cache
        save_json(profile_path, profile_data)
        
        return profile_data, True, None
        
    except requests.exceptions.RequestException as e:
        # If request failed, try to load from cache
        if profile_path.exists():
            cached_data = load_json(profile_path)
            if cached_data:
                return cached_data, False, str(e)
        
        raise e

def normalize_profile_data(profile: Dict[str, Any], image_path: Optional[str] = None) -> Dict[str, Any]:
    """Normalize profile data for consistent output."""
    contact = profile.get("contact") or {}
    pf = profile.get("patientFeedback") or {}
    wr = ((pf.get("wouldRecommend") or {}).get("value") or {})
    
    # Normalize text fields
    name = normalize_name(profile.get("name") or "")
    specialty = normalize_text(profile.get("specialty") or "")
    gmc_number = normalize_text(profile.get("gmcNumber") or "")
    
    # Normalize contact fields
    email = normalize_email(contact.get("email") or "")
    phone = normalize_text(contact.get("phone_primary_number") or "")
    
    # Handle about field - keep as structured JSON object
    about_data = profile.get("about") or {}
    if isinstance(about_data, str):
        try:
            about_data = json.loads(about_data)
        except (json.JSONDecodeError, TypeError):
            about_data = {}
    
    # Extract biography and specialClinicalInterests for new text fields
    biography = about_data.get("biography", "")
    special_clinical_interests = about_data.get("specialClinicalInterests", "")
    
    biography_text = strip_html_and_normalize(biography)
    special_clinical_interests_text = strip_html_and_normalize(special_clinical_interests)
    
    # Handle image data
    image_data = profile.get("image", "")
    image_info = get_image_info(image_data)
    
    # Create a clean version of raw_data without base64 images
    clean_raw_data = profile.copy()
    if image_info.get("has_image") and image_data.startswith("data:image"):
        clean_raw_data["image"] = "[BASE64_IMAGE_REMOVED_FOR_EXPORT]"
    
    # Build normalized profile with consistent keys
    normalized = {
        "id": profile.get("id"),
        "name": name,
        "gmcNumber": gmc_number,
        "specialty": specialty,
        "email": email,
        "phone": phone,
        "remoteConsultations": bool(profile.get("remoteConsultations")),
        "wouldRecommend_pct": wr.get("percentage"),
        "about": about_data,  # Keep as structured JSON object
        "biography_text": biography_text,
        "specialClinicalInterests_text": special_clinical_interests_text,
        "last_updated_all": normalize_date(profile.get("last_updated_all") or ""),
        "displayName": normalize_text(profile.get("displayName") or ""),
        "title": normalize_text(profile.get("title") or ""),
        "currentLocations": profile.get("currentLocations") or [],
        "fees": profile.get("fees") or {},
        "has_image": image_info.get("has_image", False),
        "image_path": image_path or "",
        "image_mime": image_info.get("mime_type", ""),
        "image_sha256": image_info.get("image_sha256", ""),
        "image_bytes": image_info.get("image_size", 0),
        "has_email": bool(email),
        "has_phone": bool(phone),
        "raw_data": clean_raw_data  # Clean version without base64 images
    }
    
    return normalized

def flatten_profile(p: Dict[str, Any], image_path: Optional[str] = None) -> Dict[str, Any]:
    """Extract commonly useful fields for CSV; keep it defensive against missing keys."""
    contact = p.get("contact") or {}
    pf = p.get("patientFeedback") or {}
    wr = ((pf.get("wouldRecommend") or {}).get("value") or {})
    
    # Handle about field - keep as structured JSON object
    about_data = p.get("about") or {}
    if isinstance(about_data, str):
        try:
            about_data = json.loads(about_data)
        except (json.JSONDecodeError, TypeError):
            about_data = {}
    
    # Extract biography and specialClinicalInterests for new text fields
    biography = about_data.get("biography", "")
    special_clinical_interests = about_data.get("specialClinicalInterests", "")
    
    biography_text = strip_html_and_normalize(biography)
    special_clinical_interests_text = strip_html_and_normalize(special_clinical_interests)
    
    # Handle image data
    image_data = p.get("image", "")
    image_info = get_image_info(image_data)
    
    # Create a clean version of raw_data without base64 images
    clean_raw_data = p.copy()
    if image_info.get("has_image") and image_data.startswith("data:image"):
        clean_raw_data["image"] = "[BASE64_IMAGE_REMOVED_FOR_EXPORT]"
    
    # Some profiles include both 'name' and a separate 'displayName'; keep basic.
    row = {
        "id": p.get("id"),
        "name": normalize_name(p.get("name") or ""),
        "gmcNumber": p.get("gmcNumber") or "",
        "specialty": p.get("specialty") or "",
        "email": normalize_email(contact.get("email") or ""),
        "phone": p.get("phone_primary_number") or "",
        "remoteConsultations": bool(p.get("remoteConsultations")),
        "wouldRecommend_pct": wr.get("percentage"),
        "about": json.dumps(about_data, ensure_ascii=False),  # Keep as JSON string for CSV
        "biography_text": biography_text,
        "specialClinicalInterests_text": special_clinical_interests_text,
        "last_updated_all": normalize_date(p.get("last_updated_all") or ""),
        "has_image": image_info.get("has_image", False),
        "image_path": image_path or "",
        "image_mime": image_info.get("mime_type", ""),
        "image_sha256": image_info.get("image_sha256", ""),
        "image_bytes": image_info.get("image_size", 0),
        "has_email": bool(contact.get("email")),
        "has_phone": bool(p.get("phone_primary_number")),
        # Store a clean compact raw JSON string for downstream use
        "raw_data": json.dumps(clean_raw_data, ensure_ascii=False),
    }
    return row

def write_csv_header(csv_path: Path, fieldnames: List[str]) -> None:
    """Create or clear CSV file and write header."""
    # Always start fresh for CSV to avoid duplicates
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

def append_csv_rows(csv_path: Path, rows: Iterable[Dict[str, Any]], fieldnames: List[str]) -> None:
    """Append rows to CSV file."""
    with open(csv_path, 'a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        for r in rows:
            writer.writerow(r)

def write_jsonl_header(jsonl_path: Path) -> None:
    """Create or clear JSONL file."""
    # Always start fresh for JSONL to avoid duplicates
    jsonl_path.write_text("", encoding="utf-8")

def append_jsonl_rows(jsonl_path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    """Append normalized profile data to JSONL file."""
    with jsonl_path.open("a", encoding="utf-8") as f:
        for row in rows:
            # Convert to JSON string and write line by line
            json_line = json.dumps(row, ensure_ascii=False, separators=(',', ':'))
            f.write(json_line + '\n')

def get_all_fieldnames(profiles: List[Dict[str, Any]]) -> List[str]:
    """Get all possible field names from all profiles."""
    fieldnames = set()
    for profile in profiles:
        if profile and isinstance(profile, dict):
            fieldnames.update(profile.keys())
    return sorted(list(fieldnames))

def create_export_manifest(profiles: List[Dict[str, Any]], csv_path: Path, 
                          jsonl_path: Optional[Path] = None, 
                          manifest_path: Optional[Path] = None) -> None:
    """Create a manifest file with export metadata."""
    if manifest_path is None:
        manifest_path = csv_path.parent / "manifest.json"
    
    fieldnames = get_all_fieldnames(profiles)
    
    manifest = {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "schema_version": "1.0",
        "total_profiles": len(profiles),
        "output_files": {
            "csv": str(csv_path),
            "jsonl": str(jsonl_path) if jsonl_path else None
        },
        "cache_source": "cache_phin/profiles/",
        "export_mode": "cache_only",
        "field_count": len(fieldnames),
        "sample_profile_ids": [p.get('id') for p in profiles[:5]] if profiles else []
    }
    
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    
    print(f"Export manifest created: {manifest_path}")

def letters_iter(s: str) -> List[str]:
    s = s.strip().upper()
    if s == "A-Z":
        return [chr(c) for c in range(ord("A"), ord("Z") + 1)]
    # allow comma-separated custom letters like "A,C,D"
    return [x.strip() for x in s.split(",") if x.strip()]

def load_consultant_ids_from_cache(cache_dir: Path, index_files: Optional[str] = None, 
                                  index_file: Optional[str] = None) -> List[int]:
    """Load consultant IDs from cached index files instead of API calls."""
    all_ids = set()
    
    if index_file:
        # Single specific index file
        file_path = Path(index_file)
        if not file_path.is_absolute():
            file_path = cache_dir / "index" / file_path
        if file_path.exists():
            data = load_json(file_path)
            if data:
                ids = extract_consultant_ids(data)
                all_ids.update(ids)
                print(f"Loaded {len(ids)} consultant IDs from {file_path}")
        else:
            print(f"Warning: Index file {file_path} not found", file=sys.stderr)
    
    elif index_files:
        # Glob pattern for multiple index files
        if not index_files.startswith('/') and not index_files.startswith('\\') and not index_files.startswith('cache_'):
            # Relative path, assume it's relative to cache_dir
            pattern = str(cache_dir / index_files)
        else:
            pattern = index_files
        
        matching_files = glob.glob(pattern)
        if not matching_files:
            print(f"Warning: No files found matching pattern: {pattern}", file=sys.stderr)
            return []
        
        for file_path in matching_files:
            data = load_json(Path(file_path))
            if data:
                ids = extract_consultant_ids(data)
                all_ids.update(ids)
                print(f"Loaded {len(ids)} consultant IDs from {file_path}")
        
        print(f"Total unique consultant IDs loaded: {len(all_ids)}")
    
    return list(all_ids)

def should_skip_profile(cid: int, cache_dir: Path) -> bool:
    """Check if profile already exists in cache and should be skipped."""
    profile_path = cache_path_for_profile(cache_dir, cid)
    return profile_path.exists()

def run(letters: str, out_csv: Path, cache_dir: Path,
        max_profiles: Optional[int],
        min_delay: float, max_delay: float,
        index_files: Optional[str] = None,
        index_file: Optional[str] = None,
        jsonl_path: Optional[Path] = None,
        refresh: bool = False,
        refresh_id: Optional[int] = None,
        refresh_ids: Optional[List[int]] = None,
        stale_days: Optional[int] = None,
        save_images: bool = True,
        export_cache_only: bool = False,
        manifest_path: Optional[Path] = None) -> None:
    
    ensure_dirs(cache_dir)
    
    # Setup state management
    output_dir = out_csv.parent
    state_file = output_dir / "state.json"
    images_dir = output_dir / "images"
    
    state = load_state(state_file)
    state["last_run_at"] = datetime.now(timezone.utc).isoformat()
    
    # Update delay ranges
    index_delay = (max(0.8, min_delay * 0.8), max_delay * 0.9)
    profile_delay = (min_delay, max_delay)
    
    # Determine fieldnames based on whether we're including image fields
    base_fieldnames = [
        "id", "name", "gmcNumber", "specialty",
        "email", "phone", "remoteConsultations",
        "wouldRecommend_pct", "about", "biography_text", "specialClinicalInterests_text", 
        "last_updated_all", "has_email", "has_phone"
    ]
    
    if save_images:
        image_fieldnames = ["has_image", "image_path", "image_mime", "image_sha256", "image_bytes"]
        fieldnames = base_fieldnames + image_fieldnames + ["raw_data"]
    else:
        fieldnames = base_fieldnames + ["raw_data"]
    
    # Check if we're in refresh-only mode (no export)
    refresh_only_mode = (refresh or refresh_id or refresh_ids or stale_days) and not out_csv.name.startswith('temp_')
    
    # Only write headers if not in refresh-only mode
    if not refresh_only_mode:
        write_csv_header(out_csv, fieldnames)
        
        if jsonl_path:
            write_jsonl_header(jsonl_path)
    
    # Initialize counters
    total_checked = 0
    total_updated = 0
    total_unchanged = 0
    total_errors = 0
    seen_ids = set()
    
    # Handle cache-only export mode
    if export_cache_only:
        print("Exporting from cache only (no network requests)...")
        
        # Find all cached profile files
        profile_files = list(cache_dir.glob("profiles/*.json"))
        if not profile_files:
            print("No cached profile files found!")
            return
        
        print(f"Found {len(profile_files)} cached profile files")
        
        # Collect all profiles first to ensure clean overwrites
        all_profiles = []
        all_flattened = []
        all_normalized = []
        
        # Process each cached profile
        for i, profile_file in enumerate(profile_files):
            if max_profiles is not None and total_checked >= max_profiles:
                print(f"Reached max-profiles={max_profiles}; stopping.")
                break
            
            try:
                # Extract consultant ID from filename
                cid = int(profile_file.stem)
                
                # Load profile data
                profile_data = load_json(profile_file)
                if not profile_data:
                    print(f"[{cid}] Failed to load profile data")
                    total_errors += 1
                    continue
                
                # Handle image processing if requested
                image_path = None
                if save_images:
                    # Check if image exists in the profile data
                    if 'image' in profile_data and profile_data['image']:
                        image_info = get_image_info(profile_data['image'])
                        if image_info:
                            image_path = save_image(image_info, images_dir, cid)
                
                # Store processed data
                all_profiles.append(profile_data)
                all_flattened.append(flatten_profile(profile_data, image_path))
                if jsonl_path:
                    all_normalized.append(normalize_profile_data(profile_data, image_path))
                
                total_checked += 1
                if i % 1000 == 0:
                    print(f"Processed {i}/{len(profile_files)} cached profiles...")
                
            except Exception as e:
                print(f"Error processing {profile_file}: {e}")
                total_errors += 1
                continue
        
        # Write all data at once to ensure clean overwrites
        print("Writing all data to output files...")
        
        # Write CSV (already has header from earlier)
        append_csv_rows(out_csv, all_flattened, fieldnames)
        
        # Write JSONL (already has header from earlier)
        if jsonl_path and all_normalized:
            append_jsonl_rows(jsonl_path, all_normalized)
        
        # Create manifest
        create_export_manifest(all_profiles, out_csv, jsonl_path, manifest_path)
        
        # Print summary and return early
        print(f"\n=== Cache Export Summary ===")
        print(f"Written from cache: {total_checked}")
        print(f"Errors: {total_errors}")
        print(f"Output files: {', '.join([str(out_csv)] + ([str(jsonl_path)] if jsonl_path else []))}")
        return
    
    # Determine which consultant IDs to process
    if refresh_id:
        # Single ID refresh
        consultant_ids = [refresh_id]
        print(f"Refreshing single consultant ID: {refresh_id}")
    elif refresh_ids:
        # Specific IDs refresh
        consultant_ids = refresh_ids
        print(f"Refreshing {len(consultant_ids)} specific consultant IDs")
    elif index_files or index_file:
        # Load from cached index files
        print("Loading consultant IDs from cached index files...")
        consultant_ids = load_consultant_ids_from_cache(cache_dir, index_files, index_file)
        
        if not consultant_ids:
            print("No consultant IDs found in cached index files.")
            return
        
        print(f"Processing {len(consultant_ids)} consultant IDs from cache...")
    else:
        # Original behavior: fetch from API by letters
        consultant_ids = []
        for letter in letters_iter(letters):
            try:
                idx = fetch_index_letter(letter, cache_dir, delay_range=index_delay)
                ids = extract_consultant_ids(idx)
                consultant_ids.extend(ids)
            except Exception as e:
                print(f"[{letter}] index fetch failed: {e}", file=sys.stderr)
                continue
    
    # Check if we're in refresh-only mode (no export)
    refresh_only_mode = (refresh or refresh_id or refresh_ids or stale_days) and not out_csv.name.startswith('temp_')
    
    if refresh_only_mode:
        print("Running in refresh-only mode - updating cache only, no output files generated")
        # For refresh-only mode, we'll skip the CSV/JSONL processing later
    
    # Process consultant IDs
    for cid in consultant_ids:
        if max_profiles is not None and total_checked >= max_profiles:
            print(f"Reached max-profiles={max_profiles}; stopping.")
            break
        
        if cid in seen_ids:
            continue
        
        seen_ids.add(cid)
        total_checked += 1
        
        # Check if we should refresh this profile
        if not refresh and not refresh_id and not refresh_ids and not stale_days:
            # Normal mode: skip if already cached
            if should_skip_profile(cid, cache_dir):
                print(f"[{cid}] Profile already cached, skipping...")
                continue
        
        try:
            # Fetch profile with conditional GET
            prof, was_updated, error_msg = fetch_profile_with_conditional_get(
                cid, cache_dir, state, profile_delay
            )
            
            if error_msg:
                print(f"[{cid}] Using cached data due to error: {error_msg}")
            elif was_updated:
                print(f"[{cid}] Profile updated")
            else:
                print(f"[{cid}] Profile unchanged (304)")
            
            # Handle image processing
            image_path = None
            if save_images:
                image_data = prof.get("image", "")
                image_info = get_image_info(image_data)
                if image_info.get("has_image"):
                    image_path = save_image(image_info, images_dir, cid)
            
            # Update state
            update_profile_state(state, cid, prof, 
                               Response(), image_path)  # We don't have the response object here
            
            # Prepare output data
            row = flatten_profile(prof, image_path)
            append_csv_rows(out_csv, [row], fieldnames)
            
            if jsonl_path:
                normalized = normalize_profile_data(prof, image_path)
                append_jsonl_rows(jsonl_path, [normalized])
            
            if was_updated:
                total_updated += 1
                print(f"[{cid}] Profile updated")
            else:
                total_unchanged += 1
                print(f"[{cid}] Profile unchanged")
            
            # Occasionally take a longer human-ish pause
            if random.random() < 0.06:
                rand_sleep(5.0, 12.0)
                
        except Exception as e:
            total_errors += 1
            print(f"[{cid}] profile fetch failed: {e}", file=sys.stderr)
            # small cooldown after an error to be extra gentle
            rand_sleep(3.0, 6.0)
    
    # Save final state
    save_state(state_file, state)
    
    # Print summary
    output_files = [str(out_csv)]
    if jsonl_path:
        output_files.append(str(jsonl_path))
    
    print(f"\n=== Summary ===")
    print(f"Checked: {total_checked}")
    print(f"Updated: {total_updated}")
    print(f"Unchanged: {total_unchanged}")
    print(f"Errors: {total_errors}")
    print(f"Output files: {', '.join(output_files)}")
    print(f"State saved to: {state_file}")

def main():
    parser = argparse.ArgumentParser(description="PHIN stealth JSON fetcher with update capabilities")
    parser.add_argument("--letters", default="A-Z",
                        help="Letters to fetch, e.g. 'A-Z' or 'A,C,D' (default: A-Z)")
    parser.add_argument("--out", default="phin_consultants.csv",
                        help="Output CSV path")
    parser.add_argument("--jsonl",
                        help="Output JSONL path (optional)")
    parser.add_argument("--cache", default="cache_phin",
                        help="Cache directory (will be created)")
    parser.add_argument("--max-profiles", type=int, default=None,
                        help="Stop after N profiles (for testing)")
    parser.add_argument("--delay-min", type=float, default=1.2,
                        help="Minimum delay between requests (seconds)")
    parser.add_argument("--delay-max", type=float, default=3.2,
                        help="Maximum delay between requests (seconds)")
    parser.add_argument("--index-files", 
                        help="Glob pattern for cached index files (e.g., 'cache_phin/index/*.json')")
    parser.add_argument("--index-file",
                        help="Single cached index file to load from (e.g., 'practitionerA-Z.json')")
    
    # Update flags
    parser.add_argument("--refresh", action="store_true",
                        help="Recheck all cached IDs for updates")
    parser.add_argument("--id", type=int,
                        help="Refresh single consultant ID")
    parser.add_argument("--ids",
                        help="Comma-separated list of consultant IDs to refresh")
    parser.add_argument("--stale-days", type=int,
                        help="Refresh only if last fetched >N days ago")
    parser.add_argument("--save-images", action="store_true", default=True,
                        help="Save images to disk (default: True)")
    parser.add_argument("--export-cache-only", action="store_true",
                        help="Write outputs from cached profiles only (no network requests)")
    parser.add_argument("--manifest",
                        help="Path for export manifest file (optional, defaults to output directory)")
    
    args = parser.parse_args()
    
    # Validate arguments
    if (args.index_files or args.index_file) and args.letters != "A-Z":
        print("Warning: --index-files/--index-file overrides --letters argument", file=sys.stderr)
    
    # Parse refresh IDs
    refresh_ids = None
    if args.ids:
        try:
            refresh_ids = [int(x.strip()) for x in args.ids.split(',')]
        except ValueError:
            print("Error: --ids must be comma-separated integers", file=sys.stderr)
            sys.exit(1)
    
    # Check for conflicting refresh modes
    refresh_modes = sum([bool(args.refresh), bool(args.id), bool(args.ids), bool(args.stale_days)])
    if refresh_modes > 1:
        print("Error: Only one refresh mode can be specified (--refresh, --id, --ids, or --stale-days)", file=sys.stderr)
        sys.exit(1)
    
    out_csv = Path(args.out)
    cache_dir = Path(args.cache)
    jsonl_path = Path(args.jsonl) if args.jsonl else None
    
    print(f"Starting at {datetime.now(timezone.utc).isoformat()}Z")
    run(
        letters=args.letters,
        out_csv=out_csv,
        cache_dir=cache_dir,
        max_profiles=args.max_profiles,
        min_delay=args.delay_min,
        max_delay=args.delay_max,
        index_files=args.index_files,
        index_file=args.index_file,
        jsonl_path=jsonl_path,
        refresh=args.refresh,
        refresh_id=args.id,
        refresh_ids=refresh_ids,
        stale_days=args.stale_days,
        save_images=args.save_images,
        export_cache_only=args.export_cache_only,
        manifest_path=Path(args.manifest) if args.manifest else None,
    )

if __name__ == "__main__":
    main()
