#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PHIN Search HTML Parser

Robust HTML parser for extracting consultant data from PHIN search results.
Handles pagination and extracts all available consultant information.

Based on the search URL pattern:
https://www.phin.org.uk/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id=7&s_page_number={page}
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

def extract_consultant_data_from_html(html_content: str, procedure_id: int) -> List[Dict[str, Any]]:
    """Extract consultant data from search results HTML."""
    
    consultants = []
    
    # First, try to extract from the __SAPPER__ JavaScript object
    sapper_match = re.search(r'__SAPPER__.*?results:\[(.*?)\],page:', html_content, re.DOTALL)
    if sapper_match:
        results_data = sapper_match.group(1)
        print(f"Found results data in __SAPPER__: {len(results_data)} characters")
        
        # Extract individual consultant objects
        consultant_objects = re.findall(r'\{[^}]*id:\d+[^}]*\}', results_data)
        print(f"Found {len(consultant_objects)} consultant objects in __SAPPER__")
        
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
            print(f"Extracted {len(consultants)} consultants from __SAPPER__ data")
            # Don't return yet - we need to add admissions data from HTML
    
    # Always use HTML parsing to get the admissions data
    print("Using HTML parsing to extract additional data...")
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Find all search result elements
    search_results = soup.find_all('div', class_='search-result')
    
    print(f"Found {len(search_results)} search result elements")
    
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
    
    print(f"Extracted admissions for {len(admissions_map)} consultants from HTML")
    
    # Add admissions data to __SAPPER__ extracted consultants
    for consultant in consultants:
        consultant_id = consultant.get('consultant_id')
        if consultant_id in admissions_map:
            consultant['admissions'] = admissions_map[consultant_id]
    
    # If __SAPPER__ extraction worked and we have admissions data, return it
    if consultants and admissions_map:
        print(f"Enhanced {len(consultants)} consultants with admissions data")
        return consultants
    
    for i, result in enumerate(search_results):
        consultant_data = {
            "procedure_id": procedure_id,
            "extracted_from": "search_results_html_parser"
        }
        
        # Get all links in this result
        links = result.find_all('a', href=True)
        
        # Extract consultant ID from profile links
        consultant_id = None
        profile_url = None
        
        for link in links:
            href = link.get('href', '')
            if '/profiles/consultants/' in href:
                # Extract consultant ID from URLs like /profiles/consultants/neil-cahoon-12345?procedureId=7
                id_match = re.search(r'/profiles/consultants/[^/]+-(\d+)', href)
                if id_match:
                    consultant_id = int(id_match.group(1))
                    profile_url = href
                    break
        
        if not consultant_id:
            continue  # Skip if we can't find a consultant ID
        
        consultant_data['consultant_id'] = consultant_id
        consultant_data['profile_url'] = profile_url
        
        # Extract consultant name from the link text or nearby elements
        name_found = False
        for link in links:
            if '/profiles/consultants/' in link.get('href', ''):
                name_text = link.get_text(strip=True)
                if name_text and len(name_text) > 3:  # Avoid empty or very short names
                    consultant_data['name'] = name_text
                    name_found = True
                    break
        
        # If no name found in links, try to extract from the result text
        if not name_found:
            result_text = result.get_text()
            name_patterns = [
                r'(Mr|Ms|Dr|Professor)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*',
            ]
            
            for pattern in name_patterns:
                name_match = re.search(pattern, result_text)
                if name_match:
                    consultant_data['name'] = name_match.group(0).strip()
                    break
        
        # Extract other data from the result text
        result_text = result.get_text()
        
        # Extract specialty
        if 'Plastic surgery' in result_text:
            consultant_data['specialty'] = 'Plastic surgery'
        elif 'General surgery' in result_text:
            consultant_data['specialty'] = 'General surgery'
        
        # Extract admissions count
        admission_match = re.search(r'Admissions[:\s]*(\d+|7 or fewer|\-)', result_text, re.IGNORECASE)
        if admission_match:
            admissions_text = admission_match.group(1)
            if admissions_text == "7 or fewer":
                consultant_data['admissions'] = "7 or fewer"
            elif admissions_text == "-":
                consultant_data['admissions'] = "-"
            else:
                consultant_data['admissions'] = int(admissions_text)
        
        # Extract satisfaction percentage
        satisfaction_match = re.search(r'(\d+)%', result_text)
        if satisfaction_match:
            consultant_data['satisfaction_percentage'] = int(satisfaction_match.group(1))
        
        # Extract distance
        distance_match = re.search(r'(\d+)\s*miles?', result_text, re.IGNORECASE)
        if distance_match:
            consultant_data['distance_miles'] = int(distance_match.group(1))
        
        # Extract consultation fees
        fee_patterns = [
            r'£(\d+(?:-\d+)?)',
            r'No charge',
        ]
        
        for pattern in fee_patterns:
            fee_match = re.search(pattern, result_text, re.IGNORECASE)
            if fee_match:
                if 'No charge' in fee_match.group(0):
                    consultant_data['consultation_fee'] = "No charge"
                else:
                    consultant_data['consultation_fee'] = fee_match.group(1)
                break
        
        # Extract remote consultation availability
        if 'remote' in result_text.lower():
            consultant_data['remote_consultations'] = True
        
        consultants.append(consultant_data)
    
    return consultants

