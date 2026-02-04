from sqlalchemy import Column, Integer, String, Float, DateTime, BigInteger, Index
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()


class PriceHistory(Base):
    __tablename__ = 'price_history'
    
    # Primary key composite: product_id + timestamp
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    
    product_id = Column(String(50), nullable=False, index=True)  # Shopee Item ID
    shop_id = Column(String(50), nullable=False, index=True)     # Shopee Shop ID
    
    # Price data
    price = Column(Float, nullable=False)
    original_price = Column(Float)
    discount_percent = Column(Float)
    
    # Stock & Sales
    stock = Column(Integer)
    sold = Column(Integer, default=0)
    
    # Timestamp - CRITICAL for TimescaleDB
    timestamp = Column(DateTime, nullable=False, index=True, default=datetime.utcnow)
    
    # Additional metrics (optional)
    view_count = Column(Integer)
    liked_count = Column(Integer)
    
    # Source tracking
    source = Column(String(50), default='shopee')  # shopee, manual, api, etc.
    
    # Indexes for efficient queries
    __table_args__ = (
        Index('idx_price_history_product_time', 'product_id', 'timestamp'),
        Index('idx_price_history_shop_time', 'shop_id', 'timestamp'),
        Index('idx_price_history_time', 'timestamp'),
    )
    
    def __repr__(self):
        return f"<PriceHistory(product_id={self.product_id}, price={self.price}, timestamp={self.timestamp})>"


class PriceStatistics(Base):
    __tablename__ = 'price_statistics'
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    product_id = Column(String(50), nullable=False, unique=True, index=True)
    
    # Price statistics
    current_price = Column(Float)
    min_price = Column(Float)
    max_price = Column(Float)
    avg_price = Column(Float)
    median_price = Column(Float)
    
    # Price changes
    price_change_24h = Column(Float)  # %
    price_change_7d = Column(Float)   # %
    price_change_30d = Column(Float)  # %
    
    # Volatility
    price_volatility = Column(Float)  # Standard deviation
    price_trend = Column(String(20))  # 'increasing', 'decreasing', 'stable'
    
    # Data points
    data_points_count = Column(Integer)
    first_seen = Column(DateTime)
    last_seen = Column(DateTime)
    
    # Updated timestamp
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<PriceStatistics(product_id={self.product_id}, avg_price={self.avg_price})>"


"""
TimescaleDB Setup SQL Commands
Chạy sau khi tạo tables:

-- Convert price_history to hypertable
SELECT create_hypertable('price_history', 'timestamp', 
                         chunk_time_interval => INTERVAL '7 days');

-- Create continuous aggregate for daily statistics
CREATE MATERIALIZED VIEW price_history_daily
WITH (timescaledb.continuous) AS
SELECT 
    product_id,
    time_bucket('1 day', timestamp) AS bucket,
    AVG(price) as avg_price,
    MIN(price) as min_price,
    MAX(price) as max_price,
    FIRST(price, timestamp) as open_price,
    LAST(price, timestamp) as close_price,
    COUNT(*) as data_points
FROM price_history
GROUP BY product_id, bucket;

-- Add refresh policy (automatic updates)
SELECT add_continuous_aggregate_policy('price_history_daily',
    start_offset => INTERVAL '1 month',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');

-- Create compression policy (save storage)
SELECT add_compression_policy('price_history', INTERVAL '30 days');

-- Create retention policy (auto-delete old data if needed)
-- SELECT add_retention_policy('price_history', INTERVAL '1 year');
"""
