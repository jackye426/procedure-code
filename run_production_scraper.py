#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Production Scraper Launcher

Easy launcher for the PHIN production scraper with different modes.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

def load_config(config_file: str = "production_config.json") -> dict:
    """Load configuration from JSON file."""
    
    if Path(config_file).exists():
        with open(config_file, 'r') as f:
            return json.load(f)
    else:
        print(f"⚠️  Configuration file {config_file} not found, using defaults")
        return {}

def run_scraper(mode: str, config: dict, extra_args: list = None):
    """Run the production scraper with specified mode."""
    
    # Base command
    cmd = ["python", "phin_production_scraper.py"]
    
    # Add mode-specific arguments
    if mode == "test":
        cmd.extend(["--test-mode", "--batch-size", "2", "--max-workers", "2", "--max-pages", "5"])
        print("🧪 Running in TEST mode (5 procedures, limited pages)")
        
    elif mode == "small":
        cmd.extend(["--batch-size", "10", "--max-workers", "3", "--max-pages", "20"])
        print("🔬 Running in SMALL mode (10 procedures per batch)")
        
    elif mode == "medium":
        cmd.extend(["--batch-size", "20", "--max-workers", "5", "--max-pages", "50"])
        print("⚡ Running in MEDIUM mode (20 procedures per batch)")
        
    elif mode == "full":
        cmd.extend(["--batch-size", "50", "--max-workers", "8", "--max-pages", "100"])
        print("🚀 Running in FULL mode (50 procedures per batch)")
        
    elif mode == "resume":
        cmd.extend(["--batch-size", "20", "--max-workers", "5"])
        print("🔄 Running in RESUME mode")
        
    else:
        print(f"❌ Unknown mode: {mode}")
        return False
    
    # Add configuration-based arguments
    scraper_settings = config.get("scraper_settings", {})
    
    if "distance_miles" in scraper_settings:
        cmd.extend(["--distance", str(scraper_settings["distance_miles"])])
    
    if "max_pages_per_procedure" in scraper_settings:
        cmd.extend(["--max-pages", str(scraper_settings["max_pages_per_procedure"])])
    
    # Add output directory
    output_settings = config.get("output_settings", {})
    if "output_dir" in output_settings:
        cmd.extend(["--output-dir", output_settings["output_dir"]])
    
    # Add extra arguments
    if extra_args:
        cmd.extend(extra_args)
    
    print(f"Command: {' '.join(cmd)}")
    print()
    
    try:
        # Run the scraper
        result = subprocess.run(cmd, check=True)
        print("✅ Scraper completed successfully!")
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Scraper failed with return code {e.returncode}")
        return False
    except KeyboardInterrupt:
        print("\n⏹️  Scraper interrupted by user")
        return False
    except Exception as e:
        print(f"❌ Error running scraper: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="PHIN Production Scraper Launcher")
    parser.add_argument("mode", choices=["test", "small", "medium", "full", "resume"],
                       help="Scraper mode")
    parser.add_argument("--config", default="production_config.json",
                       help="Configuration file")
    parser.add_argument("--resume-from", type=int, default=0,
                       help="Resume from batch number (for resume mode)")
    parser.add_argument("--extra-args", nargs="*",
                       help="Extra arguments to pass to the scraper")
    
    args = parser.parse_args()
    
    print("PHIN Production Scraper Launcher")
    print("=" * 40)
    
    # Load configuration
    config = load_config(args.config)
    
    # Prepare extra arguments
    extra_args = []
    if args.resume_from > 0:
        extra_args.extend(["--resume-from", str(args.resume_from)])
    if args.extra_args:
        extra_args.extend(args.extra_args)
    
    # Run the scraper
    success = run_scraper(args.mode, config, extra_args)
    
    if success:
        print("\n🎉 Scraping completed successfully!")
        print("\nCheck the output directory for results:")
        
        output_dir = config.get("output_settings", {}).get("output_dir", "production_output")
        print(f"  📁 {output_dir}/")
        print("  📊 procedure_results_*.json - Individual batch results")
        print("  📋 procedure_results_complete.json - Complete results")
        print("  👥 consultants_with_procedures.csv - Updated consultant data")
        print("  📝 consultants_with_procedures.jsonl - Updated consultant data (JSONL)")
        
    else:
        print("\n❌ Scraping failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()








