#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test Sapper Data Extraction

Test what data is actually available in the __SAPPER__ JavaScript object.
"""

import requests
import re
import json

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

def test_sapper_extraction():
    """Test what data is available in the __SAPPER__ object."""
    
    url = f"{SEARCH_URL}?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id=7&s_page_number=1"
    
    resp = requests.get(url, headers=HEADERS)
    if resp.status_code != 200:
        print(f"Failed to get page: {resp.status_code}")
        return
    
    html_content = resp.text
    
    # Extract the __SAPPER__ object
    sapper_match = re.search(r'__SAPPER__=(.*?);', html_content, re.DOTALL)
    if not sapper_match:
        print("No __SAPPER__ object found")
        return
    
    sapper_data = sapper_match.group(1)
    print(f"__SAPPER__ data length: {len(sapper_data)} characters")
    
    # Look for the results array
    results_match = re.search(r'results:\[(.*?)\],page:', sapper_data, re.DOTALL)
    if results_match:
        results_data = results_match.group(1)
        print(f"Results data length: {len(results_data)} characters")
        
        # Show first 1000 characters of results data
        print(f"\nFirst 1000 characters of results data:")
        print(results_data[:1000])
        
        # Try to extract individual consultant objects
        consultant_objects = re.findall(r'\{[^}]*id:\d+[^}]*\}', results_data)
        print(f"\nFound {len(consultant_objects)} consultant objects")
        
        if consultant_objects:
            print(f"\nFirst consultant object:")
            print(consultant_objects[0])
            
            # Try to extract specific fields
            first_obj = consultant_objects[0]
            
            fields_to_extract = [
                'id', 'name', 'gmcNumber', 'specialty', 'admissions', 
                'patientSatisfaction', 'distance', 'remoteConsultations',
                'firstConsultation'
            ]
            
            print(f"\nExtracted fields from first consultant:")
            for field in fields_to_extract:
                if field in first_obj:
                    print(f"  {field}: Found")
                else:
                    print(f"  {field}: Not found")
    
    # Look for page information
    page_match = re.search(r'page:\{([^}]+)\}', sapper_data)
    if page_match:
        page_data = page_match.group(1)
        print(f"\nPage data: {page_data}")
    
    # Look for total count
    total_match = re.search(r'total:(\d+)', sapper_data)
    if total_match:
        total = total_match.group(1)
        print(f"\nTotal: {total}")

if __name__ == "__main__":
    test_sapper_extraction()








