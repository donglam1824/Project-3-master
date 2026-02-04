import pandas as pd
import numpy as np
from pathlib import Path
import pickle
import json
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional

# ML Libraries
from sklearn.model_selection import train_test_split, cross_val_score, GridSearchCV
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.linear_model import LinearRegression, Ridge, Lasso, ElasticNet
from sklearn.ensemble import (
    RandomForestRegressor, 
    GradientBoostingRegressor,
    RandomForestClassifier,
    GradientBoostingClassifier
)
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
from sklearn.svm import SVR, SVC
from sklearn.neighbors import KNeighborsRegressor, KNeighborsClassifier
from sklearn.metrics import (
    mean_absolute_error, 
    mean_squared_error,
    r2_score,
    accuracy_score,
    classification_report,
    confusion_matrix
)

import warnings
warnings.filterwarnings('ignore')


def load_price_history(file_path):
    try:
        file_path = Path(file_path)
        
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if 'data' in data and 'history' in data['data']:
            history = data['data']['history']
            
            df = pd.DataFrame({
                'timestamp': pd.to_datetime(history['timestamps'], unit='ms'),
                'price': history['prices']
            })
            
            df = df.sort_values('timestamp').reset_index(drop=True)
            return df
        
        return None
        
    except Exception as e:
        print(f"Error loading price history from {file_path}: {e}")
        return None


