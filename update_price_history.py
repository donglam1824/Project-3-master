"""
Script để cập nhật price history từ các file products CSV
"""
import pandas as pd
import json
from pathlib import Path
from datetime import datetime
import re
from collections import defaultdict

def parse_csv_timestamp(filename):

    pattern = r'(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2})'
    match = re.search(pattern, filename)
    
    if match:
        year, month, day, hour, minute = map(int, match.groups())
        return datetime(year, month, day, hour, minute)
    
    return None


def load_price_history_json(file_path):

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except Exception as e:
        print(f"️ Lỗi đọc {file_path.name}: {e}")
        return None


def save_price_history_json(file_path, data):

    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f" Lỗi lưu {file_path.name}: {e}")
        return False


def create_price_history_structure(product_id, product_name, price, timestamp_ms, link=None, image=None):

    return {
        "success": True,
        "data": {
            "product": {
                "name": product_name or "Sản phẩm",
                "image": image,
                "currentPrice": int(price),
                "link": link
            },
            "history": {
                "prices": [int(price)],
                "timestamps": [timestamp_ms]
            }
        },
        "product_name": product_name or "Sản phẩm",
        "product_id": product_id,
        "last_updated": datetime.now().isoformat()
    }


def update_price_history_from_products(products_dir="data/products", 
                                       price_history_dir="data/price_history",
                                       max_files=None):
    
    # Cập nhật price history từ tất cả CSV files trong products

    products_path = Path(products_dir)
    price_history_path = Path(price_history_dir)
    price_history_path.mkdir(exist_ok=True)
    
    # Tìm tất cả CSV files
    csv_files = sorted(products_path.glob("shopee_products_*.csv"))
    
    if not csv_files:
        print(" Không tìm thấy file CSV nào!")
        return
    
    if max_files:
        csv_files = csv_files[:max_files]
    
    print(" CẬP NHẬT PRICE HISTORY")
    print(f" Products dir: {products_path}")
    print(f" Price history dir: {price_history_path}")
    print(f" Số file CSV: {len(csv_files)}")
    
    # Collect all price data
    price_updates = defaultdict(list)  # {product_id: [(timestamp_ms, price, product_name, link, image), ...]}
    
    total_rows = 0
    valid_products = 0
    
    print(" Đang đọc dữ liệu...")
    
    for idx, csv_file in enumerate(csv_files, 1):
        print(f"[{idx}/{len(csv_files)}] {csv_file.name}...", end=' ')
        
        # Parse timestamp từ filename
        timestamp_dt = parse_csv_timestamp(csv_file.name)
        if timestamp_dt is None:
            print("️ Không parse được timestamp")
            continue
        
        timestamp_ms = int(timestamp_dt.timestamp() * 1000)
        
        try:
            # Read CSV
            df = pd.read_csv(csv_file)
            
            # Kiểm tra columns cần thiết
            if 'ID' not in df.columns or 'Giá' not in df.columns:
                print("️ Thiếu cột ID hoặc Giá")
                continue
            
            # Filter valid rows
            df_valid = df[df['ID'].notna() & df['Giá'].notna()].copy()
            
            rows_in_file = len(df_valid)
            total_rows += rows_in_file
            
            # Collect price data
            for _, row in df_valid.iterrows():
                product_id = str(row['ID'])
                price = float(row['Giá'])
                product_name = str(row.get('Tên sản phẩm', 'Sản phẩm'))
                link = str(row.get('Link sản phẩm', None)) if pd.notna(row.get('Link sản phẩm')) else None
                image = str(row.get('Link hình ảnh', None)) if pd.notna(row.get('Link hình ảnh')) else None
                
                price_updates[product_id].append((timestamp_ms, price, product_name, link, image))
                valid_products += 1
            
            print(f" {rows_in_file} sản phẩm")
            
        except Exception as e:
            print(f" Lỗi: {e}")
            continue
    
    print(f"\n Tổng hợp:")
    print(f"  - Tổng rows: {total_rows:,}")
    print(f"  - Tổng price points: {valid_products:,}")
    print(f"  - Số sản phẩm unique: {len(price_updates):,}\n")
    
    # Update price history files
    print(" Đang cập nhật price history files...")
    
    created = 0
    updated = 0
    skipped = 0
    errors = 0
    
    for idx, (product_id, price_data) in enumerate(price_updates.items(), 1):
        if idx % 100 == 0:
            print(f"  Processed {idx}/{len(price_updates)} products...")
        
        price_history_file = price_history_path / f"price_history_{product_id}.json"
        
        # Sort by timestamp
        price_data.sort(key=lambda x: x[0])
        
        # Load existing data
        existing_data = load_price_history_json(price_history_file)
        
        if existing_data is None:
            # Create new file
            first_entry = price_data[0]
            timestamp_ms, price, product_name, link, image = first_entry
            
            new_data = create_price_history_structure(
                product_id, product_name, price, timestamp_ms, link, image
            )
            
            # Add all price points
            for timestamp_ms, price, _, _, _ in price_data:
                if timestamp_ms not in new_data['data']['history']['timestamps']:
                    new_data['data']['history']['timestamps'].append(timestamp_ms)
                    new_data['data']['history']['prices'].append(int(price))
            
            if save_price_history_json(price_history_file, new_data):
                created += 1
        
        else:
            # Update existing file
            # Check if old format or new format
            if 'data' not in existing_data or 'history' not in existing_data.get('data', {}):
                # Old format or corrupted - recreate
                first_entry = price_data[0]
                timestamp_ms, price, product_name, link, image = first_entry
                
                new_data = create_price_history_structure(
                    product_id, product_name, price, timestamp_ms, link, image
                )
                
                # Add all price points
                for timestamp_ms, price, _, _, _ in price_data:
                    if timestamp_ms not in new_data['data']['history']['timestamps']:
                        new_data['data']['history']['timestamps'].append(timestamp_ms)
                        new_data['data']['history']['prices'].append(int(price))
                
                if save_price_history_json(price_history_file, new_data):
                    updated += 1
                continue
            
            existing_timestamps = existing_data['data']['history']['timestamps']
            existing_prices = existing_data['data']['history']['prices']
            
            changes_made = False
            
            for timestamp_ms, price, product_name, link, image in price_data:
                if timestamp_ms not in existing_timestamps:
                    # Add new price point
                    existing_timestamps.append(timestamp_ms)
                    existing_prices.append(int(price))
                    changes_made = True
            
            if changes_made:
                # Sort by timestamp
                sorted_data = sorted(zip(existing_timestamps, existing_prices))
                existing_data['data']['history']['timestamps'] = [t for t, p in sorted_data]
                existing_data['data']['history']['prices'] = [p for t, p in sorted_data]
                
                # Update metadata
                existing_data['data']['product']['currentPrice'] = existing_data['data']['history']['prices'][-1]
                existing_data['last_updated'] = datetime.now().isoformat()
            
                if save_price_history_json(price_history_file, existing_data):
                    updated += 1
            else:
                skipped += 1
    
    print(f"\n HOÀN THÀNH!")
    print(f"   Files mới tạo: {created:,}")
    print(f"   Files cập nhật: {updated:,}")
    print(f"  ️ Files bỏ qua (không thay đổi): {skipped:,}")
    print(f"   Lỗi: {errors:,}")
    
    return {
        'created': created,
        'updated': updated,
        'skipped': skipped,
        'errors': errors,
        'total_products': len(price_updates)
    }


if __name__ == "__main__":
    # Run update
    results = update_price_history_from_products(
        products_dir="data/products",
        price_history_dir="data/price_history",
        max_files=None,  # Process all files
    )

