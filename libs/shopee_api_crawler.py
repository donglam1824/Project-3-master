import requests
import json
import time
import random
from typing import Optional, Dict, Any
from urllib.parse import urljoin
from libs.features_calculation import (
    calculate_shop_age,
    calculate_days_since,
    calculate_trust_score,
    calculate_service_score,
    calculate_overall_score,
    assess_risk_level
)

class ShopeeAPICrawler:
    """
    Shopee API Crawler class for fetching shop and product data via official API endpoints.
    This approach is faster and more reliable than Selenium-based crawling.
    """
    
    def __init__(self, 
                 base_url: str = "https://shopee.vn",
                 request_delay: float = 1.0,
                 max_retries: int = 3):
        """
        Initialize the Shopee API Crawler.
        
        Args:
            base_url (str): Base URL for Shopee API
            request_delay (float): Delay between requests in seconds
            max_retries (int): Maximum number of retry attempts
        """
        self.base_url = base_url
        self.request_delay = request_delay
        self.max_retries = max_retries
        self.session = requests.Session()
        
        # Setup realistic headers
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': 'https://shopee.vn/',
            'Origin': 'https://shopee.vn',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin'
        }
        
        self.session.headers.update(self.headers)
    
    def _make_request(self, url: str, params: Optional[Dict] = None) -> Optional[Dict[str, Any]]:
        """
        Make HTTP request with retry logic and error handling.
        
        Args:
            url (str): API endpoint URL
            params (Dict, optional): Query parameters
            
        Returns:
            Dict or None: JSON response or None if failed
        """
        for attempt in range(self.max_retries):
            try:
                # Add random delay to avoid rate limiting
                if attempt > 0:
                    delay = self.request_delay * (2 ** attempt) + random.uniform(0.5, 1.5)
                    print(f"Retry {attempt + 1}, waiting {delay:.2f}s...")
                    time.sleep(delay)
                else:
                    time.sleep(self.request_delay + random.uniform(0.1, 0.3))
                
                response = self.session.get(url, params=params, timeout=30)
                response.raise_for_status()
                
                # Parse JSON response
                json_data = response.json()
                
                if json_data.get('error'):
                    print(f"API Error: {json_data.get('error_msg', 'Unknown error')}")
                    return None
                
                return json_data
                
            except requests.exceptions.RequestException as e:
                print(f"Request error (attempt {attempt + 1}): {e}")
                if attempt == self.max_retries - 1:
                    print(f"Max retries reached for URL: {url}")
                    return None
            
            except json.JSONDecodeError as e:
                print(f"JSON decode error: {e}")
                return None
        
        return None
    
    def get_shop_base_info(self, shop_id: str) -> Optional[Dict[str, Any]]:
        """
        Get basic shop information.
        
        Args:
            shop_id (str): Shop ID
            
        Returns:
            Dict or None: Shop base information or None if failed
        """
        url = urljoin(self.base_url, "/api/v4/shop/get_shop_base")
        params = {"shopid": shop_id}
        shop_data = {}
        
        print(f"Fetching shop base info for shop ID: {shop_id}")
        response_data = self._make_request(url, params)
        
        if response_data and 'data' in response_data:
            data = response_data['data']
            shop_data['shop_id'] = shop_id
            shop_data['name'] = data.get('name', '')
            shop_data['follower_count'] = data.get('follower_count', 0)
            shop_data['description'] = data.get('description', '')
            shop_data['item_count'] = data.get('item_count', 0)
            shop_data['response_rate'] = data.get('response_rate', 0)
            shop_data['rating_star'] = data.get('rating_star', 0.0)
            shop_data['rating_normal'] = data.get('shop_rating', {}).get('rating_normal', 0.0)
            shop_data['rating_good'] = data.get('shop_rating', {}).get('rating_good', 0.0)
            shop_data['rating_bad'] = data.get('shop_rating', {}).get('rating_bad', 0.0)
            return shop_data

        return None
    
    def get_shop_detail_info(self, shop_id: str) -> Optional[Dict[str, Any]]:
        url = urljoin(self.base_url, "/api/v4/shop/get_shop_detail")
        params = {"shopid": shop_id}
        
        response_data = self._make_request(url, params)
        
        if not response_data or 'data' not in response_data:
            return None
        
        data = response_data['data']
        shop_rating = data.get('shop_rating', {}) if isinstance(data.get('shop_rating'), dict) else {}
        
        shop_features = {
            # === IDENTITY ===
            'shop_id': shop_id,
            'name': data.get('name', ''),
            'shop_location': data.get('shop_location', ''),
            'country': data.get('country', 'VN'),
            
            # === TRUST SIGNALS (Weight: 40%) ===
            'rating_star': data.get('rating_star', 0.0),
            'rating_good': shop_rating.get('rating_good', 0),
            'rating_bad': shop_rating.get('rating_bad', 0),
            'rating_normal': shop_rating.get('rating_normal', 0),
            'total_ratings': (
                shop_rating.get('rating_good', 0) +
                shop_rating.get('rating_bad', 0) +
                shop_rating.get('rating_normal', 0)
            ),
            
            # === SERVICE QUALITY (Weight: 30%) ===
            'response_rate': data.get('response_rate', 0),
            'response_time': data.get('response_time', 0),
            'preparation_time': data.get('preparation_time', 0),
            'cancellation_rate': data.get('cancellation_rate', 0),
            'show_low_fulfillment_warning': data.get('show_low_fulfillment_warning', False),
            
            # === POPULARITY (Weight: 15%) ===
            'follower_count': data.get('follower_count', 0),
            'item_count': data.get('item_count', 0),
            
            # === VERIFICATION (Weight: 10%) ===
            'is_verified': data.get('is_shopee_verified', False),
            'is_official': data.get('is_official_shop', False),
            'is_preferred_plus': data.get('is_preferred_plus_seller', False),
            
            # === ACTIVITY STATUS (Weight: 5%) ===
            'is_semi_inactive': data.get('is_semi_inactive', False),
            'visibility': data.get('visibility', 0),
            'warning': data.get('warning', 0),
            'last_active_time': data.get('last_active_time', 0),
            
            # === TEMPORAL FEATURES ===
            'shop_age_days': calculate_shop_age(data.get('ctime', 0)),
            'days_since_update': calculate_days_since(data.get('mtime', 0)),
            'has_new_products': data.get('show_new_arrival_items', False),
            'latest_product_days': calculate_days_since(data.get('latest_item_ctime', 0)),
            
            # === PROMOTIONAL FEATURES ===
            'has_active_sale': any([
                data.get('has_shopee_flash_sale', False),
                data.get('has_in_shop_flash_sale', False),
                data.get('has_brand_sale', False)
            ]),
            'has_flash_sale': data.get('has_flash_sale', False),
            'min_discount': data.get('campaign_hot_deal_discount_min', 0),
        }
        
        # === CALCULATED SCORES ===
        shop_features['trust_score'] = calculate_trust_score(shop_features)
        shop_features['service_score'] = calculate_service_score(shop_features)
        shop_features['overall_score'] = calculate_overall_score(shop_features)
        shop_features['risk_level'] = assess_risk_level(shop_features)
        
        return shop_features
    
    def get_shop_products(self, shop_id: str, offset: int = 0, limit: int = 30) -> Optional[Dict[str, Any]]:
        """
        Get shop products.
        
        Args:
            shop_id (str): Shop ID
            offset (int): Offset for pagination
            limit (int): Number of products to fetch (max 60)
            
        Returns:
            Dict or None: Shop products data or None if failed
        """
        url = urljoin(self.base_url, "/api/v4/shop/search_items")
        params = {
            "shopid": shop_id,
            "offset": offset,
            "limit": min(limit, 60),  # Shopee API limit
            "order": "desc",
            "sort_by": "ctime"
        }
        
        print(f"Fetching shop products for shop ID: {shop_id} (offset: {offset}, limit: {limit})")
        response_data = self._make_request(url, params)
        
        if response_data and 'data' in response_data:
            return response_data['data']
        
        return None
    
    def get_product_detail(self, item_id: str, shop_id: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed product information.
        
        Args:
            item_id (str): Product item ID
            shop_id (str): Shop ID
            
        Returns:
            Dict or None: Product detail data or None if failed
        """
        url = urljoin(self.base_url, "api/v4/pdp/get_pc")
        params = {
            "item_id": item_id,
            "shop_id": shop_id
        }
        
        print(f"Fetching product detail for item ID: {item_id}, shop ID: {shop_id}")
        response_data = self._make_request(url, params)
        
        if response_data and 'data' in response_data:
            return response_data['data']
        
        return None
    
    def save_data_to_json(self, shop_data: Dict[str, Any], filename: str) -> bool:
        """
        Save shop data to JSON file.
        
        Args:
            shop_data (Dict): Shop data to save
            filename (str): Output filename
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(shop_data, f, ensure_ascii=False, indent=2)
            
            print(f"Shop data saved to: {filename}")
            return True
        
        except Exception as e:
            print(f"Error saving shop data: {e}")
            return False
    
    def close(self):
        """Close the session."""
        if self.session:
            self.session.close()
            print("Session closed.")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

if __name__ == "__main__":
    # Test the crawler
    test_shop_id = "189268414"
    
    with ShopeeAPICrawler() as crawler:
        # Test base info
        shop_data = crawler.get_shop_base_info(test_shop_id)
        print(json.dumps(shop_data, indent=2, ensure_ascii=False))