# Configuration System - Quick Reference

## ✅ Configuration is Working!

Your FDA Aggregation Engine now has a robust, flexible configuration system.

## 🎯 How It Works

### Configuration Priority (High → Low)

```
1. Environment Variables (.env files)
   ↓ overrides
2. YAML Configuration Files (config/*.yaml)
   ↓ overrides  
3. Code Defaults (Pydantic models)
```

## 📁 Configuration Files

### YAML Files (Main Configuration)
```
config/
├── development.yaml    ← Development settings
└── production.yaml     ← Production settings
```

### Environment Files (Optional Overrides)
```
.env.example           ← Template (commit to git)
.env.development       ← Dev overrides (commit to git)
.env.production        ← Prod overrides (careful with secrets!)
.env                   ← Local overrides (NOT in git)
.env.local             ← Machine-specific (NOT in git)
```

## 🚀 Usage Examples

### 1. Default Configuration (Uses development.yaml)
```bash
uv run fda-engine info
uv run fda-engine process data/raw/
```

### 2. Specific Environment
```bash
# Uses config/production.yaml + .env.production
uv run fda-engine --env production process data/raw/

# Uses config/development.yaml + .env.development  
uv run fda-engine --env development process data/raw/
```

### 3. Custom YAML File
```bash
uv run fda-engine --config my-config.yaml process data/raw/
```

### 4. Environment Variables Only
```bash
# Set variables
export FDA_ENGINE_STORAGE__PARQUET_PATH=/custom/path
export FDA_ENGINE_PROCESSING__BATCH_SIZE=50000

# Run
uv run fda-engine process data/raw/
```

### 5. Mix Everything (Maximum Flexibility)
```bash
# Priority: .env > production.yaml > defaults
uv run fda-engine --env production process data/raw/
```

## 🔧 Configuration Validation

### Check Current Configuration
```bash
# View summary
uv run fda-engine info

# Detailed validation
uv run python scripts/validate_config.py
```

### Example Output
```
✓ Loaded environment file: .env.development
✓ Loaded YAML config: config/development.yaml

FDA Aggregation Engine Configuration
┌────────────────┬──────────────┐
│ Environment    │ development  │
│ Batch Size     │ 10000        │
│ DuckDB Memory  │ 4GB          │
└────────────────┴──────────────┘
```

## 📝 Editing Configuration

### Edit YAML Config
```bash
# Development
vim config/development.yaml

# Production  
vim config/production.yaml
```

### Create Local Overrides
```bash
# Copy example
cp .env.example .env

# Edit
vim .env

# Add your overrides
FDA_ENGINE_PROCESSING__BATCH_SIZE=20000
FDA_ENGINE_DUCKDB__MEMORY_LIMIT=8GB
```

## 🔑 Environment Variable Naming

Convert YAML paths to environment variables:

```yaml
# YAML
storage:
  parquet_path: data/parquet
processing:
  batch_size: 10000

# Environment Variables
FDA_ENGINE_STORAGE__PARQUET_PATH=data/parquet
FDA_ENGINE_PROCESSING__BATCH_SIZE=10000
```

**Rules:**
- Prefix: `FDA_ENGINE_`
- Nested keys: Use `__` (double underscore)
- All UPPERCASE

## 📖 Complete Documentation

- **[docs/CONFIGURATION.md](docs/CONFIGURATION.md)** - Full configuration guide
- **[config/development.yaml](config/development.yaml)** - Dev config example
- **[config/production.yaml](config/production.yaml)** - Prod config example
- **[.env.example](.env.example)** - All environment variables

## ✨ Key Features

✅ **Layered Configuration** - Override at any level  
✅ **Type Validation** - Pydantic ensures correct types  
✅ **Auto-loading** - Detects .env files automatically  
✅ **Environment-aware** - Different configs per environment  
✅ **Validation** - Built-in config validation  
✅ **Documentation** - Every setting documented  

## 🎓 Best Practices

### Development
- ✅ Use `config/development.yaml` for base settings
- ✅ Use `.env` for local overrides (not committed)
- ✅ Set `log_format: console` for readable output

### Production
- ✅ Use `config/production.yaml` for base settings
- ✅ Use environment variables for secrets
- ✅ Use `.env.production` for deployment-specific values
- ⚠️ Never commit secrets to git

### Testing
```bash
# Validate config loads correctly
uv run python scripts/validate_config.py

# Check what config is used
uv run fda-engine info

# Test with different environments
uv run fda-engine --env development info
uv run fda-engine --env production info
```

## 🆘 Troubleshooting

### Config not loading?
```bash
# Check files exist
ls -la config/
ls -la .env*

# Validate YAML syntax
python -c "import yaml; yaml.safe_load(open('config/development.yaml'))"

# Check environment variables
env | grep FDA_ENGINE
```

### Wrong values?
```bash
# See what's loaded
uv run python scripts/validate_config.py

# Check priority
# Remember: .env > YAML > defaults
```

### Environment variables not working?
```bash
# Ensure correct naming
# ✅ Correct: FDA_ENGINE_STORAGE__PARQUET_PATH
# ❌ Wrong:   FDA_ENGINE_STORAGE.PARQUET_PATH

# Load .env manually to test
export $(cat .env | xargs)
```

---

**🎉 Your configuration system is production-ready!**
