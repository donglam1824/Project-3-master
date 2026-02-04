"""
Database Migration Scripts
Migrate data từ CSV/JSON sang PostgreSQL và TimescaleDB
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import json
import os
from typing import List, Dict
from datetime import datetime
import logging
from tqdm import tqdm

from database.connection import db_manager
from database.repository import (
    shop_repo, device_repo, product_repo, 
    price_history_repo
)
from database.models import Shop, Device, Product

logger = logging.getLogger(__name__)


class DataMigration:
    # Main migration class
    
    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.stats = {
            'shops': {'success': 0, 'failed': 0},
            'devices': {'success': 0, 'failed': 0},
            'products': {'success': 0, 'failed': 0},
            'price_history': {'success': 0, 'failed': 0},
        }
    
    def initialize_databases(self):
        # Initialize all database connections and create tables
        logger.info("Initializing databases...")
        
        # Initialize connections
        db_manager.initialize_all()
        
        # Create tables
        db_manager.create_all_tables()
        
        logger.info("Databases initialized successfully")
    
    def migrate_shops(self):
        # Migrate shops từ CSV
        logger.info("Migrating shops...")
        
        shops_file = self.data_dir / "shops" / "shopee_shops.csv"
        
        if not shops_file.exists():
            logger.warning(f"Shops file not found: {shops_file}")
            return
        
        try:
            df = pd.read_csv(shops_file, encoding='utf-8')
            logger.info(f"Found {len(df)} shops to migrate")
            
            shops_data = []
            for _, row in tqdm(df.iterrows(), total=len(df), desc="Processing shops"):
                try:
                    shop_data = {
                        'shop_id': str(row.get('shop_id', '')),
                        'name': str(row.get('name', 'Unknown')),
                        'shop_location': str(row.get('shop_location', '')) if pd.notna(row.get('shop_location')) else None,
                        'rating_star': float(row.get('rating_star', 0)) if pd.notna(row.get('rating_star')) else None,
                        'response_rate': float(row.get('response_rate', 0)) if pd.notna(row.get('response_rate')) else None,
                        'response_time': int(row.get('response_time', 0)) if pd.notna(row.get('response_time')) else None,
                        'follower_count': int(row.get('follower_count', 0)) if pd.notna(row.get('follower_count')) else 0,
                        'is_official': bool(row.get('is_official', False)),
                        'is_verified': bool(row.get('is_verified', False)),
                        'is_shopee_verified': bool(row.get('is_shopee_verified', False)),
                        'item_count': int(row.get('item_count', 0)) if pd.notna(row.get('item_count')) else 0,
                    }
                    shops_data.append(shop_data)
                    self.stats['shops']['success'] += 1
                    
                except Exception as e:
                    logger.error(f"Error processing shop row: {e}")
                    self.stats['shops']['failed'] += 1
            
            # Bulk upsert
            if shops_data:
                count = shop_repo.bulk_upsert(shops_data)
                logger.info(f"Migrated {count} shops successfully")
        
        except Exception as e:
            logger.error(f"Error migrating shops: {e}")
    
    def migrate_devices(self):
        # Migrate devices từ CSV
        logger.info("Migrating devices...")
        
        devices_file = self.data_dir / "devices" / "devices_detail.csv"
        
        if not devices_file.exists():
            logger.warning(f"Devices file not found: {devices_file}")
            return
        
        try:
            df = pd.read_csv(devices_file, encoding='utf-8')
            logger.info(f"Found {len(df)} devices to migrate")
            
            devices_data = []
            for _, row in tqdm(df.iterrows(), total=len(df), desc="Processing devices"):
                try:
                    # Handle device_name vs name
                    device_name = row.get('device_name') or row.get('name')
                    if pd.isna(device_name):
                        device_name = 'Unknown'
                    
                    # Extract brand from device_name if not available
                    brand = row.get('brand')
                    if pd.isna(brand) and device_name != 'Unknown':
                        # Try to extract brand from first word
                        brand = device_name.split()[0] if device_name else None
                    
                    device_data = {
                        'key': str(row.get('key', '')),
                        'name': str(device_name),
                        'brand': str(brand) if pd.notna(brand) else None,
                        'url': str(row.get('url', '')) if pd.notna(row.get('url')) else None,
                        'announced': str(row.get('announced', row.get('release_date', ''))) if pd.notna(row.get('announced', row.get('release_date'))) else None,
                        'status': str(row.get('status', '')) if pd.notna(row.get('status')) else None,
                        'dimensions': str(row.get('dimensions', row.get('body', ''))) if pd.notna(row.get('dimensions', row.get('body'))) else None,
                        'weight': str(row.get('weight', '')) if pd.notna(row.get('weight')) else None,
                        'build': str(row.get('build', '')) if pd.notna(row.get('build')) else None,
                        'sim': str(row.get('sim', '')) if pd.notna(row.get('sim')) else None,
                        'display_type': str(row.get('display_type', '')) if pd.notna(row.get('display_type')) else None,
                        'display_size': str(row.get('display_size', '')) if pd.notna(row.get('display_size')) else None,
                        'display_resolution': str(row.get('display_resolution', row.get('display_res', ''))) if pd.notna(row.get('display_resolution', row.get('display_res'))) else None,
                        'os': str(row.get('os', row.get('os_type', ''))) if pd.notna(row.get('os', row.get('os_type'))) else None,
                        'chipset': str(row.get('chipset', '')) if pd.notna(row.get('chipset')) else None,
                        'cpu': str(row.get('cpu', '')) if pd.notna(row.get('cpu')) else None,
                        'gpu': str(row.get('gpu', '')) if pd.notna(row.get('gpu')) else None,
                        'card_slot': str(row.get('card_slot', '')) if pd.notna(row.get('card_slot')) else None,
                        'internal': str(row.get('internal', row.get('storage', ''))) if pd.notna(row.get('internal', row.get('storage'))) else None,
                        'main_camera': str(row.get('main_camera', row.get('camera', ''))) if pd.notna(row.get('main_camera', row.get('camera'))) else None,
                        'selfie_camera': str(row.get('selfie_camera', '')) if pd.notna(row.get('selfie_camera')) else None,
                        'battery_type': str(row.get('battery_type', row.get('battery', ''))) if pd.notna(row.get('battery_type', row.get('battery'))) else None,
                        'colors': str(row.get('colors', '')) if pd.notna(row.get('colors')) else None,
                    }
                    
                    # Store full specs as JSON if available
                    specs_columns = [col for col in df.columns if col not in device_data.keys()]
                    if specs_columns:
                        specs_json = {col: row.get(col) for col in specs_columns if pd.notna(row.get(col))}
                        device_data['specs_json'] = specs_json
                    
                    devices_data.append(device_data)
                    self.stats['devices']['success'] += 1
                    
                except Exception as e:
                    logger.error(f"Error processing device row: {e}")
                    self.stats['devices']['failed'] += 1
            
            # Bulk upsert
            if devices_data:
                count = device_repo.bulk_upsert(devices_data)
                logger.info(f"Migrated {count} devices successfully")
        
        except Exception as e:
            logger.error(f"Error migrating devices: {e}")
    
    def migrate_products(self):
        # Migrate products từ CSV files
        logger.info("Migrating products...")
        
        products_dir = self.data_dir / "products"
        processed_dir = self.data_dir / "processed"
        
        # Try different product files
        product_files = []
        if processed_dir.exists():
            product_files.extend(processed_dir.glob("processed_products*.csv"))
            product_files.extend(processed_dir.glob("unique_products*.csv"))
        
        if products_dir.exists():
            product_files.extend(products_dir.glob("shopee_products*.csv"))
        
        if not product_files:
            logger.warning("No product files found")
            return
        
        for file in product_files:
            logger.info(f"Processing file: {file}")
            try:
                df = pd.read_csv(file, encoding='utf-8')
                logger.info(f"Found {len(df)} products in {file.name}")
                
                products_data = []
                for _, row in tqdm(df.iterrows(), total=len(df), desc=f"Processing {file.name}"):
                    try:
                        # Map CSV columns to database fields (support multiple formats)
                        # Try product_name first, then Tên sản phẩm, then name
                        product_name = row.get('product_name') or row.get('Tên sản phẩm') or row.get('Tên') or row.get('name')
                        if pd.isna(product_name):
                            product_name = 'Unknown'
                        
                        # Try product_id first, then ID
                        prod_id = row.get('product_id') or row.get('ID')
                        if pd.isna(prod_id):
                            continue  # Skip if no ID
                        
                        product_data = {
                            'product_id': str(prod_id),
                            'name': str(product_name),
                            'brand': str(row.get('Brand', row.get('brand', ''))) if pd.notna(row.get('Brand', row.get('brand'))) else None,
                            'price': float(row.get('Giá', row.get('price', 0))) if pd.notna(row.get('Giá', row.get('price'))) else 0,
                            'original_price': float(row.get('Giá gốc', row.get('original_price', 0))) if pd.notna(row.get('Giá gốc', row.get('original_price'))) else None,
                            'discount': float(row.get('Giảm giá', row.get('discount', 0))) if pd.notna(row.get('Giảm giá', row.get('discount'))) else 0,
                            'stock': int(row.get('Kho', row.get('stock', 0))) if pd.notna(row.get('Kho', row.get('stock'))) else 0,
                            'sold': int(row.get('Đã bán', row.get('sold', 0))) if pd.notna(row.get('Đá bán', row.get('sold'))) else 0,
                            'view_count': int(row.get('view_count', 0)) if pd.notna(row.get('view_count')) else 0,
                            'liked_count': int(row.get('Lượt thích', row.get('liked_count', 0))) if pd.notna(row.get('Lượt thích', row.get('liked_count'))) else 0,
                            'rating_star': float(row.get('Đánh giá', row.get('rating_star', 0))) if pd.notna(row.get('Đánh giá', row.get('rating_star'))) else None,
                            'rating_count_total': int(row.get('Số đánh giá', row.get('rating_count', 0))) if pd.notna(row.get('Số đánh giá', row.get('rating_count'))) else 0,
                            'device_key': str(row.get('matched_key', row.get('device_key', ''))) if pd.notna(row.get('matched_key', row.get('device_key'))) else None,
                            'url': str(row.get('URL', row.get('url', ''))) if pd.notna(row.get('URL', row.get('url'))) else None,
                        }
                        
                        # Handle shop ID mapping (need to look up in database)
                        shop_id_str = str(row.get('Shop ID', row.get('shop_id', '')))
                        if shop_id_str and shop_id_str != 'nan':
                            shop_db_id = shop_repo.get_id_by_shop_id(shop_id_str)
                            if shop_db_id:
                                product_data['shop_id_fk'] = shop_db_id
                        
                        # Handle device key mapping (check matched_key first, then device_key)
                        device_key = product_data.get('device_key')
                        if device_key:
                            device_db_id = device_repo.get_id_by_key(device_key)
                            if device_db_id:
                                product_data['device_id_fk'] = device_db_id
                        
                        # Store match confidence and method if available
                        if pd.notna(row.get('match_confidence')):
                            product_data['match_confidence'] = float(row.get('match_confidence'))
                        if pd.notna(row.get('match_method')):
                            product_data['match_method'] = str(row.get('match_method'))
                        
                        products_data.append(product_data)
                        self.stats['products']['success'] += 1
                        
                    except Exception as e:
                        logger.error(f"Error processing product row: {e}")
                        self.stats['products']['failed'] += 1
                
                # Bulk upsert in batches
                batch_size = 1000
                for i in range(0, len(products_data), batch_size):
                    batch = products_data[i:i+batch_size]
                    count = product_repo.bulk_upsert(batch)
                    logger.info(f"Migrated batch {i//batch_size + 1}: {count} products")
            
            except Exception as e:
                logger.error(f"Error processing file {file}: {e}")
    
    def migrate_price_history(self):
        # Migrate price history từ JSON files
        logger.info("Migrating price history...")
        
        price_history_dir = self.data_dir / "price_history"
        
        if not price_history_dir.exists():
            logger.warning(f"Price history directory not found: {price_history_dir}")
            return
        
        json_files = list(price_history_dir.glob("price_history_*.json"))
        logger.info(f"Found {len(json_files)} price history files")
        
        for json_file in tqdm(json_files, desc="Processing price history files"):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # Extract product_id and shop_id from filename
                # Format: price_history_{shop_id}_{product_id}.json
                filename_parts = json_file.stem.replace('price_history_', '').split('_')
                if len(filename_parts) >= 2:
                    shop_id = filename_parts[0]
                    product_id = filename_parts[1]
                else:
                    logger.warning(f"Cannot parse filename: {json_file.name}")
                    continue
                
                # Process price history data
                price_points = []
                if isinstance(data, dict) and 'data' in data and isinstance(data['data'], dict):
                    history = data['data'].get('history', {})
                    prices = history.get('prices', [])
                    timestamps = history.get('timestamps', [])
                    
                    # Ensure prices and timestamps have same length
                    if len(prices) == len(timestamps):
                        for price, timestamp_ms in zip(prices, timestamps):
                            try:
                                price_point = {
                                    'product_id': product_id,
                                    'shop_id': shop_id,
                                    'price': float(price) if price else 0,
                                    'timestamp': datetime.fromtimestamp(timestamp_ms / 1000),  # Convert ms to seconds
                                    'stock': None,
                                    'sold': None,
                                    'source': 'shopee'
                                }
                                price_points.append(price_point)
                                
                            except Exception as e:
                                logger.error(f"Error processing price point: {e}")
                    else:
                        logger.warning(f"Mismatched prices ({len(prices)}) and timestamps ({len(timestamps)}) in {json_file.name}")
                
                # Bulk insert
                if price_points:
                    count = price_history_repo.bulk_insert(price_points)
                    self.stats['price_history']['success'] += count
                    logger.debug(f"Inserted {count} price points from {json_file.name}")
            
            except Exception as e:
                logger.error(f"Error processing file {json_file}: {e}")
                self.stats['price_history']['failed'] += 1
        
        logger.info(f"Migrated {self.stats['price_history']['success']} price history records")
    
    def run_full_migration(self):

        logger.info("Starting full database migration")
        
        start_time = datetime.now()
        
        try:
            # 1. Initialize databases
            self.initialize_databases()
            
            # 2. Migrate in order (dependencies matter)
            self.migrate_shops()
            self.migrate_devices()
            self.migrate_products()
            self.migrate_price_history()
            
            # 3. Print statistics
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            logger.info("Migration completed!")
            logger.info(f"Duration: {duration:.2f} seconds")
            logger.info("Statistics:")
            for entity, stats in self.stats.items():
                logger.info(f"  {entity.capitalize()}: {stats['success']} success, {stats['failed']} failed")
        
        except Exception as e:
            logger.error(f"Migration failed: {e}")
            raise


def main():
    """Main entry point"""
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run migration
    migration = DataMigration(data_dir="data")
    migration.run_full_migration()


if __name__ == "__main__":
    main()
