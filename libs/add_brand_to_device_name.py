import pandas as pd
import os

def add_brand_to_device_name():
    """
    Đọc file devices.csv và brands.csv, sau đó thêm tên thương hiệu 
    vào đầu mỗi device name
    """
    # Đường dẫn đến các file
    devices_file = 'data/devices/devices.csv'
    brands_file = 'data/brands/brands.csv'
    output_file = 'data/devices/devices_with_brand.csv'
    
    # Đọc file CSV
    print("Đang đọc file devices.csv...")
    devices_df = pd.read_csv(devices_file)
    
    print("Đang đọc file brands.csv...")
    brands_df = pd.read_csv(brands_file)
    
    # Tạo dictionary mapping từ brand key sang brand name
    brand_mapping = dict(zip(brands_df['key'], brands_df['brand_name']))
    
    print(f"\nTổng số thiết bị: {len(devices_df)}")
    print(f"Tổng số thương hiệu: {len(brand_mapping)}")
    
    # Hàm để trích xuất brand key từ device key
    def extract_brand_key(device_key):
        """
        Trích xuất brand key từ device key
        Ví dụ: 'acer_betouch_e100-2959' -> 'acer'
        """
        if pd.isna(device_key):
            return None
        # Lấy phần trước dấu gạch dưới đầu tiên
        parts = str(device_key).split('_', 1)
        return parts[0] if parts else None
    
    # Hàm để thêm brand vào device name
    def add_brand_prefix(row):
        """
        Thêm tên thương hiệu vào đầu device name nếu chưa có
        """
        device_name = row['device_name']
        device_key = row['key']
        
        # Trích xuất brand key
        brand_key = extract_brand_key(device_key)
        
        if brand_key and brand_key in brand_mapping:
            brand_name = brand_mapping[brand_key]
            
            # Kiểm tra xem device name đã có brand chưa
            if not device_name.startswith(brand_name):
                return f"{brand_name} {device_name}"
        
        return device_name
    
    # Tạo cột mới với brand name
    print("\nĐang xử lý thêm tên thương hiệu...")
    devices_df['device_name_with_brand'] = devices_df.apply(add_brand_prefix, axis=1)
    
    # Thống kê
    changed_count = (devices_df['device_name'] != devices_df['device_name_with_brand']).sum()
    print(f"Số thiết bị đã được thêm tên thương hiệu: {changed_count}")
    
    # Hiển thị một số ví dụ
    print("\n=== Một số ví dụ trước và sau ===")
    sample_df = devices_df[devices_df['device_name'] != devices_df['device_name_with_brand']].head(10)
    for idx, row in sample_df.iterrows():
        print(f"\nTrước: {row['device_name']}")
        print(f"Sau:   {row['device_name_with_brand']}")
    
    # Cập nhật cột device_name với giá trị mới
    devices_df['device_name'] = devices_df['device_name_with_brand']
    
    # Xóa cột tạm
    devices_df = devices_df.drop('device_name_with_brand', axis=1)
    
    # Lưu file mới
    print(f"\nĐang lưu file kết quả vào {output_file}...")
    devices_df.to_csv(output_file, index=False, encoding='utf-8')
    
    print(f" Hoàn thành! File đã được lưu tại: {output_file}")
    print(f" Tổng số dòng: {len(devices_df)}")
    
    # Tùy chọn: Ghi đè file gốc (bỏ comment nếu muốn)
    # devices_df.to_csv(devices_file, index=False, encoding='utf-8')
    # print(f" Đã cập nhật file gốc: {devices_file}")
    
    return devices_df

if __name__ == "__main__":
    try:
        result_df = add_brand_to_device_name()
        print("\n Script đã chạy thành công!")
    except Exception as e:
        print(f"\n Lỗi khi chạy script: {str(e)}")
        import traceback
        traceback.print_exc()
