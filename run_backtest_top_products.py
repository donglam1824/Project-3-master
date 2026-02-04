from pathlib import Path
from model_training_pipeline import evaluate_model_accuracy
import json
import pandas as pd
import sys

# Đọc số lượng sản phẩm từ command line
if len(sys.argv) > 1:
    if sys.argv[1].lower() == 'all':
        max_products = None
        print(" Chạy backtest trên TẤT CẢ sản phẩm có dữ liệu giá")
    else:
        max_products = int(sys.argv[1])
        print(f" Chạy backtest trên Top {max_products} sản phẩm")
else:
    max_products = None
    print(" Chạy backtest trên TẤT CẢ sản phẩm có dữ liệu giá")

print("="*80)

# Đọc product IDs từ unique_products.csv
csv_file = Path("data/processed/unique_products.csv")
if not csv_file.exists():
    print(f" Không tìm thấy file {csv_file}")
    sys.exit(1)

df_products = pd.read_csv(csv_file)
print(f" Tìm thấy {len(df_products)} sản phẩm trong unique_products.csv")

# Lấy danh sách product IDs có dữ liệu
data_dir = Path("data/price_history")
available_files = {f.stem.replace("price_history_", ""): f for f in data_dir.glob("price_history_*.json")}
print(f" Tìm thấy {len(available_files)} file price history")

# Lọc products có file price history
valid_product_ids = []
for _, row in df_products.iterrows():
    product_id = row.get('ID', '')
    # Chuyển sang string và loại bỏ khoảng trắng
    if pd.notna(product_id):
        product_id = str(product_id).strip()
        if product_id and product_id in available_files:
            valid_product_ids.append(product_id)

print(f" Có {len(valid_product_ids)} sản phẩm có dữ liệu giá")

# Chọn số lượng sản phẩm
if max_products is None:
    selected_products = valid_product_ids
    print(f" Sẽ chạy backtest trên TẤT CẢ {len(selected_products)} sản phẩm")
else:
    selected_products = valid_product_ids[:max_products]
    print(f" Sẽ chạy backtest trên {len(selected_products)} sản phẩm đầu tiên")

print("="*80)

# Tạo temp directory với symlinks hoặc copy files
data_dir = Path("data/price_history")
temp_dir = Path("data/temp_backtest")
temp_dir.mkdir(exist_ok=True)

# Copy selected product files vào temp dir
import shutil
for prod_id in selected_products:
    source = data_dir / f"price_history_{prod_id}.json"
    if source.exists():
        dest = temp_dir / f"price_history_{prod_id}.json"
        shutil.copy2(source, dest)
        print(f" Copied: {prod_id}")

# Monkey patch để dùng temp directory
import model_training_pipeline
original_data_dir = Path("data/price_history")

# Run evaluation
from model_training_pipeline import (
    Path, load_price_history, backtest_price_model, 
    pd, datetime
)

print(" BẮT ĐẦU ĐÁNH GIÁ ĐỘ CHÍNH XÁC MÔ HÌNH")

days_back_list = [7, 15, 30]
forecast_horizons = [7, 15, 30]

data_dir = Path("data/temp_backtest")
price_files = sorted(data_dir.glob("*.json"))

print(f" Đánh giá trên {len(price_files)} sản phẩm (Top products)")
print(f" Days back: {days_back_list}")
print(f" Forecast horizons: {forecast_horizons}\n")

all_results = []
successful_tests = 0
failed_tests = 0

min_train_points = 10
max_days_back = max(days_back_list)
max_forecast = max(forecast_horizons)
min_required = min_train_points + max_days_back + max_forecast

print(f" Yêu cầu dữ liệu:")
print(f"  - Train tối thiểu: {min_train_points} điểm")
print(f"  - Days back tối đa: {max_days_back} ngày")
print(f"  - Forecast tối đa: {max_forecast} ngày")
print(f"  - Tổng tối thiểu: {min_required} điểm dữ liệu\n")

