from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy import func, and_, or_, desc, asc
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import logging

from database.models import Shop, Device, Product, User, SearchHistory
from database.timescale_models import PriceHistory, PriceStatistics
from database.connection import get_postgres_session, get_timescale_session
from database.cache import cache, cached, ProductCache, DatabaseConfig

logger = logging.getLogger(__name__)


class BaseRepository:
    
    def __init__(self, model_class, session_getter):
        self.model = model_class
        self.session_getter = session_getter
    
    def get_by_id(self, id: int) -> Optional[Any]:
        with self.session_getter() as session:
            return session.query(self.model).filter_by(id=id).first()
    
    def get_all(self, limit: int = 100, offset: int = 0) -> List[Any]:
        with self.session_getter() as session:
            return session.query(self.model).limit(limit).offset(offset).all()
    
    def create(self, **kwargs) -> Any:
        with self.session_getter() as session:
            entity = self.model(**kwargs)
            session.add(entity)
            session.commit()
            session.refresh(entity)
            return entity
    
    def update(self, id: int, **kwargs) -> Optional[Any]:
        with self.session_getter() as session:
            entity = session.query(self.model).filter_by(id=id).first()
            if entity:
                for key, value in kwargs.items():
                    setattr(entity, key, value)
                session.commit()
                session.refresh(entity)
            return entity
    
    def delete(self, id: int) -> bool:
        with self.session_getter() as session:
            entity = session.query(self.model).filter_by(id=id).first()
            if entity:
                session.delete(entity)
                session.commit()
                return True
            return False
    
    def count(self) -> int:
        with self.session_getter() as session:
            return session.query(func.count(self.model.id)).scalar()


class ShopRepository(BaseRepository):
    
    def __init__(self):
        super().__init__(Shop, get_postgres_session)
    
    def get_by_shop_id(self, shop_id: str) -> Optional[Shop]:
        with self.session_getter() as session:
            return session.query(Shop).filter_by(shop_id=shop_id).first()
    
    def get_id_by_shop_id(self, shop_id: str) -> Optional[int]:
        with self.session_getter() as session:
            shop = session.query(Shop.id).filter_by(shop_id=shop_id).first()
            return shop.id if shop else None
    
    def search_by_name(self, name: str, limit: int = 20) -> List[Shop]:
        with self.session_getter() as session:
            return session.query(Shop)\
                .filter(Shop.name.ilike(f"%{name}%"))\
                .limit(limit)\
                .all()
    
    def get_official_shops(self, limit: int = 50) -> List[Shop]:
        with self.session_getter() as session:
            return session.query(Shop)\
                .filter(Shop.is_official == True)\
                .order_by(desc(Shop.rating_star))\
                .limit(limit)\
                .all()
    
    def get_top_rated(self, limit: int = 50) -> List[Shop]:
        with self.session_getter() as session:
            return session.query(Shop)\
                .filter(Shop.rating_star.isnot(None))\
                .order_by(desc(Shop.rating_star))\
                .limit(limit)\
                .all()
    
    def bulk_upsert(self, shops_data: List[Dict]) -> int:
        count = 0
        with self.session_getter() as session:
            for shop_data in shops_data:
                shop_id = shop_data.get('shop_id')
                if not shop_id:
                    continue
                
                shop = session.query(Shop).filter_by(shop_id=shop_id).first()
                if shop:
                    # Update
                    for key, value in shop_data.items():
                        setattr(shop, key, value)
                    shop.updated_at = datetime.utcnow()
                else:
                    # Insert
                    shop = Shop(**shop_data)
                    session.add(shop)
                count += 1
            
            session.commit()
        return count


