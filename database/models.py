from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, JSON, ForeignKey, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class Shop(Base):
    __tablename__ = 'shops'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    shop_id = Column(String(50), unique=True, nullable=False, index=True)  # Shopee Shop ID
    name = Column(String(255), nullable=False)
    shop_location = Column(String(100))
    rating_star = Column(Float)
    response_rate = Column(Float)
    response_time = Column(Integer)  # seconds
    follower_count = Column(Integer)
    is_official = Column(Boolean, default=False)
    is_verified = Column(Boolean, default=False)
    is_shopee_verified = Column(Boolean, default=False)
    item_count = Column(Integer, default=0)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    products = relationship("Product", back_populates="shop")
    
    def __repr__(self):
        return f"<Shop(id={self.shop_id}, name={self.name})>"


class Device(Base):
    __tablename__ = 'devices'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False, index=True)  # GSMArena device key
    name = Column(String(255), nullable=False, index=True)
    brand = Column(String(50), index=True)
    url = Column(String(500))
    
    # Specifications
    announced = Column(String(50))
    status = Column(String(100))
    dimensions = Column(String(100))
    weight = Column(String(50))
    build = Column(String(255))
    sim = Column(String(255))
    
    # Display
    display_type = Column(String(255))
    display_size = Column(String(50))
    display_resolution = Column(String(100))
    
    # Platform
    os = Column(String(100))
    chipset = Column(String(255))
    cpu = Column(String(255))
    gpu = Column(String(255))
    
    # Memory
    card_slot = Column(String(255))
    internal = Column(String(255))
    
    # Camera
    main_camera = Column(Text)
    main_camera_features = Column(Text)
    main_camera_video = Column(String(255))
    selfie_camera = Column(Text)
    selfie_camera_features = Column(Text)
    selfie_camera_video = Column(String(255))
    
    # Sound & Comms
    loudspeaker = Column(String(50))
    audio_jack = Column(String(50))
    wlan = Column(String(255))
    bluetooth = Column(String(255))
    positioning = Column(String(255))
    nfc = Column(String(50))
    radio = Column(String(50))
    usb = Column(String(255))
    
    # Features
    sensors = Column(String(500))
    
    # Battery
    battery_type = Column(String(255))
    battery_charging = Column(String(255))
    
    # Misc
    colors = Column(String(255))
    models = Column(String(255))
    sar = Column(String(255))
    sar_eu = Column(String(255))
    price = Column(String(100))
    
    # Full specs as JSON
    specs_json = Column(JSON)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    products = relationship("Product", back_populates="device")
    
    # Indexes
    __table_args__ = (
        Index('idx_device_brand_name', 'brand', 'name'),
    )
    
    def __repr__(self):
        return f"<Device(key={self.key}, name={self.name})>"


class Product(Base):
    __tablename__ = 'products'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(String(50), nullable=False, index=True)  # Shopee Item ID
    shop_id_fk = Column(Integer, ForeignKey('shops.id'), nullable=True, index=True)
    device_id_fk = Column(Integer, ForeignKey('devices.id'), nullable=True, index=True)
    
    # Product Info
    name = Column(String(500), nullable=False)
    brand = Column(String(50), index=True)
    price = Column(Float, nullable=False)
    original_price = Column(Float)
    discount = Column(Float)
    stock = Column(Integer)
    
    # Stats
    sold = Column(Integer, default=0)
    view_count = Column(Integer, default=0)
    liked_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    
    # Rating
    rating_star = Column(Float)
    rating_count_1 = Column(Integer, default=0)
    rating_count_2 = Column(Integer, default=0)
    rating_count_3 = Column(Integer, default=0)
    rating_count_4 = Column(Integer, default=0)
    rating_count_5 = Column(Integer, default=0)
    rating_count_total = Column(Integer, default=0)
    
    # Additional Info
    description = Column(Text)
    images = Column(JSON)  # List of image URLs
    category_path = Column(String(500))
    
    # Flags
    is_official_shop = Column(Boolean, default=False)
    is_free_shipping = Column(Boolean, default=False)
    is_on_flash_sale = Column(Boolean, default=False)
    is_ads = Column(Boolean, default=False)
    
    # URL
    url = Column(String(1000))
    
    # Device Matching
    device_key = Column(String(100), index=True)  # Matched GSMArena device key
    matching_confidence = Column(Float)  # 0.0 - 1.0
    
    # Metadata
    crawled_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    shop = relationship("Shop", back_populates="products")
    device = relationship("Device", back_populates="products")
    
    # Indexes
    __table_args__ = (
        Index('idx_product_brand_price', 'brand', 'price'),
        Index('idx_product_device', 'device_key'),
        Index('idx_product_shop', 'shop_id_fk'),
    )
    
    def __repr__(self):
        return f"<Product(id={self.product_id}, name={self.name[:50]})>"


class User(Base):
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    
    # Profile
    full_name = Column(String(255))
    phone = Column(String(20))
    
    # Preferences
    preferred_brands = Column(JSON)  # List of brand names
    price_range_min = Column(Float)
    price_range_max = Column(Float)
    
    # Status
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime)
    
    # Relationships
    search_history = relationship("SearchHistory", back_populates="user")
    
    def __repr__(self):
        return f"<User(username={self.username}, email={self.email})>"


class SearchHistory(Base):
    __tablename__ = 'search_history'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    
    # Query Info
    query = Column(String(500), nullable=False)
    filters = Column(JSON)  # Stored filters: brand, price_range, etc.
    
    # Results
    results_count = Column(Integer)
    clicked_product_id = Column(String(50))
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    user = relationship("User", back_populates="search_history")
    
    def __repr__(self):
        return f"<SearchHistory(user_id={self.user_id}, query={self.query[:30]})>"
