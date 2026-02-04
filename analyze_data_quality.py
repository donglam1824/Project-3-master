"""
Analyze Price History Data Quality
Tìm products có price variation tốt cho ML training
"""

import pandas as pd
from pathlib import Path
import json
from ml_models import load_price_history
import numpy as np


def analyze_all_products(limit=100):
    """Analyze data quality of all price history files"""
    
    price_history_dir = Path("data/price_history")
    json_files = list(price_history_dir.glob("price_history_*.json"))
    
    print(f"{'='*80}")
    print(f"PRICE HISTORY DATA QUALITY ANALYSIS")
    print(f"{'='*80}")
    print(f"\n Found {len(json_files)} price history files")
    print(f"   Analyzing up to {limit} files...\n")
    
    results = []
    
    for idx, file in enumerate(json_files[:limit], 1):
        if idx % 20 == 0:
            print(f"   Progress: {idx}/{min(limit, len(json_files))}...")
        
        product_id = file.stem.replace('price_history_', '')
        
        try:
            df = load_price_history(file)
            
            if df is None or len(df) < 10:
                continue
            
            # Calculate metrics
            price_std = df['price'].std()
            price_mean = df['price'].mean()
            price_range = df['price'].max() - df['price'].min()
            price_cv = price_std / price_mean if price_mean > 0 else 0
            
            num_records = len(df)
            date_range = (df['timestamp'].max() - df['timestamp'].min()).days
            
            # Calculate price changes
            price_changes = df['price'].diff().abs()
            num_changes = (price_changes > 0).sum()
            pct_days_with_changes = num_changes / len(df) * 100 if len(df) > 0 else 0
            
            results.append({
                'product_id': product_id,
                'num_records': num_records,
                'date_range_days': date_range,
                'price_mean': price_mean,
                'price_std': price_std,
                'price_range': price_range,
                'price_cv': price_cv,
                'price_min': df['price'].min(),
                'price_max': df['price'].max(),
                'num_price_changes': num_changes,
                'pct_days_with_changes': pct_days_with_changes,
                'current_price': df['price'].iloc[-1]
            })
            
        except Exception as e:
            continue
    
    df_results = pd.DataFrame(results)
    
    # Analysis
    print(f"\n{'='*80}")
    print(f"ANALYSIS RESULTS ({len(df_results)} products)")
    print(f"{'='*80}")
    
    # Overall statistics
    print(f"\n Overall Statistics:")
    print(f"   - Avg records per product: {df_results['num_records'].mean():.0f}")
    print(f"   - Avg date range: {df_results['date_range_days'].mean():.0f} days")
    print(f"   - Avg price: {df_results['price_mean'].mean():,.0f}₫")
    print(f"   - Avg price volatility (CV): {df_results['price_cv'].mean()*100:.2f}%")
    
    # Price variation categories
    print(f"\n Price Variation Categories:")
    
    total = len(df_results)
    
    # Absolute variation (important for buying decisions)
    no_change = (df_results['price_range'] == 0).sum()
    tiny_change = ((df_results['price_range'] > 0) & (df_results['price_range'] < 50000)).sum()
    small_change = ((df_results['price_range'] >= 50000) & (df_results['price_range'] < 100000)).sum()
    good_change = ((df_results['price_range'] >= 100000) & (df_results['price_range'] < 500000)).sum()
    large_change = (df_results['price_range'] >= 500000).sum()
    
    print(f"\n  By Absolute Price Range:")
    print(f"   - No change (0₫):                {no_change:4d} ({no_change/total*100:5.1f}%)  Cannot use")
    print(f"   - Tiny (<50k):                   {tiny_change:4d} ({tiny_change/total*100:5.1f}%) ️  Too small")
    print(f"   - Small (50k-100k):              {small_change:4d} ({small_change/total*100:5.1f}%) ️  Marginal")
    print(f"   - Good (100k-500k):              {good_change:4d} ({good_change/total*100:5.1f}%)  Usable")
    print(f"   - Large (>500k):                 {large_change:4d} ({large_change/total*100:5.1f}%)  Excellent")
    
    # Relative variation (CV)
    print(f"\n  By Coefficient of Variation (CV):")
    zero_var = (df_results['price_std'] == 0).sum()
    very_low = ((df_results['price_cv'] > 0) & (df_results['price_cv'] < 0.01)).sum()
    low = ((df_results['price_cv'] >= 0.01) & (df_results['price_cv'] < 0.03)).sum()
    medium = ((df_results['price_cv'] >= 0.03) & (df_results['price_cv'] < 0.10)).sum()
    high = (df_results['price_cv'] >= 0.10).sum()
    
    print(f"   - Zero variation (CV=0):         {zero_var:4d} ({zero_var/total*100:5.1f}%)  Cannot use")
    print(f"   - Very low (CV<1%):              {very_low:4d} ({very_low/total*100:5.1f}%) ️  Hard to train")
    print(f"   - Low variation (1-3%):          {low:4d} ({low/total*100:5.1f}%) ️  Marginal")
    print(f"   - Medium variation (3-10%):      {medium:4d} ({medium/total*100:5.1f}%)  Good")
    print(f"   - High variation (>10%):         {high:4d} ({high/total*100:5.1f}%)  Excellent")
    
    # Combined criteria: Either absolute OR relative
    usable_absolute = good_change + large_change
    usable_relative = medium + high
    # Products that pass EITHER criterion
    usable_combined = len(df_results[
        (df_results['price_range'] >= 100000) | 
        (df_results['price_cv'] >= 0.03)
    ])
    
    print(f"\n    Usable products (≥100k OR CV≥3%): {usable_combined}/{total} ({usable_combined/total*100:.1f}%)")
    print(f"      (Passes absolute only: {usable_absolute} | Passes CV only: {usable_relative})")
    
    # Price change frequency
    print(f"\n Price Change Frequency:")
    static = (df_results['num_price_changes'] == 0).sum()
    rare = ((df_results['pct_days_with_changes'] > 0) & (df_results['pct_days_with_changes'] < 10)).sum()
    occasional = ((df_results['pct_days_with_changes'] >= 10) & (df_results['pct_days_with_changes'] < 50)).sum()
    frequent = (df_results['pct_days_with_changes'] >= 50).sum()
    
    print(f"   - Static (no changes):           {static:4d} ({static/total*100:5.1f}%)")
    print(f"   - Rare changes (<10% days):      {rare:4d} ({rare/total*100:5.1f}%)")
    print(f"   - Occasional (10-50%):           {occasional:4d} ({occasional/total*100:5.1f}%)")
    print(f"   - Frequent (>50%):               {frequent:4d} ({frequent/total*100:5.1f}%)")
    
    # Top 10 products with best variation
    print(f"\n Top 10 Products with Best Price Variation:")
    print(f"{'='*80}")
    print(f"{'Rank':>4} | {'Product ID':>25} | {'CV':>6} | {'Range':>10} | {'Changes':>8}")
    print(f"{'-'*80}")
    
    top_products = df_results.nlargest(10, 'price_cv')
    for idx, (_, row) in enumerate(top_products.iterrows(), 1):
        print(f"{idx:4d} | {row['product_id']:>25s} | {row['price_cv']*100:5.1f}% | "
              f"{row['price_range']:>9,.0f}₫ | {row['num_price_changes']:>7.0f}")
    
    # Save results
    output_file = Path("outputs/reports/price_history_quality.csv")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    df_results.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"\n Full results saved to: {output_file}")
    
    # Save list of good products for ML
    good_products_list = df_results[
        ((df_results['price_range'] >= 100000) | 
         (df_results['price_cv'] >= 0.03))
    ]['product_id'].tolist()
    good_products_file = Path("outputs/reports/good_products_for_ml.txt")
    
    with open(good_products_file, 'w', encoding='utf-8') as f:
        f.write(f"# Good products for ML training (≥100k range OR CV≥3%)\n")
        f.write(f"# Total: {len(good_products_list)} products\n")
        f.write(f"# Using EITHER absolute (≥100k) OR relative (≥3% CV) threshold\n")
        f.write(f"# This captures meaningful price changes for buying decisions\n\n")
        for pid in good_products_list:
            f.write(f"{pid}\n")
    
    print(f" Good products list saved to: {good_products_file}")
    
    return df_results


