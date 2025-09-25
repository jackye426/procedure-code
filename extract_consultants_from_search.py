#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extract Consultants from PHIN Search Results

This script extracts consultant data from the search results HTML,
including consultant IDs, names, specialties, and other information.
"""

import requests
import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Set
import argparse
from bs4 import BeautifulSoup
import time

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

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

def safe_request(url: str, timeout: float = 15.0) -> requests.Response:
    """Make a safe request with error handling."""
    try:
        resp = SESSION.get(url, timeout=timeout)
        return resp
    except Exception as e:
        print(f"Request failed: {e}")
        raise

def extract_consultants_from_search_html(html_content: str, procedure_id: int) -> List[Dict[str, Any]]:
    """Extract consultant data from search results HTML."""
    
    soup = BeautifulSoup(html_content, 'html.parser')
    consultants = []
    
    # Find all search result elements
    search_results = soup.find_all('div', class_='search-result')
    
    print(f"Found {len(search_results)} search result elements")
    
    for result in search_results:
        consultant_data = {
            "procedure_id": procedure_id,
            "extracted_from": "search_results"
        }
        
        # Extract consultant name
        name_elem = result.find(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
        if name_elem:
            consultant_data['name'] = name_elem.get_text(strip=True)
        
        # Extract specialty
        specialty_elem = result.find('p', class_=re.compile(r'specialty|speciality'))
        if specialty_elem:
            consultant_data['specialty'] = specialty_elem.get_text(strip=True)
        
        # Extract consultant ID from profile links
        profile_links = result.find_all('a', href=re.compile(r'/profiles/consultants/'))
        consultant_ids = set()
        
        for link in profile_links:
            href = link.get('href', '')
            # Extract ID from URLs like /profiles/consultants/georgios-samouris-296254?procedureId=7
            id_match = re.search(r'/profiles/consultants/[^/]+-(\d+)', href)
            if id_match:
                consultant_ids.add(int(id_match.group(1)))
        
        if consultant_ids:
            consultant_data['consultant_ids'] = list(consultant_ids)
            consultant_data['primary_consultant_id'] = list(consultant_ids)[0]  # Use first ID as primary
        
        # Extract admissions count
        admissions_text = result.get_text()
        admission_match = re.search(r'Admissions[:\s]*(\d+)', admissions_text, re.IGNORECASE)
        if admission_match:
            consultant_data['admissions'] = int(admission_match.group(1))
        
        # Extract satisfaction percentage
        satisfaction_match = re.search(r'(\d+)%', admissions_text)
        if satisfaction_match:
            consultant_data['satisfaction_percentage'] = int(satisfaction_match.group(1))
        
        # Extract distance
        distance_match = re.search(r'(\d+)\s*miles?', admissions_text, re.IGNORECASE)
        if distance_match:
            consultant_data['distance_miles'] = int(distance_match.group(1))
        
        # Extract consultation fees
        fee_match = re.search(r'£(\d+(?:-\d+)?)', admissions_text)
        if fee_match:
            consultant_data['consultation_fee'] = fee_match.group(1)
        
        # Extract remote consultation availability
        if 'remote' in admissions_text.lower():
            consultant_data['remote_consultations'] = True
        
        if consultant_data.get('name') or consultant_data.get('consultant_ids'):
            consultants.append(consultant_data)
    
    return consultants

def get_all_consultants_for_procedure(procedure_id: int, max_pages: int = 10) -> List[Dict[str, Any]]:
    """Get all consultants for a procedure across multiple pages."""
    
    print(f"Getting all consultants for procedure {procedure_id}")
    
    all_consultants = []
    seen_consultant_ids = set()
    
    for page in range(1, max_pages + 1):
        print(f"Fetching page {page}...")
        
        # Try different pagination patterns
        pagination_urls = [
            f"{SEARCH_URL}?s_procedure_id={procedure_id}&page={page}",
            f"{SEARCH_URL}?s_procedure_id={procedure_id}&p={page}",
            f"{SEARCH_URL}?s_procedure_id={procedure_id}&offset={(page-1)*20}",
        ]
        
        page_consultants = []
        
        for url in pagination_urls:
            try:
                resp = safe_request(url)
                if resp.status_code == 200:
                    consultants = extract_consultants_from_search_html(resp.text, procedure_id)
                    if consultants:
                        page_consultants = consultants
                        print(f"  ✓ Found {len(consultants)} consultants on page {page}")
                        break
                else:
                    print(f"  ✗ Page {page} failed with status {resp.status_code}")
            except Exception as e:
                print(f"  ✗ Page {page} exception: {e}")
            
            time.sleep(1)  # Rate limiting
        
        if not page_consultants:
            print(f"No more consultants found on page {page}, stopping")
            break
        
        # Add new consultants (avoid duplicates)
        for consultant in page_consultants:
            consultant_ids = consultant.get('consultant_ids', [])
            if consultant_ids:
                primary_id = consultant_ids[0]
                if primary_id not in seen_consultant_ids:
                    all_consultants.append(consultant)
                    seen_consultant_ids.add(primary_id)
        
        time.sleep(2)  # Longer pause between pages
    
    print(f"Total unique consultants found: {len(all_consultants)}")
    return all_consultants

def test_multiple_procedures(procedure_ids: List[int]) -> Dict[str, Any]:
    """Test multiple procedures to compare efficiency."""
    
    print(f"Testing {len(procedure_ids)} procedures")
    
    results = {
        "procedure_results": {},
        "total_consultants": 0,
        "unique_consultant_ids": set(),
        "efficiency_metrics": {}
    }
    
    for procedure_id in procedure_ids:
        print(f"\n=== Testing Procedure {procedure_id} ===")
        
        consultants = get_all_consultants_for_procedure(procedure_id, max_pages=5)
        
        results["procedure_results"][f"procedure_{procedure_id}"] = {
            "procedure_id": procedure_id,
            "consultants_found": len(consultants),
            "consultants": consultants
        }
        
        results["total_consultants"] += len(consultants)
        
        # Collect unique consultant IDs
        for consultant in consultants:
            consultant_ids = consultant.get('consultant_ids', [])
            results["unique_consultant_ids"].update(consultant_ids)
        
        time.sleep(3)  # Longer pause between procedures
    
    results["unique_consultant_ids"] = list(results["unique_consultant_ids"])
    results["unique_consultant_count"] = len(results["unique_consultant_ids"])
    
    return results

def compare_with_current_approach(search_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compare the search approach with the current individual testing approach."""
    
    # Current approach metrics (from your data)
    current_approach = {
        "total_consultants": 13487,
        "procedure_ids_tested": 500,
        "total_requests": 13487 * 500,  # 6,743,500 requests
        "estimated_time_hours": (13487 * 500) / 3600,  # At 1 req/sec
        "successful_requests": int(13487 * 500 * 0.02)  # ~2% success rate
    }
    
    # Search approach metrics
    search_approach = {
        "procedures_tested": len(search_results["procedure_results"]),
        "total_requests": len(search_results["procedure_results"]) * 5,  # 5 pages per procedure
        "estimated_time_hours": (len(search_results["procedure_results"]) * 5) / 3600,
        "consultants_found": search_results["total_consultants"],
        "unique_consultants": search_results["unique_consultant_count"]
    }
    
    comparison = {
        "current_approach": current_approach,
        "search_approach": search_approach,
        "efficiency_improvement": {
            "request_reduction_factor": current_approach["total_requests"] / search_approach["total_requests"],
            "time_savings_hours": current_approach["estimated_time_hours"] - search_approach["estimated_time_hours"],
            "coverage_ratio": search_approach["unique_consultants"] / current_approach["total_consultants"]
        }
    }
    
    return comparison

