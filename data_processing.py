# Xử lý và chuẩn hóa dữ liệu từ Shopee

import numpy as np
import pandas as pd
import os
import re
from pathlib import Path
from typing import Optional, Dict, List


def load_data(file_path: str) -> pd.DataFrame:
    return pd.read_csv(file_path, encoding='utf-8')


def load_shop_data(shop_file: str = 'data/shops/shopee_shops.csv') -> pd.DataFrame:
    if not os.path.exists(shop_file):
        print(f"Warning: Shop file not found: {shop_file}")
        return pd.DataFrame()
    
    shops = pd.read_csv(shop_file, encoding='utf-8')
    print(f"Loaded {len(shops)} shops from {shop_file}")
    return shops


def enrich_shop_info(data: pd.DataFrame, shops_df: pd.DataFrame) -> pd.DataFrame:
    # Match Shop ID với tên shop

    if shops_df.empty or 'Shop ID' not in data.columns:
        print("Warning: Cannot enrich shop info - missing data")
        return data
    
    data = data.copy()
    
    # Tạo dictionary mapping shop_id -> shop name
    shop_name_mapping = dict(zip(shops_df['shop_id'], shops_df['name']))
    
    # Map Shop ID -> Shop Name (xử lý cả NaN và chuỗi rỗng)
    def get_shop_name(shop_id):
        try:
            if pd.isna(shop_id) or shop_id == '':
                return 'Unknown'
            return shop_name_mapping.get(int(shop_id), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
    data['Shop Name'] = data['Shop ID'].apply(get_shop_name)
    
    # Thống kê
    matched = data['Shop Name'] != 'Unknown'
    print(f"Shop matching: {matched.sum()}/{len(data)} ({matched.sum()/len(data)*100:.1f}%)")
    
    return data


def clean_data(data: pd.DataFrame) -> pd.DataFrame:
    data = data.copy()
    
    #Loại bỏ trùng lặp dựa trên ID
    if 'ID' in data.columns:
        data.drop_duplicates(subset=['ID'], keep='first', inplace=True)
    else:
        data.drop_duplicates(inplace=True)

    #Xử lý dữ liệu thiếu
    data.fillna("", inplace=True)

    #Chuyển đổi cột 'Giá' và 'Giá gốc' thành kiểu số
    data['Giá'] = pd.to_numeric(data['Giá'], errors='coerce')
    data['Giá gốc'] = pd.to_numeric(data['Giá gốc'], errors='coerce')

    #Loại bỏ các sản phẩm có giá trị 'Giá' hoặc 'Giá gốc' bằng 0
    data = data[(data['Giá'] > 0) & (data['Giá gốc'] > 0)]

    #Chuẩn hóa cột 'Tên sản phẩm' (loại bỏ khoảng trắng thừa)
    data['Tên sản phẩm'] = data['Tên sản phẩm'].str.strip()

    #Chuyển đổi cột 'Shop Mall' thành kiểu Boolean
    data['Shop Mall'] = data['Shop Mall'].map({'Có': True, 'Không': False})

    #Đảm bảo cột 'Số sao' là số thực
    data['Số sao'] = pd.to_numeric(data['Số sao'], errors='coerce')
    
    #Đảm bảo cột 'Đã bán' là số nguyên
    if 'Đã bán' in data.columns:
        data['Đã bán'] = pd.to_numeric(data['Đã bán'], errors='coerce').fillna(0).astype(int)
    
    return data

def filter_phone_products(data: pd.DataFrame) -> pd.DataFrame:
    # Lọc chỉ giữ lại các sản phẩm là điện thoại

    phone_keywords = [
        # Từ khóa chung
        'điện thoại', 'phone', 'smartphone', 'di động', 'mobile',
        
        # Thương hiệu phổ biến
        'iphone', 'samsung', 'oppo', 'xiaomi', 'vivo', 'realme', 
        'pixel', 'nokia', 'oneplus', 'galaxy', 'redmi', 'poco', 
        'techno', 'asus', 'sony', 'lg', 'huawei', 'honor',
        'motorola', 'itel', 'masstel', 'vsmart', 'bphone',
        'moto', 'infinix', 'itel', 'razer', 'rog phone',
        'htc', 'blackberry', 'nothing'
        
        # Dòng sản phẩm
        'note', 'pro', 'max', 'ultra', 'plus', 'lite', 'mini',
        'fold', 'flip', 'a series', 's series', 'reno', 'find',
        'nord', 'mix', 'mi', 'edge', 'xperia', 'wing',
        
        # Từ khóa đặc trưng
        'dual sim', '5g', '4g', 'chính hãng', 'mới 100%',
        'fullbox', 'nguyên seal', 'bản quốc tế', 'bản mỹ',
        'nội địa'
    ]
    
    non_phone_keywords = [
        # Phụ kiện bảo vệ
        'ốp lưng', 'case', 'bao da', 'flip cover', 'ốp', 'bao',
        'miếng dán', 'kính cường lực', 'dán màn hình', 'dán lưng',
        'dán camera', 'miếng dán', 'film', 'skin', 'decal',
        
        # Phụ kiện sạc
        'sạc', 'cáp', 'củ sạc', 'dây sạc', 'adapter', 'charger',
        'sạc dự phòng', 'pin dự phòng', 'powerbank', 'dock',
        'sạc không dây', 'wireless charger',
        
        # Phụ kiện âm thanh
        'tai nghe', 'earphone', 'headphone', 'airpods', 'earbud',
        'loa', 'speaker', 'bluetooth', 'true wireless',
        
        # Thiết bị khác
        'máy phiên dịch', 'đồng hồ', 'watch', 'smartwatch',
        'tablet', 'máy tính bảng', 'ipad', 'laptop',
        'vòng đeo tay', 'band', 'tracker', 'remote', 'điều khiển',
        
        # Phụ kiện khác
        'giá đỡ', 'gậy tự sướng', 'selfie stick', 'tripod',
        'đèn', 'quạt', 'thẻ nhớ', 'sim', 'mẹ bồng con',
        'máy ảnh', 'camera', 'webcam', 'gimbal', 'stabilizer',
        'tivi box', 'android box', 'router', 'usb',
        
        # Từ khóa mô tả phụ kiện
        'combo', 'bộ', 'set', 'gói', 'kèm theo', 'đi kèm',
        'phụ kiện', 'linh kiện', 'thay thế', 'chính hãng cho'

        # Máy chơi game
        'console', 'switch'
    ]
    
    def is_phone_product(name: str) -> bool:
        if pd.isna(name):
            return False
        name_lower = name.lower()
        
        # Kiểm tra có từ khóa điện thoại
        has_phone_keyword = any(kw in name_lower for kw in phone_keywords)
        
        # Kiểm tra có từ khóa loại trừ
        has_non_phone_keyword = any(kw in name_lower for kw in non_phone_keywords)
        
        return has_phone_keyword and not has_non_phone_keyword
    
    # Lọc theo tên sản phẩm
    data = data[data['Tên sản phẩm'].apply(is_phone_product)]
    
    # Lọc theo khoảng giá hợp lý cho điện thoại (1tr - 50tr)
    data = data[(data['Giá'] >= 1000000) & (data['Giá'] <= 50000000)]
    
    return data

def extract_brand(product_name: str) -> str:
    # Trích xuất brand từ tên sản phẩm
    if pd.isna(product_name):
        return 'Unknown'
    
    brand_patterns = {
        'Samsung': ['samsung', 'galaxy', 'note'],
        'Apple': ['iphone', 'apple'],
        'Oppo': ['oppo'],
        'Xiaomi': ['xiaomi', 'redmi', 'poco', 'mi '],
        'Vivo': ['vivo'],
        'Realme': ['realme'],
        'Google': ['pixel', 'google'],
        'Nokia': ['nokia'],
        'OnePlus': ['oneplus', 'one plus'],
        'Huawei': ['huawei', 'honor'],
        'LG': ['lg '],
        'Sony': ['sony', 'xperia'],
        'Asus': ['asus', 'rog phone', 'zenfone'],
        'Tecno': ['tecno'],
        'Infinix': ['infinix'],
        'Motorola': ['motorola', 'moto'],
    }
    
    name_lower = product_name.lower()
    
    for brand, keywords in brand_patterns.items():
        if any(kw in name_lower for kw in keywords):
            return brand
    
    return 'Other'


def extract_product_condition(product_name: str) -> dict:
    if pd.isna(product_name):
        return {
            'condition': 'unknown',
            'condition_detail': '',
            'origin': 'unknown',
            'origin_detail': '',
            'box_status': 'unknown',
            'activation_status': 'unknown',
            'warranty': 'unknown'
        }
    
    name_lower = product_name.lower()
    
    #Tình trạng: mới/cũ)
    condition = 'new'  # default
    condition_detail = ''
    
    # Patterns for used/second-hand
    used_patterns = [
        ('cũ', 'used'),
        ('qua sử dụng', 'used'),
        ('đã', 'used'),
        ('2nd', 'used'),
        ('secondhand', 'used'),
        ('second hand', 'used'),
        ('cty', 'used'),  # công ty thanh lý
        ('thanh lý', 'used'),
        ('đã kích hoạt', 'used'),
        ('kích mới', 'used')
    ]
    
    # Patterns for refurbished
    refurbished_patterns = [
        ('refurbished', 'refurbished'),
        ('tân trang', 'refurbished'),
        ('renewed', 'refurbished'),
        ('renew', 'refurbished'),
    ]
    
    # Patterns for like-new (với phần trăm)
    like_new_patterns = [
        ('like new', 'like_new'),
        ('likenew', 'like_new'),
        ('99%', 'like_new'),
        ('99 %', 'like_new'),
        ('98%', 'like_new'),
        ('97%', 'like_new'),
        ('95%', 'like_new'),
        ('90%', 'like_new'),
    ]
    
    # Check condition
    for pattern, cond in used_patterns:
        if pattern in name_lower:
            condition = cond
            condition_detail = pattern
            break
    
    if condition == 'new':
        for pattern, cond in refurbished_patterns:
            if pattern in name_lower:
                condition = cond
                condition_detail = pattern
                break
    
    if condition == 'new':
        for pattern, cond in like_new_patterns:
            if pattern in name_lower:
                condition = cond
                condition_detail = pattern
                break
    
    # Extract percentage detail
    import re
    percent_match = re.search(r'(\d{2,3})\s*%', name_lower)
    if percent_match:
        condition_detail = f"{percent_match.group(1)}%"
    
    #ORIGIN
    origin = 'unknown'
    origin_detail = ''
    
    # Official Vietnam
    official_vn_patterns = [
        ('chính hãng', 'official_vn', 'chính hãng VN'),
        ('chhg', 'official_vn', 'chính hãng VN'),
        ('hàng chính hãng', 'official_vn', 'chính hãng VN'),
        ('bản việt nam', 'official_vn', 'bản Việt Nam'),
        ('vn/a', 'official_vn', 'VN/A'),
        ('vna', 'official_vn', 'VN/A'),
        ('việt nam', 'official_vn', 'bản Việt Nam'),
        ('phân phối', 'official_vn', 'phân phối chính hãng'),
        ('nguyên seal', 'official_vn', 'nguyên seal'),
    ]
    
    # China origin
    china_patterns = [
        ('nội địa trung', 'china', 'nội địa Trung Quốc'),
        ('nội địa tq', 'china', 'nội địa Trung Quốc'),
        ('bản nội địa', 'china', 'nội địa Trung Quốc'),
        ('nội địa', 'china', 'nội địa Trung Quốc'),
        ('trung quốc', 'china', 'Trung Quốc'),
        ('china', 'china', 'China'),
        ('cn/a', 'china', 'CN/A'),
        ('bản trung', 'china', 'bản Trung Quốc'),
    ]
    
    # International version
    international_patterns = [
        ('quốc tế', 'international', 'bản quốc tế'),
        ('global', 'international', 'Global version'),
        ('bản quốc tế', 'international', 'bản quốc tế'),
        ('international', 'international', 'International'),
        ('us/a', 'international', 'US/A (Mỹ)'),
        ('ll/a', 'international', 'LL/A (Mỹ)'),
        ('za/a', 'international', 'ZA/A (Singapore)'),
        ('ja/a', 'international', 'JA/A (Nhật)'),
        ('hk', 'international', 'Hong Kong'),
        ('singapore', 'international', 'Singapore'),
    ]
    
    # Imported/Xách tay
    imported_patterns = [
        ('nhập khẩu', 'imported', 'nhập khẩu'),
        ('xách tay', 'imported', 'xách tay'),
        ('hàng xách', 'imported', 'xách tay'),
        ('import', 'imported', 'imported'),
    ]
    
    # Check origin (priority: official_vn > china > international > imported)
    for pattern, orig, detail in official_vn_patterns:
        if pattern in name_lower:
            origin = orig
            origin_detail = detail
            break
    
    if origin == 'unknown':
        for pattern, orig, detail in china_patterns:
            if pattern in name_lower:
                origin = orig
                origin_detail = detail
                break
    
    if origin == 'unknown':
        for pattern, orig, detail in international_patterns:
            if pattern in name_lower:
                origin = orig
                origin_detail = detail
                break
    
    if origin == 'unknown':
        for pattern, orig, detail in imported_patterns:
            if pattern in name_lower:
                origin = orig
                origin_detail = detail
                break
    
    #BOX STATUS
    box_status = 'unknown'
    
    box_patterns = [
        ('fullbox', 'fullbox'),
        ('full box', 'fullbox'),
        ('đầy đủ hộp', 'fullbox'),
        ('đủ hộp', 'fullbox'),
        ('nguyên hộp', 'fullbox'),
        ('nguyên seal', 'sealed'),
        ('seal chưa bóc', 'sealed'),
        ('sealed', 'sealed'),
        ('new seal', 'sealed'),
        ('mới 100%', 'sealed'),
        ('nobox', 'nobox'),
        ('no box', 'nobox'),
        ('không hộp', 'nobox'),
        ('open box', 'open_box'),
        ('openbox', 'open_box'),
        ('đã khui hộp', 'open_box'),
        ('khui hộp', 'open_box'),
    ]
    
    for pattern, status in box_patterns:
        if pattern in name_lower:
            box_status = status
            break
    
    #ACTIVATION STATUS
    activation_status = 'unknown'
    
    activation_patterns = [
        ('chưa kích hoạt', 'not_activated'),
        ('chưa active', 'not_activated'),
        ('chưa kích', 'not_activated'),
        ('chưa actived', 'not_activated'),
        ('not activated', 'not_activated'),
        ('unactivated', 'not_activated'),
        ('đã kích hoạt', 'activated'),
        ('đã active', 'activated'),
        ('activated', 'activated'),
        ('đã kích', 'activated'),
    ]
    
    for pattern, status in activation_patterns:
        if pattern in name_lower:
            activation_status = status
            break
    
    #WARRANTY
    warranty = 'unknown'
    
    warranty_patterns = [
        ('bảo hành chính hãng', 'official'),
        ('bảo hành 12 tháng', 'official'),
        ('bh 12', 'official'),
        ('bảo hành 24 tháng', 'official'),
        ('bh 24', 'official'),
        ('bảo hành hãng', 'official'),
        ('bảo hành shop', 'shop'),
        ('bh shop', 'shop'),
        ('bảo hành 1 đổi 1', 'shop'),
        ('bảo hành 6 tháng', 'shop'),
        ('bh 6', 'shop'),
        ('bảo hành 3 tháng', 'shop'),
        ('bh 3', 'shop'),
        ('bảo hành 1 tháng', 'shop'),
        ('không bảo hành', 'none'),
        ('no warranty', 'none'),
    ]
    
    for pattern, status in warranty_patterns:
        if pattern in name_lower:
            warranty = status
            break
    
    return {
        'condition': condition,
        'condition_detail': condition_detail,
        'origin': origin,
        'origin_detail': origin_detail,
        'box_status': box_status,
        'activation_status': activation_status,
        'warranty': warranty
    }


def extract_storage_ram(product_name: str) -> dict:
    # Trích xuất thông tin bộ nhớ và RAM từ tên sản phẩm
    import re
    
    if pd.isna(product_name):
        return {'storage_gb': None, 'ram_gb': None}
    
    name_lower = product_name.lower()
    storage_gb = None
    ram_gb = None
    
    # Pattern: RAM/Storage (8/256, 12/512, etc.)
    ram_storage_match = re.search(r'(\d{1,2})\s*/\s*(\d{2,4})\s*(?:gb)?', name_lower)
    if ram_storage_match:
        ram_gb = int(ram_storage_match.group(1))
        storage_gb = int(ram_storage_match.group(2))
    
    # Pattern: Storage only (128gb, 256gb, 512gb, 1tb)
    if storage_gb is None:
        storage_match = re.search(r'(\d{2,4})\s*(?:gb|g)\b', name_lower)
        if storage_match:
            storage_gb = int(storage_match.group(1))
        
        # 1TB, 2TB
        tb_match = re.search(r'(\d)\s*tb', name_lower)
        if tb_match:
            storage_gb = int(tb_match.group(1)) * 1024
    
    # Pattern: RAM only (8gb ram, ram 12gb)
    if ram_gb is None:
        ram_match = re.search(r'(?:ram\s*)?(\d{1,2})\s*(?:gb)?\s*ram', name_lower)
        if ram_match:
            ram_gb = int(ram_match.group(1))
    
    return {'storage_gb': storage_gb, 'ram_gb': ram_gb}


def enrich_product_details(data: pd.DataFrame) -> pd.DataFrame:
    # Làm giàu dữ liệu sản phẩm với thông tin tình trạng và cấu hình
    data = data.copy()
    
    # Extract condition info
    condition_data = data['Tên sản phẩm'].apply(extract_product_condition)
    data['condition'] = condition_data.apply(lambda x: x['condition'])
    data['condition_detail'] = condition_data.apply(lambda x: x['condition_detail'])
    data['origin'] = condition_data.apply(lambda x: x['origin'])
    data['origin_detail'] = condition_data.apply(lambda x: x['origin_detail'])
    data['box_status'] = condition_data.apply(lambda x: x['box_status'])
    data['activation_status'] = condition_data.apply(lambda x: x['activation_status'])
    data['warranty'] = condition_data.apply(lambda x: x['warranty'])

    # Shop Mall luôn là hàng chính hãng
    if 'Shop Mall' in data.columns:
        is_mall = data['Shop Mall'] == True
        data.loc[is_mall & (data['origin'] == 'unknown'), 'origin'] = 'official_vn'
        data.loc[is_mall & (data['origin_detail'] == ''), 'origin_detail'] = 'Shop Mall (chính hãng)'
        data.loc[is_mall & (data['warranty'] == 'unknown'), 'warranty'] = 'official'
        data.loc[is_mall & (data['condition'] == 'new'), 'box_status'] = data.loc[is_mall & (data['condition'] == 'new'), 'box_status'].replace('unknown', 'sealed')
    
    # Google Pixel luôn là bản quốc tế
    if 'brand' in data.columns:
        is_pixel = data['brand'].str.lower() == 'google'
        data.loc[is_pixel & (data['origin'] == 'unknown'), 'origin'] = 'international'
        data.loc[is_pixel & (data['origin_detail'] == ''), 'origin_detail'] = 'Google Pixel (bản quốc tế)'

    # Một số hãng luôn là nội địa Trung Quốc (nếu chưa xác định origin)
    china_only_brands = ['oneplus', 'huawei']
    if 'brand' in data.columns:
        brand_lower = data['brand'].str.lower()
    else:
        brand_lower = data['Tên sản phẩm'].str.lower()
    
    for brand in china_only_brands:
        is_brand = brand_lower.str.contains(brand, na=False)
        data.loc[is_brand & (data['origin'] == 'unknown'), 'origin'] = 'china'
        data.loc[is_brand & (data['origin_detail'] == ''), 'origin_detail'] = f'{brand.upper()} (nội địa TQ)'
    
    # Một số dòng điện thoại của các hãng luôn là nội địa Trung Quốc
    china_only_models = [
        # Xiaomi - các dòng chỉ bán ở TQ
        'mi mix'
        # Vivo - dòng iQOO và X series bản TQ
        'iqoo', 'vivo x', 'vivo nex', 'vivo s',
        # Oppo - một số dòng chỉ có ở TQ  
        'oppo k', 'oppo ace', 'oppo reno ace',
        # Realme - dòng GT bản TQ
        'realme gt', 'realme q',
        # Samsung - một số phiên bản W (dòng cao cấp TQ)
        'galaxy w',
        # Honor - hầu hết là bản TQ
        'honor',
        # Nubia, ZTE, Meizu, Lenovo phones
        'nubia', 'zte', 'meizu', 'lenovo legion', 'lenovo z',
        # Các brand khác
        'black shark', 'blackshark', 'red magic', 'redmagic',
        'coolpad', 'gionee', 'leeco', 'letv'
    ]
    
    name_lower = data['Tên sản phẩm'].str.lower()
    for model in china_only_models:
        is_model = name_lower.str.contains(model, na=False, regex=False)
        data.loc[is_model & (data['origin'] == 'unknown'), 'origin'] = 'china'
        data.loc[is_model & (data['origin_detail'] == ''), 'origin_detail'] = f'{model.title()} (nội địa TQ)'
    
    # Extract storage/RAM
    storage_data = data['Tên sản phẩm'].apply(extract_storage_ram)
    data['storage_gb'] = storage_data.apply(lambda x: x['storage_gb'])
    data['ram_gb'] = storage_data.apply(lambda x: x['ram_gb'])
    
    return data


def calculate_features(data: pd.DataFrame) -> pd.DataFrame:
    data = data.copy()
    
    # 1. Discount percentage
    data['discount_percent'] = ((data['Giá gốc'] - data['Giá']) / data['Giá gốc'] * 100).clip(0, 100)
    
    # 2. Price tier (phân khúc giá)
    def get_price_tier(price):
        if price < 3000000:
            return 'budget'
        elif price < 7000000:
            return 'mid_range'
        elif price < 15000000:
            return 'upper_mid'
        else:
            return 'flagship'
    
    data['price_tier'] = data['Giá'].apply(get_price_tier)
    
    # 3. Popularity score
    data['popularity_score'] = (
        data['Đã bán'].clip(0, 1000) / 1000 * 0.6 +
        data['Số sao'].fillna(4) / 5 * 0.4
    )
    
    # 4. Trust score - Xử lý NaN trước khi convert
    shop_mall = data['Shop Mall'].fillna(0).astype(int)
    rating = data['Số sao'].fillna(4) / 5
    high_sales = (data['Đã bán'].fillna(0) > 50).astype(int)
    
    data['trust_score'] = (
        shop_mall * 0.3 +
        rating * 0.4 +
        high_sales * 0.3
    )
    
    return data


def main():
    input_dir = Path('data/products')
    output_dir = Path('data/processed')
    output_dir.mkdir(exist_ok=True)
    
    # Load tất cả file sản phẩm
    all_products = []
    for csv_file in input_dir.glob('shopee_products*.csv'):
        print(f"Loading: {csv_file.name}")
        df = pd.read_csv(csv_file, encoding='utf-8')
        df['source_file'] = csv_file.name
        all_products.append(df)
    
    if not all_products:
        print("Không tìm thấy file dữ liệu!")
        return
    
    # Gộp dữ liệu
    combined_data = pd.concat(all_products, ignore_index=True)
    print(f"Total products loaded: {len(combined_data)}")
    
    # Load shop data
    shops_df = load_shop_data()
    
    # Clean data
    cleaned_data = clean_data(combined_data)
    print(f"After cleaning: {len(cleaned_data)}")
    
    # Match Shop ID với tên shop
    if not shops_df.empty:
        cleaned_data = enrich_shop_info(cleaned_data, shops_df)
    
    # Lọc sản phẩm điện thoại
    phone_data = filter_phone_products(cleaned_data)
    print(f"Phone products: {len(phone_data)}")
    
    # Trích xuất brand
    phone_data['brand'] = phone_data['Tên sản phẩm'].apply(extract_brand)
    
    # Làm giàu thông tin sản phẩm (condition, origin, storage, RAM)
    phone_data = enrich_product_details(phone_data)
    print(f"Enriched product details")
    
    # Tính features
    phone_data = calculate_features(phone_data)
    
    # Lưu kết quả
    output_file = output_dir / 'processed_products.csv'
    phone_data.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"Saved to: {output_file}")
    
    # In thống kê
    print("\n=== Statistics ===")
    print(f"Total products: {len(phone_data)}")
    print(f"Brands: {phone_data['brand'].nunique()}")
    print(f"\nBrand distribution:")
    print(phone_data['brand'].value_counts().head(10))
    print(f"\nPrice tier distribution:")
    print(phone_data['price_tier'].value_counts())
    
    # Thống kê condition
    print(f"\n=== Product Condition Stats ===")
    print(f"Condition distribution:")
    print(phone_data['condition'].value_counts())
    print(f"\nOrigin distribution:")
    print(phone_data['origin'].value_counts())
    print(f"\nBox status distribution:")
    print(phone_data['box_status'].value_counts())
    
    # Thống kê shop
    if 'Shop Name' in phone_data.columns:
        print(f"\n=== Shop Stats ===")
        print(f"Unique shops: {phone_data['Shop Name'].nunique()}")
        print(f"\nTop 10 shops by products:")
        print(phone_data['Shop Name'].value_counts().head(10))

if __name__ == "__main__":
    main()