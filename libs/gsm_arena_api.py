import requests
import random
import json
import pandas as pd

class GSMArenaAPI:
    def __init__(self):
        self.base_url = "https://script.google.com/macros/s/AKfycbxNu27V2Y2LuKUIQMK8lX1y0joB6YmG6hUwB1fNeVbgzEh22TcDGrOak03Fk3uBHmz-/exec"
        
    def make_request(self, params=None, json_data=None):
        try:
            if json_data:
                # POST request với JSON body
                response = requests.post(
                    self.base_url, 
                    json=json_data,
                )
            else:
                # GET request với query params
                response = requests.get(self.base_url, params=params)
            
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Request failed: {e}")
            return None
        
    def get_brand_list(self):
        params = {
            "route": "brand-list"
        }
        return self.make_request(params)
    
    def get_device_list(self):
        params = {
            "route": "device-list"
        }
        return self.make_request(params)
        
    def post_device_list_by_brand(self, brand_id, brand_name, page=1):
        json_data = {
            "route": "device-list-by-brand",
            "brand_id": brand_id,
            "brand_name": brand_name,
            "page": page
        }
        return self.make_request(json_data=json_data)
    
    def post_device_detail(self, key):
        json_data = {
            "route": "device-detail",
            "key": key
        }
        return self.make_request(json_data=json_data)


def update_devices_by_brands(brand_names: list):
    """
    Cập nhật devices.csv theo danh sách brand cụ thể
    
    Args:
        brand_names: Danh sách tên brand cần cập nhật
                    Ví dụ: ['Samsung', 'Apple', 'Xiaomi', 'Oppo', 'Vivo']
    
    Usage:
        from libs.gsm_arena_api import update_devices_by_brands
        update_devices_by_brands(['Samsung', 'Apple', 'Xiaomi'])
    """
    import os
    
    api = GSMArenaAPI()
    
    # Chuẩn hóa brand names (lowercase để so sánh)
    brand_names_lower = [b.lower() for b in brand_names]
    
    print("=" * 60)
    print(f" Updating devices for brands: {', '.join(brand_names)}")
    print("=" * 60)
    
    # Lấy danh sách brand từ API
    print("\n Getting brand list from API...")
    brands_response = api.get_brand_list()
    
    if not brands_response or not isinstance(brands_response, dict):
        print(" Failed to get brand list")
        return
    
    brands = brands_response.get('data', [])
    
    # Lọc các brand cần cập nhật
    selected_brands = []
    for brand in brands:
        if isinstance(brand, dict):
            brand_name = brand.get('brand_name', '')
            if brand_name.lower() in brand_names_lower:
                selected_brands.append(brand)
    
    if not selected_brands:
        print(f" No matching brands found for: {brand_names}")
        print(f"   Available brands: {[b.get('brand_name') for b in brands[:20]]}...")
        return
    
    print(f" Found {len(selected_brands)} matching brands: {[b.get('brand_name') for b in selected_brands]}")
    
    # Load existing devices
    devices_file = "data/devices/devices.csv"
    existing_devices = []
    existing_keys = set()
    
    if os.path.exists(devices_file):
        existing_df = pd.read_csv(devices_file)
        existing_devices = existing_df.to_dict('records')
        existing_keys = set(existing_df['key'].astype(str))
        print(f" Loaded {len(existing_devices)} existing devices")
    
    # Lấy devices mới cho các brand được chọn
    new_devices = []
    updated_count = 0
    
    for brand in selected_brands:
        brand_id = brand.get('brand_id')
        brand_name = brand.get('brand_name')
        
        print(f"\n Getting devices for: {brand_name}...")
        
        # Lấy tất cả pages
        page = 1
        brand_devices = []
        
        while True:
            devices_response = api.post_device_list_by_brand(brand_id, brand_name, page)

            if not devices_response or not isinstance(devices_response, dict):
                break

            if devices_response.get('status') == 429:
                print("   Rate limit exceeded. Stopping further requests.")
                break
            
            device_list = devices_response.get('data', {}).get('device_list', [])
            
            if not device_list:
                break
            
            brand_devices.extend(device_list)
            
            # Check if there are more pages
            total_page = devices_response.get('data', {}).get('total_page', 1)
            if page >= total_page:
                break
            
            page += 1
        
        print(f"    Found {len(brand_devices)} devices")
        
        # Đếm devices mới
        for device in brand_devices:
            device_key = str(device.get('key', ''))
            if device_key and device_key not in existing_keys:
                new_devices.append(device)
                existing_keys.add(device_key)
                updated_count += 1
    
    # Merge và lưu
    if new_devices:
        all_devices = existing_devices + new_devices
        df = pd.DataFrame(all_devices)
        df.to_csv(devices_file, index=False, encoding='utf-8-sig')
        print(f"\n Added {updated_count} new devices")
        print(f" Total devices saved: {len(all_devices)}")
    else:
        print(f"\n No new devices found. Existing: {len(existing_devices)}")
    
    return new_devices
    
def main():
    import os
    
    api = GSMArenaAPI()
    
    print("=" * 60)
    print(" Updating all devices from all brands")
    print("=" * 60)
    
    # Load brands từ file
    brands = pd.read_csv("data/brands/target_brands.csv").to_dict('records')
    print(f"\n Loaded {len(brands)} brands from file")
    
    # Load existing devices
    devices_file = "data/devices/devices.csv"
    existing_devices = []
    existing_keys = set()
    
    if os.path.exists(devices_file):
        existing_df = pd.read_csv(devices_file)
        existing_devices = existing_df.to_dict('records')
        existing_keys = set(existing_df['key'].astype(str))
        print(f" Loaded {len(existing_devices)} existing devices")
    
    # Lấy devices mới cho tất cả brands
    new_devices = []
    updated_count = 0
    
    if brands and isinstance(brands, list):
        for brand in brands:
            if isinstance(brand, dict):
                brand_id = brand.get('brand_id')
                brand_name = brand.get('brand_name')
                
                print(f"\n Getting devices for: {brand_name}...")
                
                # Lấy tất cả pages
                page = 1
                brand_devices = []
                
                while True:
                    devices_response = api.post_device_list_by_brand(brand_id, brand_name, page)
                    
                    if not devices_response or not isinstance(devices_response, dict):
                        break

                    if devices_response.get('status') == 429:
                        print("   Rate limit exceeded. Stopping further requests.")
                        break
                    
                    device_list = devices_response.get('data', {}).get('device_list', [])
                    
                    if not device_list:
                        break
                    
                    brand_devices.extend(device_list)
                    
                    # Check if there are more pages
                    total_page = devices_response.get('data', {}).get('total_page', 1)
                    if page >= total_page:
                        break
                    
                    page += 1
                
                print(f"    Found {len(brand_devices)} devices")
                
                # Đếm devices mới
                for device in brand_devices:
                    device_key = str(device.get('key', ''))
                    if device_key and device_key not in existing_keys:
                        new_devices.append(device)
                        existing_keys.add(device_key)
                        updated_count += 1
    
    # Merge và lưu
    if new_devices:
        all_devices = existing_devices + new_devices
        df = pd.DataFrame(all_devices)
        df.to_csv(devices_file, index=False, encoding='utf-8-sig')
        print(f"\n Added {updated_count} new devices")
        print(f" Total devices saved: {len(all_devices)}")
    else:
        print(f"\n No new devices found. Existing: {len(existing_devices)}")

if __name__ == "__main__":
    main()