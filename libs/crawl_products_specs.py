import os
import time
import pandas as pd
import signal
import sys
from libs.gsm_arena_api import GSMArenaAPI
from typing import Dict, Any

INPUT_DIR = 'data/products'
OUTPUT_DIR = 'data/phone_models'

COLUMN_ORDER = [
    'key', 'device_name', 'device_image', 
    'display_size', 'display_res', 'display_type', 'display_protection',
    'camera', 'video', 'main_camera_detail', 'camera_features',
    'selfie_camera_detail', 'ram', 'chipset', 'cpu', 'gpu',
    'battery', 'battery_type', 'release_date', 'body', 'os_type',
    'storage', 'network_technology', '5g_bands', 'wlan', 'bluetooth',
    'usb', 'sensors', 'colors', 'price'
]

def extract_phone_details(device_detail: Dict[str, Any]) -> Dict[str, Any]:
    """
    Trích xuất thông tin chi tiết từ response API
    """
    if not device_detail or device_detail.get('status') != 200:
        return {}
    
    data = device_detail.get('data', {})
    
    # Thông tin cơ bản
    details = {
        'key': data.get('key', ''),
        'device_name': data.get('device_name', ''),
        'device_image': data.get('device_image', ''),
        'display_size': data.get('display_size', ''),
        'display_res': data.get('display_res', ''),
        'camera': data.get('camera', ''),
        'video': data.get('video', ''),
        'ram': data.get('ram', ''),
        'chipset': data.get('chipset', ''),
        'battery': data.get('battery', ''),
        'battery_type': data.get('batteryType', ''),
        'release_date': data.get('release_date', ''),
        'body': data.get('body', ''),
        'os_type': data.get('os_type', ''),
        'storage': data.get('storage', ''),

    }
    
    # Trích xuất thông tin chi tiết từ more_specification
    more_specs = data.get('more_specification', [])
    
    for section in more_specs:
        section_title = section.get('title', '')
        
        if section_title == 'Network':
            for item in section.get('data', []):
                if item.get('title') == 'Technology':
                    details['network_technology'] = ', '.join(item.get('data', []))
                elif item.get('title') == '5G bands':
                    details['5g_bands'] = ', '.join(item.get('data', []))
        
        elif section_title == 'Display':
            for item in section.get('data', []):
                if item.get('title') == 'Type':
                    details['display_type'] = ', '.join(item.get('data', []))
                elif item.get('title') == 'Protection':
                    details['display_protection'] = ', '.join(item.get('data', []))
        
        elif section_title == 'Platform':
            for item in section.get('data', []):
                if item.get('title') == 'CPU':
                    details['cpu'] = ', '.join(item.get('data', []))
                elif item.get('title') == 'GPU':
                    details['gpu'] = ', '.join(item.get('data', []))
        
        elif section_title == 'Main Camera':
            for item in section.get('data', []):
                if item.get('title') == 'Triple' or item.get('title') == 'Dual':
                    details['main_camera_detail'] = ' | '.join(item.get('data', []))
                elif item.get('title') == 'Features':
                    details['camera_features'] = ', '.join(item.get('data', []))
        
        elif section_title == 'Selfie camera':
            for item in section.get('data', []):
                if item.get('title') == 'Single':
                    details['selfie_camera_detail'] = ' | '.join(item.get('data', []))
        
        elif section_title == 'Comms':
            for item in section.get('data', []):
                if item.get('title') == 'WLAN':
                    details['wlan'] = ', '.join(item.get('data', []))
                elif item.get('title') == 'Bluetooth':
                    details['bluetooth'] = ', '.join(item.get('data', []))
                elif item.get('title') == 'USB':
                    details['usb'] = ', '.join(item.get('data', []))
        
        elif section_title == 'Features':
            for item in section.get('data', []):
                if item.get('title') == 'Sensors':
                    details['sensors'] = ', '.join(item.get('data', []))
        
        elif section_title == 'Misc':
            for item in section.get('data', []):
                if item.get('title') == 'Colors':
                    details['colors'] = ', '.join(item.get('data', []))
                elif item.get('title') == 'Price':
                    details['price'] = ', '.join(item.get('data', []))
    
    return details


def get_processed_keys(output_file: str) -> set:
    """
    Lấy danh sách các key đã xử lý từ file output
    """
    if os.path.exists(output_file):
        try:
            df_done = pd.read_csv(output_file, encoding='utf-8-sig', usecols=['key'])
            return set(df_done['key'].dropna().astype(str).tolist())
        except Exception as e:
            print(f"[WARN] Không đọc được key từ {output_file}: {e}")
            return set()
    return set()