class MLPriceForecastingModel:
    
    def __init__(self, model_dir="models", price_history_dir="data/price_history"):
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True)
        self.price_history_dir = Path(price_history_dir)
        
        # Models với hyperparameters tối ưu cho time series
        self.models = {
            'rf': RandomForestRegressor(
                n_estimators=200,  # Tăng số trees
                max_depth=10,  # GIẢM depth để force learning higher-level patterns
                min_samples_split=20,  # TĂNG để tránh overfit
                min_samples_leaf=10,  # TĂNG để tránh overfit
                max_features='sqrt',  # Force feature diversity
                random_state=42
            ),
            'gb': GradientBoostingRegressor(
                n_estimators=150,
                learning_rate=0.1,  # Tăng learning rate một chút
                max_depth=4,  # GIẢM depth để tránh memorize
                min_samples_split=20,  # TĂNG regularization
                min_samples_leaf=10,
                subsample=0.7,  # GIẢM để tăng randomness
                max_features='sqrt',  # Feature sampling
                random_state=42
            )
        }
        
        self.best_model = None
        self.best_model_name = None
        self.scaler = StandardScaler()
        self.feature_names = []
    
    def load_price_history(self, product_id):
        json_files = list(self.price_history_dir.glob(f"*{product_id}*.json"))
        
        if not json_files:
            return None
        
        try:
            with open(json_files[0], 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if 'data' in data and 'history' in data['data']:
                history = data['data']['history']
                
                df = pd.DataFrame({
                    'timestamp': pd.to_datetime(history['timestamps'], unit='ms'),
                    'price': history['prices']
                })
                
                df = df.sort_values('timestamp').reset_index(drop=True)
                return df
        except Exception as e:
            print(f"Error loading price history: {e}")
            return None
        
    def prepare_features(self, df: pd.DataFrame) -> pd.DataFrame:
        # Feature engineering for price prediction
        # Tạo features từ price history data
        features = pd.DataFrame()
        
        # TIME FEATURES
        features['days_from_start'] = (df['timestamp'] - df['timestamp'].min()).dt.days
        features['day_of_week'] = df['timestamp'].dt.dayofweek
        features['day_of_month'] = df['timestamp'].dt.day
        features['month'] = df['timestamp'].dt.month
        features['quarter'] = df['timestamp'].dt.quarter
        
        # Cyclical encoding for better pattern recognition
        features['day_of_week_sin'] = np.sin(2 * np.pi * features['day_of_week'] / 7)
        features['day_of_week_cos'] = np.cos(2 * np.pi * features['day_of_week'] / 7)
        features['day_of_month_sin'] = np.sin(2 * np.pi * features['day_of_month'] / 31)
        features['day_of_month_cos'] = np.cos(2 * np.pi * features['day_of_month'] / 31)
        features['month_sin'] = np.sin(2 * np.pi * features['month'] / 12)
        features['month_cos'] = np.cos(2 * np.pi * features['month'] / 12)
        
        # E-COMMERCE SALE DAY FEATURES
        # Ngày đôi (Double dates): 3/3, 4/4, 5/5, 6/6, 7/7, 8/8, 9/9, 10/10, 11/11, 12/12
        features['is_double_day'] = (
            (df['timestamp'].dt.day == df['timestamp'].dt.month) & 
            (df['timestamp'].dt.month >= 3)
        ).astype(int)
        
        # Major sale days: 10, 20, 25 của mỗi tháng (payday shopping)
        features['is_payday_10'] = (df['timestamp'].dt.day == 10).astype(int)
        features['is_payday_20'] = (df['timestamp'].dt.day == 20).astype(int)
        features['is_payday_25'] = (df['timestamp'].dt.day == 25).astype(int)
        features['is_any_payday'] = (
            (df['timestamp'].dt.day == 10) | 
            (df['timestamp'].dt.day == 20) | 
            (df['timestamp'].dt.day == 25)
        ).astype(int)
        
        # Combine all sale days
        features['is_any_sale_day'] = (
            features['is_double_day'] | features['is_any_payday']
        ).astype(int)
        
        # Big shopping days/months in Vietnam
        features['is_mega_sale_month'] = df['timestamp'].dt.month.isin([6, 11, 12]).astype(int)
        features['is_tet_season'] = df['timestamp'].dt.month.isin([1, 2]).astype(int)
        
        # Days distance to nearest sale day (before/after)
        day = df['timestamp'].dt.day
        month = df['timestamp'].dt.month
        
        # Days before double days (shops often increase price)
        features['days_before_double_day'] = 0
        for i in range(1, 4):  # 3 days before
            is_before = ((day == month - i) & (month >= 3) & (day > 0))
            features.loc[is_before, 'days_before_double_day'] = 4 - i
        
        # Days after double days (clearance, might decrease)
        features['days_after_double_day'] = 0
        for i in range(1, 4):  # 3 days after
            is_after = ((day == month + i) & (month >= 3))
            features.loc[is_after, 'days_after_double_day'] = i
        
        # Distance to payday (helps model learn payday cycle)
        features['days_to_next_payday'] = features.apply(
            lambda row: min(
                (10 - row['day_of_month']) % 31,
                (20 - row['day_of_month']) % 31,
                (25 - row['day_of_month']) % 31
            ) if row['day_of_month'] not in [10, 20, 25] else 0,
            axis=1
        )
        
        # PRICE TREND FEATURES
        # Short-term trend (3-day)
        features['price_trend_3d'] = df['price'].diff(3).fillna(0)
        features['price_pct_trend_3d'] = df['price'].pct_change(3).fillna(0)
        
        # Medium-term trend (7-day)
        features['price_trend_7d'] = df['price'].diff(7).fillna(0)
        features['price_pct_trend_7d'] = df['price'].pct_change(7).fillna(0)
        
        # Long-term trend (14-day)
        features['price_trend_14d'] = df['price'].diff(14).fillna(0)
        features['price_pct_trend_14d'] = df['price'].pct_change(14).fillna(0)
        
        # Trend acceleration (change in trend)
        features['trend_acceleration'] = features['price_trend_3d'] - features['price_trend_7d']
        
        # Momentum indicators
        features['momentum_7d'] = (
            df['price'] / df['price'].shift(7).fillna(df['price'].iloc[0]) - 1
        ) * 100
        features['momentum_14d'] = (
            df['price'] / df['price'].shift(14).fillna(df['price'].iloc[0]) - 1
        ) * 100
        
        # ROLLING STATISTICS
        features['price_ma_7'] = df['price'].rolling(window=7, min_periods=1).mean()
        features['price_ma_14'] = df['price'].rolling(window=14, min_periods=1).mean()
        features['price_ma_30'] = df['price'].rolling(window=30, min_periods=1).mean()
        
        # Distance from moving averages
        features['price_dist_from_ma7'] = df['price'] - features['price_ma_7']
        features['price_pct_from_ma7'] = (
            (df['price'] - features['price_ma_7']) / features['price_ma_7'] * 100
        ).fillna(0)
        features['price_dist_from_ma30'] = df['price'] - features['price_ma_30']
        
        # Volatility (important for confidence intervals)
        features['price_std_7'] = df['price'].rolling(window=7, min_periods=1).std().fillna(0)
        features['price_std_14'] = df['price'].rolling(window=14, min_periods=1).std().fillna(0)
        features['price_volatility'] = (
            features['price_std_7'] / features['price_ma_7']
        ).fillna(0)
        
        # Price range features
        features['price_range_7d'] = (
            df['price'].rolling(window=7, min_periods=1).max() - 
            df['price'].rolling(window=7, min_periods=1).min()
        )
        
        # Position in range (0 = at min, 1 = at max)
        features['price_position_in_range_7d'] = (
            (df['price'] - df['price'].rolling(window=7, min_periods=1).min()) /
            (features['price_range_7d'] + 1)
        ).fillna(0.5)
        
        # Historical sale day price behavior
        features['avg_price_last_7_sale_days'] = 0.0
        features['avg_price_last_7_normal_days'] = 0.0
        
        for idx in range(len(df)):
            if idx >= 7:
                last_7_sale = df.iloc[max(0, idx-50):idx][
                    features.iloc[max(0, idx-50):idx]['is_any_sale_day'] == 1
                ]['price'].tail(7)
                last_7_normal = df.iloc[max(0, idx-50):idx][
                    features.iloc[max(0, idx-50):idx]['is_any_sale_day'] == 0
                ]['price'].tail(7)
                
                if len(last_7_sale) > 0:
                    features.loc[idx, 'avg_price_last_7_sale_days'] = last_7_sale.mean()
                if len(last_7_normal) > 0:
                    features.loc[idx, 'avg_price_last_7_normal_days'] = last_7_normal.mean()
        
        # Expected discount on sale days (learned from history)
        features['expected_sale_discount_pct'] = (
            (features['avg_price_last_7_normal_days'] - features['avg_price_last_7_sale_days']) /
            (features['avg_price_last_7_normal_days'] + 1) * 100
        ).fillna(0)
        
        # REDUCED LAG FEATURES (Only use normalized version)
        features['price_vs_yesterday_pct'] = df['price'].pct_change(1).fillna(0) * 100
        features['price_vs_last_week_pct'] = df['price'].pct_change(7).fillna(0) * 100
        
        # Keep one absolute lag for reference (7-day)
        features['price_lag_7_normalized'] = (
            df['price'].shift(7).fillna(df['price'].iloc[0]) / df['price'].mean()
        )
        
        return features
    
    def train(self, df: pd.DataFrame, target_col='price', test_size=0.2):
        """
        Train multiple models and select the best one
        """
        # Prepare features
        X = self.prepare_features(df)
        y = df[target_col].values
        
        self.feature_names = X.columns.tolist()
        
        # Scale features
        X_scaled = self.scaler.fit_transform(X)
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y, test_size=test_size, random_state=42
        )
        
        # Train and evaluate all models
        results = {}
        print("\n Training ML models...")
        print("-" * 60)
        
        for name, model in self.models.items():
            try:
                # Train
                model.fit(X_train, y_train)
                
                # Predict
                y_pred_train = model.predict(X_train)
                y_pred_test = model.predict(X_test)
                
                # Evaluate
                train_mae = mean_absolute_error(y_train, y_pred_train)
                test_mae = mean_absolute_error(y_test, y_pred_test)
                train_rmse = np.sqrt(mean_squared_error(y_train, y_pred_train))
                test_rmse = np.sqrt(mean_squared_error(y_test, y_pred_test))
                train_r2 = r2_score(y_train, y_pred_train)
                test_r2 = r2_score(y_test, y_pred_test)
                
                results[name] = {
                    'train_mae': train_mae,
                    'test_mae': test_mae,
                    'train_rmse': train_rmse,
                    'test_rmse': test_rmse,
                    'train_r2': train_r2,
                    'test_r2': test_r2,
                    'model': model
                }
                
                print(f"{name:10s} | Test MAE: {test_mae:10.2f} | Test R²: {test_r2:6.4f}")
                
            except Exception as e:
                print(f" Error training {name}: {e}")
        
        # Select best model based on test MAE
        best_name = min(results.keys(), key=lambda k: results[k]['test_mae'])
        self.best_model = results[best_name]['model']
        self.best_model_name = best_name
        
        print(f" Best model: {best_name} (Test MAE: {results[best_name]['test_mae']:.2f})")
        
        # Show feature importance for tree-based models
        if hasattr(self.best_model, 'feature_importances_'):
            print("\n Top 15 Important Features:")
            importances = self.best_model.feature_importances_
            feature_importance = pd.DataFrame({
                'feature': self.feature_names,
                'importance': importances
            }).sort_values('importance', ascending=False)
            
            for idx, row in feature_importance.head(15).iterrows():
                print(f"{row['feature']:40s} | {row['importance']:6.4f}")
        
        return results
    
    def predict(self, df: pd.DataFrame, days_ahead=30):
        if self.best_model is None:
            raise ValueError("Model not trained yet. Call train() first.")
        
        # Store historical stats for context
        historical_price_mean = df['price'].mean()
        historical_price_std = df['price'].std()
        recent_7d_mean = df['price'].tail(7).mean()
        recent_trend = df['price'].tail(7).mean() - df['price'].tail(14).head(7).mean()
        
        # Generate future predictions
        predictions = []
        prediction_dates = []
        lower_bounds = []
        upper_bounds = []
        
        last_date = df['timestamp'].iloc[-1]
        current_df = df.copy()
        
        # Use smaller steps for early predictions (more accurate)
        # Batch predict for later days
        
        for i in range(days_ahead):
            next_date = last_date + timedelta(days=i+1)
            
            # Create a hypothetical row with future date
            # Use recent average price as placeholder (will be replaced by prediction)
            future_row = pd.DataFrame({
                'timestamp': [next_date],
                'price': [recent_7d_mean]  # Temporary placeholder
            })
            
            temp_df = pd.concat([current_df, future_row], ignore_index=True)
            
            # Get features for this future date
            X_future = self.prepare_features(temp_df)
            X_scaled = self.scaler.transform(X_future.iloc[[-1]])
            
            # Predict
            pred = self.best_model.predict(X_scaled)[0]
            
            # Apply LOOSER constraints to encourage variation
            # Problem: Too tight constraints = flat predictions
            max_daily_change_pct = 0.03  # Max 3% change per day
            
            if i > 0:
                prev_pred = predictions[-1]
                max_price = prev_pred * (1 + max_daily_change_pct)
                min_price = prev_pred * (1 - max_daily_change_pct)
                pred = np.clip(pred, min_price, max_price)
            
            # Keep within historical bounds (but looser)
            pred = np.clip(pred, 
                          historical_price_mean - 4 * historical_price_std,
                          historical_price_mean + 4 * historical_price_std)
            
            predictions.append(pred)
            prediction_dates.append(next_date)
            
            # Calculate confidence interval based on:
            base_std = historical_price_std
            horizon_factor = 1 + (i / days_ahead) * 0.5  # Increases with horizon
            std_error = base_std * horizon_factor
            
            lower_bounds.append(pred - 2 * std_error)
            upper_bounds.append(pred + 2 * std_error)
            
            # Update dataframe with actual prediction (not placeholder)
            current_df = pd.concat([current_df, pd.DataFrame({
                'timestamp': [next_date],
                'price': [pred]
            })], ignore_index=True)
        
        forecast_df = pd.DataFrame({
            'date': prediction_dates,
            'predicted_price': predictions,
            'lower_bound': lower_bounds,
            'upper_bound': upper_bounds
        })
        
        # QUALITY CHECK: If predictions are too flat, apply trend adjustment
        price_range = max(predictions) - min(predictions)
        range_pct = (price_range / recent_7d_mean) * 100
        
        if range_pct < 2:  # Less than 2% variation = too flat
            print("️  Predictions too flat, applying trend-based adjustment...")
            
            # Calculate trend from recent data
            trend_slope = recent_trend / 7  # Daily trend
            
            # Apply trend to predictions
            adjusted_predictions = []
            for i, pred in enumerate(predictions):
                # Blend model prediction with trend-based prediction
                trend_pred = recent_7d_mean + (trend_slope * (i + 1))
                
                # 70% model, 30% trend
                blended = pred * 0.7 + trend_pred * 0.3
                adjusted_predictions.append(blended)
            
            forecast_df['predicted_price'] = adjusted_predictions
            
            # Recalculate bounds
            for i in range(len(adjusted_predictions)):
                base_std = historical_price_std
                horizon_factor = 1 + (i / days_ahead) * 0.5
                std_error = base_std * horizon_factor
                
                forecast_df.loc[i, 'lower_bound'] = adjusted_predictions[i] - 2 * std_error
                forecast_df.loc[i, 'upper_bound'] = adjusted_predictions[i] + 2 * std_error
        
        return forecast_df
    
    def save_model(self, filename):
        model_path = self.model_dir / filename
        
        model_data = {
            'model': self.best_model,
            'model_name': self.best_model_name,
            'scaler': self.scaler,
            'feature_names': self.feature_names,
            'timestamp': datetime.now().isoformat()
        }
        
        with open(model_path, 'wb') as f:
            pickle.dump(model_data, f)
        
        print(f" Model saved to {model_path}")
    
    def load_model(self, filename):
        model_path = self.model_dir / filename
        
        with open(model_path, 'rb') as f:
            model_data = pickle.load(f)
        
        self.best_model = model_data['model']
        self.best_model_name = model_data['model_name']
        self.scaler = model_data['scaler']
        self.feature_names = model_data['feature_names']
        
        print(f" Model loaded from {model_path}")


