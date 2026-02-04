import requests
import json
import time
import csv
from datetime import datetime
from pathlib import Path

class PriceHistoryCrawler:
    def __init__(self):
        self.api_url = "https://linhkaadz.com/api/check-price"
        self.headers = {
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        self.output_dir = Path("data/price_history")
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def crawl_price_history(self, product_link):
        """
        Crawl price history for a given Shopee product link
        
        Args:
            product_link: Full Shopee product URL
        
        Returns:
            dict: API response with price history data
        """
        payload = {
            "link": product_link
        }
        
        try:
            print(f"Crawling price history for: {product_link}")
            response = requests.post(
                self.api_url,
                json=payload,
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                print(f"✓ Successfully retrieved price history")
                return data
            else:
                print(f"✗ Error: Status code {response.status_code}")
                print(f"Response: {response.text}")
                return None
                
        except Exception as e:
            print(f"✗ Exception occurred: {str(e)}")
            return None
    
    def save_price_history(self, product_link, data):
        """Save or update price history data to JSON file"""
        if not data:
            print("No data to save")
            return
        
        # Extract product ID from link or use stored product_id
        product_id = data.get('product_id', 'N/A')
        if product_id == 'N/A':
            try:
                product_id = product_link.split('.')[-1].split('?')[0]
            except:
                product_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # File paths (without timestamp - one file per product)
        json_file = self.output_dir / f"price_history_{product_id}.json"
        
        # Check if file exists and merge data
        if json_file.exists():
            print(f"Found existing file, merging data...")
            with open(json_file, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
            
            # Merge price history
            merged_data = self.merge_price_history(existing_data, data)
        else:
            print(f"Creating new file...")
            merged_data = data
        
        # Add last update timestamp
        merged_data['last_updated'] = datetime.now().isoformat()
        
        # Save merged JSON
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(merged_data, f, ensure_ascii=False, indent=2)
        print(f"✓ Saved/Updated JSON: {json_file}")
    
    def merge_price_history(self, existing_data, new_data):
        """Merge new price history with existing data"""
        # Handle API response structure
        if 'data' in new_data and 'history' in new_data['data']:
            new_prices = new_data['data']['history'].get('prices', [])
            new_timestamps = new_data['data']['history'].get('timestamps', [])
            
            # Get existing prices and timestamps
            if 'data' in existing_data and 'history' in existing_data['data']:
                existing_prices = existing_data['data']['history'].get('prices', [])
                existing_timestamps = existing_data['data']['history'].get('timestamps', [])
            else:
                existing_prices = []
                existing_timestamps = []
            
            # Create a set of existing timestamps to avoid duplicates
            existing_ts_set = set(existing_timestamps)
            
            # Add only new data points
            for price, timestamp in zip(new_prices, new_timestamps):
                if timestamp not in existing_ts_set:
                    existing_prices.append(price)
                    existing_timestamps.append(timestamp)
                    existing_ts_set.add(timestamp)
            
            # Sort by timestamp
            sorted_data = sorted(zip(existing_timestamps, existing_prices))
            sorted_timestamps, sorted_prices = zip(*sorted_data) if sorted_data else ([], [])
            
            # Update the data structure
            if 'data' not in existing_data:
                existing_data['data'] = {}
            if 'history' not in existing_data['data']:
                existing_data['data']['history'] = {}
            
            existing_data['data']['history']['prices'] = list(sorted_prices)
            existing_data['data']['history']['timestamps'] = list(sorted_timestamps)
            
            # Update product info from new data if available
            if 'data' in new_data and 'product' in new_data['data']:
                existing_data['data']['product'] = new_data['data']['product']
            
            # Keep metadata
            if 'product_name' in new_data:
                existing_data['product_name'] = new_data['product_name']
            if 'product_id' in new_data:
                existing_data['product_id'] = new_data['product_id']
        
        return existing_data
    

    
    def crawl_from_csv(self, csv_file, start_index=0, limit=None):
        """
        Crawl price history from CSV file with product links
        
        Args:
            csv_file: Path to CSV file containing product links
            start_index: Starting index (0-based) for crawling (default: 0)
            limit: Maximum number of products to crawl (default: None - all)
        """
        try:
            with open(csv_file, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                products = list(reader)
            
            print(f"Found {len(products)} products in CSV")
            
            # Debug: Print column names
            if products:
                print(f"CSV Columns: {list(products[0].keys())}")
                print(f"First product ID: '{products[0].get('ID')}'")
            
            # Apply start_index and limit
            end_index = len(products) if limit is None else min(start_index + limit, len(products))
            products_to_crawl = products[start_index:end_index]
            
            print(f"Crawling products from index {start_index} to {end_index-1} ({len(products_to_crawl)} products)")
            
            success_count = 0
            error_count = 0
            
            for i, product in enumerate(products_to_crawl, 1):
                actual_index = start_index + i
                link = product.get('Link sản phẩm', '').strip()
                product_name = product.get('Tên sản phẩm', 'N/A')
                product_id = product.get('ID', 'N/A')
                
                if not link:
                    print(f"\n[{i}/{len(products_to_crawl)}] Skipping - No link found")
                    error_count += 1
                    continue
                
                print(f"\n[{i}/{len(products_to_crawl)}] (Index: {actual_index}) Processing...")
                print(f"Product: {product_name[:60]}...")
                print(f"ID: {product_id}")
                
                data = self.crawl_price_history(link)
                if data:
                    # Add product info to data
                    if isinstance(data, dict):
                        data['product_name'] = product_name
                        data['product_id'] = product_id
                    
                    self.save_price_history(link, data)
                    success_count += 1
                else:
                    error_count += 1
                
                # Rate limiting
                if i < len(products_to_crawl):
                    time.sleep(4)
            
            print(f"\n{'='*60}")
            print(f"Completed: {success_count} successful, {error_count} errors")
            print(f"{'='*60}")
            
        except FileNotFoundError:
            print(f"File not found: {csv_file}")
        except Exception as e:
            print(f"Error: {str(e)}")
            import traceback
            traceback.print_exc()


def main():
    # Example usage
    crawler = PriceHistoryCrawler()
    
    # Crawl from CSV file
    csv_file = r"data\processed\unique_products.csv"
    
    print("=== Crawling Price History from CSV ===\n")
    
    crawler.crawl_from_csv(csv_file, start_index=0)


if __name__ == "__main__":
    main()
