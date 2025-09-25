#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PHIN Procedure Data Scraper

Discovers and collects procedure data for PHIN consultants by testing all procedure IDs (1-1035)
for each consultant to find which procedures they perform and how many times.

API Endpoint Pattern:
https://www.phin.org.uk/profiles/consultants/{CONSULTANT_ID}.json?procedureId={PROCEDURE_ID}

Features:
- Tests all procedure IDs (1-1035) for each consultant
- Caches results to avoid re-fetching
- Rate limiting and stealth features
- CSV/JSON export
- Resume capability
- Progress tracking

Usage Examples:
# Scrape procedures for all consultants from cache
python phin_procedure_scraper.py --consultant-ids 30738,12345 --out procedures.csv

# Scrape procedures for consultants from index file
python phin_procedure_scraper.py --index-file practitionerA-Z.json --out procedures.csv

# Resume interrupted scraping
python phin_procedure_scraper.py --resume --out procedures.csv
"""

import argparse
import csv
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Set, Tuple

import requests
from requests import Response

BASE = "https://www.phin.org.uk"
PROFILE_URL = BASE + "/profiles/consultants/{id}.json"
PROCEDURE_URL = BASE + "/profiles/consultants/{id}.json?procedureId={procedure_id}"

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

# Procedure ID range
MIN_PROCEDURE_ID = 1
MAX_PROCEDURE_ID = 1035

def rand_sleep(min_s: float, max_s: float, long_prob: float = 0.05,
               long_min: float = 3.0, long_max: float = 8.0) -> None:
    """Randomized delay with occasional longer pauses."""
    if random.random() < long_prob:
        delay = random.uniform(long_min, long_max)
    else:
        delay = random.uniform(min_s, max_s)
    time.sleep(delay)

def backoff_sleep(attempt: int, base: float = 1.5, cap: float = 30.0) -> None:
    """Exponential backoff with jitter."""
    delay = min((base ** max(0, attempt - 1)) + random.uniform(0, 0.5), cap)
    time.sleep(delay)

def safe_request(url: str, max_retries: int = 5, timeout: float = 15.0) -> Response:
    """GET with retries/backoff on errors."""
    attempt = 1
    while True:
        try:
            resp = SESSION.get(url, timeout=timeout)
            if resp.status_code in (429, 503):
                backoff_sleep(attempt)
                attempt += 1
                if attempt > max_retries:
                    resp.raise_for_status()
                continue
            if resp.status_code not in (200, 404):
                resp.raise_for_status()
            return resp
        except (requests.Timeout, requests.ConnectionError) as e:
            backoff_sleep(attempt)
            attempt += 1
            if attempt > max_retries:
                raise e

def load_json(path: Path) -> Optional[Dict[str, Any]]:
    """Load JSON from file."""
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None

def save_json(path: Path, data: Dict[str, Any]) -> None:
    """Save JSON to file."""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def load_consultant_ids_from_cache(cache_dir: Path, index_file: Optional[str] = None) -> List[int]:
    """Load consultant IDs from cached index file."""
    if not index_file:
        index_file = "practitionerA-Z.json"
    
    file_path = cache_dir / "index" / index_file
    if not file_path.exists():
        print(f"Error: Index file {file_path} not found")
        return []
    
    data = load_json(file_path)
    if not data:
        print(f"Error: Could not load index file {file_path}")
        return []
    
    # Extract consultant IDs from index
    consultant_ids = []
    root = data.get("consultantIndex", {})
    for block in root.get("consultants_by_letter", []):
        for c in block.get("consultants", []):
            cid = c.get("id")
            if isinstance(cid, int):
                consultant_ids.append(cid)
    
    print(f"Loaded {len(consultant_ids)} consultant IDs from {file_path}")
    return consultant_ids

def get_procedure_data(consultant_id: int, procedure_id: int) -> Optional[Dict[str, Any]]:
    """Get procedure data for a specific consultant and procedure ID."""
    url = PROCEDURE_URL.format(id=consultant_id, procedure_id=procedure_id)
    
    try:
        resp = safe_request(url)
        if resp.status_code == 404:
            return None
        
        data = resp.json()
        
        # Check if consultant performs this procedure
        if not data.get("performsProcedure", False):
            return None
        
        # Extract procedure information
        your_procedure = data.get("yourProcedure", {})
        procedure = your_procedure.get("procedure", {})
        admissions = your_procedure.get("admissions", {})
        proc_admissions = your_procedure.get("procAdmissions", {})
        
        # Get admissions count
        admissions_private = admissions.get("private", {}).get("value", 0)
        
        # Only return procedures with private admissions > 0
        if admissions_private <= 0:
            return None
        
        return {
            "consultant_id": consultant_id,
            "consultant_name": data.get("name", ""),
            "gmc_number": data.get("gmcNumber", ""),
            "specialty": data.get("specialty", ""),
            "procedure_id": procedure_id,
            "procedure_name": procedure.get("name", ""),
            "admissions_private": admissions_private,
            "lead_episodes": proc_admissions.get("leadEpisodes", 0),
            "operating_episodes": proc_admissions.get("operatingEpisodes", 0),
            "is_proms_procedure": your_procedure.get("isPromsProcedure", False),
            "last_updated": data.get("last_updated_all", "")
        }
    
    except Exception as e:
        print(f"Error fetching procedure {procedure_id} for consultant {consultant_id}: {e}")
        return None

def load_progress(progress_file: Path) -> Dict[str, Any]:
    """Load progress from file."""
    if progress_file.exists():
        try:
            return load_json(progress_file) or {}
        except Exception:
            pass
    return {
        "completed_consultants": set(),
        "completed_procedures": {},
        "last_consultant": None,
        "last_procedure": None,
        "total_found": 0
    }

def save_progress(progress_file: Path, progress: Dict[str, Any]) -> None:
    """Save progress to file."""
    # Convert sets to lists for JSON serialization
    progress_copy = progress.copy()
    progress_copy["completed_consultants"] = list(progress["completed_consultants"])
    save_json(progress_file, progress_copy)

def write_csv_header(csv_path: Path, fieldnames: List[str]) -> None:
    """Create CSV file with header."""
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

def append_csv_rows(csv_path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    """Append rows to CSV file."""
    with open(csv_path, 'a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        for row in rows:
            writer.writerow(row)

def write_jsonl_rows(jsonl_path: Path, rows: List[Dict[str, Any]]) -> None:
    """Write rows to JSONL file."""
    with jsonl_path.open("a", encoding="utf-8") as f:
        for row in rows:
            json_line = json.dumps(row, ensure_ascii=False, separators=(',', ':'))
            f.write(json_line + '\n')

def create_procedure_summary(procedures: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Create a summary of procedures for a consultant that can be appended to their profile."""
    if not procedures:
        return {
            "procedures_count": 0,
            "procedures": [],
            "total_admissions": 0
        }
    
    # Sort procedures by admissions count (descending)
    sorted_procedures = sorted(procedures, key=lambda x: x.get("admissions_private", 0), reverse=True)
    
    # Create summary format
    procedure_summary = []
    
    for proc in sorted_procedures:
        procedure_summary.append({
            "procedure_id": proc.get("procedure_id"),
            "procedure_name": proc.get("procedure_name"),
            "admissions_private": proc.get("admissions_private", 0)
        })
    
    # Use lead_episodes as the total admissions (this is the consultant's total private admissions)
    total_admissions = procedures[0].get("lead_episodes", 0) if procedures else 0
    
    return {
        "procedures_count": len(procedures),
        "procedures": procedure_summary,
        "total_admissions": total_admissions
    }