class DemandPredictionModel:
    
    def __init__(self, model_dir="models"):
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True)
        
        # Regression models for quantity prediction
        self.regression_models = {
            'rf': RandomForestRegressor(n_estimators=100, random_state=42),
            'gb': GradientBoostingRegressor(n_estimators=100, random_state=42)
        }
        
        # Classification models for demand category
        self.classification_models = {
            'rf': RandomForestClassifier(n_estimators=100, random_state=42),
            'gb': GradientBoostingClassifier(n_estimators=100, random_state=42)
        }
        
        self.best_regressor = None
        self.best_classifier = None
        self.scaler = StandardScaler()
        self.label_encoder = LabelEncoder()
        
    def prepare_features(self, products_df: pd.DataFrame) -> pd.DataFrame:
        features = pd.DataFrame()
        
        # Price
        if 'Giá' in products_df.columns:
            features['price'] = pd.to_numeric(products_df['Giá'], errors='coerce').fillna(0)
        elif 'price' in products_df.columns:
            features['price'] = pd.to_numeric(products_df['price'], errors='coerce').fillna(0)
        else:
            features['price'] = 0
            
        if 'original_price' in products_df.columns:
            features['original_price'] = pd.to_numeric(products_df['original_price'], errors='coerce').fillna(features['price'])
        else:
            features['original_price'] = features['price']
            
        features['discount_pct'] = (
            (features['original_price'] - features['price']) / 
            features['original_price'] * 100
        ).fillna(0)
        
        # Rating
        if 'Số sao' in products_df.columns:
            features['rating_star'] = pd.to_numeric(products_df['Số sao'], errors='coerce').fillna(0)
        elif 'rating_star' in products_df.columns:
            features['rating_star'] = pd.to_numeric(products_df['rating_star'], errors='coerce').fillna(0)
        else:
            features['rating_star'] = 0
            
        if 'rating_count_total' in products_df.columns:
            features['rating_count'] = pd.to_numeric(products_df['rating_count_total'], errors='coerce').fillna(0)
        else:
            features['rating_count'] = 0
        
        # Shop
        if 'is_official_shop' in products_df.columns:
            features['is_official'] = products_df['is_official_shop'].astype(int)
        else:
            features['is_official'] = 0
            
        if 'Shop Mall' in products_df.columns:
            # Convert Vietnamese 'Có' to 1, others to 0
            features['is_mall'] = products_df['Shop Mall'].apply(
                lambda x: 1 if str(x).strip().lower() in ['có', 'true', '1', 'yes'] else 0
            )
        elif 'is_mall' in products_df.columns:
            features['is_mall'] = products_df['is_mall'].fillna(False).astype(int)
        else:
            features['is_mall'] = 0
        
        # Stock
        if 'stock' in products_df.columns:
            features['stock'] = pd.to_numeric(products_df['stock'], errors='coerce').fillna(0)
        else:
            features['stock'] = 0
        
        # Engagement
        if 'view_count' in products_df.columns:
            features['view_count'] = pd.to_numeric(products_df['view_count'], errors='coerce').fillna(0)
        else:
            features['view_count'] = 0
            
        if 'liked_count' in products_df.columns:
            features['liked_count'] = pd.to_numeric(products_df['liked_count'], errors='coerce').fillna(0)
        else:
            features['liked_count'] = 0
            
        if 'comment_count' in products_df.columns:
            features['comment_count'] = pd.to_numeric(products_df['comment_count'], errors='coerce').fillna(0)
        else:
            features['comment_count'] = 0
        
        # Calculated features
        features['price_rating_ratio'] = features['price'] / (features['rating_star'] + 0.1)
        features['engagement_score'] = (
            features['view_count'] + 
            features['liked_count'] * 2 + 
            features['comment_count'] * 5
        )
        
        return features
    
    def categorize_demand(self, sold_values):
        categories = []
        for val in sold_values:
            if val <= 10:
                categories.append('Low')
            elif val <= 50:
                categories.append('Medium')
            elif val <= 200:
                categories.append('High')
            else:
                categories.append('Very High')
        return categories
    
    def train(self, products_df: pd.DataFrame):

        if products_df is None or len(products_df) == 0:
            raise ValueError("products_df is empty or None")
        
        # Prepare features
        X = self.prepare_features(products_df)
        
        # Validate features
        if len(X) == 0:
            raise ValueError(f"prepare_features() returned empty DataFrame. Input shape: {products_df.shape}, columns: {list(products_df.columns)}")
        
        print(f" Prepared features shape: {X.shape}")
        
        if 'sold' in products_df.columns:
            y_regression = products_df['sold'].fillna(0).values
        elif 'Đã bán' in products_df.columns:
            y_regression = products_df['Đã bán'].fillna(0).values
        else:
            # If no sales column, use zeros
            y_regression = np.zeros(len(products_df))
        
        # Prepare classification target
        y_classification = self.categorize_demand(y_regression)
        y_classification_encoded = self.label_encoder.fit_transform(y_classification)
        
        # Scale features
        X_scaled = self.scaler.fit_transform(X)
        
        # Split data
        X_train, X_test, y_reg_train, y_reg_test = train_test_split(
            X_scaled, y_regression, test_size=0.2, random_state=42
        )
        
        _, _, y_clf_train, y_clf_test = train_test_split(
            X_scaled, y_classification_encoded, test_size=0.2, random_state=42
        )
        
        print("\n Training Demand Prediction Models...")
        
        print("\n Regression Models (Quantity Prediction):")
        best_reg_score = float('inf')
        
        for name, model in self.regression_models.items():
            model.fit(X_train, y_reg_train)
            y_pred = model.predict(X_test)
            
            mae = mean_absolute_error(y_reg_test, y_pred)
            rmse = np.sqrt(mean_squared_error(y_reg_test, y_pred))
            r2 = r2_score(y_reg_test, y_pred)
            
            print(f"{name:10s} | MAE: {mae:8.2f} | RMSE: {rmse:8.2f} | R²: {r2:6.4f}")
            
            if mae < best_reg_score:
                best_reg_score = mae
                self.best_regressor = model
        
        print("\n Classification Models (Demand Category):")
        best_clf_score = 0
        
        for name, model in self.classification_models.items():
            model.fit(X_train, y_clf_train)
            y_pred = model.predict(X_test)
            
            accuracy = accuracy_score(y_clf_test, y_pred)
            
            print(f"{name:10s} | Accuracy: {accuracy:6.4f}")
            
            if accuracy > best_clf_score:
                best_clf_score = accuracy
                self.best_classifier = model
        
        print(" Training completed!")
        
        # Show classification report
        y_pred = self.best_classifier.predict(X_test)
        print("\n Classification Report:")
        print(classification_report(
            y_clf_test, y_pred, 
            target_names=self.label_encoder.classes_
        ))
    
    def predict(self, products_df: pd.DataFrame):
        # Predict demand for products
  
        if self.best_regressor is None or self.best_classifier is None:
            raise ValueError("Models not trained yet. Call train() first.")
        
        # Prepare features
        X = self.prepare_features(products_df)
        X_scaled = self.scaler.transform(X)
        
        # Predict quantity
        predicted_quantity = self.best_regressor.predict(X_scaled)
        
        # Predict category
        predicted_category_encoded = self.best_classifier.predict(X_scaled)
        predicted_category = self.label_encoder.inverse_transform(predicted_category_encoded)
        
        # Calculate confidence (probability)
        predicted_proba = self.best_classifier.predict_proba(X_scaled)
        confidence = predicted_proba.max(axis=1)
        
        results = pd.DataFrame({
            'predicted_quantity': predicted_quantity,
            'demand_category': predicted_category,
            'confidence': confidence
        })
        
        return results
    
    def save_models(self, filename_prefix="demand_model"):

        model_data = {
            'regressor': self.best_regressor,
            'classifier': self.best_classifier,
            'scaler': self.scaler,
            'label_encoder': self.label_encoder,
            'timestamp': datetime.now().isoformat()
        }
        
        filepath = self.model_dir / f"{filename_prefix}.pkl"
        
        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)
        
        print(f" Models saved to {filepath}")
    
    def load_models(self, filename_prefix="demand_model"):

        filepath = self.model_dir / f"{filename_prefix}.pkl"
        
        with open(filepath, 'rb') as f:
            model_data = pickle.load(f)
        
        self.best_regressor = model_data['regressor']
        self.best_classifier = model_data['classifier']
        self.scaler = model_data['scaler']
        self.label_encoder = model_data['label_encoder']
        
        print(f" Models loaded from {filepath}")


