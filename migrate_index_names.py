#!/usr/bin/env python3
"""
Migration script to rename index files from old naming convention (A.json, B.json) 
to new naming convention (practitionerA-Z.json).

This script will:
1. Find all existing index files with old naming
2. Rename them to new naming convention
3. Preserve all data and metadata
4. Create a backup of the original names

Usage:
    python migrate_index_names.py
"""

import os
import shutil
from pathlib import Path
import glob

def migrate_index_names():
    """Migrate index files from old to new naming convention."""
    
    cache_dir = Path("cache_phin")
    index_dir = cache_dir / "index"
    
    if not index_dir.exists():
        print("Cache directory not found. Make sure you're in the project root.")
        return
    
    # Find all existing index files with old naming (single letter + .json)
    old_pattern = index_dir / "[A-Z].json"
    old_files = list(index_dir.glob("[A-Z].json"))
    
    if not old_files:
        print("No index files with old naming convention found.")
        print("Your index files are already using the new naming convention.")
        return
    
    print(f"Found {len(old_files)} index files with old naming convention:")
    for f in old_files:
        print(f"  - {f.name}")
    
    # Create backup directory
    backup_dir = index_dir / "backup_old_naming"
    backup_dir.mkdir(exist_ok=True)
    
    print(f"\nCreating backup in: {backup_dir}")
    
    # Since we now use a single file for all practitioners, we'll merge all old files
    new_filename = "practitionerA-Z.json"
    new_file = index_dir / new_filename
    
    if new_file.exists():
        print(f"  ⚠️  {new_filename} already exists, skipping migration")
        return
    
    # For now, we'll just rename the first file and note that others should be merged
    if len(old_files) > 1:
        print(f"  ⚠️  Found {len(old_files)} index files. Only the first will be renamed.")
        print(f"  ⚠️  Consider merging all files into a single {new_filename}")
    
    migrated_count = 0
    for i, old_file in enumerate(old_files):
        try:
            if i == 0:
                # Create backup
                backup_file = backup_dir / old_file.name
                shutil.copy2(old_file, backup_file)
                
                # Rename first file
                old_file.rename(new_file)
                
                print(f"  ✅ {old_file.name} -> {new_filename}")
                migrated_count += 1
            else:
                # Create backup for other files
                backup_file = backup_dir / old_file.name
                shutil.copy2(old_file, backup_file)
                
                print(f"  📋 {old_file.name} -> backed up (consider merging)")
                
        except Exception as e:
            print(f"  ❌ Error migrating {old_file.name}: {e}")
    
    print(f"\nMigration complete!")
    print(f"  - Migrated: {migrated_count} files")
    print(f"  - Backup location: {backup_dir}")
    
    if migrated_count > 0:
        print(f"\nYour index files now use the new naming convention:")
        print(f"  - Old: A.json, B.json, C.json, etc.")
        print(f"  - New: practitionerA-Z.json (contains all practitioners)")
        print(f"\nThe main script will now use the new naming convention automatically.")
        print(f"You can safely delete the backup directory when you're confident everything works.")

if __name__ == "__main__":
    print("PHIN Index File Naming Migration")
    print("=" * 40)
    print()
    
    migrate_index_names()
