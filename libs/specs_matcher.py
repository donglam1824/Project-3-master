"""
Cải thiện matching thông số kỹ thuật
Sử dụng nhiều kỹ thuật matching khác nhau để tăng độ chính xác

1. Fuzzy matching với Levenshtein distance
2. Token-based matching
3. Pattern-based extraction + matching
4. Brand + Model number matching
5. Caching matched results
"""

import re
import pandas as pd
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from difflib import SequenceMatcher
import unicodedata


@dataclass
class MatchResult:
    product_id: str
    product_name: str
    matched_device: Optional[str]
    matched_key: Optional[str]
    confidence: float
    match_method: str
    specs: Optional[Dict]


class PhoneSpecsMatcher:
    
    def __init__(self, devices_detail_path: str = "data/devices/devices_detail.csv"):
        self.devices_detail_path = Path(devices_detail_path)
        self.devices_df = None
        self.devices_index = {}  # Index cho tìm kiếm nhanh
        self.brand_models = {}   # Brand -> List of models
        self.cache = {}          # Cache kết quả matching
        
        # Brand aliases (tên khác nhau của cùng 1 hãng) - mở rộng cho thị trường VN
        # để tránh nhầm lẫn (vd: "Redmi Note 14 Pro" không bị nhầm thành iPhone 14 Pro)
        self.brand_aliases = {
            # Xiaomi đặt LÊN TRƯỚC vì có nhiều sub-brand (Redmi, POCO)
            'xiaomi': ['xiaomi', 'xiaomi redmi', 'redmi', 'poco', 'poco phone', 'pocophones'],
            # Realme cũng có thể bị nhầm
            'realme': ['realme', 'real me'],
            # Các brand khác
            'samsung': ['samsung', 'ss', 'sam sung', 'samung', 'galaxy', 'sam-sung'],
            'apple': ['apple', 'iphone', 'i phone', 'i-phone'],  # Bỏ 'ip' vì dễ nhầm
            'oppo': ['oppo', 'oppo mobile'],  # Bỏ 'op' vì quá ngắn
            'vivo': ['vivo', 'iq00', 'iqoo', 'i qoo'],
            'huawei': ['huawei', 'honor', 'hw', 'hua wei'],
            'google': ['google', 'pixel', 'gg pixel', 'google pixel'],
            'nokia': ['nokia', 'hmd'],  # Bỏ 'nk'
            'sony': ['sony', 'xperia', 'sony xperia'],
            'lg': ['lg', 'lg electronics'],
            'oneplus': ['oneplus', 'one plus', '1+', 'one-plus'],
            'asus': ['asus', 'rog', 'rog phone', 'zenfone', 'rog gaming'],
            'motorola': ['motorola', 'moto', 'lenovo moto'],
            'tecno': ['tecno', 'techno', 'tecno mobile'],
            'infinix': ['infinix', 'infinix mobile'],
            'nothing': ['nothing', 'nothing phone'],
            'zte': ['zte', 'nubia', 'zte blade'],
            # Thêm các brand phổ biến ở VN
            'masstel': ['masstel', 'mass tel'],
            'vsmart': ['vsmart', 'v smart', 'vingroup'],
            'bphone': ['bphone', 'b phone', 'bkav'],
        }
        
        # Model patterns cho từng hãng - cải tiến từ extract_phone_model.py
        self.model_patterns = {
            'samsung': [
                # Galaxy S series
                r'galaxy\s*(s\d+(?:\s*(?:ultra|plus|\+|fe|lite|5g))*)',
                r'(s\d+\s*(?:ultra|plus|\+|fe|lite|5g)*)',
                # Galaxy A series (phổ biến VN)
                r'galaxy\s*(a\d+(?:s)?(?:\s*(?:5g|pro|plus|\+))?)',
                r'(a\d+(?:s)?(?:\s*(?:5g|pro|plus|\+))?)',
                # Galaxy M series
                r'galaxy\s*(m\d+(?:s)?(?:\s*(?:5g|pro|plus|\+))?)',
                # Galaxy Note series
                r'galaxy\s*(note\s*\d+(?:\s*(?:ultra|plus|\+|5g))?)',
                r'(note\s*\d+(?:\s*(?:ultra|plus|\+|5g))?)',
                # Galaxy Z Fold/Flip series
                r'galaxy\s*(z\s*(?:fold|flip)\s*\d*(?:\s*(?:5g))?)',
                r'(z\s*(?:fold|flip)\s*\d*)',
            ],
            'apple': [
                # iPhone số (phổ biến nhất)
                r'iphone\s*(\d+\s*pro\s*max)',
                r'iphone\s*(\d+\s*pro)',
                r'iphone\s*(\d+\s*plus)',
                r'iphone\s*(\d+\s*mini)',
                r'iphone\s*(\d+)',
                # iPhone X series
                r'iphone\s*(x[sr]?\s*max)',
                r'iphone\s*(x[sr]?)',
                # iPhone SE
                r'iphone\s*(se\s*(?:20\d{2})?)',
                # Shorthand phổ biến VN
                r'ip\s*(\d+\s*(?:pro\s*max|pro|plus|mini)?)',
            ],
            'xiaomi': [
                # Xiaomi number series (14, 13, etc.)
                r'xiaomi\s*(\d+(?:\s*(?:pro|ultra|lite|t|s|5g))*)',
                # Mi series (cũ)
                r'mi\s*(\d+(?:\s*(?:pro|ultra|lite|t|5g))*)',
                # Redmi Note series (rất phổ biến VN)
                r'redmi\s*(note\s*\d+(?:\s*(?:pro|plus|\+|5g|s|c|t))*)',
                r'(note\s*\d+\s*(?:pro|plus|\+|5g|s|c|t)*)',
                # Redmi number series
                r'redmi\s*(\d+[a-z]?(?:\s*(?:pro|plus|\+|5g|s|c|t))*)',
                # Redmi K series (gaming)
                r'redmi\s*(k\d+(?:\s*(?:pro|plus|\+|ultra|5g))*)',
                # POCO series (gaming phổ biến VN)
                r'poco\s*([a-z]?\d+(?:\s*(?:pro|plus|\+|5g|x))*)',
            ],
            'oppo': [
                # Oppo A series (phổ biến nhất VN)
                r'oppo\s*(a\d+[a-z]?(?:\s*(?:pro|5g|s|k))?)',
                r'(a\d+[a-z]?(?:\s*(?:pro|5g|s|k))?)',
                # Oppo Reno series
                r'oppo\s*(reno\s*\d+[a-z]?(?:\s*(?:pro|plus|\+|5g))*)',  # reno14f, reno 14, reno14 pro
                r'(reno\s*\d+[a-z]?(?:\s*(?:pro|plus|\+|5g))*)',
                # Oppo Find series (cao cấp)
                r'oppo\s*(find\s*[nx]?\d*(?:\s*(?:pro|plus|\+|5g))?)',
                r'(find\s*[nx]?\d*(?:\s*(?:pro|plus|\+|5g))?)',
            ],
            'vivo': [
                # Vivo V series (phổ biến VN)
                r'vivo\s*(v\d+(?:[a-z])?(?:\s*(?:pro|plus|\+|5g|e|s))*)',
                r'(v\d+(?:[a-z])?(?:\s*(?:pro|plus|\+|5g|e|s))*)',
                # Vivo Y series (giá rẻ, phổ biến VN)
                r'vivo\s*(y\d+(?:[a-z])?(?:\s*(?:pro|5g|s|t))*)',
                r'(y\d+(?:[a-z])?(?:\s*(?:pro|5g|s|t))*)',
                # Vivo X series (cao cấp)
                r'vivo\s*(x\d+(?:\s*(?:pro|plus|\+|5g))*)',
                # Vivo Neo series
                r'vivo\s*(neo\s*\d+(?:\s*(?:pro|plus|\+|5g))*)',
                # iQOO series (gaming)
                r'iqoo\s*(\d+(?:\s*(?:pro|neo|z|5g))*)',
                r'vivo\s*(iqoo\s*\d+(?:\s*(?:pro|neo|z|5g))*)',
            ],
            'realme': [
                # Realme number series
                r'realme\s*(\d+(?:\s*(?:pro|plus|\+|5g|i))*)',
                # Realme C series (giá rẻ, phổ biến VN)
                r'realme\s*(c\d+(?:\s*(?:pro|plus|\+|5g|i|s))*)',
                r'(c\d+(?:\s*(?:pro|plus|\+|5g|i|s))*)',
                # Realme GT series (gaming)
                r'realme\s*(gt\s*(?:neo\s*)?\d*(?:\s*(?:pro|plus|\+|5g))*)',
                # Realme Narzo series
                r'realme\s*(narzo\s*\d+(?:\s*(?:pro|plus|\+|5g))*)',
            ],
            'google': [
                r'pixel\s*(\d+[a-z]?(?:\s*(?:pro|xl|5g))*)',
                r'google\s*pixel\s*(\d+[a-z]?(?:\s*(?:pro|xl|5g))*)',
                r'pixel\s*(fold)',
            ],
            'oneplus': [
                # OnePlus number series
                r'oneplus\s*(\d+[a-z]?(?:\s*(?:pro|plus|\+|5g|t|r))*)',
                r'one\s*plus\s*(\d+[a-z]?(?:\s*(?:pro|plus|\+|5g|t|r))*)',
                # OnePlus Nord series
                r'oneplus\s*(nord\s*(?:ce\s*)?\d*(?:\s*(?:pro|plus|\+|5g))*)',
                r'(nord\s*(?:ce\s*)?\d*(?:\s*(?:pro|plus|\+|5g))*)',
                # OnePlus Ace series
                r'oneplus\s*(ace\s*\d*(?:\s*(?:pro|plus|\+|5g))*)',
                r'(ace\s*\d*(?:\s*(?:pro|plus|\+|5g))*)',
            ],
            'asus': [
                # ROG Phone (gaming phổ biến VN)
                r'asus\s*(rog\s*phone\s*\d*(?:\s*(?:pro|plus|\+|5g))*)',
                r'(rog\s*phone\s*\d*(?:\s*(?:pro|plus|\+|5g))*)',
                # Zenfone series
                r'asus\s*(zenfone\s*\d+(?:\s*(?:pro|plus|\+|5g|flip))*)',
                r'(zenfone\s*\d+(?:\s*(?:pro|plus|\+|5g|flip))*)',
            ],
            'nokia': [
                r'nokia\s*(\d+\.?\d*(?:\s*(?:plus|\+|5g))*)',
                r'nokia\s*([a-z]\d+(?:\s*(?:plus|\+|5g))*)',
            ],
            # Thêm các brand phổ biến VN
            'tecno': [
                r'tecno\s*(spark\s*\d+(?:\s*(?:pro|plus|\+|5g|go))*)',
                r'tecno\s*(camon\s*\d+(?:\s*(?:pro|plus|\+|5g))*)',
                r'tecno\s*(pova\s*\d+(?:\s*(?:pro|plus|\+|5g))*)',
                r'tecno\s*(phantom\s*[a-z]?\d*(?:\s*(?:pro|plus|\+|5g))*)',
            ],
            'infinix': [
                r'infinix\s*(hot\s*\d+(?:\s*(?:pro|plus|\+|5g|i|play))*)',
                r'infinix\s*(note\s*\d+(?:\s*(?:pro|plus|\+|5g|i))*)',
                r'infinix\s*(zero\s*\d+(?:\s*(?:pro|plus|\+|5g))*)',
                r'infinix\s*(smart\s*\d+(?:\s*(?:pro|plus|\+))*)',
            ],
        }
        
        self._load_devices()
    
    def _load_devices(self):
        """Load và index dữ liệu devices"""
        if not self.devices_detail_path.exists():
            print(f"️ Device specs file not found: {self.devices_detail_path}")
            return
        
        # Define column names
        columns = [
            'device_name', 'image_url', 'key', 'display_size', 'display_resolution',
            'camera_main', 'video', 'ram', 'chipset', 'battery', 'charging',
            'release_date', 'dimensions', 'device_type', 'storage',
            'network', 'display_type', 'flash', 'wifi', 'bluetooth',
            'usb', 'sensors', 'colors', 'price', 'cpu', 'front_camera',
            'glass_type', 'gpu', 'camera_details', 'bands'
        ]
        
        # Read CSV
        # Detect header automatically
        try:
            # Thử đọc với header
            df_with_header = pd.read_csv(self.devices_detail_path, nrows=5)
            # Check nếu row đầu là header hợp lệ
            if 'device_name' in df_with_header.columns:
                self.devices_df = pd.read_csv(self.devices_detail_path)
            else:
                raise ValueError("No header")
        except:
            # Fallback: đọc không header
            self.devices_df = pd.read_csv(
                self.devices_detail_path,
                header=None,
                names=columns
            )
        
        # Skip header row if exists
        if self.devices_df.iloc[0]['device_name'] == '' or pd.isna(self.devices_df.iloc[0]['device_name']):
            self.devices_df = self.devices_df.iloc[1:]
        
        # Clean device names
        self.devices_df['device_name'] = self.devices_df['device_name'].fillna('').astype(str)
        self.devices_df['device_name_lower'] = self.devices_df['device_name'].str.lower().str.strip()
        
        # Build index
        self._build_index()
        
        print(f" Loaded {len(self.devices_df)} devices for matching")
    
    def _build_index(self):
        """Xây dựng index cho tìm kiếm nhanh"""
        for idx, row in self.devices_df.iterrows():
            device_name = row['device_name_lower']
            key = row.get('key', '')
            
            # Extract brand from key (format: brand_model-id)
            if pd.notna(key) and '_' in str(key):
                brand = str(key).split('_')[0].lower()
                
                if brand not in self.brand_models:
                    self.brand_models[brand] = []
                
                self.brand_models[brand].append({
                    'name': row['device_name'],
                    'name_lower': device_name,
                    'key': key,
                    'idx': idx
                })
            
            # Build word index
            words = device_name.split()
            for word in words:
                if len(word) > 2:
                    if word not in self.devices_index:
                        self.devices_index[word] = []
                    self.devices_index[word].append(idx)
    
    def _normalize_text(self, text: str) -> str:
        """Chuẩn hóa text cho matching"""
        if not text or pd.isna(text):
            return ""
        
        # Lowercase
        text = str(text).lower()
        
        # Remove accents
        text = unicodedata.normalize('NFD', text)
        text = ''.join(c for c in text if not unicodedata.combining(c))
        
        # Remove special characters except alphanumeric and spaces
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # Normalize spaces
        text = ' '.join(text.split())
        
        return text
    
    def _extract_brand(self, product_name: str) -> Optional[str]:
        """Trích xuất brand từ tên sản phẩm"""
        name_lower = self._normalize_text(product_name)
        
        for brand, aliases in self.brand_aliases.items():
            for alias in aliases:
                if alias in name_lower:
                    return brand
        
        return None
    
    def _extract_model_number(self, product_name: str, brand: str) -> Optional[str]:
        """Trích xuất model number từ tên sản phẩm"""
        name_lower = self._normalize_text(product_name)
        
        if brand in self.model_patterns:
            for pattern in self.model_patterns[brand]:
                match = re.search(pattern, name_lower)
                if match:
                    model = match.group(1).strip()
                    # Normalize model: remove extra spaces
                    model = re.sub(r'\s+', ' ', model)
                    return model
        
        # Fallback: extract alphanumeric model patterns
        generic_patterns = [
            r'\b([a-z]\d+(?:\s*(?:pro|plus|ultra|max|lite|5g))*)\b',
            r'\b(\d+\s*(?:pro|plus|ultra|max|lite|5g)+)\b',
            # Thêm pattern cho model có chữ và số như A55, S24, etc.
            r'\b([a-z]+\s*\d+[a-z]?(?:\s*(?:pro|plus|ultra|max|lite|5g))*)\b',
            # THÊM: Multiple letters + number + optional letter (reno14f, note13pro)
            r'\b([a-z]{2,}\s*\d+[a-z]?(?:\s*(?:pro|plus|ultra|max|lite|5g))*)\b',
        ]
        
        for pattern in generic_patterns:
            match = re.search(pattern, name_lower)
            if match:
                return match.group(1).strip()
        
        return None
    
    def _extract_storage_ram(self, product_name: str) -> Tuple[Optional[str], Optional[str]]:
        name_lower = self._normalize_text(product_name)
        
        storage = None
        ram = None
        
        # Pattern cho storage: 64GB, 128GB, 256GB, 512GB, 1TB
        storage_match = re.search(r'(\d+)\s*(?:gb|g)\b', name_lower)
        if storage_match:
            storage = storage_match.group(1) + "GB"
        
        # Pattern cho RAM: 4GB RAM, 8/128, 6/128
        ram_storage_match = re.search(r'(\d+)\s*/\s*(\d+)', name_lower)
        if ram_storage_match:
            ram = ram_storage_match.group(1) + "GB"
            storage = ram_storage_match.group(2) + "GB"
        
        ram_match = re.search(r'(\d+)\s*(?:gb)?\s*ram', name_lower)
        if ram_match:
            ram = ram_match.group(1) + "GB"
        
        return storage, ram
    
    def _calculate_similarity(self, str1: str, str2: str) -> float:
        """Tính độ tương đồng giữa 2 string"""
        if not str1 or not str2:
            return 0.0
        
        # Normalize
        s1 = self._normalize_text(str1)
        s2 = self._normalize_text(str2)
        
        # Sequence matcher
        ratio = SequenceMatcher(None, s1, s2).ratio()
        
        # Token overlap bonus
        tokens1 = set(s1.split())
        tokens2 = set(s2.split())
        
        if tokens1 and tokens2:
            overlap = len(tokens1 & tokens2) / max(len(tokens1), len(tokens2))
            ratio = ratio * 0.6 + overlap * 0.4
        
        return ratio
    
    def _check_exact_model_match(self, model: str, device_name: str) -> bool:
        """
        Kiểm tra model number có match với device name không
        
        Tránh các trường hợp sai:
        - A56 match với A06 (vì cùng có 'a' và '6')
        - A17 match với A14 (vì cùng có 'a1')
        - S24 match với S21 (vì cùng có 's2')
        
        Returns:
            True nếu model match chính xác
        """
        model_lower = model.lower().strip()
        device_lower = device_name.lower()
        
        # Trích xuất model number từ cả 2 string
        # Pattern: letter + số (a56, s24, note 13, etc.)
        
        # Tìm tất cả các chuỗi dạng "letter + number" trong model
        model_patterns = re.findall(r'([a-z]+)\s*(\d+)', model_lower)
        device_patterns = re.findall(r'([a-z]+)\s*(\d+)', device_lower)
        
        if not model_patterns:
            # Fallback: simple contains check
            return model_lower in device_lower
        
        # Kiểm tra từng pattern trong model có match với device không
        for letter, number in model_patterns:
            # Tạo pattern chính xác: letter + số chính xác đó
            # Ví dụ: a56  tìm "a56" hoặc "a 56" trong device
            exact_pattern = rf'\b{letter}\s*{number}\b'
            
            if re.search(exact_pattern, device_lower):
                # Tìm thấy match chính xác
                continue
            else:
                # Thử pattern không có word boundary (cho trường hợp như "galaxy a56")
                simple_pattern = rf'{letter}\s*{number}(?!\d)'  # Không có số đằng sau
                if re.search(simple_pattern, device_lower):
                    continue
                else:
                    return False
        
        return True

    def _build_full_device_name(self, brand: str, model: str) -> str:
        """
        Xây dựng tên đầy đủ của device từ brand và model
        Giúp tăng độ chính xác khi so sánh với tên trong GSMArena
        
        Ví dụ:
            brand='apple', model='14 pro'  'apple iphone 14 pro'
            brand='samsung', model='s24 ultra'  'samsung galaxy s24 ultra'
            brand='xiaomi', model='note 13 pro'  'xiaomi redmi note 13 pro'
        """
        model_lower = model.lower()
        
        # Mapping brand  prefix theo cách đặt tên của GSMArena
        brand_prefixes = {
            'apple': 'apple iphone',
            'samsung': 'samsung galaxy',
            'huawei': 'huawei',
            'google': 'google pixel',
            'sony': 'sony xperia',
            'nokia': 'nokia',
            'lg': 'lg',
            'motorola': 'motorola',
            'asus': 'asus',
            'oneplus': 'oneplus',
            'nothing': 'nothing phone',
            'zte': 'zte',
            'tecno': 'tecno',
            'infinix': 'infinix',
            'masstel': 'masstel',
            'vsmart': 'vsmart',
            'bphone': 'bkav bphone',
        }
        
        # Xử lý đặc biệt cho Xiaomi (có nhiều sub-brand)
        if brand == 'xiaomi':
            if 'redmi' in model_lower:
                return f"xiaomi {model_lower}"
            elif 'poco' in model_lower:
                return f"xiaomi {model_lower}"
            elif 'note' in model_lower:
                # Redmi Note series
                return f"xiaomi redmi {model_lower}"
            elif model_lower.startswith('k') and model_lower[1:2].isdigit():
                # Redmi K series (K60, K70...)
                return f"xiaomi redmi {model_lower}"
            else:
                # Xiaomi number series (14 Ultra, 13 Pro...)
                return f"xiaomi {model_lower}"
        
        # Xử lý đặc biệt cho Oppo (có Reno, Find, A series)
        if brand == 'oppo':
            if 'reno' in model_lower:
                return f"oppo {model_lower}"
            elif 'find' in model_lower:
                return f"oppo {model_lower}"
            else:
                # A series (a58, a78...)
                return f"oppo {model_lower}"
        
        # Xử lý đặc biệt cho Vivo
        if brand == 'vivo':
            if 'iqoo' in model_lower or 'iq00' in model_lower:
                return f"vivo {model_lower}"
            else:
                return f"vivo {model_lower}"
        
        # Xử lý đặc biệt cho Realme
        if brand == 'realme':
            if model_lower.startswith('gt'):
                return f"realme {model_lower}"
            elif model_lower.startswith('c') or model_lower.startswith('narzo'):
                return f"realme {model_lower}"
            else:
                return f"realme {model_lower}"
        
        # Xử lý đặc biệt cho Asus (ROG Phone)
        if brand == 'asus':
            if 'rog' in model_lower:
                return f"asus {model_lower}"
            elif 'zenfone' in model_lower:
                return f"asus {model_lower}"
            else:
                return f"asus {model_lower}"
            
        # Xử lý đặc biệt cho OnePlus (Nord, Ace)
        if brand == 'oneplus':
            if 'nord' in model_lower:
                return f"oneplus {model_lower}"
            elif 'ace' in model_lower:
                return f"oneplus {model_lower}"
            else:
                return f"oneplus {model_lower}"
        
        # Các brand khác - dùng prefix từ mapping
        prefix = brand_prefixes.get(brand, brand)
        
        # Tránh lặp nếu model đã chứa brand/prefix
        if brand in model_lower or any(p in model_lower for p in prefix.split()):
            return f"{prefix.split()[0]} {model_lower}"
        
        return f"{prefix} {model_lower}"

    def _match_by_brand_model(self, product_name: str, brand: str, model: str) -> Optional[Tuple[str, str, float]]:
        if brand not in self.brand_models:
            return None
        
        best_match = None
        best_score = 0
        
        search_term = self._build_full_device_name(brand, model)
        
        # Chuẩn hóa search term
        search_term_normalized = self._normalize_text(search_term)
        search_tokens = set(search_term_normalized.split())
        
        for device in self.brand_models[brand]:
            device_name_lower = device['name_lower']
            device_normalized = self._normalize_text(device_name_lower)
            
            model_match = self._check_exact_model_match(model, device_name_lower)
            
            if model_match:
                # Calculate more precise score
                score = self._calculate_similarity(search_term, device_name_lower)
                
                # Bonus for exact model match
                if model == device_name_lower or f" {model} " in f" {device_name_lower} ":
                    score += 0.2
                
                # Bonus nếu các token quan trọng match
                device_tokens = set(device_normalized.split())
                matching_tokens = search_tokens & device_tokens
                if matching_tokens:
                    score += len(matching_tokens) * 0.05
                
                # Penalty nếu device name quá khác (quá dài hoặc quá ngắn)
                len_ratio = len(search_term) / max(len(device_name_lower), 1)
                if len_ratio < 0.3 or len_ratio > 3:
                    score *= 0.8
                
                if score > best_score:
                    best_score = score
                    best_match = (device['name'], device['key'], min(score, 0.95))
        
        return best_match if best_score > 0.3 else None
    
    def _match_by_fuzzy(self, product_name: str, brand: str = None) -> Optional[Tuple[str, str, float]]:
        name_normalized = self._normalize_text(product_name)
        
        candidates = []
        
        if brand and brand in self.brand_models:
            # Search within brand
            candidates = self.brand_models[brand]
        else:
            # Search all devices
            for brand_devices in self.brand_models.values():
                candidates.extend(brand_devices)
        
        best_match = None
        best_score = 0
        
        for device in candidates:
            score = self._calculate_similarity(name_normalized, device['name_lower'])
            
            if score > best_score:
                best_score = score
                best_match = (device['name'], device['key'], score)
        
        return best_match if best_score > 0.5 else None
    
    def _match_by_tokens(self, product_name: str) -> Optional[Tuple[str, str, float]]:
        name_normalized = self._normalize_text(product_name)
        tokens = name_normalized.split()
        
        # Filter significant tokens
        significant_tokens = [t for t in tokens if len(t) > 2 and not t.isdigit()]
        
        if not significant_tokens:
            return None
        
        # Find devices with matching tokens
        device_scores = {}
        
        for token in significant_tokens:
            if token in self.devices_index:
                for idx in self.devices_index[token]:
                    device_scores[idx] = device_scores.get(idx, 0) + 1
        
        if not device_scores:
            return None
        
        # Get best match
        best_idx = max(device_scores, key=device_scores.get)
        best_count = device_scores[best_idx]
        
        # Require at least 2 matching tokens
        if best_count < 2:
            return None
        
        row = self.devices_df.iloc[best_idx]
        score = best_count / len(significant_tokens)
        
        return (row['device_name'], row.get('key', ''), score)
    
    def get_specs(self, key: str) -> Optional[Dict]:
        if pd.isna(key) or not key:
            return None
        
        matches = self.devices_df[self.devices_df['key'] == key]
        
        if matches.empty:
            return None
        
        row = matches.iloc[0]
        
        return {
            'device_name': row.get('device_name'),
            'display_size': row.get('display_size'),
            'display_resolution': row.get('display_resolution'),
            'display_type': row.get('display_type'),
            'camera_main': row.get('camera_main'),
            'front_camera': row.get('front_camera'),
            'video': row.get('video'),
            'ram': row.get('ram'),
            'storage': row.get('storage'),
            'chipset': row.get('chipset'),
            'cpu': row.get('cpu'),
            'gpu': row.get('gpu'),
            'battery': row.get('battery'),
            'charging': row.get('charging'),
            'network': row.get('network'),
            'wifi': row.get('wifi'),
            'bluetooth': row.get('bluetooth'),
            'usb': row.get('usb'),
            'sensors': row.get('sensors'),
            'release_date': row.get('release_date'),
            'dimensions': row.get('dimensions'),
            'colors': row.get('colors'),
            'price_gsm': row.get('price'),
        }
    
    def match(self, product_id: str, product_name: str) -> MatchResult:
        """
        Match sản phẩm với device specs
        
        Thử các phương pháp theo thứ tự ưu tiên:
        1. Brand + Model number matching (highest confidence)
        2. Fuzzy matching within brand
        3. Token-based matching
        4. Global fuzzy matching
        """
        # Check cache
        cache_key = f"{product_id}:{product_name}"
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        # Extract brand
        brand = self._extract_brand(product_name)
        
        result = None
        match_method = "none"
        
        # Method 1: Brand + Model
        if brand:
            model = self._extract_model_number(product_name, brand)
            if model:
                match = self._match_by_brand_model(product_name, brand, model)
                if match:
                    result = match
                    match_method = "brand_model"
        
        # Method 2: Fuzzy within brand
        if result is None and brand:
            match = self._match_by_fuzzy(product_name, brand)
            if match and match[2] > 0.5:
                result = match
                match_method = "fuzzy_brand"
        
        # Method 3: Token matching
        if result is None:
            match = self._match_by_tokens(product_name)
            if match and match[2] > 0.4:
                result = match
                match_method = "token"
        
        # Method 4: Global fuzzy
        if result is None:
            match = self._match_by_fuzzy(product_name)
            if match and match[2] > 0.6:
                result = match
                match_method = "fuzzy_global"
        
        # Build result
        if result:
            device_name, key, confidence = result
            specs = self.get_specs(key)
            
            match_result = MatchResult(
                product_id=product_id,
                product_name=product_name,
                matched_device=device_name,
                matched_key=key,
                confidence=confidence,
                match_method=match_method,
                specs=specs
            )
        else:
            match_result = MatchResult(
                product_id=product_id,
                product_name=product_name,
                matched_device=None,
                matched_key=None,
                confidence=0.0,
                match_method="none",
                specs=None
            )
        
        # Cache result
        self.cache[cache_key] = match_result
        
        return match_result
    
    def match_products(self, products_df: pd.DataFrame, 
                       id_col: str = 'ID', 
                       name_col: str = 'Tên sản phẩm',
                       min_confidence: float = 0.7,
                       output_file: str = None,
                       skip_manual: bool = True) -> pd.DataFrame:
        # Load existing results nếu có
        existing_results = {}
        manual_count = 0
        
        if output_file and skip_manual and Path(output_file).exists():
            print(f" Loading existing results from: {output_file}")
            existing_df = pd.read_csv(output_file)
            
            # Lưu lại những sản phẩm đã match manual
            for _, row in existing_df.iterrows():
                if row['match_method'] == 'manual':
                    product_id = str(row['product_id'])
                    existing_results[product_id] = {
                        'product_id': product_id,
                        'product_name': row['product_name'],
                        'matched_key': row['matched_key'],
                        'matched_device': row['matched_device'],
                        'match_confidence': row['match_confidence'],
                        'match_method': 'manual',
                    }
                    manual_count += 1
            
            if manual_count > 0:
                print(f" Found {manual_count} manual matches. These will be preserved.")
        
        results = []
        matched_count = 0
        high_confidence_count = 0
        skipped_count = 0
        
        for idx, row in products_df.iterrows():
            product_id = str(row[id_col])
            product_name = str(row[name_col])
            
            # Kiểm tra xem sản phẩm đã được match manual chưa
            if product_id in existing_results:
                results.append(existing_results[product_id])
                skipped_count += 1
                if existing_results[product_id]['matched_device']:
                    matched_count += 1
                    high_confidence_count += 1
                continue
            
            match = self.match(product_id, product_name)
            
            if match.matched_device:
                matched_count += 1
            
            # Chỉ điền key và device_name nếu confidence >= min_confidence
            if match.confidence >= min_confidence:
                high_confidence_count += 1
                results.append({
                    'product_id': product_id,
                    'product_name': product_name,
                    'matched_key': match.matched_key,
                    'matched_device': match.matched_device,
                    'match_confidence': match.confidence,
                    'match_method': match.match_method,
                })
            else:
                # Không đạt ngưỡng -> không điền key và device_name
                results.append({
                    'product_id': product_id,
                    'product_name': product_name,
                    'matched_key': None,
                    'matched_device': None,
                    'match_confidence': match.confidence,
                    'match_method': f"below_threshold ({match.match_method})",
                })
        
        results_df = pd.DataFrame(results)
        
        print(f"\n Summary:")
        if skipped_count > 0:
            print(f"    Skipped (manual): {skipped_count}/{len(products_df)} ({skipped_count/len(products_df)*100:.1f}%)")
        print(f"    Total matched: {matched_count}/{len(products_df)} ({matched_count/len(products_df)*100:.1f}%)")
        print(f"    High confidence (>={min_confidence}): {high_confidence_count}/{len(products_df)} ({high_confidence_count/len(products_df)*100:.1f}%)")
        
        # Print method distribution (chỉ đếm những cái đạt ngưỡng)
        method_counts = results_df[results_df['match_confidence'] >= min_confidence]['match_method'].value_counts()
        print(f"\n Match method distribution (confidence >= {min_confidence}):")
        for method, count in method_counts.items():
            print(f"   {method}: {count} ({count/len(products_df)*100:.1f}%)")
        
        # Show confidence distribution
        print("\n Confidence distribution:")
        conf_ranges = [(0.9, 1.0), (0.8, 0.9), (0.7, 0.8), (0.5, 0.7), (0.0, 0.5)]
        for low, high in conf_ranges:
            count = len(results_df[(results_df['match_confidence'] >= low) & (results_df['match_confidence'] < high)])
            status = "" if low >= min_confidence else ""
            print(f"   {status} {low:.1f}-{high:.1f}: {count} ({count/len(products_df)*100:.1f}%)")
        
        return results_df


