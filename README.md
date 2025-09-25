# PHIN Stealth Scraper

A Python-based stealth scraper for the PHIN (Private Healthcare Information Network) API that implements a **cache-first, annual refresh workflow**. Designed for low-impact, respectful scraping with comprehensive caching and offline export capabilities.

## 🚀 **New: Annual Refresh Workflow**

The scraper now supports a **two-phase approach** that separates cache updating from data export:

1. **Cache Update Phase** (Network Operations): Refresh indexes and stale profiles
2. **Export Phase** (Offline Operations): Generate CSV/JSONL from cached data

This workflow is perfect for annual data updates and ensures your cache is always the source of truth.

## ✨ **Key Features**

- **🔄 Annual Refresh Workflow**: Separate cache updating from data export
- **📁 Cache-First Design**: `cache_phin/` directory as the single source of truth
- **🚫 Export-Only Mode**: `--export-cache-only` for offline data generation
- **📊 Multiple Output Formats**: CSV, JSONL, and optional manifest files
- **🕷️ Stealth Scraping**: Randomized delays, exponential backoff, respectful rate limiting
- **💾 Smart Caching**: ETag/Last-Modified tracking to avoid unnecessary downloads
- **🖼️ Image Handling**: Optional profile image downloads with deduplication
- **📈 Progress Tracking**: Real-time updates and comprehensive logging
- **🔄 Resume Capability**: Can resume interrupted operations from cache

## 🏗️ **Project Structure**

```
BUPA-API-Scraper/
├── phin_stealth_scraper.py    # Main scraper script
├── requirements.txt            # Python dependencies
├── README.md                  # This documentation
├── cache_phin/                # 🎯 SOURCE OF TRUTH (never delete)
│   ├── index/                # Practitioner index file (practitionerA-Z.json) containing all practitioners
│   └── profiles/             # Individual consultant profiles (*.json)
├── consultants.csv            # Current CSV export
├── consultants.jsonl          # Current JSONL export
├── state.json                 # Profile update tracking
└── exports/                   # Optional: Create for snapshots
    ├── 2024-annual/
    ├── 2025-annual/
    └── manifest.json
```

## 📦 **Installation**

1. **Clone the repository:**
```bash
git clone <repository-url>
cd BUPA-API-Scraper
```

2. **Install dependencies:**
```bash
pip install -r requirements.txt
```

## 🎯 **Usage: Annual Refresh Workflow**

### **Phase 1: Cache Update (Network Operations)**

Update your cache with fresh data from PHIN:

```bash
# Annual refresh - update all indexes and profiles older than 30 days
python phin_stealth_scraper.py --letters A-Z --stale-days 30 --out temp_refresh.csv

# Chunked refresh for rate-limit safety (recommended)
python phin_stealth_scraper.py --letters A-C --stale-days 7 --out temp_refresh.csv
python phin_stealth_scraper.py --letters D-F --stale-days 7 --out temp_refresh.csv
# ... continue with remaining letters
```

**What happens:**
- Fetches fresh A-Z index files
- Downloads updated consultant profiles (respects ETag/Last-Modified)
- Updates `cache_phin/` directory
- **No output files generated** (cache-only mode)

### **Phase 2: Export (Offline Operations)**

Generate clean CSV/JSONL exports from your cached data:

```bash
# Export all cached profiles (no network requests)
python phin_stealth_scraper.py --export-cache-only --out consultants.csv --jsonl consultants.jsonl

# Export with custom manifest location
python phin_stealth_scraper.py --export-cache-only --out consultants.csv --manifest exports/manifest.json

# Export subset for testing
python phin_stealth_scraper.py --export-cache-only --out test.csv --max-profiles 100
```

**What happens:**
- Reads all profiles from `cache_phin/profiles/`
- Processes data using `flatten_profile()` and `normalize_profile_data()`
- Writes clean CSV and JSONL files
- Generates export manifest with metadata
- **100% offline** - no network requests

## 🔧 **Advanced Usage**

### **Refresh-Only Mode**

Update cache without generating output files:

```bash
# Refresh all data, no exports
python phin_stealth_scraper.py --letters A-Z --stale-days 30 --out temp_refresh.csv

# Refresh specific consultants
python phin_stealth_scraper.py --id 12345 --out temp_refresh.csv
python phin_stealth_scraper.py --ids "12345,67890" --out temp_refresh.csv

# Force refresh all cached profiles
python phin_stealth_scraper.py --refresh --out temp_refresh.csv
```

### **Testing and Debug**

```bash
# Test with small subset
python phin_stealth_scraper.py --letters A --max-profiles 25

# Test export functionality
python phin_stealth_scraper.py --export-cache-only --out test.csv --max-profiles 10

# Load from specific cached index
python phin_stealth_scraper.py --index-file practitionerA-Z.json --max-profiles 100
```

### **Custom Settings**

```bash
# Adjust delays for rate limiting
python phin_stealth_scraper.py --delay-min 2.0 --delay-max 4.0

# Custom cache directory
python phin_stealth_scraper.py --cache my_cache

# Control image downloads
python phin_stealth_scraper.py --save-images  # Default: enabled
```

