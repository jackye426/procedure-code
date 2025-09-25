#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test Known PHIN API Patterns

Test the existing API patterns that we know work to see if we can
find a search API endpoint that follows a similar pattern.
"""

import requests
import json
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
import argparse

BASE = "https://www.phin.org.uk"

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

def safe_request(url: str, timeout: float = 15.0) -> requests.Response:
    """Make a safe request with error handling."""
    try:
        resp = SESSION.get(url, timeout=timeout)
        return resp
    except Exception as e:
        print(f"Request failed: {e}")
        raise

def test_known_working_apis():
    """Test the APIs we know work to understand the pattern."""
    
    print("=== Testing Known Working APIs ===")
    
    # Test the consultant profile API (we know this works)
    consultant_id = 30738  # Mr John Payne
    profile_url = f"{BASE}/profiles/consultants/{consultant_id}.json"
    print(f"Testing consultant profile API: {profile_url}")
    
    try:
        resp = safe_request(profile_url)
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"✓ Working! Keys: {list(data.keys())}")
            print(f"  Response size: {len(resp.text)} characters")
        else:
            print(f"✗ Failed: {resp.status_code}")
    except Exception as e:
        print(f"✗ Exception: {e}")
    
    # Test the procedure API (we know this works)
    procedure_url = f"{BASE}/profiles/consultants/{consultant_id}.json?procedureId=46"
    print(f"\nTesting procedure API: {procedure_url}")
    
    try:
        resp = safe_request(procedure_url)
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"✓ Working! Keys: {list(data.keys())}")
            print(f"  Response size: {len(resp.text)} characters")
        else:
            print(f"✗ Failed: {resp.status_code}")
    except Exception as e:
        print(f"✗ Exception: {e}")
    
    # Test the index API (we know this works)
    index_url = f"{BASE}/A-Z-consultant-index.json?letter=A"
    print(f"\nTesting index API: {index_url}")
    
    try:
        resp = safe_request(index_url)
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"✓ Working! Keys: {list(data.keys())}")
            print(f"  Response size: {len(resp.text)} characters")
        else:
            print(f"✗ Failed: {resp.status_code}")
    except Exception as e:
        print(f"✗ Exception: {e}")

def test_search_api_variations():
    """Test search API variations based on the known working patterns."""
    
    print(f"\n=== Testing Search API Variations ===")
    
    # Based on the working patterns, test search variations
    search_variations = [
        # Following the consultant profile pattern
        f"{BASE}/search/consultants.json",
        f"{BASE}/search/consultants/7.json",  # procedure ID as path
        f"{BASE}/search/consultants/procedure/7.json",
        
        # Following the index pattern
        f"{BASE}/search-consultants.json",
        f"{BASE}/search-consultants-by-procedure.json",
        
        # Following the procedure pattern
        f"{BASE}/search/consultants.json?procedureId=7",
        f"{BASE}/search/consultants.json?procedure_id=7",
        f"{BASE}/search/consultants.json?procedure=7",
        
        # Alternative patterns
        f"{BASE}/consultants/search.json",
        f"{BASE}/consultants/by-procedure.json",
        f"{BASE}/consultants/procedure/7.json",
        f"{BASE}/consultants.json?search=procedure&id=7",
        f"{BASE}/consultants.json?filter=procedure&value=7",
    ]
    
    results = {}
    
    for url in search_variations:
        print(f"Testing: {url}")
        
        try:
            resp = safe_request(url)
            print(f"Status: {resp.status_code}")
            
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    results[url] = {
                        "status": resp.status_code,
                        "is_json": True,
                        "response_keys": list(data.keys()) if isinstance(data, dict) else "Not a dict",
                        "response_size": len(resp.text),
                        "has_consultants": "consultant" in str(data).lower(),
                        "sample_data": str(data)[:200] + "..." if len(str(data)) > 200 else str(data)
                    }
                    print(f"✓ JSON response with keys: {results[url]['response_keys']}")
                    if results[url]['has_consultants']:
                        print(f"✓ Contains consultant data")
                except json.JSONDecodeError:
                    results[url] = {
                        "status": resp.status_code,
                        "is_json": False,
                        "response_size": len(resp.text),
                        "is_html": "html" in resp.headers.get("content-type", "").lower(),
                        "has_consultants": "consultant" in resp.text.lower()
                    }
                    print(f"✓ Non-JSON response (HTML: {results[url]['is_html']})")
                    if results[url]['has_consultants']:
                        print(f"✓ Contains consultant data in HTML")
            else:
                results[url] = {
                    "status": resp.status_code,
                    "error": resp.text[:200] if resp.text else "No response body"
                }
                print(f"✗ Failed: {resp.status_code}")
                
        except Exception as e:
            results[url] = {
                "error": str(e)
            }
            print(f"✗ Exception: {e}")
        
        time.sleep(1)  # Rate limiting
    
    return results

def test_procedure_list_api():
    """Test if there's a procedure list API that might help us discover all procedures."""
    
    print(f"\n=== Testing Procedure List APIs ===")
    
    procedure_list_variations = [
        f"{BASE}/procedures.json",
        f"{BASE}/procedures/list.json",
        f"{BASE}/procedures/all.json",
        f"{BASE}/api/procedures.json",
        f"{BASE}/data/procedures.json",
        f"{BASE}/procedures/index.json",
        f"{BASE}/procedure-codes.json",
        f"{BASE}/procedure-ids.json",
    ]
    
    results = {}
    
    for url in procedure_list_variations:
        print(f"Testing: {url}")
        
        try:
            resp = safe_request(url)
            print(f"Status: {resp.status_code}")
            
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    results[url] = {
                        "status": resp.status_code,
                        "is_json": True,
                        "response_keys": list(data.keys()) if isinstance(data, dict) else "Not a dict",
                        "response_size": len(resp.text),
                        "has_procedures": "procedure" in str(data).lower(),
                        "sample_data": str(data)[:200] + "..." if len(str(data)) > 200 else str(data)
                    }
                    print(f"✓ JSON response with keys: {results[url]['response_keys']}")
                    if results[url]['has_procedures']:
                        print(f"✓ Contains procedure data")
                except json.JSONDecodeError:
                    results[url] = {
                        "status": resp.status_code,
                        "is_json": False,
                        "response_size": len(resp.text),
                        "is_html": "html" in resp.headers.get("content-type", "").lower(),
                        "has_procedures": "procedure" in resp.text.lower()
                    }
                    print(f"✓ Non-JSON response (HTML: {results[url]['is_html']})")
                    if results[url]['has_procedures']:
                        print(f"✓ Contains procedure data in HTML")
            else:
                results[url] = {
                    "status": resp.status_code,
                    "error": resp.text[:200] if resp.text else "No response body"
                }
                print(f"✗ Failed: {resp.status_code}")
                
        except Exception as e:
            results[url] = {
                "error": str(e)
            }
            print(f"✗ Exception: {e}")
        
        time.sleep(1)  # Rate limiting
    
    return results

