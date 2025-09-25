#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Improved SAPPER Data Extraction

Extract the complete data including admissions count by properly parsing the JavaScript.
"""

import requests
import re
import json
from typing import Dict, Any, List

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

def extract_sapper_data_with_variables(html_content: str) -> List[Dict[str, Any]]:
    """Extract consultant data from __SAPPER__ object with proper variable resolution."""
    
    # Extract the complete __SAPPER__ object
    sapper_match = re.search(r'__SAPPER__=(.*?);', html_content, re.DOTALL)
    if not sapper_match:
        print("No __SAPPER__ object found")
        return []
    
    sapper_data = sapper_match.group(1)
    print(f"__SAPPER__ data length: {len(sapper_data)} characters")
    
    # Look for the function call at the end that defines the variables
    # Pattern like: (function(a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r){return {...}}(true,false,"2025-09-02T00:00:00.000Z","Plastic surgery",39,200,...))
    function_call_match = re.search(r'\}\(([^)]+)\)\]', sapper_data)
    if function_call_match:
        variables_str = function_call_match.group(1)
        print(f"Found variable definitions: {variables_str[:200]}...")
        
        # Parse the variables
        variables = []
        current_var = ""
        in_string = False
        escape_next = False
        paren_depth = 0
        
        for char in variables_str:
            if escape_next:
                current_var += char
                escape_next = False
                continue
                
            if char == '\\':
                escape_next = True
                current_var += char
                continue
                
            if char == '"' and not escape_next:
                in_string = not in_string
                current_var += char
                continue
                
            if not in_string:
                if char == '(':
                    paren_depth += 1
                elif char == ')':
                    paren_depth -= 1
                elif char == ',' and paren_depth == 0:
                    variables.append(current_var.strip())
                    current_var = ""
                    continue
            
            current_var += char
        
        # Add the last variable
        if current_var.strip():
            variables.append(current_var.strip())
        
        print(f"Parsed {len(variables)} variables")
        
        # Convert variables to actual values
        variable_values = {}
        var_names = 'abcdefghijklmnopqrstuvwxyz'
        
        for i, var_value in enumerate(variables):
            if i < len(var_names):
                var_name = var_names[i]
                # Clean up the value
                if var_value.startswith('"') and var_value.endswith('"'):
                    variable_values[var_name] = var_value[1:-1]  # Remove quotes
                elif var_value in ['true', 'false']:
                    variable_values[var_name] = var_value == 'true'
                elif var_value.isdigit():
                    variable_values[var_name] = int(var_value)
                else:
                    try:
                        # Try to parse as number
                        if '.' in var_value:
                            variable_values[var_name] = float(var_value)
                        else:
                            variable_values[var_name] = int(var_value)
                    except:
                        variable_values[var_name] = var_value
        
        print(f"Variable mappings: {dict(list(variable_values.items())[:10])}...")  # Show first 10
    else:
        print("No variable definitions found")
        variable_values = {}
    
    # Extract the results array
    results_match = re.search(r'results:\[(.*?)\],page:', sapper_data, re.DOTALL)
    if not results_match:
        print("No results array found")
        return []
    
    results_data = results_match.group(1)
    print(f"Results data length: {len(results_data)} characters")
    
    # Extract individual consultant objects
    consultant_objects = re.findall(r'\{[^}]*id:\d+[^}]*\}', results_data)
    print(f"Found {len(consultant_objects)} consultant objects")
    
    consultants = []
    
    for obj in consultant_objects:
        consultant = {
            "procedure_id": 7,  # Breast implants
            "extracted_from": "improved_sapper_extraction"
        }
        
        # Extract consultant ID
        id_match = re.search(r'id:(\d+)', obj)
        if id_match:
            consultant['consultant_id'] = int(id_match.group(1))
        
        # Extract name
        name_match = re.search(r'name:"([^"]+)"', obj)
        if name_match:
            consultant['name'] = name_match.group(1)
        
        # Extract GMC number
        gmc_match = re.search(r'gmcNumber:"([^"]+)"', obj)
        if gmc_match:
            consultant['gmc_number'] = gmc_match.group(1)
        
        # Extract admissions with variable resolution
        admissions_patterns = [
            r'admissions:\{private:\{value:([a-z])\}\}',  # Variable reference
            r'admissions:\{private:\{value:(\d+)\}\}',    # Direct number
        ]
        
        for pattern in admissions_patterns:
            admissions_match = re.search(pattern, obj)
            if admissions_match:
                value = admissions_match.group(1)
                if value.isdigit():
                    consultant['admissions'] = int(value)
                elif value in variable_values:
                    consultant['admissions'] = variable_values[value]
                break
        
        if 'admissions:{private:{suppressed:' in obj:
            consultant['admissions'] = "suppressed"
        
        # Extract specialty with variable resolution
        specialty_patterns = [
            r'specialty:([a-z])',      # Variable reference
            r'specialty:"([^"]+)"',    # Direct string
        ]
        
        for pattern in specialty_patterns:
            specialty_match = re.search(pattern, obj)
            if specialty_match:
                value = specialty_match.group(1)
                if value in variable_values:
                    consultant['specialty'] = variable_values[value]
                else:
                    consultant['specialty'] = value
                break
        
        # Extract satisfaction percentage with variable resolution
        satisfaction_patterns = [
            r'patientSatisfaction:\{value:\{percentage:([a-z])\}\}',  # Variable reference
            r'patientSatisfaction:\{value:\{percentage:(\d+)\}\}',    # Direct number
        ]
        
        for pattern in satisfaction_patterns:
            satisfaction_match = re.search(pattern, obj)
            if satisfaction_match:
                value = satisfaction_match.group(1)
                if value.isdigit():
                    consultant['satisfaction_percentage'] = int(value)
                elif value in variable_values:
                    consultant['satisfaction_percentage'] = variable_values[value]
                break
        
        if 'patientSatisfaction:{suppressed:' in obj:
            consultant['satisfaction_percentage'] = "suppressed"
        
        # Extract distance with variable resolution
        distance_patterns = [
            r'distance:([a-z])',    # Variable reference
            r'distance:(\d+)',      # Direct number
        ]
        
        for pattern in distance_patterns:
            distance_match = re.search(pattern, obj)
            if distance_match:
                value = distance_match.group(1)
                if value.isdigit():
                    consultant['distance_miles'] = int(value)
                elif value in variable_values:
                    consultant['distance_miles'] = variable_values[value]
                break
        
        # Extract remote consultations
        remote_patterns = [
            r'remoteConsultations:([a-z])',    # Variable reference
            r'remoteConsultations:(true|false)',  # Direct boolean
        ]
        
        for pattern in remote_patterns:
            remote_match = re.search(pattern, obj)
            if remote_match:
                value = remote_match.group(1)
                if value in ['true', 'false']:
                    consultant['remote_consultations'] = value == 'true'
                elif value in variable_values:
                    consultant['remote_consultations'] = variable_values[value]
                break
        
        if consultant.get('consultant_id'):
            consultants.append(consultant)
    
    return consultants

def test_improved_extraction():
    """Test the improved extraction on breast implants page 1."""
    
    url = f"{SEARCH_URL}?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id=7&s_page_number=1"
    
    print("Testing improved SAPPER extraction...")
    print(f"URL: {url}")
    
    resp = requests.get(url, headers=HEADERS)
    if resp.status_code != 200:
        print(f"Failed to get page: {resp.status_code}")
        return
    
    consultants = extract_sapper_data_with_variables(resp.text)
    
    print(f"\n=== EXTRACTION RESULTS ===")
    print(f"Total consultants extracted: {len(consultants)}")
    
    # Show first few consultants with detailed data
    for i, consultant in enumerate(consultants[:5]):
        print(f"\nConsultant {i+1}:")
        for key, value in consultant.items():
            print(f"  {key}: {value}")
    
    # Look for Mr Omar Quaba specifically
    omar_quaba = None
    for consultant in consultants:
        if consultant.get('name') == 'Mr Omar Quaba':
            omar_quaba = consultant
            break
    
    if omar_quaba:
        print(f"\n=== MR OMAR QUABA DATA ===")
        for key, value in omar_quaba.items():
            print(f"  {key}: {value}")
    else:
        print(f"\nMr Omar Quaba not found in the results")
    
    # Save results
    results = {
        "total_consultants": len(consultants),
        "consultants": consultants
    }
    
    with open('improved_extraction_results.json', 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    print(f"\nResults saved to: improved_extraction_results.json")

if __name__ == "__main__":
    test_improved_extraction()