for idx, file_path in enumerate(price_files, 1):
    product_id = file_path.stem.replace("price_history_", "")
    print(f"\n[{idx}/{len(price_files)}] Testing: {product_id}")
    
    try:
        df = load_price_history(str(file_path))
        
        if df is None or len(df) < min_required:
            print(f"  Bỏ qua - Không đủ dữ liệu (có {len(df) if df is not None else 0} điểm, cần tối thiểu {min_required} điểm)")
            failed_tests += 1
            continue
        
        backtest_results = backtest_price_model(
            df, 
            days_back_list=days_back_list,
            forecast_horizons=forecast_horizons
        )
        
        if backtest_results is None:
            print(f"  Không thể backtest")
            failed_tests += 1
            continue
        
        print(f"   Tests: {backtest_results['total_tests']}")
        print(f"   Avg Error: {backtest_results['avg_abs_pct_error']:.2f}%")
        print(f"   Best: {backtest_results['best_case_pct_error']:.2f}%")
        print(f"   Worst: {backtest_results['worst_case_pct_error']:.2f}%")
        
        for result in backtest_results['detailed_results']:
            result['product_id'] = product_id
            result['data_points'] = len(df)
            all_results.append(result)
        
        successful_tests += 1
        
    except Exception as e:
        print(f"   Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        failed_tests += 1
        continue

# Generate report
if all_results:
    print(" TỔNG KẾT ĐÁNH GIÁ")
    
    results_df = pd.DataFrame(all_results)
    
    output_dir = Path("outputs/evaluation")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    results_file = output_dir / f"backtest_results_top10_{timestamp}.csv"
    results_df.to_csv(results_file, index=False, encoding='utf-8-sig')
    print(f"\n Đã lưu kết quả chi tiết: {results_file}")
    
    print(f"\n THỐNG KÊ TỔNG THỂ:")
    print(f"   Tests thành công: {successful_tests}/{len(price_files)}")
    print(f"   Tests thất bại: {failed_tests}/{len(price_files)}")
    print(f"   Tổng số dự đoán: {len(results_df)}")
    
    print(f"\n ĐỘ CHÍNH XÁC:")
    print(f"  Trung bình sai số (%): {results_df['abs_pct_error'].mean():.2f}%")
    print(f"  Trung vị sai số (%): {results_df['abs_pct_error'].median():.2f}%")
    print(f"  Độ lệch chuẩn: {results_df['abs_pct_error'].std():.2f}%")
    print(f"  Sai số tốt nhất: {results_df['abs_pct_error'].min():.2f}%")
    print(f"  Sai số tệ nhất: {results_df['abs_pct_error'].max():.2f}%")
    
    print(f"\n THEO THỜI GIAN DỰ ĐOÁN:")
    for horizon in sorted(results_df['forecast_horizon'].unique()):
        horizon_df = results_df[results_df['forecast_horizon'] == horizon]
        avg_error = horizon_df['abs_pct_error'].mean()
        median_error = horizon_df['abs_pct_error'].median()
        print(f"  {horizon} ngày: Avg={avg_error:.2f}%, Median={median_error:.2f}%")
    
    print(f"\n️ THEO NGÀY QUAY LẠI:")
    for days_back in sorted(results_df['days_back'].unique()):
        back_df = results_df[results_df['days_back'] == days_back]
        avg_error = back_df['abs_pct_error'].mean()
        median_error = back_df['abs_pct_error'].median()
        print(f"  {days_back} ngày trước: Avg={avg_error:.2f}%, Median={median_error:.2f}%")
    
    if 'model_type' in results_df.columns:
        print(f"\n THEO LOẠI MÔ HÌNH:")
        for model_type in sorted(results_df['model_type'].unique()):
            model_df = results_df[results_df['model_type'] == model_type]
            if len(model_df) > 0:
                avg_error = model_df['abs_pct_error'].mean()
                median_error = model_df['abs_pct_error'].median()
                print(f"  {model_type:10s}: Avg={avg_error:.2f}%, Median={median_error:.2f}% ({len(model_df)} tests)")
    
    print(f"\n PHÂN BỐ ĐỘ CHÍNH XÁC:")
    excellent = len(results_df[results_df['abs_pct_error'] <= 5])
    good = len(results_df[(results_df['abs_pct_error'] > 5) & (results_df['abs_pct_error'] <= 10)])
    fair = len(results_df[(results_df['abs_pct_error'] > 10) & (results_df['abs_pct_error'] <= 20)])
    poor = len(results_df[results_df['abs_pct_error'] > 20])
    
    print(f"   Xuất sắc (≤5%): {excellent} ({excellent/len(results_df)*100:.1f}%)")
    print(f"   Tốt (5-10%): {good} ({good/len(results_df)*100:.1f}%)")
    print(f"  ️ Trung bình (10-20%): {fair} ({fair/len(results_df)*100:.1f}%)")
    print(f"   Kém (>20%): {poor} ({poor/len(results_df)*100:.1f}%)")
    
    summary_file = output_dir / f"backtest_summary_{timestamp}.txt"
    with open(summary_file, 'w', encoding='utf-8') as f:
        f.write(f"ĐÁNH GIÁ ĐỘ CHÍNH XÁC MÔ HÌNH DỰ ĐOÁN GIÁ - {len(selected_products)} PRODUCTS\n")
        f.write("="*80 + "\n\n")
        f.write(f"Thời gian: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Số sản phẩm test: {len(price_files)}\n")
        f.write(f"Tests thành công: {successful_tests}\n")
        f.write(f"Tổng số dự đoán: {len(results_df)}\n\n")
        f.write(f"Trung bình sai số: {results_df['abs_pct_error'].mean():.2f}%\n")
        f.write(f"Trung vị sai số: {results_df['abs_pct_error'].median():.2f}%\n")
        f.write(f"Xuất sắc (≤5%): {excellent/len(results_df)*100:.1f}%\n")
        f.write(f"Tốt (5-10%): {good/len(results_df)*100:.1f}%\n")
    
    print(f"\n Đã lưu báo cáo tóm tắt: {summary_file}")

else:
    print("\n Không có kết quả nào được tạo ra!")

# Cleanup
print("\n Dọn dẹp temp directory...")
shutil.rmtree(temp_dir)

print("\n Hoàn thành đánh giá!")
