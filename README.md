### A. Cài Đặt và Chạy Hệ Thống

#### A.1. Requirements
- Python 3.8+
- PostgreSQL 13+
- Redis 6+

#### A.2. Installation Steps

**1. Clone repository và cài đặt dependencies:**
- Clone project từ Git
- Install requirements: `pip install -r requirements.txt`

**2. Setup database:**
- Start PostgreSQL và Redis (Docker hoặc local)
- Run database migrations

**3. Load và process data:**
- Chạy data processing scripts
- Train ML models

**4. Run applications:**
- Dashboard: Streamlit

### B. File Structure

**Main files:**
- `dashboard.py` - Streamlit dashboard  
- `ml_models.py` - ML models
- `data_processing.py` - Data processing
- `model_training_pipeline.py` - Training pipeline

**Directories:**
- `database/` - Database layer (models, repository, connection, cache)
- `libs/` - Core libraries (crawlers, matching, features)
- `data/` - Data storage (products, devices, price_history, processed)
- `models/` - Trained ML models
- `outputs/` - Results and reports
- `docs/` - Documentation
- `scripts/` - Utility scripts

### C. Environment Variables

**Database:**
- DATABASE_URL - PostgreSQL connection string
- REDIS_URL - Redis connection string

**API:**
- API_HOST, API_PORT - Server configuration

**Paths:**
- MODEL_DIR - Trained models location
- OUTPUT_DIR - Results output  
- DATA_DIR - Data storage
- PRICE_HISTORY_DIR - Price history data

### D. References

**Libraries:**
- scikit-learn: https://scikit-learn.org
- Streamlit: https://streamlit.io
- FastAPI: https://fastapi.tiangolo.com
- TimescaleDB: https://www.timescale.com

**Data Sources:**
- Shopee: https://shopee.vn
- GSMArena: https://www.gsmarena.com