def main():
    parser = argparse.ArgumentParser(description="Extract consultants from PHIN search results")
    parser.add_argument("--procedure-ids", default="7,46,47,49,52,54,55",
                       help="Comma-separated procedure IDs to test (default: 7,46,47,49,52,54,55)")
    parser.add_argument("--output", default="search_consultants_results.json",
                       help="Output file for results (default: search_consultants_results.json)")
    parser.add_argument("--max-pages", type=int, default=5,
                       help="Maximum pages to fetch per procedure (default: 5)")
    
    args = parser.parse_args()
    
    procedure_ids = [int(x.strip()) for x in args.procedure_ids.split(',')]
    output_file = Path(args.output)
    
    print(f"PHIN Search Consultant Extractor")
    print(f"Testing procedure IDs: {procedure_ids}")
    print(f"Max pages per procedure: {args.max_pages}")
    print(f"Output file: {output_file}")
    print("=" * 60)
    
    # Test multiple procedures
    results = test_multiple_procedures(procedure_ids)
    
    # Compare with current approach
    comparison = compare_with_current_approach(results)
    results["efficiency_comparison"] = comparison
    
    # Save results
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to: {output_file}")
    
    # Print summary
    print("\n=== SUMMARY ===")
    print(f"Procedures tested: {len(results['procedure_results'])}")
    print(f"Total consultants found: {results['total_consultants']}")
    print(f"Unique consultant IDs: {results['unique_consultant_count']}")
    
    # Efficiency comparison
    eff = comparison["efficiency_improvement"]
    print(f"\nEfficiency Comparison:")
    print(f"  Request reduction: {eff['request_reduction_factor']:.0f}x fewer requests")
    print(f"  Time savings: {eff['time_savings_hours']:.1f} hours")
    print(f"  Coverage ratio: {eff['coverage_ratio']:.1%} of total consultants")
    
    # Per-procedure results
    print(f"\nPer-procedure results:")
    for proc_key, proc_data in results["procedure_results"].items():
        print(f"  {proc_data['procedure_id']}: {proc_data['consultants_found']} consultants")

if __name__ == "__main__":
    main()








