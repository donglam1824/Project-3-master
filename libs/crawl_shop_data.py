import pandas as pd
import os
from pathlib import Path
from datetime import datetime
from libs.shopee_api_crawler import ShopeeAPICrawler

SHOPS_FILE = 'data/shops/shopee_shops.csv'

def load_all_products():
    """Load tất cả file products từ folder data/products"""
    products_dir = Path('data/products')
    all_products = []
    
    for csv_file in products_dir.glob('shopee_products*.csv'):
        print(f"Loading: {csv_file.name}")
        df = pd.read_csv(csv_file, encoding='utf-8')
        all_products.append(df)
    
    if all_products:
        return pd.concat(all_products, ignore_index=True)
    return pd.DataFrame()

def load_existing_shops():
    """Load danh sách shop đã có từ file shopee_shops.csv"""
    if os.path.exists(SHOPS_FILE):
        df = pd.read_csv(SHOPS_FILE, encoding='utf-8')
        print(f"Loaded {len(df)} existing shops from {SHOPS_FILE}")
        return df
    print(f"No existing shops file found at {SHOPS_FILE}")
    return pd.DataFrame()

def get_list_shop(data):
    """Lấy danh sách unique shop IDs từ products"""
    # Lọc bỏ giá trị rỗng và NaN
    shop_ids = data['Shop ID'].dropna()
    shop_ids = shop_ids[shop_ids != '']
    return shop_ids.unique().tolist()

def get_shop_data_api(shop_id):
    """
    Get shop data using Shopee API endpoints.
    Much faster and more reliable than Selenium crawling.
    """
    print(f"Fetching data for shop ID: {shop_id} using API...")
    
    with ShopeeAPICrawler() as crawler:
        shop_data = crawler.get_shop_detail_info(shop_id)
        
        if shop_data:
            print("Successfully fetched shop data via API!")
            return shop_data
        else:
            print("Failed to fetch shop data via API")
            return None
        
def save_shop_data(new_shops, existing_df):
    """
    Gộp shops mới với shops đã có và lưu vào file duy nhất.
    """
    if not new_shops:
        print("No new shops to save.")
        return False
    
    try:
        new_df = pd.DataFrame(new_shops)
        
        # Gộp với dữ liệu cũ (nếu có)
        if not existing_df.empty:
            combined_df = pd.concat([existing_df, new_df], ignore_index=True)
            # Loại bỏ trùng lặp theo shop_id
            combined_df = combined_df.drop_duplicates(subset=['shop_id'], keep='last')
        else:
            combined_df = new_df
        
        # Tạo thư mục nếu chưa có
        os.makedirs(os.path.dirname(SHOPS_FILE), exist_ok=True)
        
        combined_df.to_csv(SHOPS_FILE, index=False, encoding='utf-8-sig')
        print(f"✅ Shop data saved to: {SHOPS_FILE} (Total: {len(combined_df)} shops)")
        return True
    except Exception as e:
        print(f"Error saving shop data to CSV: {e}")
        return False

def main():
    # Load tất cả products
    data = load_all_products()
    if data.empty:
        print("Không tìm thấy file products!")
        return
    
    # Lấy danh sách shop IDs từ products
    all_shop_ids = get_list_shop(data)
    print(f"Found {len(all_shop_ids)} unique shops in products")
    
    # Load shops đã có
    existing_df = load_existing_shops()
    existing_shop_ids = set()
    if not existing_df.empty:
        existing_shop_ids = set(existing_df['shop_id'].astype(int).tolist())
    
    # Lọc chỉ lấy shops chưa có
    new_shop_ids = [int(sid) for sid in all_shop_ids if int(sid) not in existing_shop_ids]
    print(f"New shops to crawl: {len(new_shop_ids)}")
    
    if not new_shop_ids:
        print("All shops already exist in database. Nothing to crawl.")
        return
    
    # Crawl từng shop mới
    new_shop_data = []
    for idx, shop_id in enumerate(new_shop_ids, 1):
        print(f"\n[{idx}/{len(new_shop_ids)}] Processing shop: {shop_id}")
        
        shop_data = get_shop_data_api(shop_id)
        
        if shop_data:
            new_shop_data.append(shop_data)
            
            # Lưu sau mỗi 10 shops để tránh mất dữ liệu
            if len(new_shop_data) % 10 == 0:
                save_shop_data(new_shop_data, existing_df)
                # Cập nhật existing_df với dữ liệu mới
                existing_df = load_existing_shops()
                new_shop_data = []
        
        # Delay giữa các shop
        if idx < len(new_shop_ids):
            import time
            import random
            delay = random.uniform(2, 4)
            print(f"Waiting {delay:.1f}s before next shop...")
            time.sleep(delay)
    
    # Lưu các shops còn lại
    if new_shop_data:
        save_shop_data(new_shop_data, existing_df)
    
    print(f"\nDone! Crawled {len(new_shop_ids)} new shops.")

if __name__ == "__main__":
    main()