def scrape_procedures(consultant_ids: List[int], output_dir: Path, 
                     resume: bool = False, max_consultants: Optional[int] = None,
                     delay_min: float = 0.5, delay_max: float = 2.0,
                     batch_size: int = 50) -> None:
    """Main procedure scraping function."""
    
    # Setup output files
    csv_path = output_dir / "procedures.csv"
    jsonl_path = output_dir / "procedures.jsonl"
    summary_csv_path = output_dir / "procedure_summaries.csv"
    summary_jsonl_path = output_dir / "procedure_summaries.jsonl"
    progress_file = output_dir / "procedure_progress.json"
    
    # Field names for detailed CSV
    fieldnames = [
        "consultant_id", "consultant_name", "gmc_number", "specialty",
        "procedure_id", "procedure_name", "admissions_private", 
        "lead_episodes", "operating_episodes", "is_proms_procedure",
        "last_updated"
    ]
    
    # Field names for summary CSV
    summary_fieldnames = [
        "consultant_id", "consultant_name", "gmc_number", "specialty",
        "procedures_count", "total_admissions", "procedures_summary", "last_updated"
    ]
    
    # Load progress if resuming
    progress = load_progress(progress_file)
    if resume:
        print(f"Resuming from previous progress...")
        print(f"Completed consultants: {len(progress['completed_consultants'])}")
        print(f"Total procedures found: {progress['total_found']}")
    else:
        # Start fresh
        write_csv_header(csv_path, fieldnames)
        write_csv_header(summary_csv_path, summary_fieldnames)
        jsonl_path.write_text("", encoding="utf-8")
        summary_jsonl_path.write_text("", encoding="utf-8")
        progress = {
            "completed_consultants": set(),
            "completed_procedures": {},
            "last_consultant": None,
            "last_procedure": None,
            "total_found": 0
        }
    
    # Convert list back to set for processing
    if isinstance(progress["completed_consultants"], list):
        progress["completed_consultants"] = set(progress["completed_consultants"])
    
    total_consultants = len(consultant_ids)
    total_procedures = MAX_PROCEDURE_ID - MIN_PROCEDURE_ID + 1
    total_combinations = total_consultants * total_procedures
    
    print(f"Starting procedure scraping...")
    print(f"Consultants: {total_consultants}")
    print(f"Procedure IDs: {MIN_PROCEDURE_ID}-{MAX_PROCEDURE_ID} ({total_procedures})")
    print(f"Total combinations to test: {total_combinations:,}")
    
    processed_combinations = 0
    found_procedures = []
    
    # Process each consultant
    for i, consultant_id in enumerate(consultant_ids):
        if max_consultants and i >= max_consultants:
            break
            
        if consultant_id in progress["completed_consultants"]:
            print(f"[{i+1}/{total_consultants}] Consultant {consultant_id} already completed, skipping...")
            continue
        
        print(f"\n[{i+1}/{total_consultants}] Processing consultant {consultant_id}...")
        consultant_procedures = []
        
        # Process procedure IDs in batches
        procedure_ids = list(range(MIN_PROCEDURE_ID, MAX_PROCEDURE_ID + 1))
        
        for batch_start in range(0, len(procedure_ids), batch_size):
            batch_end = min(batch_start + batch_size, len(procedure_ids))
            batch_procedure_ids = procedure_ids[batch_start:batch_end]
            
            print(f"  Processing batch {batch_start//batch_size + 1}/{(len(procedure_ids) + batch_size - 1)//batch_size} (IDs {batch_start + 1}-{batch_end})")
            
            batch_found = 0
            for procedure_id in batch_procedure_ids:
                # Check if we've already tested this combination
                proc_key = f"{consultant_id}_{procedure_id}"
                if proc_key in progress.get("completed_procedures", {}):
                    continue
                
                # Get procedure data
                procedure_data = get_procedure_data(consultant_id, procedure_id)
                
                if procedure_data:
                    consultant_procedures.append(procedure_data)
                    found_procedures.append(procedure_data)
                    progress["total_found"] += 1
                    batch_found += 1
                    print(f"    Found: {procedure_data['procedure_name']} (ID: {procedure_id}) - {procedure_data['admissions_private']} admissions")
                
                # Mark as completed
                if "completed_procedures" not in progress:
                    progress["completed_procedures"] = {}
                progress["completed_procedures"][proc_key] = True
                
                processed_combinations += 1
                
                # Rate limiting
                rand_sleep(delay_min, delay_max)
            
            # Save progress after each batch
            save_progress(progress_file, progress)
            
            print(f"    Batch complete: {batch_found} procedures found")
            
            # Longer pause between batches
            if batch_end < len(procedure_ids):
                rand_sleep(2.0, 5.0)
        
        # Save consultant's procedures
        if consultant_procedures:
            # Save detailed procedures
            append_csv_rows(csv_path, consultant_procedures, fieldnames)
            write_jsonl_rows(jsonl_path, consultant_procedures)
            
            # Create and save summary
            procedure_summary = create_procedure_summary(consultant_procedures)
            summary_row = {
                "consultant_id": consultant_id,
                "consultant_name": consultant_procedures[0]["consultant_name"],
                "gmc_number": consultant_procedures[0]["gmc_number"],
                "specialty": consultant_procedures[0]["specialty"],
                "procedures_count": procedure_summary["procedures_count"],
                "total_admissions": procedure_summary["total_admissions"],
                "procedures_summary": json.dumps(procedure_summary["procedures"], ensure_ascii=False),
                "last_updated": consultant_procedures[0]["last_updated"]
            }
            
            append_csv_rows(summary_csv_path, [summary_row], summary_fieldnames)
            write_jsonl_rows(summary_jsonl_path, [summary_row])
            
            print(f"  Saved {len(consultant_procedures)} procedures for consultant {consultant_id}")
            print(f"  Total admissions: {procedure_summary['total_admissions']}")
        
        # Mark consultant as completed
        progress["completed_consultants"].add(consultant_id)
        progress["last_consultant"] = consultant_id
        
        # Save progress
        save_progress(progress_file, progress)
        
        # Occasional longer pause
        if random.random() < 0.1:
            rand_sleep(3.0, 8.0)
    
    print(f"\n=== Scraping Complete ===")
    print(f"Total procedures found: {len(found_procedures)}")
    print(f"Output files:")
    print(f"  Detailed procedures CSV: {csv_path}")
    print(f"  Detailed procedures JSONL: {jsonl_path}")
    print(f"  Procedure summaries CSV: {summary_csv_path}")
    print(f"  Procedure summaries JSONL: {summary_jsonl_path}")
    print(f"  Progress: {progress_file}")

