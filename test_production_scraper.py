#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test Production Scraper

Test the production scraper with a small subset of procedures.
"""

import subprocess
import sys
import json
from pathlib import Path

def test_production_scraper():
    """Test the production scraper with a small subset."""
    
    print("🧪 Testing PHIN Production Scraper")
    print("=" * 50)
    
    # Test with a small subset
    test_args = [
        "python", "phin_production_scraper.py",
        "--test-mode",  # Only process first 5 procedures
        "--batch-size", "2",  # Small batch size
        "--max-workers", "2",  # Limited parallelism
        "--max-pages", "5",  # Limit pages for testing
        "--output-dir", "test_production_output"
    ]
    
    print(f"Running command: {' '.join(test_args)}")
    print()
    
    try:
        # Run the production scraper
        result = subprocess.run(test_args, capture_output=True, text=True, timeout=300)
        
        print("STDOUT:")
        print(result.stdout)
        
        if result.stderr:
            print("STDERR:")
            print(result.stderr)
        
        print(f"Return code: {result.returncode}")
        
        if result.returncode == 0:
            print("✅ Test completed successfully!")
            
            # Check output files
            output_dir = Path("test_production_output")
            if output_dir.exists():
                files = list(output_dir.glob("*"))
                print(f"\n📁 Output files created: {len(files)}")
                for file in files:
                    print(f"  - {file.name}")
                
                # Check if we have results
                results_files = list(output_dir.glob("procedure_results_*.json"))
                if results_files:
                    print(f"\n📊 Results files: {len(results_files)}")
                    
                    # Load and display summary
                    for results_file in results_files:
                        try:
                            with open(results_file, 'r') as f:
                                data = json.load(f)
                            
                            total_procedures = len(data.get("procedures", {}))
                            total_consultants = data.get("total_consultants", 0)
                            errors = len(data.get("errors", []))
                            
                            print(f"  {results_file.name}:")
                            print(f"    - Procedures: {total_procedures}")
                            print(f"    - Consultants: {total_consultants}")
                            print(f"    - Errors: {errors}")
                            
                        except Exception as e:
                            print(f"    - Error reading {results_file.name}: {e}")
                
                # Check for updated consultants file
                consultants_file = output_dir / "consultants_with_procedures.csv"
                if consultants_file.exists():
                    print(f"\n👥 Updated consultants file: {consultants_file}")
                    print(f"   Size: {consultants_file.stat().st_size / 1024 / 1024:.1f} MB")
            
        else:
            print("❌ Test failed!")
            return False
            
    except subprocess.TimeoutExpired:
        print("⏰ Test timed out after 5 minutes")
        return False
    except Exception as e:
        print(f"❌ Error running test: {e}")
        return False
    
    return True

def check_dependencies():
    """Check if required dependencies are available."""
    
    print("🔍 Checking dependencies...")
    
    required_modules = ['requests', 'pandas', 'beautifulsoup4']
    missing_modules = []
    
    for module in required_modules:
        try:
            if module == 'beautifulsoup4':
                import bs4
            else:
                __import__(module)
            print(f"  ✅ {module}")
        except ImportError:
            print(f"  ❌ {module}")
            missing_modules.append(module)
    
    if missing_modules:
        print(f"\n❌ Missing dependencies: {', '.join(missing_modules)}")
        print("Install with: pip install " + " ".join(missing_modules))
        return False
    
    print("✅ All dependencies available")
    return True

def main():
    """Main test function."""
    
    print("PHIN Production Scraper Test")
    print("=" * 40)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    print()
    
    # Check if required files exist
    required_files = [
        "phin_production_scraper.py",
        "PHIN Procedure Group IDs - Procedure groups (1).csv",
        "consultants.csv"
    ]
    
    missing_files = []
    for file in required_files:
        if Path(file).exists():
            print(f"✅ {file}")
        else:
            print(f"❌ {file}")
            missing_files.append(file)
    
    if missing_files:
        print(f"\n❌ Missing required files: {', '.join(missing_files)}")
        sys.exit(1)
    
    print()
    
    # Run the test
    if test_production_scraper():
        print("\n🎉 Production scraper test completed successfully!")
        print("\nNext steps:")
        print("1. Review the test output in 'test_production_output/'")
        print("2. If satisfied, run the full production scraper:")
        print("   python phin_production_scraper.py --batch-size 20 --max-workers 5")
    else:
        print("\n❌ Production scraper test failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()