## 📊 **Output Formats**

### **CSV Structure**

The scraper extracts these key fields:
- **Basic Info**: `id`, `name`, `gmcNumber`, `specialty`
- **Contact**: `email`, `phone`
- **Feedback**: `wouldRecommend_pct`, `needs_met_percentage`
- **Location**: `hospital_name`, `hospital_city`, `hospital_region`
- **Fees**: `self_pay_fee`, `self_pay_currency`
- **Images**: `has_image`, `image_path`, `image_mime`
- **Raw Data**: Complete JSON profile as `raw_data` field

### **JSONL Structure**

- **Normalized Data**: Clean, structured profile information
- **Full Profiles**: Complete consultant data in readable format
- **Image Metadata**: Image information and paths
- **Consistent Schema**: All profiles follow the same structure

### **Export Manifest**

Generated automatically with:
- Export date and schema version
- Total profile count and field count
- Output file paths and cache source
- Sample profile IDs for verification

## 🕷️ **Stealth Features**

### **Rate Limiting**
- **Randomized Delays**: 1.2-3.2 seconds between requests (configurable)
- **Pattern Breaking**: 8% chance of 5-12 second pauses
- **Exponential Backoff**: Intelligent retry logic for 429/503 errors
- **Respectful Scraping**: Designed to minimize API impact

### **Caching Strategy**
- **ETag Tracking**: Uses HTTP headers to avoid unnecessary downloads
- **Last-Modified**: Respects server-side modification dates
- **Conditional GET**: Only downloads changed data
- **State Persistence**: Tracks profile update history

## 🔄 **Workflow Examples**

### **Complete Annual Workflow**

```bash
# 1. Update cache (run periodically)
python phin_stealth_scraper.py --letters A-Z --stale-days 30 --out temp_refresh.csv

# 2. Export data (whenever you need it)
python phin_stealth_scraper.py --export-cache-only --out consultants.csv --jsonl consultants.jsonl
```

### **Monthly Maintenance**

```bash
# Check for updates monthly
python phin_stealth_scraper.py --letters A-Z --stale-days 30 --out temp_refresh.csv

# Export fresh data
python phin_stealth_scraper.py --export-cache-only --out monthly_export.csv
```

### **Chunked Updates (Rate-Limit Safe)**

```bash
# Update in small batches
python phin_stealth_scraper.py --letters A-C --stale-days 7 --out temp_refresh.csv
python phin_stealth_scraper.py --letters D-F --stale-days 7 --out temp_refresh.csv
python phin_stealth_scraper.py --letters G-I --stale-days 7 --out temp_refresh.csv

# Then export all at once
python phin_stealth_scraper.py --export-cache-only --out consultants.csv
```

## ⚠️ **Important Notes**

### **Cache Directory**
- **NEVER DELETE** `cache_phin/` - it's your data source
- **Backup regularly** if you need to preserve data
- **Don't modify** cached files manually

### **Output Files**
- **Always overwritten** during export (no duplicates)
- **Clean generation** from cache each time
- **Manifest tracking** for export history

### **Network Usage**
- **Export mode**: 0 network requests (100% offline)
- **Update mode**: Respectful API calls with delays
- **Resume capability**: Skip already cached data

## 🐛 **Troubleshooting**

### **Common Issues**

1. **Rate Limiting**: Increase delays with `--delay-min` and `--delay-max`
2. **Cache Corruption**: Use `--refresh` to rebuild cache
3. **Export Errors**: Check file permissions and disk space
4. **Memory Issues**: Use `--max-profiles` to limit processing

### **Debug Commands**

```bash
# Test export with small subset
python phin_stealth_scraper.py --export-cache-only --out test.csv --max-profiles 10

# Check cache contents
ls cache_phin/profiles/ | wc -l  # Count cached profiles

# Verify export files
head -5 consultants.csv  # Check CSV structure
```

## 📈 **Performance & Best Practices**

### **Recommended Workflow**
1. **Start small**: Test with `--max-profiles 100`
2. **Update regularly**: Use `--stale-days 30` for monthly updates
3. **Export when needed**: Use `--export-cache-only` for data generation
4. **Monitor progress**: Watch console output for issues
5. **Respect limits**: Don't decrease delays below 1.2 seconds

### **Resource Usage**
- **Memory**: Processes profiles incrementally
- **Disk**: Efficient JSON storage with compression
- **Network**: Minimal API calls through smart caching
- **CPU**: Optimized data processing

## 🔮 **Future Enhancements**

- **Incremental exports**: Export only changed profiles
- **Database integration**: Direct database exports
- **Scheduled updates**: Automated cache refresh
- **Data validation**: Profile data quality checks
- **Export formats**: Additional output formats (XML, Parquet)

## 📄 **License**

This project is for educational and research purposes. Please respect the PHIN API terms of service and implement appropriate rate limiting.

## 🤝 **Contributing**

Feel free to submit issues and enhancement requests! The annual refresh workflow makes this tool perfect for long-term data collection projects.