def get_total_pages_from_html(html_content: str) -> int:
    """Extract total number of pages from pagination HTML."""
    
    # First, try to extract from the __SAPPER__ JavaScript object
    sapper_match = re.search(r'__SAPPER__.*?total:(\d+)', html_content)
    if sapper_match:
        total_pages = int(sapper_match.group(1))
        print(f"Found total pages in __SAPPER__: {total_pages}")
        return total_pages
    
    # Look for pagination patterns
    pagination_patterns = [
        r'(\d+)\s*\.\.\.\s*(\d+)',  # "12345 ... 41"
        r'Page\s+\d+\s+of\s+(\d+)',  # "Page 1 of 41"
        r'(\d+)\s+pages?',  # "41 pages"
    ]
    
    for pattern in pagination_patterns:
        matches = re.findall(pattern, html_content, re.IGNORECASE)
        if matches:
            if len(matches[0]) == 2:  # Pattern with two numbers
                return int(matches[0][1])  # Take the second number (total pages)
            else:  # Pattern with one number
                return int(matches[0])
    
    # Look for the specific pagination structure we found: "1 2 3 4 5 ... 41"
    # Find the last number in the pagination sequence
    pagination_section = re.search(r'(\d+\s+){4,}\.\.\.\s+(\d+)', html_content)
    if pagination_section:
        return int(pagination_section.group(2))
    
    # Look for "Load more" followed by numbers
    load_more_match = re.search(r'Load more\s+(\d+)', html_content, re.IGNORECASE)
    if load_more_match:
        # The number after "Load more" might be the total count, not pages
        # But we can use it to estimate pages (assuming ~12 consultants per page)
        total_consultants = int(load_more_match.group(1))
        estimated_pages = (total_consultants // 12) + 1
        return estimated_pages
    
    # If no pagination found, return 1
    return 1

def get_all_consultants_for_procedure(procedure_id: int, procedure_name: str = "", distance: int = 360, max_pages: int = 50) -> List[Dict[str, Any]]:
    """Get all consultants for a procedure across all pages."""
    
    print(f"Getting all consultants for procedure {procedure_id} ({procedure_name})")
    print(f"Distance: {distance} miles, Max pages: {max_pages}")
    
    all_consultants = []
    seen_consultant_ids = set()
    
    # Build the base URL
    base_url = f"{SEARCH_URL}?f_distance={distance}&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input={procedure_name}&s_procedure_id={procedure_id}&s_page_number="
    
    # First, get page 1 to determine total pages
    print("Fetching page 1 to determine total pages...")
    url = base_url + "1"
    
    try:
        resp = safe_request(url)
        if resp.status_code == 200:
            # Extract consultants from page 1
            consultants = extract_consultant_data_from_html(resp.text, procedure_id)
            print(f"Page 1: Found {len(consultants)} consultants")
            
            # Add new consultants
            for consultant in consultants:
                consultant_id = consultant.get('consultant_id')
                if consultant_id and consultant_id not in seen_consultant_ids:
                    all_consultants.append(consultant)
                    seen_consultant_ids.add(consultant_id)
            
            # Get total pages from pagination
            total_pages = get_total_pages_from_html(resp.text)
            print(f"Total pages detected: {total_pages}")
            
            # Limit to max_pages if specified
            if max_pages and total_pages > max_pages:
                total_pages = max_pages
                print(f"Limited to {max_pages} pages")
            
            # Fetch remaining pages
            for page in range(2, total_pages + 1):
                print(f"Fetching page {page}/{total_pages}...")
                
                url = base_url + str(page)
                try:
                    resp = safe_request(url)
                    if resp.status_code == 200:
                        consultants = extract_consultant_data_from_html(resp.text, procedure_id)
                        print(f"  Found {len(consultants)} consultants on page {page}")
                        
                        # Add new consultants
                        new_consultants = 0
                        for consultant in consultants:
                            consultant_id = consultant.get('consultant_id')
                            if consultant_id and consultant_id not in seen_consultant_ids:
                                all_consultants.append(consultant)
                                seen_consultant_ids.add(consultant_id)
                                new_consultants += 1
                        
                        print(f"  Added {new_consultants} new consultants")
                        
                        if not consultants:
                            print(f"  No consultants found on page {page}, stopping")
                            break
                    else:
                        print(f"  Failed with status {resp.status_code}")
                        break
                        
                except Exception as e:
                    print(f"  Error on page {page}: {e}")
                    break
                
                time.sleep(2)  # Rate limiting between pages
        else:
            print(f"Failed to get page 1: {resp.status_code}")
            
    except Exception as e:
        print(f"Error getting page 1: {e}")
    
    print(f"Total unique consultants found: {len(all_consultants)}")
    return all_consultants

def test_multiple_procedures(procedure_ids: List[int], procedure_names: List[str] = None, distance: int = 360, max_pages: int = 10) -> Dict[str, Any]:
    """Test multiple procedures to get comprehensive coverage."""
    
    if not procedure_names:
        procedure_names = [""] * len(procedure_ids)
    
    print(f"Testing {len(procedure_ids)} procedures with distance {distance} miles")
    
    results = {
        "procedure_results": {},
        "total_consultants": 0,
        "unique_consultant_ids": set(),
        "efficiency_metrics": {}
    }
    
    for i, procedure_id in enumerate(procedure_ids):
        procedure_name = procedure_names[i] if i < len(procedure_names) else ""
        
        print(f"\n=== Testing Procedure {procedure_id}: {procedure_name} ===")
        
        consultants = get_all_consultants_for_procedure(
            procedure_id, 
            procedure_name, 
            distance=distance, 
            max_pages=max_pages
        )
        
        results["procedure_results"][f"procedure_{procedure_id}"] = {
            "procedure_id": procedure_id,
            "procedure_name": procedure_name,
            "consultants_found": len(consultants),
            "consultants": consultants
        }
        
        results["total_consultants"] += len(consultants)
        
        # Collect unique consultant IDs
        for consultant in consultants:
            consultant_id = consultant.get('consultant_id')
            if consultant_id:
                results["unique_consultant_ids"].add(consultant_id)
        
        time.sleep(3)  # Longer pause between procedures
    
    results["unique_consultant_ids"] = list(results["unique_consultant_ids"])
    results["unique_consultant_count"] = len(results["unique_consultant_ids"])
    
    return results

def calculate_efficiency_metrics(search_results: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate efficiency metrics compared to current approach."""
    
    # Current approach metrics
    current_approach = {
        "total_consultants": 13487,
        "procedure_ids_tested": 500,
        "total_requests": 13487 * 500,  # 6,743,500 requests
        "estimated_time_hours": (13487 * 500) / 3600,  # At 1 req/sec
        "successful_requests": int(13487 * 500 * 0.02)  # ~2% success rate
    }
    
    # Search approach metrics
    total_pages = sum(
        len(proc_data.get("consultants", [])) // 10 + 1  # Estimate pages needed
        for proc_data in search_results["procedure_results"].values()
    )
    
    search_approach = {
        "procedures_tested": len(search_results["procedure_results"]),
        "total_requests": total_pages,
        "estimated_time_hours": total_pages / 3600,  # At 1 req/sec
        "consultants_found": search_results["total_consultants"],
        "unique_consultants": search_results["unique_consultant_count"],
        "average_consultants_per_procedure": search_results["total_consultants"] / len(search_results["procedure_results"]) if search_results["procedure_results"] else 0
    }
    
    # Estimate total coverage if we tested all procedures
    estimated_total_procedures = 1000  # Conservative estimate
    estimated_total_consultants = search_approach["average_consultants_per_procedure"] * estimated_total_procedures
    
    comparison = {
        "current_approach": current_approach,
        "search_approach": search_approach,
        "projected_full_coverage": {
            "estimated_procedures": estimated_total_procedures,
            "estimated_total_consultants": estimated_total_consultants,
            "estimated_total_requests": estimated_total_procedures * 25,  # ~25 pages per procedure
            "estimated_time_hours": (estimated_total_procedures * 25) / 3600
        },
        "efficiency_improvement": {
            "request_reduction_factor": current_approach["total_requests"] / search_approach["total_requests"] if search_approach["total_requests"] > 0 else 0,
            "time_savings_hours": current_approach["estimated_time_hours"] - search_approach["estimated_time_hours"],
            "coverage_ratio": search_approach["unique_consultants"] / current_approach["total_consultants"] if current_approach["total_consultants"] > 0 else 0
        }
    }
    
    return comparison

def main():
    parser = argparse.ArgumentParser(description="PHIN Search HTML Parser")
    parser.add_argument("--procedure-ids", default="7,46,47,49,52,54,55",
                       help="Comma-separated procedure IDs to test (default: 7,46,47,49,52,54,55)")
    parser.add_argument("--procedure-names", default="Breast implants,Colonoscopy - therapeutic,Colonoscopy - diagnostic,Sigmoidoscopy - diagnostic,Anal lesion removal,Haemorrhoid banding injections and cryotherapy,Anal fistula procedure",
                       help="Comma-separated procedure names (default: Breast implants,Colonoscopy - therapeutic,...)")
    parser.add_argument("--output", default="phin_search_results.json",
                       help="Output file for results (default: phin_search_results.json)")
    parser.add_argument("--distance", type=int, default=360,
                       help="Search distance in miles (default: 360)")
    parser.add_argument("--max-pages", type=int, default=10,
                       help="Maximum pages to fetch per procedure (default: 10)")
    parser.add_argument("--test-breast-implants", action="store_true",
                       help="Test breast implants (procedure 7) with full pagination")
    
    args = parser.parse_args()
    
    procedure_ids = [int(x.strip()) for x in args.procedure_ids.split(',')]
    procedure_names = [x.strip() for x in args.procedure_names.split(',')]
    output_file = Path(args.output)
    
    print(f"PHIN Search HTML Parser")
    print(f"Testing procedure IDs: {procedure_ids}")
    print(f"Procedure names: {procedure_names}")
    print(f"Search distance: {args.distance} miles")
    print(f"Max pages per procedure: {args.max_pages}")
    print(f"Output file: {output_file}")
    print("=" * 60)
    
    # Test breast implants with full pagination if requested
    if args.test_breast_implants:
        print(f"\n=== Testing Breast Implants (Procedure 7) with Full Pagination ===")
        breast_consultants = get_all_consultants_for_procedure(
            7, 
            "Breast implants", 
            distance=args.distance, 
            max_pages=50  # Allow more pages for breast implants
        )
        
        # Save breast implants results
        breast_results = {
            "procedure_id": 7,
            "procedure_name": "Breast implants",
            "consultants_found": len(breast_consultants),
            "consultants": breast_consultants
        }
        
        with open('breast_implants_full_results.json', 'w', encoding='utf-8') as f:
            json.dump(breast_results, f, indent=2, ensure_ascii=False)
        print(f"Breast implants results saved to: breast_implants_full_results.json")
    
    # Test multiple procedures
    results = test_multiple_procedures(
        procedure_ids, 
        procedure_names, 
        distance=args.distance, 
        max_pages=args.max_pages
    )
    
    # Calculate efficiency metrics
    efficiency = calculate_efficiency_metrics(results)
    results["efficiency_analysis"] = efficiency
    
    # Save results
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to: {output_file}")
    
    # Print summary
    print("\n=== SUMMARY ===")
    print(f"Procedures tested: {len(results['procedure_results'])}")
    print(f"Total consultants found: {results['total_consultants']}")
    print(f"Unique consultant IDs: {results['unique_consultant_count']}")
    
    # Per-procedure results
    print(f"\nPer-procedure results:")
    for proc_key, proc_data in results["procedure_results"].items():
        print(f"  {proc_data['procedure_id']} ({proc_data.get('procedure_name', '')}): {proc_data['consultants_found']} consultants")
    
    # Efficiency comparison
    eff = efficiency["efficiency_improvement"]
    print(f"\nEfficiency Comparison:")
    print(f"  Request reduction: {eff['request_reduction_factor']:.0f}x fewer requests")
    print(f"  Time savings: {eff['time_savings_hours']:.1f} hours")
    print(f"  Coverage ratio: {eff['coverage_ratio']:.1%} of total consultants")
    
    # Projected full coverage
    proj = efficiency["projected_full_coverage"]
    print(f"\nProjected Full Coverage (1000 procedures):")
    print(f"  Estimated consultants: {proj['estimated_total_consultants']:.0f}")
    print(f"  Estimated requests: {proj['estimated_total_requests']:.0f}")
    print(f"  Estimated time: {proj['estimated_time_hours']:.1f} hours")

if __name__ == "__main__":
    main()
