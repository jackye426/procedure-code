#!/usr/bin/env python3
"""
Export all cached PHIN profile JSON files to CSV and JSONL formats.
This script reads all the cached profile files and exports them together.
"""

import json
import csv
import glob
from pathlib import Path
from typing import Dict, Any, List
import sys

def load_profile(file_path: Path) -> Dict[str, Any]:
    """Load a profile JSON file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading {file_path}: {e}")
        return None

def flatten_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten nested profile data for CSV export."""
    flattened = {}
    
    # Basic fields
    flattened['id'] = profile.get('id')
    flattened['name'] = profile.get('name')
    flattened['gmcNumber'] = profile.get('gmcNumber')
    flattened['specialty'] = profile.get('specialty')
    flattened['performsProcedure'] = profile.get('performsProcedure')
    flattened['remoteConsultations'] = profile.get('remoteConsultations')
    flattened['remoteVideoConsultations'] = profile.get('remoteVideoConsultations')
    flattened['remoteAudioConsultations'] = profile.get('remoteAudioConsultations')
    
    # Contact info
    contact = profile.get('contact', {})
    flattened['phone'] = contact.get('phone_primary_number')
    flattened['email'] = contact.get('email')
    
    # Patient feedback
    feedback = profile.get('patientFeedback', {})
    if 'wouldRecommend' in feedback:
        rec = feedback['wouldRecommend'].get('value', {})
        flattened['recommend_percentage'] = rec.get('percentage')
        flattened['recommend_total'] = rec.get('total')
    
    if 'needsMet' in feedback:
        needs = feedback['needsMet'].get('value', {})
        flattened['needs_met_percentage'] = needs.get('percentage')
        flattened['needs_met_total'] = needs.get('total')
    
    # About section
    about = profile.get('about', {})
    if 'subSpecialties' in about:
        flattened['subSpecialties'] = '; '.join(about['subSpecialties'])
    
    # Admissions
    admissions = profile.get('admissions', {})
    flattened['private_admissions'] = admissions.get('private', {}).get('value')
    flattened['nhs_admissions'] = admissions.get('nhs', {}).get('value')
    
    # Fees
    fees = profile.get('fees', {})
    if 'selfPay' in fees and 'feesAtSites' in fees['selfPay']:
        fee_sites = fees['selfPay']['feesAtSites']
        if fee_sites:
            flattened['self_pay_fee'] = fee_sites[0].get('fee', {}).get('value')
            flattened['self_pay_currency'] = fee_sites[0].get('fee', {}).get('currency')
    
    # Locations
    locations = profile.get('currentLocations', {})
    hospitals = locations.get('hospitals', [])
    if hospitals:
        hospital = hospitals[0]  # Take first hospital
        flattened['hospital_name'] = hospital.get('name')
        flattened['hospital_city'] = hospital.get('location', {}).get('city')
        flattened['hospital_region'] = hospital.get('location', {}).get('region_name')
        flattened['hospital_postcode'] = hospital.get('location', {}).get('postcode')
        flattened['hospital_latitude'] = hospital.get('location', {}).get('latitude')
        flattened['hospital_longitude'] = hospital.get('location', {}).get('longitude')
    
    return flattened

def get_all_fieldnames(profiles: List[Dict[str, Any]]) -> List[str]:
    """Get all possible field names from all profiles."""
    fieldnames = set()
    for profile in profiles:
        if profile:
            flattened = flatten_profile(profile)
            fieldnames.update(flattened.keys())
    return sorted(list(fieldnames))

def export_to_csv(profiles: List[Dict[str, Any]], csv_path: str):
    """Export profiles to CSV."""
    if not profiles:
        print("No profiles to export")
        return
    
    fieldnames = get_all_fieldnames(profiles)
    
    with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        
        for profile in profiles:
            if profile:
                flattened = flatten_profile(profile)
                writer.writerow(flattened)
    
    print(f"Exported {len(profiles)} profiles to {csv_path}")

def export_to_jsonl(profiles: List[Dict[str, Any]], jsonl_path: str):
    """Export profiles to JSONL."""
    if not profiles:
        print("No profiles to export")
        return
    
    with open(jsonl_path, 'w', encoding='utf-8') as f:
        for profile in profiles:
            if profile:
                json.dump(profile, f, ensure_ascii=False)
                f.write('\n')
    
    print(f"Exported {len(profiles)} profiles to {jsonl_path}")

def main():
    cache_dir = Path("cache_phin/profiles")
    csv_output = "consultants.csv"
    jsonl_output = "consultants.jsonl"
    
    if not cache_dir.exists():
        print(f"Cache directory {cache_dir} not found!")
        sys.exit(1)
    
    # Find all JSON profile files
    profile_files = list(cache_dir.glob("*.json"))
    print(f"Found {len(profile_files)} cached profile files")
    
    if not profile_files:
        print("No profile files found to export")
        sys.exit(1)
    
    # Load all profiles
    print("Loading profiles...")
    profiles = []
    for i, file_path in enumerate(profile_files):
        if i % 1000 == 0:
            print(f"Loaded {i}/{len(profile_files)} profiles...")
        
        profile = load_profile(file_path)
        if profile:
            profiles.append(profile)
    
    print(f"Successfully loaded {len(profiles)} profiles")
    
    # Export to CSV
    print("Exporting to CSV...")
    export_to_csv(profiles, csv_output)
    
    # Export to JSONL
    print("Exporting to JSONL...")
    export_to_jsonl(profiles, jsonl_output)
    
    print("Export completed successfully!")

if __name__ == "__main__":
    main()
