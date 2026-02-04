import pandas as pd
from pathlib import Path

def analyze_bestselling_devices():
    # Đọc dữ liệu
    data_dir = Path("data/processed")
    
    print("Đang đọc dữ liệu...")
    matched_df = pd.read_csv(data_dir / "unique_products_matched.csv")
    products_df = pd.read_csv(data_dir / "processed_products.csv")
    
    # Merge dữ liệu để lấy thông tin "Đã bán"
    # Sử dụng product_id từ matched và ID từ products
    merged_df = matched_df.merge(
        products_df[['ID', 'Đã bán', 'Giá', 'Số sao', 'Shop Mall', 'brand']],
        left_on='product_id',
        right_on='ID',
        how='left'
    )
    
    # Lọc các sản phẩm đã được match (có matched_device)
    matched_only = merged_df[merged_df['matched_device'].notna() & (merged_df['matched_device'] != '')]
    
    print(f"\n Tổng số sản phẩm: {len(merged_df):,}")
    print(f" Số sản phẩm đã match thiết bị: {len(matched_only):,}")
    print(f" Tỷ lệ match: {len(matched_only)/len(merged_df)*100:.1f}%")
    
    # Chuyển "Đã bán" sang số
    matched_only['Đã bán'] = pd.to_numeric(matched_only['Đã bán'], errors='coerce').fillna(0)
    
    # Thống kê theo matched_device
    device_stats = matched_only.groupby('matched_device').agg({
        'product_id': 'count',  # Số lượng listing
        'Đã bán': 'sum',  # Tổng số lượng đã bán
        'Giá': 'mean',  # Giá trung bình
        'Số sao': 'mean',  # Rating trung bình
        'match_confidence': 'mean',  # Độ tin cậy matching trung bình
        'Shop Mall': lambda x: (x == True).sum()  # Số shop mall
    }).reset_index()
    
    # Đổi tên cột
    device_stats.columns = [
        'Mẫu điện thoại',
        'Số listing',
        'Tổng đã bán',
        'Giá TB',
        'Rating TB',
        'Confidence TB',
        'Số shop mall'
    ]
    
    # Sắp xếp theo tổng đã bán
    device_stats = device_stats.sort_values('Tổng đã bán', ascending=False)
    
    # Lưu kết quả
    output_file = data_dir / "bestselling_devices_stats.csv"
    device_stats.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"\n Đã lưu vào: {output_file}")
    
    # Hiển thị thống kê
    print("TOP 30")
    
    top_30 = device_stats.head(30).copy()
    top_30['Giá TB'] = top_30['Giá TB'].apply(lambda x: f"{x:,.0f} ₫")
    top_30['Rating TB'] = top_30['Rating TB'].apply(lambda x: f"{x:.2f}")
    top_30['Confidence TB'] = top_30['Confidence TB'].apply(lambda x: f"{x:.2f}")
    
    print(top_30.to_string(index=False))
    
    # Top 10 có nhiều listing nhất
    print("\n Top 10 mẫu có nhiều listing nhất:")
    top_listings = device_stats.nlargest(10, 'Số listing')[['Mẫu điện thoại', 'Số listing', 'Tổng đã bán']]
    for idx, row in top_listings.iterrows():
        print(f"   {row['Mẫu điện thoại']}: {row['Số listing']} listings, {row['Tổng đã bán']:,.0f} đã bán")
    
    # Top 10 rating cao nhất (có ít nhất 3 listings)
    print("\n Top 10 mẫu có rating cao nhất (≥3 listings):")
    top_rating = device_stats[device_stats['Số listing'] >= 3].nlargest(10, 'Rating TB')[
        ['Mẫu điện thoại', 'Rating TB', 'Số listing', 'Tổng đã bán']
    ]
    for idx, row in top_rating.iterrows():
        print(f"   {row['Mẫu điện thoại']}: {row['Rating TB']:.2f}, {row['Số listing']} listings, {row['Tổng đã bán']:,.0f} đã bán")
    
    # Top 10 giá cao nhất
    print("\n Top 10 mẫu có giá trung bình cao nhất:")
    top_price = device_stats.nlargest(10, 'Giá TB')[['Mẫu điện thoại', 'Giá TB', 'Số listing', 'Tổng đã bán']]
    for idx, row in top_price.iterrows():
        print(f"   {row['Mẫu điện thoại']}: {row['Giá TB']:,.0f}₫, {row['Số listing']} listings, {row['Tổng đã bán']:,.0f} đã bán")
    
    # Thống kê theo thương hiệu
    print("\n Thống kê theo thương hiệu (từ matched devices):")
    matched_only['brand_from_device'] = matched_only['matched_device'].str.split().str[0]
    brand_stats = matched_only.groupby('brand_from_device').agg({
        'Đã bán': 'sum',
        'product_id': 'count'
    }).sort_values('Đã bán', ascending=False).head(15)
    
    for brand, row in brand_stats.iterrows():
        print(f"   {brand}: {row['Đã bán']:,.0f} đã bán, {row['product_id']} listings")
    
    # Thống kê match confidence
    print("\n Phân bố độ tin cậy matching:")
    print(f"   Confidence trung bình: {matched_only['match_confidence'].mean():.3f}")
    print(f"   Confidence median: {matched_only['match_confidence'].median():.3f}")
    print(f"   Confidence cao nhất: {matched_only['match_confidence'].max():.3f}")
    print(f"   Confidence thấp nhất: {matched_only['match_confidence'].min():.3f}")
    
    confidence_bins = pd.cut(
        matched_only['match_confidence'], 
        bins=[0, 0.5, 0.7, 0.85, 0.95, 1.0],
        labels=['0-0.5 (Thấp)', '0.5-0.7 (TB)', '0.7-0.85 (Khá)', '0.85-0.95 (Cao)', '0.95-1.0 (Rất cao)']
    )
    print("\n  Phân bố theo mức độ:")
    for level, count in confidence_bins.value_counts().sort_index().items():
        pct = count / len(matched_only) * 100
        print(f"    - {level}: {count:,} ({pct:.1f}%)")
    
    return device_stats

if __name__ == "__main__":
    stats = analyze_bestselling_devices()
    print("\n Hoàn thành!")
