"""
Database __init__.py
Export các classes và functions chính
"""

from database.config import DatabaseConfig, config
from database.connection import (
    DatabaseManager, 
    db_manager,
    get_postgres_session,
    get_timescale_session,
    get_redis,
    get_chroma_collection
)
from database.models import (
    Base as PostgresBase,
    Shop,
    Device,
    Product,
    User,
    SearchHistory
)
from database.timescale_models import (
    Base as TimescaleBase,
    PriceHistory,
    PriceStatistics
)
from database.cache import (
    RedisCache,
    cache,
    cached,
    invalidate_cache,
    ProductCache,
    SearchCache,
    SessionCache
)
from database.repository import (
    shop_repo,
    device_repo,
    product_repo,
    price_history_repo,
    user_repo,
    search_history_repo
)

__all__ = [
    # Config
    'DatabaseConfig',
    'config',
    
    # Connection
    'DatabaseManager',
    'db_manager',
    'get_postgres_session',
    'get_timescale_session',
    'get_redis',
    'get_chroma_collection',
    
    # Models
    'PostgresBase',
    'TimescaleBase',
    'Shop',
    'Device',
    'Product',
    'User',
    'SearchHistory',
    'PriceHistory',
    'PriceStatistics',
    
    # Cache
    'RedisCache',
    'cache',
    'cached',
    'invalidate_cache',
    'ProductCache',
    'SearchCache',
    'SessionCache',
    
    # Repository
    'shop_repo',
    'device_repo',
    'product_repo',
    'price_history_repo',
    'user_repo',
    'search_history_repo',
]