class DeviceRepository(BaseRepository):
    
    def __init__(self):
        super().__init__(Device, get_postgres_session)
    
    def get_by_key(self, key: str) -> Optional[Device]:
        with self.session_getter() as session:
            return session.query(Device).filter_by(key=key).first()
    
    def get_id_by_key(self, key: str) -> Optional[int]:
        with self.session_getter() as session:
            device = session.query(Device.id).filter_by(key=key).first()
            return device.id if device else None
    
    def search_by_name(self, name: str, limit: int = 20) -> List[Device]:
        with self.session_getter() as session:
            return session.query(Device)\
                .filter(Device.name.ilike(f"%{name}%"))\
                .limit(limit)\
                .all()
    
    def get_by_brand(self, brand: str, limit: int = 100) -> List[Device]:
        with self.session_getter() as session:
            return session.query(Device)\
                .filter(Device.brand.ilike(f"%{brand}%"))\
                .order_by(desc(Device.created_at))\
                .limit(limit)\
                .all()
    
    def search(self, query: str, brand: Optional[str] = None, limit: int = 20) -> List[Device]:
        with self.session_getter() as session:
            q = session.query(Device).filter(Device.name.ilike(f"%{query}%"))
            
            if brand:
                q = q.filter(Device.brand.ilike(f"%{brand}%"))
            
            return q.order_by(desc(Device.created_at)).limit(limit).all()
    
    def bulk_upsert(self, devices_data: List[Dict]) -> int:
        count = 0
        with self.session_getter() as session:
            for device_data in devices_data:
                key = device_data.get('key')
                if not key:
                    continue
                
                device = session.query(Device).filter_by(key=key).first()
                if device:
                    # Update
                    for k, v in device_data.items():
                        setattr(device, k, v)
                    device.updated_at = datetime.utcnow()
                else:
                    # Insert
                    device = Device(**device_data)
                    session.add(device)
                count += 1
            
            session.commit()
        return count


class ProductRepository(BaseRepository):

    def __init__(self):
        super().__init__(Product, get_postgres_session)
    
    @cached('product', ttl=DatabaseConfig.CACHE_TTL_LONG)
    def get_by_product_id(self, product_id: str) -> Optional[Product]:
        with self.session_getter() as session:
            return session.query(Product).filter_by(product_id=product_id).first()
    
    def search_products(
        self,
        query: Optional[str] = None,
        brand: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        device_key: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        order_by: str = 'sold'  # sold, price, rating_star, created_at
    ) -> Tuple[List[Product], int]:
        with self.session_getter() as session:
            q = session.query(Product)
            
            # Filters
            if query:
                q = q.filter(Product.name.ilike(f"%{query}%"))
            
            if brand:
                q = q.filter(Product.brand.ilike(f"%{brand}%"))
            
            if min_price is not None:
                q = q.filter(Product.price >= min_price)
            
            if max_price is not None:
                q = q.filter(Product.price <= max_price)
            
            if device_key:
                q = q.filter(Product.device_key == device_key)
            
            # Get total count
            total = q.count()
            
            # Order by
            if order_by == 'price':
                q = q.order_by(asc(Product.price))
            elif order_by == 'rating_star':
                q = q.order_by(desc(Product.rating_star))
            elif order_by == 'created_at':
                q = q.order_by(desc(Product.created_at))
            else:  # sold
                q = q.order_by(desc(Product.sold))
            
            # Pagination
            products = q.limit(limit).offset(offset).all()
            
            return products, total
    
    def get_bestsellers(self, limit: int = 50) -> List[Product]:
        with self.session_getter() as session:
            return session.query(Product)\
                .filter(Product.sold > 0)\
                .order_by(desc(Product.sold))\
                .limit(limit)\
                .all()
    
    def get_by_device(self, device_key: str, limit: int = 50) -> List[Product]:
        with self.session_getter() as session:
            return session.query(Product)\
                .filter(Product.device_key == device_key)\
                .order_by(desc(Product.sold))\
                .limit(limit)\
                .all()
    
    def get_by_shop(self, shop_id: int, limit: int = 50) -> List[Product]:
        with self.session_getter() as session:
            return session.query(Product)\
                .filter(Product.shop_id_fk == shop_id)\
                .order_by(desc(Product.sold))\
                .limit(limit)\
                .all()
    
    def bulk_upsert(self, products_data: List[Dict]) -> int:
        count = 0
        with self.session_getter() as session:
            for product_data in products_data:
                product_id = product_data.get('product_id')
                if not product_id:
                    continue
                
                product = session.query(Product).filter_by(product_id=product_id).first()
                if product:
                    # Update
                    for key, value in product_data.items():
                        setattr(product, key, value)
                    product.updated_at = datetime.utcnow()
                else:
                    # Insert
                    product = Product(**product_data)
                    session.add(product)
                count += 1
                
                # Invalidate cache
                ProductCache.invalidate_product(product_id)
            
            session.commit()
        return count


