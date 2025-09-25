#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debug Pagination Detection

Debug why the pagination detection isn't working correctly.
"""

import requests
from bs4 import BeautifulSoup
import re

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

def get_search_page(page: int = 1):
    """Get a specific page of search results."""
    url = f"{SEARCH_URL}?f_distance=360&s_location_input=United%20Kingdom&s_location_coordinates=55.378051%2C-3.435973&s_procedure_input=Breast%20implants&s_procedure_id=7&s_page_number={page}"
    resp = requests.get(url, headers=HEADERS)
    return resp.text if resp.status_code == 200 else None

def debug_pagination():
    """Debug the pagination structure."""
    
    print("=== Debugging Pagination Structure ===")
    
    # Get page 1
    html_content = get_search_page(1)
    if not html_content:
        print("Failed to get page 1")
        return
    
    soup = BeautifulSoup(html_content, 'html.parser')
    
    print(f"HTML length: {len(html_content)} characters")
    
    # Look for pagination elements
    print(f"\n=== Looking for Pagination Elements ===")
    
    # Look for pagination divs/navs
    pagination_elements = soup.find_all(['div', 'nav', 'ul', 'ol'], class_=re.compile(r'pagination|page|nav'))
    print(f"Found {len(pagination_elements)} pagination elements")
    
    for i, elem in enumerate(pagination_elements):
        print(f"Pagination element {i+1}:")
        print(f"  Tag: {elem.name}")
        print(f"  Classes: {elem.get('class', [])}")
        print(f"  Text: {elem.get_text().strip()}")
    
    # Look for pagination text patterns
    print(f"\n=== Looking for Pagination Text Patterns ===")
    
    pagination_patterns = [
        r'(\d+)\s*\.\.\.\s*(\d+)',  # "12345 ... 41"
        r'Page\s+\d+\s+of\s+(\d+)',  # "Page 1 of 41"
        r'(\d+)\s+pages?',  # "41 pages"
        r'Load more\s+(\d+)',  # "Load more 12345"
        r'(\d+)\s*\.\.\.\s*(\d+)\s*Next',  # "12345 ... 41 Next"
        r'Previous\s+(\d+)\s*\.\.\.\s*(\d+)',  # "Previous 12345 ... 41"
    ]
    
    for pattern in pagination_patterns:
        matches = re.findall(pattern, html_content, re.IGNORECASE)
        if matches:
            print(f"Pattern '{pattern}': {matches}")
    
    # Look for specific pagination text
    print(f"\n=== Looking for Specific Pagination Text ===")
    
    # Look for "Load more" text
    if "Load more" in html_content:
        print("Found 'Load more' text")
        # Extract the number after "Load more"
        load_more_match = re.search(r'Load more\s+(\d+)', html_content, re.IGNORECASE)
        if load_more_match:
            print(f"Load more number: {load_more_match.group(1)}")
    
    # Look for "Next" text
    if "Next" in html_content:
        print("Found 'Next' text")
    
    # Look for "Previous" text
    if "Previous" in html_content:
        print("Found 'Previous' text")
    
    # Look for page numbers
    page_numbers = re.findall(r'\b(\d+)\b', html_content)
    # Filter out small numbers that are likely not page numbers
    large_numbers = [num for num in page_numbers if int(num) > 10]
    if large_numbers:
        print(f"Large numbers found: {large_numbers}")
    
    # Look for pagination in specific areas
    print(f"\n=== Looking for Pagination in Specific Areas ===")
    
    # Look for pagination in the bottom area
    bottom_section = html_content[-2000:]  # Last 2000 characters
    if "Load more" in bottom_section:
        print("Found 'Load more' in bottom section")
        print(f"Bottom section: {bottom_section}")
    
    # Look for pagination in script tags
    script_tags = soup.find_all('script')
    for script in script_tags:
        if script.string and ('page' in script.string.lower() or 'pagination' in script.string.lower()):
            print(f"Script with pagination data:")
            print(f"  Content: {script.string[:300]}...")
    
    # Save the HTML for manual inspection
    with open('pagination_debug.html', 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"\nHTML saved to: pagination_debug.html")

def test_page_2():
    """Test page 2 to see if it exists."""
    
    print(f"\n=== Testing Page 2 ===")
    
    html_content = get_search_page(2)
    if not html_content:
        print("Page 2 does not exist or failed to load")
        return
    
    soup = BeautifulSoup(html_content, 'html.parser')
    search_results = soup.find_all('div', class_='search-result')
    
    print(f"Page 2 HTML length: {len(html_content)} characters")
    print(f"Page 2 search results: {len(search_results)}")
    
    if search_results:
        print("Page 2 exists and has results")
        
        # Look for pagination on page 2
        if "Load more" in html_content:
            print("Page 2 has 'Load more' text")
        if "Next" in html_content:
            print("Page 2 has 'Next' text")
        if "Previous" in html_content:
            print("Page 2 has 'Previous' text")
    else:
        print("Page 2 has no search results")

def main():
    print("PHIN Pagination Debug")
    print("=" * 30)
    
    # Debug pagination structure
    debug_pagination()
    
    # Test page 2
    test_page_2()

if __name__ == "__main__":
    main()