def main():
    parser = argparse.ArgumentParser(description="Test known PHIN API patterns")
    parser.add_argument("--output", default="known_api_patterns_test.json",
                       help="Output file for results (default: known_api_patterns_test.json)")
    
    args = parser.parse_args()
    output_file = Path(args.output)
    
    print(f"PHIN Known API Patterns Tester")
    print(f"Output file: {output_file}")
    print("=" * 60)
    
    results = {
        "test_timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # Test 1: Known working APIs
    print("\n=== TEST 1: Known Working APIs ===")
    test_known_working_apis()
    
    # Test 2: Search API variations
    print(f"\n=== TEST 2: Search API Variations ===")
    search_results = test_search_api_variations()
    results["search_api_variations"] = search_results
    
    # Test 3: Procedure list APIs
    print(f"\n=== TEST 3: Procedure List APIs ===")
    procedure_results = test_procedure_list_api()
    results["procedure_list_apis"] = procedure_results
    
    # Save results
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to: {output_file}")
    
    # Print summary
    print("\n=== SUMMARY ===")
    
    # Search API summary
    successful_search = [k for k, v in search_results.items() if v.get("status") == 200 and v.get("is_json")]
    print(f"Successful search API endpoints: {len(successful_search)}")
    for endpoint in successful_search:
        result = search_results[endpoint]
        print(f"  ✓ {endpoint}: {result.get('response_keys', 'Unknown keys')}")
    
    # Procedure list summary
    successful_procedures = [k for k, v in procedure_results.items() if v.get("status") == 200 and v.get("is_json")]
    print(f"\nSuccessful procedure list endpoints: {len(successful_procedures)}")
    for endpoint in successful_procedures:
        result = procedure_results[endpoint]
        print(f"  ✓ {endpoint}: {result.get('response_keys', 'Unknown keys')}")
    
    # Overall recommendation
    total_successful = len(successful_search) + len(successful_procedures)
    if total_successful > 0:
        print(f"\n🎉 Found {total_successful} working JSON API endpoints!")
        print("Recommendation: Use JSON API endpoints instead of HTML parsing")
    else:
        print(f"\n❌ No working JSON API endpoints found")
        print("Recommendation: Continue with HTML parsing approach")
        print("\nHTML parsing is the only viable option for search results.")

if __name__ == "__main__":
    main()








