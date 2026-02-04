import pandas as pd
import numpy as np
from pathlib import Path
import json
import pickle
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings('ignore')

from sklearn.model_selection import train_test_split, cross_val_score, GridSearchCV
from sklearn.metrics import (
    mean_absolute_error, 
    mean_squared_error,
    r2_score,
    accuracy_score,
    classification_report,
)

# Import custom models
from ml_models import (
    MLPriceForecastingModel, 
    DemandPredictionModel, 
    PriceClassificationModel,
    backtest_price_model,
    load_price_history
)


class ModelTrainingPipeline:
    """
    Complete training pipeline for all ML models
    """
    
    def __init__(self, data_dir="data", model_dir="models", output_dir="outputs"):
        self.data_dir = Path(data_dir)
        self.model_dir = Path(model_dir)
        self.output_dir = Path(output_dir)
        
        # Create directories
        self.model_dir.mkdir(exist_ok=True)
        self.output_dir.mkdir(exist_ok=True)
        (self.output_dir / "evaluation").mkdir(exist_ok=True)
        (self.output_dir / "reports").mkdir(exist_ok=True)
        
        self.training_history = []
        
    def load_price_data(self, price_history_dir="data/price_history"):
        price_dir = Path(price_history_dir)
        all_data = []
        
        print(f" Loading price history from {price_dir}...")
        
        for json_file in price_dir.glob("*.json"):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                if 'data' in data and 'history' in data['data']:
                    history = data['data']['history']
                    
                    df = pd.DataFrame({
                        'timestamp': pd.to_datetime(history['timestamps'], unit='ms'),
                        'price': history['prices'],
                        'product_id': json_file.stem
                    })
                    
                    all_data.append(df)
            except Exception as e:
                print(f"  ️ Error loading {json_file.name}: {e}")
        
        if all_data:
            combined_df = pd.concat(all_data, ignore_index=True)
            print(f" Loaded {len(combined_df)} price records from {len(all_data)} products")
            return combined_df
        else:
            print(" No price data loaded")
            return None
    
    def load_product_data(self, products_file=None):
        # if products_file is None:
        #     # Load most recent products file
        #     products_dir = Path("data/products")
        #     if not products_dir.exists():
        #         print(f" Products directory not found: {products_dir}")
        #         return None
            
        #     # Get most recent shopee_products file
        #     product_files = sorted(products_dir.glob("shopee_products_*.csv"))
        #     if not product_files:
        #         print(f" No product files found in {products_dir}")
        #         return None
            
        #     products_file = product_files[-1]  # Most recent
        #     print(f" Loading most recent products file: {products_file.name}")
        # else:
        #     products_file = Path(products_file)
        
        # if not products_file.exists():
        #     print(f" Product file not found: {products_file}")
        #     return None
        
        products_file = Path("data/processed/unique_products.csv")

        try:
            df = pd.read_csv(products_file)
            print(f" Loaded {len(df)} product records")
            print(f"   Columns: {list(df.columns)}")
            return df
        except Exception as e:
            print(f" Error loading product data: {e}")
            return None
    
    def train_price_forecasting_models(self, price_df: pd.DataFrame, max_products=None):

        print(" TRAINING PRICE FORECASTING MODELS")
        
        results = {}
        
        # Group by product and train individual models
        products = price_df['product_id'].unique()
        
        # Determine how many to train
        if max_products:
            products_to_train = products[:max_products]
            print(f"\nTraining on first {max_products} of {len(products)} products...")
        else:
            products_to_train = products
            print(f"\nTraining on ALL {len(products)} products...")
        
        successful_trains = 0
        failed_trains = 0
        
        for idx, product_id in enumerate(products_to_train, 1):
            product_data = price_df[price_df['product_id'] == product_id].copy()
            product_data = product_data.sort_values('timestamp').reset_index(drop=True)
            product_data['days_from_start'] = (
                product_data['timestamp'] - product_data['timestamp'].min()
            ).dt.days
            
            if len(product_data) < 30:  # Need enough data
                print(f"  [{idx}/{len(products_to_train)}] Skipping {product_id}: insufficient data ({len(product_data)} points)")
                failed_trains += 1
                continue
            
            print(f"\n [{idx}/{len(products_to_train)}] Training model for product {product_id}...")
            
            try:
                # Initialize model
                forecaster = MLPriceForecastingModel(model_dir=self.model_dir)
                
                # Train
                train_results = forecaster.train(product_data, test_size=0.2)
                
                # Save model
                model_filename = f"price_model_{product_id}.pkl"
                forecaster.save_model(model_filename)
                
                # Make predictions
                forecast = forecaster.predict(product_data, days_ahead=30)
                
                # Save forecast
                forecast_path = self.output_dir / "evaluation" / f"forecast_{product_id}.csv"
                forecast.to_csv(forecast_path, index=False)
                
                results[product_id] = {
                    'train_results': train_results,
                    'model_file': model_filename,
                    'best_model': forecaster.best_model_name,
                    'data_points': len(product_data)
                }
                
                successful_trains += 1
                print(f"   Success! Best model: {forecaster.best_model_name}")
                
            except Exception as e:
                print(f"   Error: {e}")
                failed_trains += 1
        
        print(f" Successfully trained {successful_trains} price forecasting models")
        print(f" Failed: {failed_trains}")
        
        # Log training history (only metadata, not model objects)
        self.training_history.append({
            'timestamp': datetime.now().isoformat(),
            'model_type': 'price_forecasting',
            'num_models': successful_trains,
            'trained_products': list(results.keys()),
            'model_files': [r['model_file'] for r in results.values()]
        })
        
        return results
    
    def train_demand_prediction_model(self, products_df: pd.DataFrame):

        print(" TRAINING DEMAND PREDICTION MODEL")
        
        try:
            # Validate input
            if products_df is None or len(products_df) == 0:
                print("️ No product data available for demand prediction")
                return None, None
            
            # Ensure DataFrame is properly formatted
            if not isinstance(products_df, pd.DataFrame):
                print(f" Invalid input type: {type(products_df)}")
                return None, None
            
            # Initialize model
            demand_model = DemandPredictionModel(model_dir=self.model_dir)
            
            # Train
            demand_model.train(products_df)
            
            # Save model
            demand_model.save_models("demand_prediction_model")
            
            # Make predictions on test set
            predictions = demand_model.predict(products_df)
            
            # Save predictions
            results_df = products_df.copy()
            if isinstance(predictions, dict):
                results_df['predicted_demand'] = predictions.get('predicted_quantity', 0)
                results_df['demand_category'] = predictions.get('demand_category', 'unknown')
                results_df['prediction_confidence'] = predictions.get('confidence', 0)
            else:
                print("️ Predictions format unexpected, skipping result save")
                return demand_model, predictions
            
            output_path = self.output_dir / "evaluation" / "demand_predictions.csv"
            results_df.to_csv(output_path, index=False)
            
            print(f"\n Demand prediction model trained and saved")
            print(f"   Results saved to: {output_path}")
            
            # Log training
            self.training_history.append({
                'timestamp': datetime.now().isoformat(),
                'model_type': 'demand_prediction',
                'model_file': 'demand_prediction_model.pkl'
            })
            
            return demand_model, predictions
            
        except KeyError as e:
            print(f" Error training demand model - Missing column: {e}")
            import traceback
            traceback.print_exc()
            return None, None
        except AttributeError as e:
            print(f" Error training demand model - Attribute error: {e}")
            import traceback
            traceback.print_exc()
            return None, None
        except Exception as e:
            print(f" Error training demand model: {e}")
            import traceback
            traceback.print_exc()
            return None, None
    
    def train_classification_model(self, products_df: pd.DataFrame):

        print(" TRAINING CLASSIFICATION MODEL")
        
        try:
            # Validate input
            if products_df is None or len(products_df) == 0:
                print("️ No product data available for classification")
                return None, None
            
            # Initialize model
            classifier = PriceClassificationModel(model_dir=self.model_dir)
            
            # Train price segment classifier
            # Model will handle Vietnamese column names internally
            classifier.train_price_segment_classifier(products_df)
            
            # Make predictions
            predictions = classifier.predict_segment(products_df)
            
            # Save results
            results_df = products_df.copy()
            results_df['price_segment'] = predictions
            
            output_path = self.output_dir / "evaluation" / "price_segments.csv"
            results_df.to_csv(output_path, index=False)
            
            print(f"\n Classification model trained")
            print(f"   Results saved to: {output_path}")
            
            # Log training
            self.training_history.append({
                'timestamp': datetime.now().isoformat(),
                'model_type': 'price_classification'
            })
            
            return classifier, predictions
            
        except Exception as e:
            print(f" Error training classification model: {e}")
            return None, None
    
    def evaluate_model_performance(self, model_name: str, y_true, y_pred, model_type='regression'):

        print(f"\n Evaluating {model_name}...")
        
        evaluation = {
            'model_name': model_name,
            'model_type': model_type,
            'timestamp': datetime.now().isoformat()
        }
        
        if model_type == 'regression':
            # Regression metrics
            mae = mean_absolute_error(y_true, y_pred)
            rmse = np.sqrt(mean_squared_error(y_true, y_pred))
            r2 = r2_score(y_true, y_pred)
            
            # MAPE (Mean Absolute Percentage Error)
            mape = np.mean(np.abs((y_true - y_pred) / y_true)) * 100
            
            evaluation['metrics'] = {
                'mae': float(mae),
                'rmse': float(rmse),
                'r2_score': float(r2),
                'mape': float(mape)
            }
            
            print(f"MAE:  {mae:,.2f}")
            print(f"RMSE: {rmse:,.2f}")
            print(f"R²:   {r2:.4f}")
            print(f"MAPE: {mape:.2f}%")
            
        elif model_type == 'classification':
            # Classification metrics
            accuracy = accuracy_score(y_true, y_pred)
            
            evaluation['metrics'] = {
                'accuracy': float(accuracy)
            }
            
            print(f"Accuracy: {accuracy:.4f}")
            print("\nClassification Report:")
            print(classification_report(y_true, y_pred))
        
        # Save evaluation
        eval_path = self.output_dir / "evaluation" / f"{model_name}_evaluation.json"
        with open(eval_path, 'w') as f:
            json.dump(evaluation, f, indent=2)
        
        print(f" Evaluation saved to {eval_path}")
        
        return evaluation
    
    def generate_training_report(self):

        print(" GENERATING TRAINING REPORT")
        
        report = {
            'generated_at': datetime.now().isoformat(),
            'training_sessions': len(self.training_history),
            'sessions': self.training_history
        }
        
        # Save report
        report_path = self.output_dir / "reports" / f"training_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_path, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"\n Training report saved to {report_path}")
        
        # Print summary
        print("\n Training Summary:")
        print(f"  Total sessions: {len(self.training_history)}")
        
        model_types = {}
        for session in self.training_history:
            model_type = session.get('model_type', 'unknown')
            model_types[model_type] = model_types.get(model_type, 0) + 1
        
        print("\n  Models trained:")
        for model_type, count in model_types.items():
            print(f"    - {model_type}: {count}")
        
        return report
    
    def run_complete_pipeline(self, train_price_models=True, train_demand_model=True, 
                             train_classification=True, max_price_products=20):


        print(" STARTING COMPLETE ML TRAINING PIPELINE")
        print(f"Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        start_time = datetime.now()
        
        print("STEP 1: LOADING DATA")
        print("="*70)
        
        price_df = self.load_price_data()
        products_df = self.load_product_data()
        
        if price_df is None and products_df is None:
            print("\n No data available for training. Exiting...")
            return
        
        # Step 2: Train price forecasting models
        if train_price_models and price_df is not None:
            price_models = self.train_price_forecasting_models(price_df, max_products=max_price_products)
        
        # Step 3: Train demand prediction model
        if train_demand_model and products_df is not None:
            demand_model, demand_preds = self.train_demand_prediction_model(products_df)
        
        # Step 4: Train classification model
        if train_classification and products_df is not None:
            classifier, classifications = self.train_classification_model(products_df)
        
        # Step 5: Generate report
        report = self.generate_training_report()
        
        # Summary
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        print(" PIPELINE COMPLETED")
        print(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Duration: {duration:.2f} seconds")
        print(f"\nAll models and reports saved to:")
        print(f"  Models: {self.model_dir}")
        print(f"  Outputs: {self.output_dir}")


class ModelMonitoring:

    def __init__(self, model_dir="models", monitoring_dir="outputs/monitoring"):
        self.model_dir = Path(model_dir)
        self.monitoring_dir = Path(monitoring_dir)
        self.monitoring_dir.mkdir(parents=True, exist_ok=True)
        
        self.performance_log = []
        
    def log_prediction(self, model_name: str, prediction, actual=None, features=None):

        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'model_name': model_name,
            'prediction': float(prediction) if prediction is not None else None,
            'actual': float(actual) if actual is not None else None,
            'features': features
        }
        
        self.performance_log.append(log_entry)
        
        # Save to file periodically
        if len(self.performance_log) % 100 == 0:
            self.save_performance_log()
    
    def save_performance_log(self):

        log_path = self.monitoring_dir / f"performance_log_{datetime.now().strftime('%Y%m%d')}.json"
        
        with open(log_path, 'w') as f:
            json.dump(self.performance_log, f, indent=2)
        
        print(f" Performance log saved ({len(self.performance_log)} entries)")
    
    def calculate_drift(self, recent_window=100):
        if len(self.performance_log) < recent_window:
            print("Not enough data to calculate drift")
            return None
        
        recent_logs = self.performance_log[-recent_window:]
        
        predictions = [log['prediction'] for log in recent_logs if log['prediction'] is not None]
        actuals = [log['actual'] for log in recent_logs if log['actual'] is not None]
        
        if len(actuals) < 10:
            print("Not enough actual values to calculate drift")
            return None
        
        # Calculate error metrics
        errors = [abs(p - a) for p, a in zip(predictions[:len(actuals)], actuals)]
        
        drift_metrics = {
            'mean_error': np.mean(errors),
            'std_error': np.std(errors),
            'max_error': np.max(errors),
            'num_predictions': len(predictions),
            'num_actuals': len(actuals)
        }
        
        print("\n Drift Analysis:")
        print(f"  Mean Error: {drift_metrics['mean_error']:,.2f}")
        print(f"  Std Error: {drift_metrics['std_error']:,.2f}")
        print(f"  Max Error: {drift_metrics['max_error']:,.2f}")
        
        return drift_metrics
    
    def alert_if_degradation(self, threshold=0.15):

        drift = self.calculate_drift()
        
        if drift is None:
            return
        
        # Simple threshold-based alerting
        if drift['mean_error'] > threshold * np.mean([log['actual'] for log in self.performance_log if log['actual']]):
            print("\n️ ALERT: Model performance degradation detected!")
            print(f"   Mean error exceeds {threshold*100:.0f}% of actual values")
            print("   Consider retraining the model")


def demo_training_pipeline():

    print(" ML Training Pipeline")
    
    # Initialize pipeline
    pipeline = ModelTrainingPipeline()
    
    # Run complete pipeline with production settings
    pipeline.run_complete_pipeline(
        train_price_models=True,
        train_demand_model=True,
        train_classification=True,
        max_price_products=None  # Train ALL products
    )
    
    print("\n Training completed!")
    print("Models saved to 'models/' directory")
    print("Run dashboard.py to see predictions from trained models")


def evaluate_model_accuracy(max_products=10, days_back_list=[7, 15, 30], forecast_horizons=[7, 15, 30]):
    """
    Đánh giá độ chính xác của model bằng backtesting
    
    Args:
        max_products: Số lượng sản phẩm tối đa để test
        days_back_list: List các ngày quay lại để test
        forecast_horizons: List số ngày dự đoán
    """
    print(" BẮT ĐẦU ĐÁNH GIÁ ĐỘ CHÍNH XÁC MÔ HÌNH")
    print("="*80)
    
    data_dir = Path("data/price_history")
    price_files = sorted(data_dir.glob("*.json"))
    
    if not price_files:
        print("️ Không tìm thấy file price history nào!")
        return
    
    if max_products:
        price_files = price_files[:max_products]
    
    print(f" Đánh giá trên {len(price_files)} sản phẩm")
    print(f" Days back: {days_back_list}")
    print(f" Forecast horizons: {forecast_horizons}\n")
    
    all_results = []
    successful_tests = 0
    failed_tests = 0
    
    # Calculate minimum data points needed
    min_train_points = 10  # Minimum for model training
    max_days_back = max(days_back_list) if days_back_list else 30
    max_forecast = max(forecast_horizons) if forecast_horizons else 30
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
            # Load price history
            df = load_price_history(str(file_path))
            
            if df is None or len(df) < min_required:
                print(f"  ️ Bỏ qua - Không đủ dữ liệu (có {len(df) if df is not None else 0} điểm, cần tối thiểu {min_required} điểm)")
                failed_tests += 1
                continue
            
            # Run backtest
            backtest_results = backtest_price_model(
                df, 
                days_back_list=days_back_list,
                forecast_horizons=forecast_horizons
            )
            
            if backtest_results is None:
                print(f"  ️ Không thể backtest")
                failed_tests += 1
                continue
            
            # Print summary
            print(f"   Tests: {backtest_results['total_tests']}")
            print(f"   Avg Error: {backtest_results['avg_abs_pct_error']:.2f}%")
            print(f"   Best: {backtest_results['best_case_pct_error']:.2f}%")
            print(f"   Worst: {backtest_results['worst_case_pct_error']:.2f}%")
            
            # Store results
            for result in backtest_results['detailed_results']:
                result['product_id'] = product_id
                result['data_points'] = len(df)
                all_results.append(result)
            
            successful_tests += 1
            
        except Exception as e:
            print(f"   Lỗi: {str(e)}")
            failed_tests += 1
            continue
    
    # Generate report
    if all_results:
        print("\n" + "="*80)
        print(" TỔNG KẾT ĐÁNH GIÁ")
        print("="*80)
        
        results_df = pd.DataFrame(all_results)
        
        # Save detailed results
        output_dir = Path("outputs/evaluation")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        results_file = output_dir / f"backtest_results_{timestamp}.csv"
        results_df.to_csv(results_file, index=False, encoding='utf-8-sig')
        print(f"\n Đã lưu kết quả chi tiết: {results_file}")
        
        # Overall statistics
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
        
        # Break down by forecast horizon
        print(f"\n THEO THỜI GIAN DỰ ĐOÁN:")
        for horizon in sorted(results_df['forecast_horizon'].unique()):
            horizon_df = results_df[results_df['forecast_horizon'] == horizon]
            avg_error = horizon_df['abs_pct_error'].mean()
            median_error = horizon_df['abs_pct_error'].median()
            print(f"  {horizon} ngày: Avg={avg_error:.2f}%, Median={median_error:.2f}%")
        
        # Break down by days_back
        print(f"\n️ THEO NGÀY QUAY LẠI:")
        for days_back in sorted(results_df['days_back'].unique()):
            back_df = results_df[results_df['days_back'] == days_back]
            avg_error = back_df['abs_pct_error'].mean()
            median_error = back_df['abs_pct_error'].median()
            print(f"  {days_back} ngày trước: Avg={avg_error:.2f}%, Median={median_error:.2f}%")
        
        # Model performance
        if 'model_type' in results_df.columns:
            print(f"\n THEO LOẠI MÔ HÌNH:")
            for model_type in results_df['model_type'].unique():
                model_df = results_df[results_df['model_type'] == model_type]
                if len(model_df) > 0:
                    avg_error = model_df['abs_pct_error'].mean()
                    print(f"  {model_type}: Avg={avg_error:.2f}% ({len(model_df)} tests)")
        
        # Accuracy bands
        print(f"\n PHÂN BỐ ĐỘ CHÍNH XÁC:")
        excellent = len(results_df[results_df['abs_pct_error'] <= 5])
        good = len(results_df[(results_df['abs_pct_error'] > 5) & (results_df['abs_pct_error'] <= 10)])
        fair = len(results_df[(results_df['abs_pct_error'] > 10) & (results_df['abs_pct_error'] <= 20)])
        poor = len(results_df[results_df['abs_pct_error'] > 20])
        
        print(f"   Xuất sắc (≤5%): {excellent} ({excellent/len(results_df)*100:.1f}%)")
        print(f"   Tốt (5-10%): {good} ({good/len(results_df)*100:.1f}%)")
        print(f"  ️ Trung bình (10-20%): {fair} ({fair/len(results_df)*100:.1f}%)")
        print(f"   Kém (>20%): {poor} ({poor/len(results_df)*100:.1f}%)")
        
        # Create summary report
        summary_file = output_dir / f"backtest_summary_{timestamp}.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("ĐÁNH GIÁ ĐỘ CHÍNH XÁC MÔ HÌNH DỰ ĐOÁN GIÁ\n")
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
        print("\n️ Không có kết quả nào được tạo ra!")
    
    print("\n Hoàn thành đánh giá!")


if __name__ == "__main__":
    demo_training_pipeline()
    # evaluate_model_accuracy()