class PriceClassificationModel:
    
    def __init__(self, model_dir="models"):
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(exist_ok=True)
        
        self.models = {
            'rf': RandomForestClassifier(n_estimators=100, random_state=42),
            'gb': GradientBoostingClassifier(n_estimators=100, random_state=42),
            'dt': DecisionTreeClassifier(max_depth=10, random_state=42)
        }
        
        self.best_model = None
        self.scaler = StandardScaler()
        self.label_encoders = {}
        
    def prepare_features(self, products_df: pd.DataFrame):

        features = pd.DataFrame()
        
        # Price
        if 'Giá' in products_df.columns:
            price_col = products_df['Giá'].fillna(0)
        elif 'price' in products_df.columns:
            price_col = products_df['price'].fillna(0)
        else:
            price_col = pd.Series([0] * len(products_df))
        
        features['price'] = price_col
        features['price_log'] = np.log1p(price_col)
        
        # Rating
        if 'Số sao' in products_df.columns:
            features['rating_star'] = products_df['Số sao'].fillna(0)
        elif 'rating_star' in products_df.columns:
            features['rating_star'] = products_df['rating_star'].fillna(0)
        else:
            features['rating_star'] = 0
        
        if 'rating_count_total' in products_df.columns:
            features['rating_count'] = products_df['rating_count_total'].fillna(0)
        else:
            features['rating_count'] = 0
        
        # Sales
        if 'Đã bán' in products_df.columns:
            sold_col = products_df['Đã bán'].fillna(0)
        elif 'sold' in products_df.columns:
            sold_col = products_df['sold'].fillna(0)
        else:
            sold_col = pd.Series([0] * len(products_df))
        
        features['sold'] = sold_col
        features['sold_log'] = np.log1p(sold_col)
        
        # Shop quality
        if 'is_official_shop' in products_df.columns:
            features['is_official'] = products_df['is_official_shop'].fillna(False).astype(int)
        else:
            features['is_official'] = 0
        
        if 'Shop Mall' in products_df.columns:
            # Convert Vietnamese 'Có' to 1, others to 0
            features['is_mall'] = products_df['Shop Mall'].apply(
                lambda x: 1 if str(x).strip().lower() in ['có', 'true', '1', 'yes'] else 0
            )
        else:
            features['is_mall'] = 0
        
        # Discount
        if 'discount' in products_df.columns:
            features['discount_pct'] = products_df['discount'].fillna(0)
        else:
            features['discount_pct'] = 0
        
        # Value score
        features['value_score'] = (
            features['rating_star'] * features['sold_log'] / 
            (features['price_log'] + 1)
        )
        
        return features
    
    def categorize_price_segment(self, prices):

        segments = []
        for price in prices:
            if price < 3000000:
                segments.append('Budget')
            elif price < 7000000:
                segments.append('Mid-Range')
            elif price < 15000000:
                segments.append('Premium')
            else:
                segments.append('Flagship')
        return segments
    
    def train_price_segment_classifier(self, products_df: pd.DataFrame):

        X = self.prepare_features(products_df)
        
        if 'Giá' in products_df.columns:
            price_col = products_df['Giá']
        elif 'price' in products_df.columns:
            price_col = products_df['price']
        else:
            print("️ Missing 'price' or 'Giá' column")
            return
        
        y = self.categorize_price_segment(price_col)
        
        # Encode labels
        le = LabelEncoder()
        y_encoded = le.fit_transform(y)
        self.label_encoders['price_segment'] = le
        
        # Scale features
        X_scaled = self.scaler.fit_transform(X)
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y_encoded, test_size=0.2, random_state=42
        )
        
        print("\n Training Price Segment Classifier...")
        print("-" * 60)
        
        best_accuracy = 0
        
        for name, model in self.models.items():
            model.fit(X_train, y_train)
            y_pred = model.predict(X_test)
            
            accuracy = accuracy_score(y_test, y_pred)
            print(f"{name:10s} | Accuracy: {accuracy:6.4f}")
            
            if accuracy > best_accuracy:
                best_accuracy = accuracy
                self.best_model = model
        
        print(f" Best model accuracy: {best_accuracy:.4f}")
        
        # Detail report
        y_pred = self.best_model.predict(X_test)
        print("\n Classification Report:")
        print(classification_report(y_test, y_pred, target_names=le.classes_))
    
    def predict_segment(self, products_df: pd.DataFrame):

        if self.best_model is None:
            # Fallback to rule-based if model not trained
            if 'Giá' in products_df.columns:
                return self.categorize_price_segment(products_df['Giá'])
            elif 'price' in products_df.columns:
                return self.categorize_price_segment(products_df['price'])
            else:
                return ['Unknown'] * len(products_df)
        
        X = self.prepare_features(products_df)
        X_scaled = self.scaler.transform(X)
        
        predictions = self.best_model.predict(X_scaled)
        le = self.label_encoders['price_segment']
        
        return le.inverse_transform(predictions)


