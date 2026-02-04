"""
Script để kiểm tra dữ liệu có sẵn và tìm sản phẩm phù hợp cho backtesting
"""
from pathlib import Path
import json
import pandas as pd

def check_data_availability(min_points=50):
    """Kiểm tra và liệt kê các sản phẩm có đủ dữ liệu"""
    
    data_dir = Path("data/price_history")
    price_files = sorted(data_dir.glob("*.json"))
    
    print(" KIỂM TRA DỮ LIỆU PRICE HISTORY")
    print("="*80)
    print(f" Thư mục: {data_dir}")
    print(f" Tổng số files: {len(price_files)}")
    print(f" Yêu cầu tối thiểu: {min_points} điểm dữ liệu\n")
    
    stats = {
        'total_files': len(price_files),
        'enough_data': [],
        'insufficient_data': [],
        'data_points_distribution': {}
    }
    
    for file_path in price_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if 'data' in data and 'history' in data['data']:
                num_points = len(data['data']['history']['prices'])
                
                product_id = file_path.stem.replace("price_history_", "")
                
                # Categorize by data points
                if num_points >= min_points:
                    stats['enough_data'].append({
                        'product_id': product_id,
                        'file': file_path.name,
                        'points': num_points
                    })
                else:
                    stats['insufficient_data'].append({
                        'product_id': product_id,
                        'file': file_path.name,
                        'points': num_points
                    })
                
                # Distribution
                bucket = (num_points // 10) * 10
                bucket_key = f"{bucket}-{bucket+9}"
                if bucket_key not in stats['data_points_distribution']:
                    stats['data_points_distribution'][bucket_key] = 0
                stats['data_points_distribution'][bucket_key] += 1
        
        except Exception as e:
            print(f"️ Lỗi đọc {file_path.name}: {e}")
    
    # Print summary
    print(f" KẾT QUẢ:")
    print(f"   Đủ dữ liệu (>={min_points} điểm): {len(stats['enough_data'])} sản phẩm")
    print(f"  ️ Không đủ dữ liệu (<{min_points} điểm): {len(stats['insufficient_data'])} sản phẩm")
    
    print(f"\n PHÂN BỐ DỮ LIỆU:")
    for bucket, count in sorted(stats['data_points_distribution'].items(), key=lambda x: int(x[0].split('-')[0])):
        bar = "█" * (count // 5 if count > 5 else count)
        print(f"  {bucket:>10} điểm: {bar} ({count} sản phẩm)")
    
    if stats['enough_data']:
        print(f"\n TOP 10 SẢN PHẨM CÓ NHIỀU DỮ LIỆU NHẤT:")
        sorted_products = sorted(stats['enough_data'], key=lambda x: x['points'], reverse=True)[:10]
        for i, prod in enumerate(sorted_products, 1):
            print(f"  {i:2d}. {prod['product_id'][:30]:30s} - {prod['points']:4d} điểm")
        
        print(f"\n ĐỀ XUẤT THAM SỐ BACKTEST:")
        max_points = sorted_products[0]['points']
        
        if max_points >= 60:
            print("   Có thể test với: days_back=[7, 15, 30], forecast=[7, 15, 30]")
            print(f"     Yêu cầu: 10 (train) + 30 (back) + 30 (forecast) = 70 điểm")
        elif max_points >= 40:
            print("  ️ Nên giảm xuống: days_back=[7, 15], forecast=[7, 15]")
            print(f"     Yêu cầu: 10 (train) + 15 (back) + 15 (forecast) = 40 điểm")
        elif max_points >= 30:
            print("  ️ Chỉ test ngắn hạn: days_back=[7], forecast=[7, 15]")
            print(f"     Yêu cầu: 10 (train) + 7 (back) + 15 (forecast) = 32 điểm")
        else:
            print("   Dữ liệu quá ít, không nên backtest")
        
        # Suggest specific products to test
        print(f"\n SẢN PHẨM ĐỀ XUẤT TEST (Top 5):")
        for i, prod in enumerate(sorted_products[:5], 1):
            print(f"  {i}. {prod['file']}")
    
    else:
        print("\n Không có sản phẩm nào đủ dữ liệu để backtest!")
        print(f"   Cần ít nhất {min_points} điểm dữ liệu.")
    
    return stats


if __name__ == "__main__":
    # Check with different thresholds
    print("\n" + "="*80)
    stats_50 = check_data_availability(min_points=50)
    
    print("\n\n" + "="*80)
    print(" KIỂM TRA VỚI NGƯỠNG THẤP HƠN")
    print("="*80)
    stats_30 = check_data_availability(min_points=30)
