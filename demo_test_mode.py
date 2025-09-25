#!/usr/bin/env python3
"""
Demo script to show the updated --test-api functionality.
This script demonstrates how the --test-api flag now fetches up to 5 profiles
instead of just one profile.
"""

import asyncio
import subprocess
import sys
from pathlib import Path

async def demo_test_mode():
    """Demonstrate the updated test mode functionality"""
    
    print("=" * 60)
    print("PHIN API Scraper - Test Mode Demo")
    print("=" * 60)
    print()
    print("The --test-api flag has been updated to fetch up to 5 profiles")
    print("instead of just 1 profile. This allows for better testing while")
    print("still keeping the data volume low.")
    print()
    
    # Check if the main script exists
    if not Path("test_url_extraction.py").exists():
        print("❌ Error: test_url_extraction.py not found!")
        print("Please run this demo from the same directory as the main script.")
        return
    
    print("📋 Available test options:")
    print("  1. --test-api (fetches up to 5 profiles from letter A)")
    print("  2. --test-api --force-refresh (clears cache and fetches fresh data)")
    print("  3. --test-api --max-concurrent 1 (single-threaded test)")
    print()
    
    print("🚀 Running test mode with default settings...")
    print("   Command: python test_url_extraction.py --test-api")
    print()
    
    try:
        # Run the test mode
        result = subprocess.run([
            sys.executable, "test_url_extraction.py", "--test-api"
        ], capture_output=True, text=True, timeout=120)
        
        if result.returncode == 0:
            print("✅ Test mode completed successfully!")
            print()
            print("📊 Output summary:")
            print(result.stdout)
        else:
            print("❌ Test mode failed!")
            print("Error output:")
            print(result.stderr)
            
    except subprocess.TimeoutExpired:
        print("⏰ Test mode timed out after 2 minutes")
        print("This might indicate the API is slow or there are network issues")
    except Exception as e:
        print(f"❌ Error running test mode: {e}")
    
    print()
    print("=" * 60)
    print("Demo completed!")
    print("=" * 60)
    print()
    print("Next steps:")
    print("1. Check the output/ directory for the CSV file")
    print("2. Check the cache/ directory for cached data")
    print("3. Review phin_scraper.log for detailed logs")
    print("4. Run without --test-api to scrape all profiles")

if __name__ == "__main__":
    asyncio.run(demo_test_mode())
