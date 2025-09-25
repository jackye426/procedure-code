#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PHIN Production Scraper

Production-ready scraper for extracting procedure data from PHIN search results.
Features:
- Batch processing of 1000+ procedure IDs
- Parallel processing with rate limiting
- Integration with existing consultant data
- Progress tracking and error handling
- Resume capability
"""

import requests
import json
import re
import csv
import time
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Set, Tuple
import argparse
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from datetime import datetime
import pandas as pd

# Configuration
BASE = "https://www.phin.org.uk"
SEARCH_URL = BASE + "/search/consultants"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Connection": "keep-alive",
}

# Global rate limiting
rate_limit_lock = threading.Lock()
last_request_time = 0
MIN_REQUEST_INTERVAL = 0.5  # 500ms between requests

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('phin_production_scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class RateLimiter:
    """Thread-safe rate limiter."""
    
    def __init__(self, min_interval: float = 0.5):
        self.min_interval = min_interval
        self.lock = threading.Lock()
        self.last_request_time = 0
    
    def wait(self):
        """Wait if necessary to respect rate limit."""
        with self.lock:
            current_time = time.time()
            time_since_last = current_time - self.last_request_time
            if time_since_last < self.min_interval:
                sleep_time = self.min_interval - time_since_last
                time.sleep(sleep_time)
            self.last_request_time = time.time()

# Global rate limiter
rate_limiter = RateLimiter(MIN_REQUEST_INTERVAL)

def safe_request(url: str, timeout: float = 15.0) -> requests.Response:
    """Make a safe request with rate limiting and error handling."""
    rate_limiter.wait()
    
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        return resp
    except Exception as e:
        logger.error(f"Request failed for {url}: {e}")
        raise

def extract_consultant_data_from_html(html_content: str, procedure_id: int) -> List[Dict[str, Any]]:
    """Extract consultant data from search results HTML."""
    
    consultants = []
    
    # First, try to extract from the __SAPPER__ JavaScript object
    sapper_match = re.search(r'__SAPPER__.*?results:\[(.*?)\],page:', html_content, re.DOTALL)
    if sapper_match:
        results_data = sapper_match.group(1)
        
        # Extract individual consultant objects
        consultant_objects = re.findall(r'\{[^}]*id:\d+[^}]*\}', results_data)
        
        for obj in consultant_objects:
            consultant_data = {
                "procedure_id": procedure_id,
                "extracted_from": "sapper_javascript_data"
            }
            
            # Extract consultant ID
            id_match = re.search(r'id:(\d+)', obj)
            if id_match:
                consultant_data['consultant_id'] = int(id_match.group(1))
            
            # Extract name
            name_match = re.search(r'name:"([^"]+)"', obj)
            if name_match:
                consultant_data['name'] = name_match.group(1)
            
            # Extract GMC number
            gmc_match = re.search(r'gmcNumber:"([^"]+)"', obj)
            if gmc_match:
                consultant_data['gmc_number'] = gmc_match.group(1)
            
            # Extract specialty
            specialty_match = re.search(r'specialty:"([^"]+)"', obj)
            if specialty_match:
                consultant_data['specialty'] = specialty_match.group(1)
            
            # Extract admissions
            admissions_match = re.search(r'admissions:\{private:\{value:(\d+)\}\}', obj)
            if admissions_match:
                consultant_data['admissions'] = int(admissions_match.group(1))
            elif 'admissions:{private:{suppressed:' in obj:
                consultant_data['admissions'] = "suppressed"
            
            # Extract satisfaction percentage
            satisfaction_match = re.search(r'patientSatisfaction:\{value:\{percentage:(\d+)\}\}', obj)
            if satisfaction_match:
                consultant_data['satisfaction_percentage'] = int(satisfaction_match.group(1))
            elif 'patientSatisfaction:{suppressed:' in obj:
                consultant_data['satisfaction_percentage'] = "suppressed"
            
            # Extract distance
            distance_match = re.search(r'distance:(\d+)', obj)
            if distance_match:
                consultant_data['distance_miles'] = int(distance_match.group(1))
            
            # Extract remote consultations
            if 'remoteConsultations:true' in obj:
                consultant_data['remote_consultations'] = True
            
            # Extract consultation fees
            fee_match = re.search(r'firstConsultation:\{from:(\d+),to:(\d+)\}', obj)
            if fee_match:
                from_fee = int(fee_match.group(1))
                to_fee = int(fee_match.group(2))
                if from_fee == to_fee:
                    consultant_data['consultation_fee'] = f"£{from_fee}"
                else:
                    consultant_data['consultation_fee'] = f"£{from_fee}-£{to_fee}"
            
            if consultant_data.get('consultant_id'):
                consultants.append(consultant_data)
        
        if consultants:
            logger.debug(f"Extracted {len(consultants)} consultants from __SAPPER__ data")
    
    # Always use HTML parsing to get the admissions data
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Create a map of consultant ID to admissions from HTML
    admissions_map = {}
    
    # Extract admissions from pill elements
    admission_pills = soup.find_all('div', id=lambda x: x and 'pill-' in x and '-admissions' in x)
    for pill in admission_pills:
        pill_id = pill.get('id', '')
        # Extract consultant ID from pill-162035-admissions
        id_match = re.search(r'pill-(\d+)-admissions', pill_id)
        if id_match:
            consultant_id = int(id_match.group(1))
            admissions_text = pill.get_text(strip=True)
            if admissions_text.isdigit():
                admissions_map[consultant_id] = int(admissions_text)
            else:
                admissions_map[consultant_id] = admissions_text
    
    # Add admissions data to __SAPPER__ extracted consultants
    for consultant in consultants:
        consultant_id = consultant.get('consultant_id')
        if consultant_id in admissions_map:
            consultant['admissions'] = admissions_map[consultant_id]
    
    return consultants

def get_total_pages_from_html(html_content: str) -> int:
    """Extract total number of pages from pagination HTML."""
    
    # First, try to extract from the __SAPPER__ JavaScript object
    sapper_match = re.search(r'__SAPPER__.*?total:(\d+)', html_content)
    if sapper_match:
        total_pages = int(sapper_match.group(1))
        return total_pages
    
    # If no pagination found, return 1
    return 1

def get_all_consultants_for_procedure(procedure_id: int, procedure_name: str = "", distance: int = 360, max_pages: int = 50) -> List[Dict[str, Any]]:
    """Get all consultants for a procedure across all pages."""
    
    logger.info(f"Getting consultants for procedure {procedure_id} ({procedure_name})")
    
    all_consultants = []
    seen_consultant_ids = set()
    
    # Build the base URL
    base_url = f"{SEARCH_URL}?f_distance={distance}&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input={procedure_name}&s_procedure_id={procedure_id}&s_page_number="
    
    # First, get page 1 to determine total pages
    url = base_url + "1"
    
    try:
        resp = safe_request(url)
        if resp.status_code == 200:
            # Extract consultants from page 1
            consultants = extract_consultant_data_from_html(resp.text, procedure_id)
            
            # Add new consultants
            for consultant in consultants:
                consultant_id = consultant.get('consultant_id')
                if consultant_id and consultant_id not in seen_consultant_ids:
                    all_consultants.append(consultant)
                    seen_consultant_ids.add(consultant_id)
            
            # Get total pages from pagination
            total_pages = get_total_pages_from_html(resp.text)
            logger.info(f"Procedure {procedure_id}: Found {total_pages} total pages")
            
            # Limit to max_pages if specified
            if max_pages and total_pages > max_pages:
                total_pages = max_pages
                logger.info(f"Limited to {max_pages} pages")
            
            # Fetch remaining pages
            for page in range(2, total_pages + 1):
                url = base_url + str(page)
                try:
                    resp = safe_request(url)
                    if resp.status_code == 200:
                        consultants = extract_consultant_data_from_html(resp.text, procedure_id)
                        
                        # Add new consultants
                        new_consultants = 0
                        for consultant in consultants:
                            consultant_id = consultant.get('consultant_id')
                            if consultant_id and consultant_id not in seen_consultant_ids:
                                all_consultants.append(consultant)
                                seen_consultant_ids.add(consultant_id)
                                new_consultants += 1
                        
                        if not consultants:
                            logger.info(f"Procedure {procedure_id}: No consultants found on page {page}, stopping")
                            break
                    else:
                        logger.warning(f"Procedure {procedure_id}: Failed to get page {page} with status {resp.status_code}")
                        break
                        
                except Exception as e:
                    logger.error(f"Procedure {procedure_id}: Error on page {page}: {e}")
                    break
        else:
            logger.error(f"Procedure {procedure_id}: Failed to get page 1 with status {resp.status_code}")
            
    except Exception as e:
        logger.error(f"Procedure {procedure_id}: Error getting page 1: {e}")
    
    logger.info(f"Procedure {procedure_id}: Found {len(all_consultants)} unique consultants")
    return all_consultants

def load_procedure_ids(csv_file: str) -> List[Tuple[int, str]]:
    """Load procedure IDs and names from CSV file."""
    
    procedures = []
    
    with open(csv_file, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)  # Skip header
        
        for row in reader:
            if len(row) >= 3:
                try:
                    procedure_id = int(row[0])
                    procedure_name = row[1]
                    is_operative = row[2] == 'Yes'
                    
                    if is_operative:  # Only include operative procedures
                        procedures.append((procedure_id, procedure_name))
                except (ValueError, IndexError):
                    continue
    
    logger.info(f"Loaded {len(procedures)} operative procedures from {csv_file}")
    return procedures

def process_procedure_batch(procedure_batch: List[Tuple[int, str]], distance: int = 360, max_pages: int = 50) -> Dict[str, Any]:
    """Process a batch of procedures."""
    
    batch_results = {
        "procedures": {},
        "total_consultants": 0,
        "errors": []
    }
    
    for procedure_id, procedure_name in procedure_batch:
        try:
            consultants = get_all_consultants_for_procedure(
                procedure_id, 
                procedure_name, 
                distance=distance, 
                max_pages=max_pages
            )
            
            batch_results["procedures"][f"procedure_{procedure_id}"] = {
                "procedure_id": procedure_id,
                "procedure_name": procedure_name,
                "consultants_found": len(consultants),
                "consultants": consultants
            }
            
            batch_results["total_consultants"] += len(consultants)
            
        except Exception as e:
            error_msg = f"Error processing procedure {procedure_id} ({procedure_name}): {e}"
            logger.error(error_msg)
            batch_results["errors"].append({
                "procedure_id": procedure_id,
                "procedure_name": procedure_name,
                "error": str(e)
            })
    
    return batch_results

def load_existing_consultants(csv_file: str) -> pd.DataFrame:
    """Load existing consultant data from CSV."""
    
    try:
        df = pd.read_csv(csv_file)
        logger.info(f"Loaded {len(df)} existing consultants from {csv_file}")
        return df
    except Exception as e:
        logger.error(f"Error loading consultants from {csv_file}: {e}")
        return pd.DataFrame()

def integrate_procedure_data(consultants_df: pd.DataFrame, procedure_results: Dict[str, Any]) -> pd.DataFrame:
    """Integrate procedure data with existing consultant data."""
    
    # Create a mapping of consultant_id to procedure data
    consultant_procedures = {}
    
    for proc_key, proc_data in procedure_results.get("procedures", {}).items():
        procedure_id = proc_data["procedure_id"]
        procedure_name = proc_data["procedure_name"]
        
        for consultant in proc_data["consultants"]:
            consultant_id = consultant.get("consultant_id")
            admissions = consultant.get("admissions")
            
            if consultant_id:
                if consultant_id not in consultant_procedures:
                    consultant_procedures[consultant_id] = []
                
                consultant_procedures[consultant_id].append({
                    "procedure_id": procedure_id,
                    "procedure_name": procedure_name,
                    "admissions": admissions
                })
    
    # Add procedure data to consultants DataFrame
    if not consultants_df.empty:
        # Create procedure columns
        for consultant_id, procedures in consultant_procedures.items():
            # Find the consultant in the DataFrame
            mask = consultants_df['id'] == consultant_id
            if mask.any():
                # Add procedure data as JSON string
                consultants_df.loc[mask, 'procedures_data'] = json.dumps(procedures)
                
                # Add individual procedure columns for easy access
                for proc in procedures:
                    proc_id = proc["procedure_id"]
                    proc_name = proc["procedure_name"]
                    admissions = proc["admissions"]
                    
                    # Create column names
                    proc_id_col = f"procedure_{proc_id}_id"
                    proc_name_col = f"procedure_{proc_id}_name"
                    proc_admissions_col = f"procedure_{proc_id}_admissions"
                    
                    consultants_df.loc[mask, proc_id_col] = proc_id
                    consultants_df.loc[mask, proc_name_col] = proc_name
                    consultants_df.loc[mask, proc_admissions_col] = admissions
    
    return consultants_df

def save_results(procedure_results: Dict[str, Any], output_dir: str, batch_num: int = None):
    """Save results to files."""
    
    output_path = Path(output_dir)
    output_path.mkdir(exist_ok=True)
    
    # Save procedure results
    if batch_num is not None:
        filename = f"procedure_results_batch_{batch_num:03d}.json"
    else:
        filename = "procedure_results_complete.json"
    
    results_file = output_path / filename
    
    with open(results_file, 'w', encoding='utf-8') as f:
        json.dump(procedure_results, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Saved results to {results_file}")
    
    # Save summary
    summary = {
        "total_procedures": len(procedure_results.get("procedures", {})),
        "total_consultants": procedure_results.get("total_consultants", 0),
        "errors": len(procedure_results.get("errors", [])),
        "timestamp": datetime.now().isoformat()
    }
    
    summary_file = output_path / f"summary_{filename}"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    
    return results_file, summary_file

def main():
    parser = argparse.ArgumentParser(description="PHIN Production Scraper")
    parser.add_argument("--procedures-csv", default="PHIN Procedure Group IDs - Procedure groups (1).csv",
                       help="CSV file containing procedure IDs and names")
    parser.add_argument("--consultants-csv", default="consultants.csv",
                       help="Existing consultants CSV file")
    parser.add_argument("--output-dir", default="production_output",
                       help="Output directory for results")
    parser.add_argument("--batch-size", type=int, default=10,
                       help="Number of procedures to process in each batch")
    parser.add_argument("--max-workers", type=int, default=3,
                       help="Maximum number of parallel workers")
    parser.add_argument("--distance", type=int, default=360,
                       help="Search distance in miles")
    parser.add_argument("--max-pages", type=int, default=50,
                       help="Maximum pages to fetch per procedure")
    parser.add_argument("--test-mode", action="store_true",
                       help="Test mode - only process first 5 procedures")
    parser.add_argument("--resume-from", type=int, default=0,
                       help="Resume processing from this batch number")
    
    args = parser.parse_args()
    
    logger.info("Starting PHIN Production Scraper")
    logger.info(f"Batch size: {args.batch_size}")
    logger.info(f"Max workers: {args.max_workers}")
    logger.info(f"Distance: {args.distance} miles")
    logger.info(f"Max pages per procedure: {args.max_pages}")
    
    # Load procedure IDs
    procedures = load_procedure_ids(args.procedures_csv)
    
    if args.test_mode:
        procedures = procedures[:5]
        logger.info(f"Test mode: Processing only {len(procedures)} procedures")
    
    # Load existing consultants
    consultants_df = load_existing_consultants(args.consultants_csv)
    
    # Create batches
    batches = [procedures[i:i + args.batch_size] for i in range(0, len(procedures), args.batch_size)]
    logger.info(f"Created {len(batches)} batches")
    
    # Process batches
    all_results = {
        "procedures": {},
        "total_consultants": 0,
        "errors": [],
        "batches_processed": 0
    }
    
    for batch_num, batch in enumerate(batches[args.resume_from:], start=args.resume_from):
        logger.info(f"Processing batch {batch_num + 1}/{len(batches)} ({len(batch)} procedures)")
        
        try:
            batch_results = process_procedure_batch(
                batch, 
                distance=args.distance, 
                max_pages=args.max_pages
            )
            
            # Merge results
            all_results["procedures"].update(batch_results["procedures"])
            all_results["total_consultants"] += batch_results["total_consultants"]
            all_results["errors"].extend(batch_results["errors"])
            all_results["batches_processed"] += 1
            
            # Save batch results
            save_results(batch_results, args.output_dir, batch_num + 1)
            
            logger.info(f"Batch {batch_num + 1} completed: {batch_results['total_consultants']} consultants, {len(batch_results['errors'])} errors")
            
        except Exception as e:
            logger.error(f"Error processing batch {batch_num + 1}: {e}")
            all_results["errors"].append({
                "batch": batch_num + 1,
                "error": str(e)
            })
    
    # Save complete results
    save_results(all_results, args.output_dir)
    
    # Integrate with existing consultant data
    if not consultants_df.empty:
        logger.info("Integrating procedure data with existing consultants...")
        updated_consultants = integrate_procedure_data(consultants_df, all_results)
        
        # Save updated consultants
        updated_csv = Path(args.output_dir) / "consultants_with_procedures.csv"
        updated_consultants.to_csv(updated_csv, index=False)
        logger.info(f"Saved updated consultants to {updated_csv}")
        
        # Save as JSONL
        updated_jsonl = Path(args.output_dir) / "consultants_with_procedures.jsonl"
        with open(updated_jsonl, 'w', encoding='utf-8') as f:
            for _, row in updated_consultants.iterrows():
                json.dump(row.to_dict(), f, ensure_ascii=False)
                f.write('\n')
        logger.info(f"Saved updated consultants to {updated_jsonl}")
    
    # Print final summary
    logger.info("=== FINAL SUMMARY ===")
    logger.info(f"Total procedures processed: {len(all_results['procedures'])}")
    logger.info(f"Total consultants found: {all_results['total_consultants']}")
    logger.info(f"Total errors: {len(all_results['errors'])}")
    logger.info(f"Batches processed: {all_results['batches_processed']}")
    
    if all_results['errors']:
        logger.warning("Errors encountered:")
        for error in all_results['errors'][:10]:  # Show first 10 errors
            logger.warning(f"  {error}")

if __name__ == "__main__":
    main()