def format_currency(value):
    return f"{value:,.0f}₫"


def predict_demand_with_insights(products_df, device_name, demand_model=None):

    # Dự đoán nhu cầu với insights chi tiết (tương tự price_forecasting_advanced)

    # Filter products for device
    device_products = products_df[
        products_df.get('matched_device') == device_name
    ].copy()
    
    if device_products.empty:
        return None
    
    # Convert sold to numeric
    device_products['sold'] = pd.to_numeric(
        device_products.get('Đã bán', 0), 
        errors='coerce'
    ).fillna(0)
    
    # Create features
    features = {}
    
    # Aggregated metrics
    features['total_sold'] = device_products['sold'].sum()
    features['num_listings'] = len(device_products)
    features['avg_sold_per_listing'] = device_products['sold'].mean()
    features['median_sold'] = device_products['sold'].median()
    features['std_sold'] = device_products['sold'].std()
    
    # Price metrics
    features['avg_price'] = device_products['Giá'].mean()
    features['min_price'] = device_products['Giá'].min()
    features['max_price'] = device_products['Giá'].max()
    features['price_range'] = features['max_price'] - features['min_price']
    features['price_std'] = device_products['Giá'].std()
    
    # Quality metrics
    features['avg_rating'] = device_products['Số sao'].mean()
    features['high_rated_ratio'] = (device_products['Số sao'] >= 4.5).sum() / features['num_listings']
    
    # Shop metrics
    features['mall_ratio'] = (device_products.get('Shop Mall', False) == True).sum() / features['num_listings']
    
    # Calculate velocity
    time_period_days = 30
    daily_velocity = features['total_sold'] / time_period_days
    
    # Adjust velocity based on factors
    velocity_multiplier = 1.0
    
    if features['avg_rating'] >= 4.5:
        velocity_multiplier *= 1.2
    elif features['avg_rating'] <= 3.5:
        velocity_multiplier *= 0.8
    
    if features['mall_ratio'] >= 0.5:
        velocity_multiplier *= 1.15
    
    # Price category adjustment
    avg_price = features['avg_price']
    if 3000000 <= avg_price < 5000000:  # competitive
        velocity_multiplier *= 1.1
    
    adjusted_velocity = daily_velocity * velocity_multiplier
    
    # Generate predictions
    predictions = {
        'next_7_days': adjusted_velocity * 7,
        'next_30_days': adjusted_velocity * 30,
        'next_60_days': adjusted_velocity * 60,
        'next_90_days': adjusted_velocity * 90
    }
    
    # Calculate confidence
    confidence = 0.5
    if features['num_listings'] >= 20:
        confidence += 0.2
    elif features['num_listings'] >= 10:
        confidence += 0.1
    
    if features['total_sold'] >= 1000:
        confidence += 0.15
    elif features['total_sold'] >= 100:
        confidence += 0.1
    
    if features['total_sold'] > 0:
        cv = features['std_sold'] / features['total_sold']
        if cv < 0.5:
            confidence += 0.1
    
    if features['avg_rating'] >= 4.5:
        confidence += 0.05
    
    confidence = min(confidence, 0.95)
    
    # Generate insights
    insights = []
    daily_vel = predictions['next_30_days'] / 30
    
    if daily_vel > 100:
        insights.append(" Nhu cầu CỰC KỲ CAO! Sản phẩm đang rất hot")
    elif daily_vel > 50:
        insights.append(" Nhu cầu cao, xu hướng tăng mạnh")
    elif daily_vel > 20:
        insights.append(" Nhu cầu ổn định, thị trường khá tốt")
    elif daily_vel > 5:
        insights.append(" Nhu cầu trung bình")
    else:
        insights.append("️ Nhu cầu thấp, cần xem xét")
    
    if features['avg_rating'] >= 4.5:
        insights.append(f" Đánh giá xuất sắc ({features['avg_rating']:.1f}/5.0)")
    elif features['avg_rating'] >= 4.0:
        insights.append(f" Đánh giá tốt ({features['avg_rating']:.1f}/5.0)")
    else:
        insights.append(f"️ Đánh giá cần cải thiện ({features['avg_rating']:.1f}/5.0)")
    
    if features['mall_ratio'] >= 0.5:
        insights.append(f" {features['mall_ratio']*100:.0f}% listings từ Shop Mall (đáng tin cậy)")
    
    # Price insights
    if avg_price < 3000000:
        insights.append(" Phân khúc giá rẻ - dễ tiếp cận")
    elif avg_price < 5000000:
        insights.append(" Mức giá cạnh tranh - sweet spot")
    elif avg_price < 10000000:
        insights.append(" Phân khúc tầm trung")
    elif avg_price < 15000000:
        insights.append(" Phân khúc cao cấp")
    else:
        insights.append(" Phân khúc flagship - cao nhất")
    
    if features['num_listings'] >= 50:
        insights.append(f" Thị trường cạnh tranh cao ({features['num_listings']} listings)")
    elif features['num_listings'] >= 20:
        insights.append(f" Thị trường ổn định ({features['num_listings']} listings)")
    
    if velocity_multiplier > 1.1:
        insights.append(f" Các yếu tố tích cực tăng cường nhu cầu (+{(velocity_multiplier-1)*100:.0f}%)")
    elif velocity_multiplier < 0.9:
        insights.append(f"️ Các yếu tố tiêu cực ảnh hưởng nhu cầu ({(velocity_multiplier-1)*100:.0f}%)")
    
    # Generate recommendation
    if daily_vel > 50 and features['avg_rating'] >= 4.5 and confidence > 0.7:
        recommendation = {
            'action': 'STRONG BUY',
            'reason': 'Nhu cầu cao + Chất lượng tốt + Độ tin cậy cao',
            'score': 0.9
        }
    elif daily_vel > 20 and features['avg_rating'] >= 4.0:
        recommendation = {
            'action': 'BUY',
            'reason': 'Nhu cầu tốt và chất lượng ổn định',
            'score': 0.75
        }
    elif daily_vel > 10:
        recommendation = {
            'action': 'HOLD',
            'reason': 'Nhu cầu trung bình, nên theo dõi thêm',
            'score': 0.5
        }
    else:
        recommendation = {
            'action': 'WAIT',
            'reason': 'Nhu cầu thấp, nên chờ đợi hoặc xem xét sản phẩm khác',
            'score': 0.3
        }
    
    return {
        'device_name': device_name,
        'current_metrics': features,
        'velocity': {
            'daily': float(daily_velocity),
            'daily_adjusted': float(adjusted_velocity),
            'multiplier': float(velocity_multiplier)
        },
        'predictions': predictions,
        'confidence': float(confidence),
        'insights': insights,
        'recommendation': recommendation
    }


