#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test PHIN Search API Endpoints

Test if there are JSON API endpoints that can be accessed directly
instead of parsing HTML from the search results.
"""

import requests
import json
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
import argparse

BASE = "https://www.phin.org.uk"
SEARCH_URL = BASE + "/search/consultants"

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

def test_json_api_endpoints(procedure_id: int) -> Dict[str, Any]:
    """Test various JSON API endpoint patterns."""
    
    print(f"=== Testing JSON API Endpoints for Procedure {procedure_id} ===")
    
    # Test different API endpoint patterns
    api_patterns = {
        "search_json": f"/search/consultants.json?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "api_search": f"/api/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "api_consultants": f"/api/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "search_api": f"/search/api/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "consultants_api": f"/consultants/api?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "data_search": f"/data/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "v1_search": f"/api/v1/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "v2_search": f"/api/v2/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
    }
    
    results = {}
    
    for pattern_name, pattern_path in api_patterns.items():
        url = BASE + pattern_path
        print(f"Testing {pattern_name}: {url}")
        
        try:
            resp = safe_request(url)
            print(f"Status: {resp.status_code}")
            
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    results[pattern_name] = {
                        "status": resp.status_code,
                        "is_json": True,
                        "response_keys": list(data.keys()) if isinstance(data, dict) else "Not a dict",
                        "response_size": len(resp.text),
                        "has_consultants": "consultant" in str(data).lower(),
                        "sample_data": str(data)[:300] + "..." if len(str(data)) > 300 else str(data)
                    }
                    print(f"✓ JSON response with keys: {results[pattern_name]['response_keys']}")
                    if results[pattern_name]['has_consultants']:
                        print(f"✓ Contains consultant data")
                except json.JSONDecodeError:
                    results[pattern_name] = {
                        "status": resp.status_code,
                        "is_json": False,
                        "response_size": len(resp.text),
                        "is_html": "html" in resp.headers.get("content-type", "").lower(),
                        "has_consultants": "consultant" in resp.text.lower()
                    }
                    print(f"✓ Non-JSON response (HTML: {results[pattern_name]['is_html']})")
                    if results[pattern_name]['has_consultants']:
                        print(f"✓ Contains consultant data in HTML")
            else:
                results[pattern_name] = {
                    "status": resp.status_code,
                    "error": resp.text[:200] if resp.text else "No response body"
                }
                print(f"✗ Failed: {resp.status_code}")
                
        except Exception as e:
            results[pattern_name] = {
                "error": str(e)
            }
            print(f"✗ Exception: {e}")
        
        time.sleep(1)  # Rate limiting
    
    return results

def test_ajax_endpoints(procedure_id: int) -> Dict[str, Any]:
    """Test potential AJAX endpoints that might be called by the frontend."""
    
    print(f"\n=== Testing AJAX Endpoints for Procedure {procedure_id} ===")
    
    # Test AJAX-specific headers
    ajax_headers = HEADERS.copy()
    ajax_headers.update({
        "X-Requested-With": "XMLHttpRequest",
        "X-API-Key": "test",  # Some APIs require API keys
        "Referer": f"https://www.phin.org.uk/search/consultants?s_procedure_id={procedure_id}",
    })
    
    # Test AJAX endpoint patterns
    ajax_patterns = {
        "ajax_search": f"/ajax/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "ajax_consultants": f"/ajax/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "search_ajax": f"/search/ajax/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
        "api_ajax": f"/api/ajax/search/consultants?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id={procedure_id}&s_page_number=1",
    }
    
    results = {}
    
    for pattern_name, pattern_path in ajax_patterns.items():
        url = BASE + pattern_path
        print(f"Testing {pattern_name}: {url}")
        
        try:
            resp = SESSION.get(url, headers=ajax_headers, timeout=15)
            print(f"Status: {resp.status_code}")
            
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    results[pattern_name] = {
                        "status": resp.status_code,
                        "is_json": True,
                        "response_keys": list(data.keys()) if isinstance(data, dict) else "Not a dict",
                        "response_size": len(resp.text),
                        "has_consultants": "consultant" in str(data).lower(),
                        "sample_data": str(data)[:300] + "..." if len(str(data)) > 300 else str(data)
                    }
                    print(f"✓ JSON response with keys: {results[pattern_name]['response_keys']}")
                    if results[pattern_name]['has_consultants']:
                        print(f"✓ Contains consultant data")
                except json.JSONDecodeError:
                    results[pattern_name] = {
                        "status": resp.status_code,
                        "is_json": False,
                        "response_size": len(resp.text),
                        "is_html": "html" in resp.headers.get("content-type", "").lower(),
                        "has_consultants": "consultant" in resp.text.lower()
                    }
                    print(f"✓ Non-JSON response (HTML: {results[pattern_name]['is_html']})")
                    if results[pattern_name]['has_consultants']:
                        print(f"✓ Contains consultant data in HTML")
            else:
                results[pattern_name] = {
                    "status": resp.status_code,
                    "error": resp.text[:200] if resp.text else "No response body"
                }
                print(f"✗ Failed: {resp.status_code}")
                
        except Exception as e:
            results[pattern_name] = {
                "error": str(e)
            }
            print(f"✗ Exception: {e}")
        
        time.sleep(1)  # Rate limiting
    
    return results

def test_post_endpoints(procedure_id: int) -> Dict[str, Any]:
    """Test POST endpoints that might accept search parameters."""
    
    print(f"\n=== Testing POST Endpoints for Procedure {procedure_id} ===")
    
    # Search parameters as JSON
    search_params = {
        "f_distance": 360,
        "s_location_input": "United Kingdom",
        "s_location_coordinates": "55.378051,-3.435973",
        "s_procedure_input": "Breast implants",
        "s_procedure_id": procedure_id,
        "s_page_number": 1
    }
    
    # Test POST endpoint patterns
    post_patterns = {
        "search_post": "/search/consultants",
        "api_search_post": "/api/search/consultants",
        "api_consultants_post": "/api/consultants",
        "search_api_post": "/search/api/consultants",
        "ajax_search_post": "/ajax/search/consultants",
    }
    
    results = {}
    
    for pattern_name, pattern_path in post_patterns.items():
        url = BASE + pattern_path
        print(f"Testing {pattern_name}: {url}")
        
        try:
            # Try with JSON data
            resp = SESSION.post(url, json=search_params, timeout=15)
            print(f"Status (JSON): {resp.status_code}")
            
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    results[pattern_name] = {
                        "status": resp.status_code,
                        "method": "POST",
                        "data_format": "JSON",
                        "is_json": True,
                        "response_keys": list(data.keys()) if isinstance(data, dict) else "Not a dict",
                        "response_size": len(resp.text),
                        "has_consultants": "consultant" in str(data).lower(),
                        "sample_data": str(data)[:300] + "..." if len(str(data)) > 300 else str(data)
                    }
                    print(f"✓ JSON response with keys: {results[pattern_name]['response_keys']}")
                    if results[pattern_name]['has_consultants']:
                        print(f"✓ Contains consultant data")
                except json.JSONDecodeError:
                    results[pattern_name] = {
                        "status": resp.status_code,
                        "method": "POST",
                        "data_format": "JSON",
                        "is_json": False,
                        "response_size": len(resp.text),
                        "is_html": "html" in resp.headers.get("content-type", "").lower(),
                        "has_consultants": "consultant" in resp.text.lower()
                    }
                    print(f"✓ Non-JSON response (HTML: {results[pattern_name]['is_html']})")
                    if results[pattern_name]['has_consultants']:
                        print(f"✓ Contains consultant data in HTML")
            else:
                results[pattern_name] = {
                    "status": resp.status_code,
                    "method": "POST",
                    "data_format": "JSON",
                    "error": resp.text[:200] if resp.text else "No response body"
                }
                print(f"✗ Failed: {resp.status_code}")
                
        except Exception as e:
            results[pattern_name] = {
                "method": "POST",
                "data_format": "JSON",
                "error": str(e)
            }
            print(f"✗ Exception: {e}")
        
        time.sleep(1)  # Rate limiting
    
    return results

def main():
    parser = argparse.ArgumentParser(description="Test PHIN search API endpoints")
    parser.add_argument("--procedure-id", type=int, default=7,
                       help="Procedure ID to test (default: 7 - Breast implants)")
    parser.add_argument("--output", default="api_endpoints_test.json",
                       help="Output file for results (default: api_endpoints_test.json)")
    
    args = parser.parse_args()
    
    output_file = Path(args.output)
    
    print(f"PHIN Search API Endpoints Tester")
    print(f"Testing procedure ID: {args.procedure_id}")
    print(f"Output file: {output_file}")
    print("=" * 60)
    
    results = {
        "test_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tested_procedure_id": args.procedure_id
    }
    
    # Test 1: JSON API endpoints
    print("\n=== TEST 1: JSON API Endpoints ===")
    json_results = test_json_api_endpoints(args.procedure_id)
    results["json_api_endpoints"] = json_results
    
    # Test 2: AJAX endpoints
    print(f"\n=== TEST 2: AJAX Endpoints ===")
    ajax_results = test_ajax_endpoints(args.procedure_id)
    results["ajax_endpoints"] = ajax_results
    
    # Test 3: POST endpoints
    print(f"\n=== TEST 3: POST Endpoints ===")
    post_results = test_post_endpoints(args.procedure_id)
    results["post_endpoints"] = post_results
    
    # Save results
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to: {output_file}")
    
    # Print summary
    print("\n=== SUMMARY ===")
    
    # JSON API summary
    successful_json = [k for k, v in json_results.items() if v.get("status") == 200 and v.get("is_json")]
    print(f"Successful JSON API endpoints: {len(successful_json)}")
    for endpoint in successful_json:
        result = json_results[endpoint]
        print(f"  ✓ {endpoint}: {result.get('response_keys', 'Unknown keys')}")
    
    # AJAX summary
    successful_ajax = [k for k, v in ajax_results.items() if v.get("status") == 200 and v.get("is_json")]
    print(f"\nSuccessful AJAX endpoints: {len(successful_ajax)}")
    for endpoint in successful_ajax:
        result = ajax_results[endpoint]
        print(f"  ✓ {endpoint}: {result.get('response_keys', 'Unknown keys')}")
    
    # POST summary
    successful_post = [k for k, v in post_results.items() if v.get("status") == 200 and v.get("is_json")]
    print(f"\nSuccessful POST endpoints: {len(successful_post)}")
    for endpoint in successful_post:
        result = post_results[endpoint]
        print(f"  ✓ {endpoint}: {result.get('response_keys', 'Unknown keys')}")
    
    # Overall recommendation
    total_successful = len(successful_json) + len(successful_ajax) + len(successful_post)
    if total_successful > 0:
        print(f"\n🎉 Found {total_successful} working JSON API endpoints!")
        print("Recommendation: Use JSON API endpoints instead of HTML parsing")
    else:
        print(f"\n❌ No working JSON API endpoints found")
        print("Recommendation: Continue with HTML parsing approach")

if __name__ == "__main__":
    main()








