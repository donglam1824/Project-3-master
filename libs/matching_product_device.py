"""
Script để match sản phẩm trong unique_products.csv với device database từ GSMArena
Sử dụng PhoneSpecsMatcher để tìm device tương ứng cho mỗi sản phẩm
"""

import pandas as pd
from pathlib import Path 
from specs_matcher import PhoneSpecsMatcher


def match_unique_products(min_confidence: float = 0.7, skip_manual: bool = True):
    """
    Match các sản phẩm trong unique_products.csv với device database
    
    Args:
        min_confidence: Ngưỡng confidence tối thiểu để chấp nhận match (0-1)
        skip_manual: Nếu True, bỏ qua các sản phẩm đã được match thủ công (default True)
    """
    print("=" * 80)
    print("📱 MATCHING UNIQUE PRODUCTS WITH DEVICE DATABASE")
    print(f"⚙️  Minimum confidence threshold: {min_confidence} ({min_confidence*100:.0f}%)")
    print(f"✋ Skip manual matches: {skip_manual}")
    print("=" * 80)
    
    # Đường dẫn file
    input_file = Path("data/processed/unique_products.csv")
    output_file = Path("data/processed/unique_products_matched.csv")
    
    # Kiểm tra file tồn tại
    if not input_file.exists():
        print(f" ERROR: File not found: {input_file}")
        return
    
    # Load products
    print(f"\n Loading products from: {input_file}")
    products_df = pd.read_csv(input_file)
    print(f" Loaded {len(products_df)} unique products")
    
    # Initialize matcher
    print("\n Initializing PhoneSpecsMatcher...")
    matcher = PhoneSpecsMatcher()
    
    # Match products
    print(f"\n Matching products with device database...")
    print(f"   (This may take a while for {len(products_df)} products...)")
    
    matched_df = matcher.match_products(
        products_df, 
        id_col='ID',
        name_col='Tên sản phẩm',
        min_confidence=min_confidence,
        output_file=str(output_file),
        skip_manual=skip_manual
    )
    
    # Save results
    print(f"\n Saving results to: {output_file}")
    matched_df.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f" Saved successfully!")
    
    # Show statistics
    print("\n" + "=" * 80)
    print(" MATCHING RESULTS SUMMARY")
    print("=" * 80)
    
    total = len(matched_df)
    matched_count = matched_df['matched_device'].notna().sum()
    high_conf_count = (matched_df['match_confidence'] >= min_confidence).sum()
    
    print(f"\n Overall Statistics:")
    print(f"   • Total products: {total}")
    print(f"   • Matched (any confidence): {matched_count} ({matched_count/total*100:.1f}%)")
    print(f"   • High confidence (>={min_confidence}): {high_conf_count} ({high_conf_count/total*100:.1f}%)")
    print(f"   • Not matched: {total - matched_count} ({(total-matched_count)/total*100:.1f}%)")
    
    # Confidence distribution
    print(f"\n Confidence Distribution:")
    conf_ranges = [
        (0.9, 1.0, "Excellent (90-100%)"),
        (0.8, 0.9, "Very Good (80-90%)"),
        (0.7, 0.8, "Good (70-80%)"),
        (0.5, 0.7, "Fair (50-70%)"),
        (0.0, 0.5, "Poor (0-50%)")
    ]
    
    for low, high, label in conf_ranges:
        count = ((matched_df['match_confidence'] >= low) & 
                 (matched_df['match_confidence'] < high)).sum()
        if low == 0.9:  # Include 1.0 in the last range
            count = (matched_df['match_confidence'] >= low).sum()
        pct = count / total * 100
        print(f"   {label:20s}: {count:4d} ({pct:5.1f}%)")
    
    # Match method distribution (only high confidence)
    high_conf_df = matched_df[matched_df['match_confidence'] >= min_confidence]
    if len(high_conf_df) > 0:
        print(f"\n Match Method Distribution (confidence >= {min_confidence}):")
        method_counts = high_conf_df['match_method'].value_counts()
        for method, count in method_counts.items():
            pct = count / len(high_conf_df) * 100
            print(f"   • {method:20s}: {count:4d} ({pct:5.1f}%)")
    
    # Sample high confidence matches
    print(f"\n✨ Sample HIGH Confidence Matches (>= {min_confidence}):")
    high_conf_sample = matched_df[
        matched_df['match_confidence'] >= min_confidence
    ].head(10)
    
    for idx, row in high_conf_sample.iterrows():
        print(f"\n    {row['product_name'][:60]}")
        print(f"      ➜ {row['matched_device']}")
        print(f"       Confidence: {row['match_confidence']:.2%} | Method: {row['match_method']}")
        print(f"       Device Key: {row['matched_key']}")
    
    # Sample low confidence (needs review)
    low_conf_sample = matched_df[
        (matched_df['match_confidence'] > 0) & 
        (matched_df['match_confidence'] < min_confidence)
    ].head(5)
    
    if len(low_conf_sample) > 0:
        print(f"\n  Sample LOW Confidence Matches (< {min_confidence}) - NEEDS REVIEW:")
        for idx, row in low_conf_sample.iterrows():
            print(f"\n    {row['product_name'][:60]}")
            print(f"       {row['matched_device']}")
            print(f"       Confidence: {row['match_confidence']:.2%} | Method: {row['match_method']}")
    
    # Sample unmatched
    unmatched_sample = matched_df[matched_df['matched_device'].isna()].head(5)
    if len(unmatched_sample) > 0:
        print(f"\n Sample UNMATCHED Products:")
        for idx, row in unmatched_sample.iterrows():
            print(f"   • {row['product_name'][:70]}")
    
    print("\n" + "=" * 80)
    print(f"✅ DONE! Results saved to: {output_file}")
    print("=" * 80)
    
    # Manual matching guide
    print("\n" + "=" * 80)
    print("📝 MANUAL MATCHING GUIDE")
    print("=" * 80)
    print("  Để đánh dấu sản phẩm match thủ công:")
    print(f"  1. Mở file: {output_file}")
    print("  2. Tìm sản phẩm cần match thủ công (confidence thấp hoặc không match)")
    print("  3. Điền thông tin:")
    print("     • matched_key: key từ GSMArena (vd: samsung_galaxy_s22+_5g-11252)")
    print("     • matched_device: tên device (vd: Samsung Galaxy S22+ 5G)")
    print("     • match_confidence: 1.0")
    print("     • match_method: 'manual'")
    print("  4. Lưu file và chạy lại script")
    print("  5. Các sản phẩm có match_method='manual' sẽ được giữ nguyên")
    print("\n  📖 Chi tiết: Xem file MANUAL_MATCHING_GUIDE.md")
    print("  🔍 Tìm device key: data/devices/devices.csv hoặc gsmarena.com")
    print("=" * 80)
    
    return matched_df


if __name__ == "__main__":
    # Chạy matching với confidence threshold 0.7 (70%)
    # skip_manual=True: Bỏ qua các sản phẩm đã match thủ công
    # skip_manual=False: Match lại tất cả (ghi đè manual matches)
    matched_df = match_unique_products(
        min_confidence=0.7,
        skip_manual=True  # Đặt False nếu muốn match lại tất cả
    )
