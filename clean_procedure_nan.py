#!/usr/bin/env python3
"""
Script to clean NaN values from procedure code fields in consultants_with_procedures files.
Only removes NaN values for procedure-related fields (procedure_*_id, procedure_*_name, procedure_*_admissions).
Keeps all other data intact including other NaN values that are not procedure-related.
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def clean_jsonl_file(input_file, output_file):
    """Clean JSONL file by removing procedure-related NaN values."""
    logger.info(f"Processing JSONL file: {input_file}")
    
    cleaned_records = []
    total_records = 0
    cleaned_count = 0
    
    with open(input_file, 'r', encoding='utf-8') as infile:
        for line_num, line in enumerate(infile, 1):
            if line.strip():
                try:
                    record = json.loads(line)
                    total_records += 1
                    
                    # Create a copy and remove procedure-related NaN values
                    cleaned_record = {}
                    for key, value in record.items():
                        # Skip procedure-related fields that are NaN, None, or empty strings
                        if (key.startswith('procedure_') and 
                            (value is None or 
                             value == '' or 
                             (isinstance(value, float) and np.isnan(value)) or
                             str(value).lower() == 'nan')):
                            cleaned_count += 1
                            continue  # Skip this field
                        else:
                            cleaned_record[key] = value
                    
                    cleaned_records.append(cleaned_record)
                    
                    if line_num % 1000 == 0:
                        logger.info(f"Processed {line_num} records...")
                        
                except json.JSONDecodeError as e:
                    logger.error(f"Error parsing line {line_num}: {e}")
                    continue
    
    # Write cleaned records
    with open(output_file, 'w', encoding='utf-8') as outfile:
        for record in cleaned_records:
            json.dump(record, outfile, ensure_ascii=False)
            outfile.write('\n')
    
    logger.info(f"JSONL cleaning complete: {total_records} records, {cleaned_count} procedure NaN fields removed")
    return total_records, cleaned_count

def clean_csv_file(input_file, output_file):
    """Clean CSV file by removing procedure-related NaN values."""
    logger.info(f"Processing CSV file: {input_file}")
    
    try:
        # Read CSV file
        df = pd.read_csv(input_file)
        logger.info(f"Loaded CSV with {len(df)} rows and {len(df.columns)} columns")
        
        # Identify procedure-related columns
        procedure_columns = [col for col in df.columns if col.startswith('procedure_')]
        logger.info(f"Found {len(procedure_columns)} procedure-related columns")
        
        # Remove procedure columns that are all NaN
        columns_to_drop = []
        for col in procedure_columns:
            if df[col].isna().all() or (df[col] == '').all():
                columns_to_drop.append(col)
        
        # Drop columns that are entirely NaN or empty
        df_cleaned = df.drop(columns=columns_to_drop)
        
        # For remaining procedure columns, replace NaN values with empty strings
        remaining_procedure_cols = [col for col in procedure_columns if col in df_cleaned.columns]
        for col in remaining_procedure_cols:
            df_cleaned[col] = df_cleaned[col].fillna('')
        
        # Save cleaned CSV
        df_cleaned.to_csv(output_file, index=False)
        
        logger.info(f"CSV cleaning complete: {len(df)} rows, dropped {len(columns_to_drop)} empty procedure columns")
        logger.info(f"Remaining columns: {len(df_cleaned.columns)}")
        
        return len(df), len(columns_to_drop)
        
    except Exception as e:
        logger.error(f"Error processing CSV: {e}")
        return 0, 0

def main():
    """Main function to clean both CSV and JSONL files."""
    
    # Input and output file paths
    input_dir = Path("production_output")
    csv_input = input_dir / "consultants_with_procedures.csv"
    jsonl_input = input_dir / "consultants_with_procedures.jsonl"
    
    csv_output = input_dir / "consultants_with_procedures_cleaned.csv"
    jsonl_output = input_dir / "consultants_with_procedures_cleaned.jsonl"
    
    logger.info("=== PHIN Data Cleaning Script ===")
    logger.info("Removing NaN values from procedure code fields only")
    logger.info("Preserving all other data including non-procedure NaN values")
    
    total_records = 0
    total_cleaned = 0
    
    # Clean JSONL file
    if jsonl_input.exists():
        records, cleaned = clean_jsonl_file(jsonl_input, jsonl_output)
        total_records += records
        total_cleaned += cleaned
    else:
        logger.warning(f"JSONL file not found: {jsonl_input}")
    
    # Clean CSV file
    if csv_input.exists():
        records, cleaned = clean_csv_file(csv_input, csv_output)
        total_records += records
        total_cleaned += cleaned
    else:
        logger.warning(f"CSV file not found: {csv_input}")
    
    # Summary
    logger.info("=== CLEANING COMPLETE ===")
    logger.info(f"Total records processed: {total_records}")
    logger.info(f"Total procedure NaN fields removed: {total_cleaned}")
    logger.info(f"Cleaned files created:")
    if jsonl_output.exists():
        logger.info(f"  📄 {jsonl_output}")
    if csv_output.exists():
        logger.info(f"  📊 {csv_output}")

if __name__ == "__main__":
    main()
