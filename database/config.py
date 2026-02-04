import os
from typing import Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class DatabaseConfig:
    """Configuration cho tất cả database connections"""
    
    # PostgreSQL Configuration
    POSTGRES_HOST = os.getenv('POSTGRES_HOST', 'localhost')
    POSTGRES_PORT = int(os.getenv('POSTGRES_PORT', 5432))
    POSTGRES_DB = os.getenv('POSTGRES_DB', 'phone_recommendation')
    POSTGRES_USER = os.getenv('POSTGRES_USER', 'postgres')
    POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD', '')
    
    @classmethod
    def get_postgres_url(cls) -> str:
        """Get PostgreSQL connection URL"""
        return f"postgresql://{cls.POSTGRES_USER}:{cls.POSTGRES_PASSWORD}@{cls.POSTGRES_HOST}:{cls.POSTGRES_PORT}/{cls.POSTGRES_DB}"
    
    # TimescaleDB Configuration (có thể dùng chung với PostgreSQL)
    TIMESCALE_HOST = os.getenv('TIMESCALE_HOST', os.getenv('POSTGRES_HOST', 'localhost'))
    TIMESCALE_PORT = int(os.getenv('TIMESCALE_PORT', os.getenv('POSTGRES_PORT', 5432)))
    TIMESCALE_DB = os.getenv('TIMESCALE_DB', 'phone_timeseries')
    TIMESCALE_USER = os.getenv('TIMESCALE_USER', os.getenv('POSTGRES_USER', 'postgres'))
    TIMESCALE_PASSWORD = os.getenv('TIMESCALE_PASSWORD', os.getenv('POSTGRES_PASSWORD', ''))
    
    @classmethod
    def get_timescale_url(cls) -> str:
        """Get TimescaleDB connection URL"""
        return f"postgresql://{cls.TIMESCALE_USER}:{cls.TIMESCALE_PASSWORD}@{cls.TIMESCALE_HOST}:{cls.TIMESCALE_PORT}/{cls.TIMESCALE_DB}"
    
    # Redis Configuration
    REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
    REDIS_PORT = int(os.getenv('REDIS_PORT', 6379))
    REDIS_DB = int(os.getenv('REDIS_DB', 0))
    REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', None)
    REDIS_DECODE_RESPONSES = True
    
    # Redis TTL settings (seconds)
    CACHE_TTL_SHORT = 300      # 5 minutes - for frequently changing data
    CACHE_TTL_MEDIUM = 3600    # 1 hour - for moderately stable data
    CACHE_TTL_LONG = 86400     # 24 hours - for stable data
    CACHE_TTL_SESSION = 7200   # 2 hours - for user sessions
    
    @classmethod
    def get_redis_url(cls) -> str:
        """Get Redis connection URL"""
        if cls.REDIS_PASSWORD:
            return f"redis://:{cls.REDIS_PASSWORD}@{cls.REDIS_HOST}:{cls.REDIS_PORT}/{cls.REDIS_DB}"
        return f"redis://{cls.REDIS_HOST}:{cls.REDIS_PORT}/{cls.REDIS_DB}"
    
    # ChromaDB Configuration
    CHROMA_HOST = os.getenv('CHROMA_HOST', 'localhost')
    CHROMA_PORT = int(os.getenv('CHROMA_PORT', 8000))
    CHROMA_PERSIST_DIR = os.getenv('CHROMA_PERSIST_DIR', './data/chroma_db')
    CHROMA_COLLECTION_NAME = os.getenv('CHROMA_COLLECTION_NAME', 'phone_embeddings')
    
    # Connection Pool Settings
    POOL_SIZE = int(os.getenv('DB_POOL_SIZE', 10))
    MAX_OVERFLOW = int(os.getenv('DB_MAX_OVERFLOW', 20))
    POOL_TIMEOUT = int(os.getenv('DB_POOL_TIMEOUT', 30))
    POOL_RECYCLE = int(os.getenv('DB_POOL_RECYCLE', 3600))
    
    # Query Settings
    QUERY_TIMEOUT = int(os.getenv('QUERY_TIMEOUT', 30))
    
    # Feature Flags
    USE_REDIS_CACHE = os.getenv('USE_REDIS_CACHE', 'true').lower() == 'true'
    USE_QUERY_CACHE = os.getenv('USE_QUERY_CACHE', 'true').lower() == 'true'
    DEBUG_SQL = os.getenv('DEBUG_SQL', 'false').lower() == 'true'


# Export for easy import
config = DatabaseConfig()