def calculate_price_statistics(price_history_df):
    
    if price_history_df is None or price_history_df.empty:
        return None
    
    stats = {
        'current_price': float(price_history_df['price'].iloc[-1]),
        'min_price': float(price_history_df['price'].min()),
        'max_price': float(price_history_df['price'].max()),
        'avg_price': float(price_history_df['price'].mean()),
        'price_volatility': float(price_history_df['price'].std()),
        'price_range': float(price_history_df['price'].max() - price_history_df['price'].min()),
        'num_data_points': len(price_history_df),
        'date_range_days': (price_history_df['timestamp'].max() - price_history_df['timestamp'].min()).days,
        'first_recorded': price_history_df['timestamp'].min().strftime('%Y-%m-%d'),
        'last_updated': price_history_df['timestamp'].max().strftime('%Y-%m-%d')
    }
    return stats


def backtest_price_model(price_history_df, days_back_list=[7, 15, 30], forecast_horizons=[7, 15, 30]):

    # Backtesting: Dự đoán từ N ngày trước và so sánh với giá thực tế
   
    if price_history_df is None or len(price_history_df) < 10:
        return None
    
    df = price_history_df.copy()
    df = df.sort_values('timestamp').reset_index(drop=True)
    
    results = []
    
    for days_back in days_back_list:
        # Kiểm tra xem có đủ dữ liệu không
        if len(df) <= days_back:
            continue
        
        # Lấy dữ liệu đến N ngày trước
        cutoff_idx = len(df) - days_back
        train_df = df.iloc[:cutoff_idx].copy()
        
        # Giá thực tế ở các thời điểm tương lai
        actual_prices = {}
        for horizon in forecast_horizons:
            future_idx = cutoff_idx + horizon - 1
            if future_idx < len(df):
                actual_prices[horizon] = float(df.iloc[future_idx]['price'])
        
        # Skip nếu không có giá thực tế nào
        if not actual_prices:
            continue
        
        # Train model với dữ liệu đến N ngày trước
        try:
            forecaster = MLPriceForecastingModel()
            forecaster.train(train_df)
            
            # Dự đoán cho các horizons
            predictions = {}
            for horizon in forecast_horizons:
                if horizon in actual_prices:
                    forecast_df = forecaster.predict(train_df, days_ahead=horizon)
                    if forecast_df is not None and len(forecast_df) > 0:
                        predictions[horizon] = float(forecast_df.iloc[-1]['predicted_price'])
            
            # Tính metrics cho từng horizon
            for horizon in predictions:
                if horizon in actual_prices:
                    pred_price = predictions[horizon]
                    actual_price = actual_prices[horizon]
                    
                    # Tính các metrics
                    error = pred_price - actual_price
                    abs_error = abs(error)
                    pct_error = (error / actual_price) * 100
                    abs_pct_error = abs(pct_error)
                    
                    results.append({
                        'days_back': days_back,
                        'forecast_horizon': horizon,
                        'train_data_points': len(train_df),
                        'actual_price': actual_price,
                        'predicted_price': pred_price,
                        'error': error,
                        'abs_error': abs_error,
                        'pct_error': pct_error,
                        'abs_pct_error': abs_pct_error,
                        'model_type': forecaster.best_model_name if hasattr(forecaster, 'best_model_name') else 'Unknown'
                    })
        
        except Exception as e:
            print(f"️ Lỗi khi backtest với days_back={days_back}: {str(e)}")
            continue
    
    if not results:
        return None
    
    # Tổng hợp metrics
    results_df = pd.DataFrame(results)
    
    summary = {
        'total_tests': len(results),
        'avg_abs_error': float(results_df['abs_error'].mean()),
        'avg_abs_pct_error': float(results_df['abs_pct_error'].mean()),
        'median_abs_pct_error': float(results_df['abs_pct_error'].median()),
        'best_case_pct_error': float(results_df['abs_pct_error'].min()),
        'worst_case_pct_error': float(results_df['abs_pct_error'].max()),
        'detailed_results': results
    }
    
    return summary