def main():
    parser = argparse.ArgumentParser(description="PHIN Procedure Data Scraper")
    parser.add_argument("--consultant-ids", 
                       help="Comma-separated list of consultant IDs to process")
    parser.add_argument("--index-file", default="practitionerA-Z.json",
                       help="Index file to load consultant IDs from")
    parser.add_argument("--cache-dir", default="cache_phin",
                       help="Cache directory containing index files")
    parser.add_argument("--out-dir", default="output",
                       help="Output directory for results")
    parser.add_argument("--resume", action="store_true",
                       help="Resume from previous progress")
    parser.add_argument("--max-consultants", type=int,
                       help="Maximum number of consultants to process")
    parser.add_argument("--delay-min", type=float, default=0.5,
                       help="Minimum delay between requests (seconds)")
    parser.add_argument("--delay-max", type=float, default=2.0,
                       help="Maximum delay between requests (seconds)")
    parser.add_argument("--batch-size", type=int, default=50,
                       help="Number of procedure IDs to process in each batch")
    
    args = parser.parse_args()
    
    # Determine consultant IDs
    consultant_ids = []
    
    if args.consultant_ids:
        try:
            consultant_ids = [int(x.strip()) for x in args.consultant_ids.split(',')]
            print(f"Using provided consultant IDs: {len(consultant_ids)} consultants")
        except ValueError:
            print("Error: --consultant-ids must be comma-separated integers")
            sys.exit(1)
    else:
        # Load from index file
        cache_dir = Path(args.cache_dir)
        consultant_ids = load_consultant_ids_from_cache(cache_dir, args.index_file)
        if not consultant_ids:
            print("Error: No consultant IDs found")
            sys.exit(1)
    
    # Create output directory
    output_dir = Path(args.out_dir)
    output_dir.mkdir(exist_ok=True)
    
    # Start scraping
    print(f"Starting at {datetime.now(timezone.utc).isoformat()}Z")
    scrape_procedures(
        consultant_ids=consultant_ids,
        output_dir=output_dir,
        resume=args.resume,
        max_consultants=args.max_consultants,
        delay_min=args.delay_min,
        delay_max=args.delay_max,
        batch_size=args.batch_size
    )

if __name__ == "__main__":
    main()
