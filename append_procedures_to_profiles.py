#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Append Procedure Data to Consultant Profiles

This script demonstrates how to merge procedure summary data with existing consultant profiles
from the main PHIN scraper output (consultants.csv/consultants.jsonl).

Usage:
python append_procedures_to_profiles.py --profiles consultants.csv --procedures procedure_summaries.csv --out enhanced_consultants.csv
"""

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, Any, List

def load_procedure_summaries(procedures_file: Path) -> Dict[int, Dict[str, Any]]:
    """Load procedure summaries indexed by consultant_id."""
    summaries = {}
    
    if procedures_file.suffix == '.csv':
        with open(procedures_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                consultant_id = int(row['consultant_id'])
                # Parse the procedures_summary JSON string
                procedures_data = json.loads(row['procedures_summary'])
                summaries[consultant_id] = {
                    'procedures_count': int(row['procedures_count']),
                    'total_admissions': int(row['total_admissions']),
                    'procedures': procedures_data,
                    'last_updated': row['last_updated']
                }
    
    elif procedures_file.suffix == '.jsonl':
        with open(procedures_file, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    data = json.loads(line)
                    consultant_id = data['consultant_id']
                    procedures_data = json.loads(data['procedures_summary'])
                    summaries[consultant_id] = {
                        'procedures_count': data['procedures_count'],
                        'total_admissions': data['total_admissions'],
                        'procedures': procedures_data,
                        'last_updated': data['last_updated']
                    }
    
    return summaries

def enhance_profile_with_procedures(profile: Dict[str, Any], procedure_data: Dict[str, Any]) -> Dict[str, Any]:
    """Add procedure data to a consultant profile."""
    enhanced = profile.copy()
    
    if procedure_data:
        enhanced['procedures_count'] = procedure_data['procedures_count']
        enhanced['total_procedure_admissions'] = procedure_data['total_admissions']
        enhanced['procedures'] = procedure_data['procedures']
        enhanced['procedures_last_updated'] = procedure_data['last_updated']
    else:
        enhanced['procedures_count'] = 0
        enhanced['total_procedure_admissions'] = 0
        enhanced['procedures'] = []
        enhanced['procedures_last_updated'] = None
    
    return enhanced

def process_csv_files(profiles_file: Path, procedures_file: Path, output_file: Path):
    """Process CSV files and create enhanced output."""
    print(f"Loading procedure summaries from {procedures_file}...")
    procedure_summaries = load_procedure_summaries(procedures_file)
    print(f"Loaded procedure data for {len(procedure_summaries)} consultants")
    
    print(f"Processing profiles from {profiles_file}...")
    
    # Read profiles and enhance with procedure data
    enhanced_profiles = []
    
    with open(profiles_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames.copy()
        
        # Add new procedure-related fields
        new_fields = ['procedures_count', 'total_procedure_admissions', 'procedures', 'procedures_last_updated']
        for field in new_fields:
            if field not in fieldnames:
                fieldnames.append(field)
        
        for row in reader:
            consultant_id = int(row['id'])
            procedure_data = procedure_summaries.get(consultant_id)
            enhanced_profile = enhance_profile_with_procedures(row, procedure_data)
            enhanced_profiles.append(enhanced_profile)
    
    # Write enhanced profiles
    print(f"Writing enhanced profiles to {output_file}...")
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(enhanced_profiles)
    
    print(f"Enhanced {len(enhanced_profiles)} profiles with procedure data")

def process_jsonl_files(profiles_file: Path, procedures_file: Path, output_file: Path):
    """Process JSONL files and create enhanced output."""
    print(f"Loading procedure summaries from {procedures_file}...")
    procedure_summaries = load_procedure_summaries(procedures_file)
    print(f"Loaded procedure data for {len(procedure_summaries)} consultants")
    
    print(f"Processing profiles from {profiles_file}...")
    
    enhanced_profiles = []
    
    with open(profiles_file, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                profile = json.loads(line)
                consultant_id = profile['id']
                procedure_data = procedure_summaries.get(consultant_id)
                enhanced_profile = enhance_profile_with_procedures(profile, procedure_data)
                enhanced_profiles.append(enhanced_profile)
    
    # Write enhanced profiles
    print(f"Writing enhanced profiles to {output_file}...")
    with open(output_file, 'w', encoding='utf-8') as f:
        for profile in enhanced_profiles:
            json_line = json.dumps(profile, ensure_ascii=False, separators=(',', ':'))
            f.write(json_line + '\n')
    
    print(f"Enhanced {len(enhanced_profiles)} profiles with procedure data")

def main():
    parser = argparse.ArgumentParser(description="Append procedure data to consultant profiles")
    parser.add_argument("--profiles", required=True,
                       help="Path to consultant profiles file (CSV or JSONL)")
    parser.add_argument("--procedures", required=True,
                       help="Path to procedure summaries file (CSV or JSONL)")
    parser.add_argument("--out", required=True,
                       help="Output file path")
    
    args = parser.parse_args()
    
    profiles_file = Path(args.profiles)
    procedures_file = Path(args.procedures)
    output_file = Path(args.out)
    
    if not profiles_file.exists():
        print(f"Error: Profiles file {profiles_file} not found")
        sys.exit(1)
    
    if not procedures_file.exists():
        print(f"Error: Procedures file {procedures_file} not found")
        sys.exit(1)
    
    # Determine file types and process accordingly
    if profiles_file.suffix == '.csv':
        process_csv_files(profiles_file, procedures_file, output_file)
    elif profiles_file.suffix == '.jsonl':
        process_jsonl_files(profiles_file, procedures_file, output_file)
    else:
        print(f"Error: Unsupported file format {profiles_file.suffix}")
        print("Supported formats: .csv, .jsonl")
        sys.exit(1)

if __name__ == "__main__":
    main()