def analyze_shop_pricing_strategy(price_history_df):
    """
    Phân tích thói quen đặt giá của shop
    Returns insights về pricing strategy
    """
    if price_history_df is None or price_history_df.empty:
        return None
    
    df = price_history_df.copy()
    insights = {
        'shop_type': 'unknown',
        'sale_day_behavior': {},
        'price_stability': 'unknown',
        'recommendations': []
    }
    
    # Detect sale days in history
    df['is_double_day'] = (
        (df['timestamp'].dt.day == df['timestamp'].dt.month) & 
        (df['timestamp'].dt.month >= 3)
    )
    df['is_payday'] = df['timestamp'].dt.day.isin([10, 20, 25])
    df['is_any_sale_day'] = df['is_double_day'] | df['is_payday']
    
    # Analyze pricing on sale days vs normal days
    if df['is_any_sale_day'].sum() > 0:
        sale_prices = df[df['is_any_sale_day']]['price']
        normal_prices = df[~df['is_any_sale_day']]['price']
        
        if len(normal_prices) > 0 and len(sale_prices) > 0:
            avg_discount = ((normal_prices.mean() - sale_prices.mean()) / normal_prices.mean()) * 100
            
            insights['sale_day_behavior'] = {
                'has_sale_pattern': True,
                'avg_discount_pct': float(avg_discount),
                'sale_frequency': float(df['is_any_sale_day'].sum() / len(df) * 100)
            }
            
            if avg_discount > 10:
                insights['shop_type'] = 'aggressive_promoter'
                insights['recommendations'].append(
                    f"Shop thường giảm giá {avg_discount:.1f}% vào ngày sale. Nên mua vào các ngày đôi hoặc 10/20/25."
                )
            elif avg_discount > 5:
                insights['shop_type'] = 'moderate_promoter'
                insights['recommendations'].append(
                    f"Shop có giảm giá nhẹ ({avg_discount:.1f}%) vào ngày sale."
                )
            elif avg_discount < -5:
                insights['shop_type'] = 'price_increaser'
                insights['recommendations'].append(
                    f"️ Shop thường TĂNG giá {abs(avg_discount):.1f}% vào ngày sale! Nên mua ngày thường."
                )
            else:
                insights['shop_type'] = 'stable_pricer'
                insights['recommendations'].append(
                    "Giá ổn định, không thay đổi nhiều theo ngày."
                )
    
    # Analyze price stability
    price_cv = df['price'].std() / df['price'].mean()
    if price_cv < 0.05:
        insights['price_stability'] = 'very_stable'
        insights['recommendations'].append(" Giá rất ổn định, mua lúc nào cũng được.")
    elif price_cv < 0.15:
        insights['price_stability'] = 'stable'
        insights['recommendations'].append(" Giá khá ổn định.")
    else:
        insights['price_stability'] = 'volatile'
        insights['recommendations'].append("️ Giá biến động nhiều, nên theo dõi kỹ.")
    
    # Check recent trend
    recent_7d = df.tail(7)['price'].mean()
    older_7d = df.iloc[-14:-7]['price'].mean() if len(df) >= 14 else df['price'].mean()
    
    if recent_7d < older_7d * 0.95:
        insights['recommendations'].append(" Giá đang giảm trong 7 ngày qua. Có thể đợi thêm.")
    elif recent_7d > older_7d * 1.05:
        insights['recommendations'].append(" Giá đang tăng. Nên mua sớm nếu cần.")
    
    return insights


class ModelServer:
    
    def __init__(self, model_dir="models", output_dir="outputs"):
        self.model_dir = Path(model_dir)
        self.output_dir = Path(output_dir)
        self.forecast_cache = {}
    
    def get_forecast_for_product(self, product_id):
        if product_id in self.forecast_cache:
            return self.forecast_cache[product_id]
        
        # Try the correct filename format: forecast_price_history_{product_id}.csv
        forecast_file = self.output_dir / "evaluation" / f"forecast_price_history_{product_id}.csv"
        if forecast_file.exists():
            try:
                forecast_df = pd.read_csv(forecast_file)
                forecast_df['date'] = pd.to_datetime(forecast_df['date'])
                self.forecast_cache[product_id] = forecast_df
                return forecast_df
            except:
                return None
        return None
    
    def has_model_for_product(self, product_id):
        model_file = self.model_dir / f"price_model_{product_id}.pkl"
        return model_file.exists()
    
    def get_available_products(self):
        if not self.model_dir.exists():
            return []
        return [f.stem.replace('price_model_', '') 
                for f in self.model_dir.glob("price_model_*.pkl")]

