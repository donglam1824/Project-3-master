"""
Script để làm sạch và sắp xếp file devices.csv
- Loại bỏ các dòng trùng lặp theo cột 'key'
- Sắp xếp theo cột 'key' theo thứ tự bảng chữ cái
"""

import csv
import os

def clean_and_sort_devices(file_path):
    """
    Làm sạch và sắp xếp file CSV devices
    
    Args:
        file_path: Đường dẫn đến file devices.csv
    """
    # Kiểm tra file có tồn tại không
    if not os.path.exists(file_path):
        print(f"❌ Không tìm thấy file: {file_path}")
        return
    
    print(f"📂 Đang xử lý file: {file_path}")
    
    # Đọc file CSV với UTF-8-sig để xử lý BOM
    with open(file_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    total_rows = len(rows)
    print(f"📊 Tổng số dòng ban đầu: {total_rows}")
    
    # Loại bỏ các dòng trùng lặp theo cột 'key' (giữ lại dòng đầu tiên)
    seen_keys = set()
    unique_rows = []
    duplicates_count = 0
    
    for row in rows:
        key = row['key']
        if key not in seen_keys:
            seen_keys.add(key)
            unique_rows.append(row)
        else:
            duplicates_count += 1
    
    print(f"🗑️  Đã loại bỏ {duplicates_count} dòng trùng lặp")
    print(f"✅ Số dòng duy nhất: {len(unique_rows)}")
    
    # Sắp xếp theo cột 'key' theo thứ tự bảng chữ cái
    sorted_rows = sorted(unique_rows, key=lambda x: x['key'].lower())
    
    print(f"🔤 Đã sắp xếp theo cột 'key'")
    
    # Ghi lại vào file
    with open(file_path, 'w', encoding='utf-8', newline='') as f:
        if sorted_rows:
            fieldnames = sorted_rows[0].keys()
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(sorted_rows)
    
    print(f"💾 Đã lưu file thành công!")
    print(f"\n📋 Thống kê:")
    print(f"   - Dòng ban đầu: {total_rows}")
    print(f"   - Dòng trùng lặp: {duplicates_count}")
    print(f"   - Dòng cuối cùng: {len(sorted_rows)}")
    
    if sorted_rows:
        print(f"\n🔍 Xem trước:")
        print(f"   - Key đầu tiên: {sorted_rows[0]['key']}")
        print(f"   - Key cuối cùng: {sorted_rows[-1]['key']}")

if __name__ == "__main__":
    # Đường dẫn đến file devices.csv
    devices_file = r'l:\Project 3\data\devices\devices.csv'
    
    print("=" * 60)
    print("🚀 BẮT ĐẦU XỬ LÝ FILE DEVICES.CSV")
    print("=" * 60)
    
    clean_and_sort_devices(devices_file)
    
    print("=" * 60)
    print("✨ HOÀN TẤT!")
    print("=" * 60)