def improve_data_matching(min_confidence: float = 0.7, skip_manual: bool = True):

    print(" Improving Phone Specs Matching")
    print(f"️  Min confidence threshold: {min_confidence} ({min_confidence*100:.0f}%)")
    print(f" Skip manual matches: {skip_manual}")
    
    # Load products
    products_file = Path("data/processed/processed_products.csv")
    if not products_file.exists():
        print(" processed_products.csv not found. Run rag_data_processing.py first.")
        return
    
    products_df = pd.read_csv(products_file)
    print(f" Loaded {len(products_df)} products")
    
    # Initialize matcher
    matcher = PhoneSpecsMatcher()
    
    # Define output file
    output_file = Path("data/processed/products_with_specs.csv")
    
    # Match products với min_confidence
    print("\n Matching products with device specs...")
    matched_df = matcher.match_products(
        products_df, 
        min_confidence=min_confidence,
        output_file=str(output_file),
        skip_manual=skip_manual
    )
    
    # Save improved data
    matched_df.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"\n Saved to: {output_file}")
    
    # Show sample HIGH confidence matches
    print(f"\n Sample HIGH confidence matches (>= {min_confidence}):")
    sample = matched_df[
        (matched_df['matched_device'].notna()) & 
        (matched_df['match_confidence'] >= min_confidence)
    ].head(10)
    
    for _, row in sample.iterrows():
        print(f"  {row['Tên sản phẩm'][:50]}...")
        print(f"     {row['matched_device']} (confidence: {row['match_confidence']:.2f}, method: {row['match_method']})")
        if row.get('chipset'):
            print(f"     Chip: {row['chipset']}")
        print()
    
    # Show sample LOW confidence (rejected)
    print(f"\n Sample REJECTED matches (< {min_confidence}):")
    rejected = matched_df[
        (matched_df['match_confidence'] > 0) & 
        (matched_df['match_confidence'] < min_confidence)
    ].head(5)
    
    for _, row in rejected.iterrows():
        print(f"   {row['Tên sản phẩm'][:50]}...")
        print(f"     (confidence: {row['match_confidence']:.2f} - below threshold)")
    
    return matched_df



if __name__ == "__main__":
    improve_data_matching()