class PriceHistoryRepository:
    def __init__(self):
        self.session_getter = get_timescale_session
    
    def add_price_point(self, product_id: str, shop_id: str, price: float, 
                       original_price: Optional[float] = None, **kwargs) -> PriceHistory:
        """Add a price data point"""
        with self.session_getter() as session:
            price_point = PriceHistory(
                product_id=product_id,
                shop_id=shop_id,
                price=price,
                original_price=original_price,
                **kwargs
            )
            session.add(price_point)
            session.commit()
            session.refresh(price_point)
            return price_point
    
    def get_price_history(
        self,
        product_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 1000
    ) -> List[PriceHistory]:
        """Get price history for a product"""
        with self.session_getter() as session:
            q = session.query(PriceHistory).filter(PriceHistory.product_id == product_id)
            
            if start_date:
                q = q.filter(PriceHistory.timestamp >= start_date)
            
            if end_date:
                q = q.filter(PriceHistory.timestamp <= end_date)
            
            return q.order_by(asc(PriceHistory.timestamp)).limit(limit).all()
    
    def get_latest_price(self, product_id: str) -> Optional[PriceHistory]:
        """Get latest price for product"""
        with self.session_getter() as session:
            return session.query(PriceHistory)\
                .filter(PriceHistory.product_id == product_id)\
                .order_by(desc(PriceHistory.timestamp))\
                .first()
    
    def get_price_stats(
        self,
        product_id: str,
        days: int = 30
    ) -> Dict[str, Any]:
        """Get price statistics for product over time period"""
        start_date = datetime.utcnow() - timedelta(days=days)
        
        with self.session_getter() as session:
            stats = session.query(
                func.min(PriceHistory.price).label('min_price'),
                func.max(PriceHistory.price).label('max_price'),
                func.avg(PriceHistory.price).label('avg_price'),
                func.count(PriceHistory.id).label('data_points')
            ).filter(
                PriceHistory.product_id == product_id,
                PriceHistory.timestamp >= start_date
            ).first()
            
            if stats and stats.data_points > 0:
                return {
                    'min_price': float(stats.min_price),
                    'max_price': float(stats.max_price),
                    'avg_price': float(stats.avg_price),
                    'data_points': stats.data_points
                }
            return {}
    
    def bulk_insert(self, price_data: List[Dict]) -> int:
        """Bulk insert price history data"""
        with self.session_getter() as session:
            price_points = [PriceHistory(**data) for data in price_data]
            session.bulk_save_objects(price_points)
            session.commit()
            return len(price_points)


class UserRepository(BaseRepository):
    
    def __init__(self):
        super().__init__(User, get_postgres_session)
    
    def get_by_username(self, username: str) -> Optional[User]:
        """Get user by username"""
        with self.session_getter() as session:
            return session.query(User).filter_by(username=username).first()
    
    def get_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        with self.session_getter() as session:
            return session.query(User).filter_by(email=email).first()
    
    def update_last_login(self, user_id: int):
        """Update last login timestamp"""
        with self.session_getter() as session:
            user = session.query(User).filter_by(id=user_id).first()
            if user:
                user.last_login = datetime.utcnow()
                session.commit()


class SearchHistoryRepository(BaseRepository):
    
    def __init__(self):
        super().__init__(SearchHistory, get_postgres_session)
    
    def add_search(self, user_id: int, query: str, filters: Optional[Dict] = None, 
                  results_count: int = 0) -> SearchHistory:
        """Record a search"""
        with self.session_getter() as session:
            search = SearchHistory(
                user_id=user_id,
                query=query,
                filters=filters or {},
                results_count=results_count
            )
            session.add(search)
            session.commit()
            session.refresh(search)
            return search
    
    def get_user_history(self, user_id: int, limit: int = 50) -> List[SearchHistory]:

        with self.session_getter() as session:
            return session.query(SearchHistory)\
                .filter(SearchHistory.user_id == user_id)\
                .order_by(desc(SearchHistory.created_at))\
                .limit(limit)\
                .all()
    
    def get_popular_queries(self, limit: int = 20, days: int = 7) -> List[Tuple[str, int]]:
   
        start_date = datetime.utcnow() - timedelta(days=days)
        
        with self.session_getter() as session:
            results = session.query(
                SearchHistory.query,
                func.count(SearchHistory.id).label('count')
            ).filter(
                SearchHistory.created_at >= start_date
            ).group_by(
                SearchHistory.query
            ).order_by(
                desc('count')
            ).limit(limit).all()
            
            return [(r.query, r.count) for r in results]

# Repository instances
shop_repo = ShopRepository()
device_repo = DeviceRepository()
product_repo = ProductRepository()
price_history_repo = PriceHistoryRepository()
user_repo = UserRepository()
search_history_repo = SearchHistoryRepository()
