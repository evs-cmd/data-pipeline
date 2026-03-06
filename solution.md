# Credit Rating Data Pipeline — Solution

## Overview

A containerised data pipeline that ingests corporate credit rating data from Excel (`.xlsm`) files, validates and transforms the data, loads it into a PostgreSQL data warehouse, and exposes it through a RESTful API.

**Key capabilities:**
- Extracts data from non-standard MASTER sheets in Excel files
- Validates rating scores, industry weights, required fields, and business rules
- Tracks every submission with version control and temporal history (SCD Type 2)
- Prevents duplicate processing via SHA-256 file hashing (idempotent)
- Exposes data via a FastAPI application behind an Nginx reverse proxy
- Fully containerised — one command to start everything

---


---

## Technology Stack

| Layer | Technology | Version |
|---|---|---|
| API Framework | FastAPI | 0.128.0 |
| ASGI Server | Uvicorn | 0.39.0 |
| ORM | SQLAlchemy | 2.0.46 |
| Data Validation | Pydantic | 2.12.5 |
| Database | PostgreSQL | 15 |
| DB Adapter | psycopg2-binary | 2.9.11 |
| Excel Parsing | openpyxl | 3.1.2 |
| DB Migrations | Alembic | 1.13.1 |
| Reverse Proxy | Nginx | 1.25-alpine |
| Container Runtime | Docker / Docker Compose | 3.8 spec |
| Python Runtime | Python | 3.11-slim |

---


## API Endpoints

Base URL: `http://localhost/api`
Interactive docs: `http://localhost/docs`

### Health

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Returns `{"status": "healthy"}` |

### Companies

| Method | Path | Description |
|---|---|---|
| GET | `/companies/` | List all companies |
| GET | `/companies/{id}` | Latest snapshot for a company |
| GET | `/companies/{id}/versions` | Full version history |
| GET | `/companies/{id}/history` | All versions + all credit metrics |
| GET | `/companies/compare` | Compare multiple companies (supports `?as_of_date=`) |

**Query params for `/compare`:**
- `company_ids` (required) — comma-separated IDs e.g. `?company_ids=1,2`
- `as_of_date` (optional) — ISO datetime for point-in-time query e.g. `?as_of_date=2024-06-01T00:00:00`

### Snapshots

| Method | Path | Description |
|---|---|---|
| GET | `/snapshots/` | List snapshots with optional filters |
| GET | `/snapshots/latest` | Latest snapshot per company |
| GET | `/snapshots/{id}` | Full snapshot including credit metrics |

**Query params for `/snapshots/`:**
- `company_id`, `from_date`, `to_date`, `sector`, `country`, `currency`

### Uploads

| Method | Path | Description |
|---|---|---|
| GET | `/uploads/` | List all file uploads |
| GET | `/uploads/stats` | Aggregate statistics |
| GET | `/uploads/{id}/details` | Upload details + quality issues |
| GET | `/uploads/{id}/file` | Download original Excel file |

---

## Docker Setup

### Services

| Service | Image | Port | Role |
|---|---|---|---|
| `postgres` | postgres:15 | 5433 (host) / 5432 (internal) | Data warehouse |
| `api` | Dockerfile.api | 8000 (internal) | FastAPI application |
| `etl` | Dockerfile.api | — | One-shot ETL runner |
| `nginx` | nginx:1.25-alpine | 80 | Reverse proxy |

---

## Commands

### Start & Stop

```bash
# Start all services in the background
docker-compose up -d

# Start and stream logs
docker-compose up

# Stop all services (keeps data volume)
docker-compose down

# Stop and remove the data volume (full reset)
docker-compose down -v

# Rebuild images and start (after code changes)
docker-compose up -d --build
```

### Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f api
docker-compose logs -f etl
docker-compose logs -f postgres
docker-compose logs -f nginx
```

### ETL

```bash
# Run ETL manually (outside compose)
docker-compose run --rm etl python src/credit_rating_etl.py

# Run ETL again after adding new Excel files to ./data/
docker-compose run --rm etl python src/credit_rating_etl.py
```

### Database

```bash
# Connect to PostgreSQL
psql -h localhost -p 5433 -U pipeline -d warehouse

# Reset all tables (keep schema)
psql -h localhost -p 5433 -U pipeline -d warehouse -f scripts/clean_warehouse.sql

# Connect inside the container
docker-compose exec postgres psql -U pipeline -d warehouse
```

### Tests

```bash
# Set up virtual environment (first time)
python -m venv venv
source venv/bin/activate        # macOS/Linux
venv\Scripts\activate           # Windows

# Install dependencies
pip install -r requirements.txt

# Run all tests
pytest tests/

# Run with verbose output
pytest tests/ -v

# Run a specific test file
pytest tests/test_extraction.py
pytest tests/test_validation.py
pytest tests/test_api.py

# Run with coverage
pytest tests/ --cov=src
```

### Development

```bash
# Run API locally (without Docker, requires local Postgres)
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Run ETL locally
python src/credit_rating_etl.py

# Check service health
curl http://localhost/health
curl http://localhost/api/companies/
```

### Docker Utilities

```bash
# List running containers
docker-compose ps

# Check resource usage
docker stats

# Inspect a container
docker-compose exec api bash

# Rebuild a single service
docker-compose build api
docker-compose up -d api
```

---