def save_batch(devices_detail: list, output_file: str):
    """
    Lưu một batch thiết bị vào file CSV, đảm bảo có header.
    """
    if not devices_detail:
        return
    df_batch = pd.DataFrame(devices_detail)

    file_exists = os.path.exists(output_file)
    file_has_content = file_exists and os.path.getsize(output_file) > 0

    # Đảm bảo tất cả các cột trong COLUMN_ORDER đều tồn tại (thêm NaN nếu thiếu)
    for col in COLUMN_ORDER:
        if col not in df_batch.columns:
            df_batch[col] = ''
    
    # Sắp xếp theo đúng thứ tự COLUMN_ORDER
    df_batch = df_batch[COLUMN_ORDER]
    
    # Ghi append, nhưng header chỉ khi file chưa tồn tại hoặc rỗng
    df_batch.to_csv(
        output_file,
        index=False,
        encoding='utf-8-sig',
        mode='a',              # luôn append (tạo mới nếu chưa có)
        header=not file_has_content
    )
    print(f" Đã lưu {len(devices_detail)} thiết bị vào {output_file}")


def crawl_products_specs(input_file: str, output_file: str, batch_size: int = 100):
    """
    Crawl thông số kỹ thuật điện thoại với checkpoint mỗi batch_size thiết bị
    
    Args:
        input_file: File CSV chứa danh sách thiết bị cần crawl
        output_file: File CSV để lưu kết quả
        batch_size: Số lượng thiết bị lưu mỗi lần (mặc định 100)
    """
    api = GSMArenaAPI()

    df = pd.read_csv(input_file, encoding='utf-8-sig')
    if 'key' not in df.columns:
        print("[ERROR] File input không có cột 'key'.")
        return

    processed_keys = get_processed_keys(output_file)
    print(f"Đã tìm thấy {len(processed_keys)} thiết bị đã xử lý trước đó")

    df['key'] = df['key'].astype(str)
    df_to_process = df[~df['key'].isin(processed_keys)].copy()

    total_devices = len(df_to_process)
    print(f"Còn {total_devices} thiết bị cần xử lý")

    if total_devices == 0:
        print("Không còn thiết bị mới. Kết thúc.")
        return pd.read_csv(output_file, encoding='utf-8-sig') if os.path.exists(output_file) else df.head(0)

    devices_detail = []
    processed_count = 0

    # Xử lý signal Ctrl+C
    def signal_handler(sig, frame):
        print(f"\n\n[INTERRUPT] Đã nhận Ctrl+C! Đang lưu {len(devices_detail)} thiết bị trong batch hiện tại...")
        if devices_detail:
            save_batch(devices_detail, output_file)
            print(f"[SUCCESS] Đã lưu thành công {len(devices_detail)} thiết bị trước khi thoát")
        else:
            print("[INFO] Không có thiết bị nào trong batch để lưu")
        print(f"[INFO] Tổng số thiết bị đã xử lý: {processed_count}/{total_devices}")
        print("Thoát chương trình...")
        sys.exit(0)
    
    # Đăng ký signal handler
    signal.signal(signal.SIGINT, signal_handler)

    try:
        for _, row in df_to_process.iterrows():
            key = str(row['key']).strip()
            print(f"[{processed_count+1}/{total_devices}] Lấy chi tiết cho: {key}")

            device_detail = api.post_device_detail(key)
            if not isinstance(device_detail, dict) or device_detail.get('status') != 200:
                print(f"   Bỏ qua {key} (response: {device_detail})")
                continue

            details = extract_phone_details(device_detail)
            if 'key' not in details or not details['key']:
                details['key'] = key

            devices_detail.append(details)
            processed_count += 1

            # Flush batch
            if len(devices_detail) >= batch_size:
                save_batch(devices_detail, output_file)
                devices_detail.clear()
                # Nhẹ nhàng giảm tải API
                time.sleep(0.5)

        # Lưu batch cuối cùng (nếu có)
        if devices_detail:
            save_batch(devices_detail, output_file)

        print(f"\n{'='*60}")
        print(f" Hoàn thành! Đã xử lý {processed_count} thiết bị mới")
        print(f" Tổng số thiết bị trong file: {len(get_processed_keys(output_file))}")
        print(f"{'='*60}")

    except Exception as e:
        print(f"\n[ERROR] Lỗi không mong muốn: {e}")
        if devices_detail:
            print(f"Đang lưu {len(devices_detail)} thiết bị trong batch...")
            save_batch(devices_detail, output_file)

    return pd.read_csv(output_file, encoding='utf-8-sig')

if __name__ == "__main__":
    input_file = "data/devices/devices.csv"
    output_file = "data/devices/devices_detail.csv"
    crawl_products_specs(input_file, output_file, batch_size=100)