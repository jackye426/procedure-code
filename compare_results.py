#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compare Results Files

Compare the structure and content of different result files.
"""

import json

def compare_results():
    """Compare the different result files."""
    
    # Load both files
    with open('breast_implants_full_results.json', 'r') as f:
        breast_data = json.load(f)

    with open('phin_search_results_with_admissions.json', 'r') as f:
        search_data = json.load(f)

    print('=== BREAST IMPLANTS FULL RESULTS ===')
    print(f'Structure: {type(breast_data)}')
    print(f'Keys: {list(breast_data.keys())}')
    print(f'Consultants found: {breast_data.get("consultants_found", "N/A")}')
    print(f'Number of consultants in array: {len(breast_data.get("consultants", []))}')

    print('\n=== PHIN SEARCH RESULTS WITH ADMISSIONS ===')
    print(f'Structure: {type(search_data)}')
    print(f'Keys: {list(search_data.keys())}')
    if 'procedure_results' in search_data:
        print(f'Procedure results keys: {list(search_data["procedure_results"].keys())}')
        proc_7 = search_data['procedure_results'].get('procedure_7', {})
        print(f'Procedure 7 consultants found: {proc_7.get("consultants_found", "N/A")}')
        print(f'Number of consultants in array: {len(proc_7.get("consultants", []))}')

    print('\n=== COMPARISON ===')
    breast_count = len(breast_data.get('consultants', []))
    search_count = len(search_data.get('procedure_results', {}).get('procedure_7', {}).get('consultants', []))
    print(f'Breast implants file: {breast_count} consultants')
    print(f'Search results file: {search_count} consultants')
    print(f'Difference: {abs(breast_count - search_count)} consultants')
    
    # Check if the data is identical
    breast_consultants = breast_data.get('consultants', [])
    search_consultants = search_data.get('procedure_results', {}).get('procedure_7', {}).get('consultants', [])
    
    if breast_count == search_count:
        print('\n=== DATA IDENTITY CHECK ===')
        identical = True
        for i, (b_consultant, s_consultant) in enumerate(zip(breast_consultants, search_consultants)):
            if b_consultant != s_consultant:
                print(f'Difference at index {i}:')
                print(f'  Breast: {b_consultant}')
                print(f'  Search: {s_consultant}')
                identical = False
                break
        
        if identical:
            print('✅ Data is identical between both files')
        else:
            print('❌ Data differs between files')
    else:
        print('❌ Different number of consultants - cannot compare data directly')
    
    # Show sample data from both files
    print('\n=== SAMPLE DATA COMPARISON ===')
    print('First 3 consultants from breast_implants_full_results.json:')
    for i, consultant in enumerate(breast_consultants[:3]):
        print(f'  {i+1}. ID: {consultant.get("consultant_id")}, Name: {consultant.get("name")}, Admissions: {consultant.get("admissions")}')
    
    print('\nFirst 3 consultants from phin_search_results_with_admissions.json:')
    for i, consultant in enumerate(search_consultants[:3]):
        print(f'  {i+1}. ID: {consultant.get("consultant_id")}, Name: {consultant.get("name")}, Admissions: {consultant.get("admissions")}')

if __name__ == "__main__":
    compare_results()