def recommend_products_for_testing(n=10):
    """Recommend best products for ML testing"""
    
    df_results = analyze_all_products(limit=200)
    
    # Filter good products - use EITHER criterion
    good_products = df_results[
        ((df_results['price_range'] >= 100000) |  # At least 100k variation (absolute)
         (df_results['price_cv'] >= 0.03)) &      # OR at least 3% variation (relative)
        (df_results['num_records'] >= 30) &       # At least 30 days
        (df_results['num_price_changes'] >= 5)    # At least 5 price changes
    ].copy()
    
    # Sort by a combined score: favor both absolute and relative variation
    good_products['variation_score'] = (
        good_products['price_range'] / 100000 +  # Normalize to 100k units
        good_products['price_cv'] * 100          # CV as percentage
    )
    good_products = good_products.nlargest(n, 'variation_score')
    
    print(f"\n{'='*80}")
    print(f"RECOMMENDED PRODUCTS FOR ML TESTING (Top {n})")
    print(f"{'='*80}\n")
    
    for idx, (_, row) in enumerate(good_products.iterrows(), 1):
        print(f"{idx}. {row['product_id']}")
        print(f"   - Records: {row['num_records']:.0f} | CV: {row['price_cv']*100:.2f}% | "
              f"Range: {row['price_range']:,.0f}₫ | Changes: {row['num_price_changes']:.0f}")
        print()
    
    return good_products


if __name__ == "__main__":
    # Run analysis
    recommend_products_for_testing(n=10)
