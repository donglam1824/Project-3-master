import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import json
from pathlib import Path

# Use trained ML models instead of on-the-fly training
from ml_models import (
    MLPriceForecastingModel, 
    DemandPredictionModel,
    ModelServer,
    format_currency,
    predict_demand_with_insights,
    calculate_price_statistics,
    analyze_shop_pricing_strategy
)
from datetime import datetime, timedelta

# Cấu hình trang
st.set_page_config(
    page_title="Phân Tích Dữ Liệu Sản Phẩm",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS tùy chỉnh
st.markdown("""
<style>
    .main {padding-top: 2rem;}

    /* Box của metric */
    div[data-testid="stMetric"] {
        background-color: #f0f2f6;
        padding: 16px;
        border-radius: 10px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.08);
    }

    /* Label (Tổng SP, Giá TB...) */
    div[data-testid="stMetric"] label {
        color: #374151;   /* xám đậm */
        font-weight: 600;
        font-size: 14px;
    }

    /* Value (số lớn) */
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] {
        color: #1d4ed8;   /* xanh đậm */
        font-weight: 800;
        font-size: 28px;
    }

    /* Delta (mũi tên nếu có) */
    div[data-testid="stMetricDelta"] {
        color: #059669 !important; /* xanh lá */
        font-weight: 600;
    }

    h1 {color: #1f77b4;}
    h2 {color: #ff7f0e;}
</style>
""", unsafe_allow_html=True)


# Load dữ liệu
@st.cache_data
def load_data():
    data_dir = Path("data/processed")
    products = pd.read_csv(data_dir / "processed_products.csv")
    unique_products = pd.read_csv(data_dir / "unique_products_matched.csv")
    matching_review = pd.read_csv(data_dir / "matching_review.csv")
    with open(data_dir / "processing_stats.json", "r", encoding="utf-8") as f:
        stats = json.load(f)
    return products, unique_products, matching_review, stats

@st.cache_data
def load_device_details():
    try:
        return pd.read_csv("data/devices/devices_detail.csv")
    except:
        return pd.DataFrame()

@st.cache_resource
def get_forecaster():
    """Get ML price forecasting model"""
    return MLPriceForecastingModel(
        model_dir="models",
        price_history_dir="data/price_history"
    )

@st.cache_resource
def get_model_server_instance():
    """Get model server for loading pre-trained models"""
    return ModelServer(model_dir="models", output_dir="outputs")


def load_backtest_results_for_product(product_id):
    """
    Load backtest results cho một sản phẩm cụ thể từ CSV files
    Returns: DataFrame với các cột [days_back, forecast_horizon, actual_price, predicted_price, error, ...]
    """
    eval_dir = Path("outputs/evaluation")
    if not eval_dir.exists():
        return None
    
    # Tìm file backtest results mới nhất
    csv_files = sorted(eval_dir.glob("backtest_results_*.csv"), key=lambda x: x.stat().st_mtime, reverse=True)
    
    if not csv_files:
        return None
    
    try:
        # Load file mới nhất
        df = pd.read_csv(csv_files[0])
        
        # Filter theo product_id
        product_results = df[df['product_id'] == product_id]
        
        if product_results.empty:
            return None
        
        return product_results
    
    except Exception as e:
        st.warning(f"Không thể load backtest results: {e}")
        return None

@st.cache_resource
def get_ml_models():
    """Load trained ML models if available"""
    try:
        price_model = MLPriceForecastingModel(
            model_dir="models",
            price_history_dir="data/price_history"
        )
        demand_model = DemandPredictionModel(model_dir="models")
        # Try to load pre-trained models
        try:
            demand_model.load_models("demand_prediction_model")
        except:
            pass
        return price_model, demand_model
    except:
        return None, None

@st.cache_data
def analyze_bestselling_devices(products_df, unique_products_df):
    merged_df = unique_products_df.merge(
        products_df[['ID', 'Đã bán', 'Giá', 'Số sao', 'Shop Mall', 'brand']],
        left_on='product_id', right_on='ID', how='left'
    )
    matched_only = merged_df[merged_df['matched_device'].notna() & (merged_df['matched_device'] != '')]
    matched_only['Đã bán'] = pd.to_numeric(matched_only['Đã bán'], errors='coerce').fillna(0)
    
    device_stats = matched_only.groupby('matched_device').agg({
        'product_id': 'count',
        'Đã bán': 'sum',
        'Giá': 'mean',
        'Số sao': 'mean',
        'match_confidence': 'mean',
        'Shop Mall': lambda x: (x == True).sum(),
        'matched_key': 'first'
    }).reset_index()
    
    device_stats.columns = ['Mẫu điện thoại', 'Số listing', 'Tổng đã bán', 'Giá TB', 'Rating TB', 'Confidence TB', 'Số shop mall', 'matched_key']
    return device_stats.sort_values('Tổng đã bán', ascending=False), matched_only

# Removed: calculate_price_statistics - now imported from ml_models

# Trang chi tiết thiết bị
def show_device_detail(device_name, matched_key, products_df, unique_products_df, devices_detail_df):
    # Scroll to top if coming from button click
    if st.session_state.get('scroll_to_top', False):
        st.markdown("""
            <script>
                window.parent.document.querySelector('section.main').scrollTo(0, 0);
            </script>
        """, unsafe_allow_html=True)
        st.session_state.scroll_to_top = False
    
    # Nút quay lại ở đầu trang
    col1, col2 = st.columns([1, 5])
    with col1:
        if st.button("️ Quay lại Dashboard", use_container_width=True, type="secondary"):
            st.session_state.selected_device = None
            st.session_state.selected_device_key = None
            st.rerun()
    with col2:
        st.title(f" {device_name}")
    
    st.markdown("---")
    
    device_info = devices_detail_df[devices_detail_df['key'] == matched_key]
    
    if not device_info.empty:
        device_info = device_info.iloc[0]
        col1, col2 = st.columns([1, 2])
        
        with col1:
            if pd.notna(device_info.get('device_image')):
                st.image(device_info['device_image'], use_container_width=True)
        
        with col2:
            st.subheader(" Thông Tin Cơ Bản")
            info_col1, info_col2 = st.columns(2)
            with info_col1:
                if pd.notna(device_info.get('release_date')):
                    st.metric(" Phát hành", device_info['release_date'])
                if pd.notna(device_info.get('price')):
                    st.metric(" Giá tham khảo", device_info['price'])
            with info_col2:
                if pd.notna(device_info.get('os_type')):
                    st.metric(" OS", device_info['os_type'])
                if pd.notna(device_info.get('body')):
                    st.metric("️ Kích thước", device_info['body'])
        
        st.markdown("---")
        st.subheader(" Thông Số Kỹ Thuật")
        
        tab1, tab2, tab3 = st.tabs([" Màn hình & Camera", "️ Hiệu năng", " Pin & Kết nối"])
        
        with tab1:
            col_a, col_b = st.columns(2)
            with col_a:
                st.write("**Màn hình**")
                if pd.notna(device_info.get('display_size')):
                    st.write(f"• Kích thước: {device_info['display_size']}")
                if pd.notna(device_info.get('display_type')):
                    st.write(f"• Loại: {device_info['display_type']}")
            with col_b:
                st.write("**Camera**")
                if pd.notna(device_info.get('camera')):
                    st.write(f"• Camera: {device_info['camera']}")
                if pd.notna(device_info.get('video')):
                    st.write(f"• Video: {device_info['video']}")
        
        with tab2:
            col_a, col_b = st.columns(2)
            with col_a:
                if pd.notna(device_info.get('chipset')):
                    st.write(f"**Chipset:** {device_info['chipset']}")
                if pd.notna(device_info.get('cpu')):
                    st.write(f"**CPU:** {device_info['cpu']}")
            with col_b:
                if pd.notna(device_info.get('ram')):
                    st.write(f"**RAM:** {device_info['ram']}")
                if pd.notna(device_info.get('storage')):
                    st.write(f"**Bộ nhớ:** {device_info['storage']}")
        
        with tab3:
            col_a, col_b = st.columns(2)
            with col_a:
                if pd.notna(device_info.get('battery')):
                    st.write(f"**Pin:** {device_info['battery']}")
                if pd.notna(device_info.get('wlan')):
                    st.write(f"**WiFi:** {device_info['wlan']}")
                if pd.notna(device_info.get('network_technology')):
                    st.write(f"**Mạng:** {device_info['network_technology']}")
            with col_b:
                if pd.notna(device_info.get('bluetooth')):
                    st.write(f"**Bluetooth:** {device_info['bluetooth']}")
                if pd.notna(device_info.get('usb')):
                    st.write(f"**USB:** {device_info['usb']}")
                if pd.notna(device_info.get('colors')):
                    st.write(f"** Màu sắc:** {device_info['colors']}")
    
    st.markdown("---")
    
    # ===== PHẦN NƠI MUA SẢN PHẨM (ĐƯA LÊN ĐẦU) =====
    st.subheader(" Nơi Mua Sản Phẩm")
    
    # Get products for this device
    matched_products = unique_products_df[unique_products_df['matched_device'] == device_name]
    
    # Initialize session state for selected product forecast
    if 'selected_forecast_product' not in st.session_state:
        st.session_state.selected_forecast_product = None
    
    if not matched_products.empty:
        product_ids = matched_products['product_id'].tolist()
        shop_products = products_df[products_df['ID'].isin(product_ids)].copy()
        shop_products['Đã bán'] = pd.to_numeric(shop_products['Đã bán'], errors='coerce').fillna(0)
        shop_products = shop_products.sort_values('Đã bán', ascending=False)
        
        st.write(f"Tìm thấy **{len(shop_products)}** sản phẩm")
        
        # Filters
        col1, col2, col3 = st.columns(3)
        with col1:
            sort_by = st.selectbox("Sắp xếp", ["Bán chạy", "Giá thấp", "Giá cao", "Rating cao"])
        with col2:
            min_price = st.number_input("Giá min (₫)", value=0, step=1000000)
        with col3:
            max_price = st.number_input("Giá max (₫)", value=50000000, step=1000000)
        
        shop_products = shop_products[(shop_products['Giá'] >= min_price) & (shop_products['Giá'] <= max_price)]
        
        if sort_by == "Bán chạy":
            shop_products = shop_products.sort_values('Đã bán', ascending=False)
        elif sort_by == "Giá thấp":
            shop_products = shop_products.sort_values('Giá')
        elif sort_by == "Giá cao":
            shop_products = shop_products.sort_values('Giá', ascending=False)
        else:
            shop_products = shop_products.sort_values('Số sao', ascending=False)
        
        # Display products
        for idx, prod in shop_products.head(20).iterrows():
            product_id = prod['ID']
            with st.container():
                st.markdown("""
                <style>
                .product-card {
                    border: 1px solid #e0e0e0;
                    border-radius: 10px;
                    padding: 15px;
                    margin-bottom: 15px;
                    background: white;
                    box-shadow: 0 2px 8px rgba(0,0,0,0.05);
                    transition: transform 0.2s;
                }
                .product-card:hover {
                    transform: translateY(-2px);
                    box-shadow: 0 4px 12px rgba(0,0,0,0.1);
                }
                </style>
                """, unsafe_allow_html=True)
                
                c1, c2, c3 = st.columns([1, 3, 1])
                with c1:
                    if pd.notna(prod.get('Link hình ảnh')):
                        st.image(prod['Link hình ảnh'], use_container_width=True)
                with c2:
                    st.markdown(f"**{prod['Tên sản phẩm']}**")
                    badge = " Mall" if prod.get('Shop Mall') else ""
                    st.caption(f"{badge} {prod.get('Shop Name', 'N/A')} |  {prod.get('Địa điểm', 'N/A')}")
                with c3:
                    st.metric("", f"{prod['Giá']:,.0f}₫")
                    st.write(f" {prod['Số sao']:.1f}")
                    st.write(f" {prod['Đã bán']:,.0f}")
                    
                    # Nút xem biểu đồ
                    if st.button(" Xem Biểu Đồ & Dự Đoán", key=f"forecast_{product_id}", use_container_width=True):
                        if st.session_state.selected_forecast_product == product_id:
                            st.session_state.selected_forecast_product = None
                        else:
                            st.session_state.selected_forecast_product = product_id
                        st.rerun()
                    
                    if pd.notna(prod.get('Link sản phẩm')):
                        st.link_button(" Mua", prod['Link sản phẩm'], use_container_width=True)
                
                # Show forecast details if this product is selected
                if st.session_state.selected_forecast_product == product_id:
                    st.markdown("---")
                    show_product_forecast(product_id, prod, products_df, device_name, matched_products)
                    st.markdown("---")
                
                st.divider()
    
    # Nút quay lại ở cuối trang
    st.markdown("---")
    col1, col2, col3 = st.columns([2, 2, 2])
    with col2:
        if st.button("️ Quay lại Dashboard", key="back_bottom", use_container_width=True, type="primary"):
            st.session_state.selected_device = None
            st.session_state.selected_device_key = None
            st.session_state.selected_forecast_product = None
            st.rerun()


def show_product_forecast(product_id, prod, products_df, device_name, matched_products):
    """Display forecast details for a specific product"""
    st.subheader(f" Phân Tích & Dự Đoán Cho: {prod.get('Shop Name', 'N/A')}")
    
    # Get model server and forecaster
    model_server = get_model_server_instance()
    forecaster = get_forecaster()
    
    # Create tabs for different analyses
    forecast_tab1, forecast_tab2, forecast_tab3, forecast_tab4 = st.tabs([
        " Dự Đoán Giá", 
        " Dự Đoán vs Thực Tế",
        " Phân Tích Nhu Cầu", 
        " Cảnh Báo Giá"
    ])
    
    with forecast_tab1:
        st.write("###  Dự Báo Giá Trong 30 Ngày Tới")
        
        price_forecast = None
        price_stats = None
        price_history = None
        use_pretrained = False
        
        # Try to find pre-trained forecast first (FAST PATH)
        if model_server.has_model_for_product(product_id):
            st.success(f" Sử dụng pre-trained model cho listing này")
            
            # Load pre-computed forecast
            forecast_df = model_server.get_forecast_for_product(product_id)
            
            if forecast_df is not None:
                # Load price history for stats
                price_history = forecaster.load_price_history(product_id)
                
                if price_history is not None:
                    price_stats = calculate_price_statistics(price_history)
                    
                    price_forecast = {
                        'forecast': forecast_df,
                        'current_price': price_stats['current_price'],
                        'model_type': 'Pre-trained ML Model',
                        'metrics': {}
                    }
                    use_pretrained = True
        
        # Fallback: Train on-the-fly if no pre-trained model (SLOW PATH)
        if not use_pretrained:
            with st.spinner(" Đang phân tích dữ liệu và tạo dự đoán..."):
                price_history = forecaster.load_price_history(product_id)
                if price_history is not None and len(price_history) >= 30:
                    # Add days_from_start for model compatibility
                    price_history['days_from_start'] = (
                        price_history['timestamp'] - price_history['timestamp'].min()
                    ).dt.days
                    
                    # Train on-the-fly
                    try:
                        train_results = forecaster.train(price_history, test_size=0.2)
                        forecast_df = forecaster.predict(price_history, days_ahead=30)
                        
                        price_forecast = {
                            'forecast': forecast_df,
                            'current_price': float(price_history['price'].iloc[-1]),
                            'model_type': f'On-the-fly: {forecaster.best_model_name}',
                            'metrics': train_results
                        }
                        
                        price_stats = calculate_price_statistics(price_history)
                        
                        # Thông báo thành công với thông tin model
                        st.info(f" Đã phân tích xong với {len(price_history)} điểm dữ liệu.")
                    except Exception as e:
                        st.error(f"Lỗi khi phân tích: {e}")
        
        # Display forecast if available
        if price_forecast and price_stats:
            col1, col2, col3, col4 = st.columns(4)
            col1.metric(" Giá Hiện Tại", format_currency(price_stats['current_price']))
            col2.metric(" Giá Thấp Nhất", format_currency(price_stats['min_price']))
            col3.metric(" Giá Cao Nhất", format_currency(price_stats['max_price']))
            col4.metric(" Giá Trung Bình", format_currency(price_stats['avg_price']))
            
            st.markdown("")
            
            # Plot historical + forecast
            fig = go.Figure()
            
            # Historical data
            fig.add_trace(go.Scatter(
                x=price_history['timestamp'],
                y=price_history['price'],
                mode='lines+markers',
                name='Giá Thực Tế',
                line=dict(color='#1f77b4', width=2),
                marker=dict(size=6)
            ))
            
            # Forecast
            forecast_df = price_forecast['forecast']
            fig.add_trace(go.Scatter(
                x=forecast_df['date'],
                y=forecast_df['predicted_price'],
                mode='lines+markers',
                name='Dự Đoán',
                line=dict(color='#ff7f0e', width=2, dash='dash'),
                marker=dict(size=6)
            ))
            
            # Confidence interval
            fig.add_trace(go.Scatter(
                x=forecast_df['date'].tolist() + forecast_df['date'].tolist()[::-1],
                y=forecast_df['upper_bound'].tolist() + forecast_df['lower_bound'].tolist()[::-1],
                fill='toself',
                fillcolor='rgba(255, 127, 14, 0.2)',
                line=dict(color='rgba(255,255,255,0)'),
                name='Khoảng Tin Cậy',
                showlegend=True
            ))
            
            # === BACKTEST RESULTS ===
            backtest_results = load_backtest_results_for_product(product_id)
            
            if backtest_results is not None and len(backtest_results) > 0:
                last_date = price_history['timestamp'].max()
                
                for _, row in backtest_results.iterrows():
                    days_back = int(row['days_back'])
                    forecast_horizon = int(row['forecast_horizon'])
                    
                    cutoff_date = last_date - timedelta(days=days_back)
                    prediction_date = cutoff_date + timedelta(days=forecast_horizon)
                    
                    actual_price = row['actual_price']
                    predicted_price = row['predicted_price']
                    error_pct = row['abs_pct_error']
                    
                    # Màu sắc theo độ chính xác
                    if error_pct <= 5:
                        color = '#2ecc71'
                        symbol = 'circle'
                    elif error_pct <= 10:
                        color = '#3498db'
                        symbol = 'diamond'
                    elif error_pct <= 20:
                        color = '#f39c12'
                        symbol = 'square'
                    else:
                        color = '#e74c3c'
                        symbol = 'x'
                    
                    fig.add_trace(go.Scatter(
                        x=[prediction_date],
                        y=[predicted_price],
                        mode='markers',
                        name=f'Test: {days_back}d back, {forecast_horizon}d ahead',
                        marker=dict(
                            size=12,
                            color=color,
                            symbol=symbol,
                            line=dict(width=2, color='white')
                        ),
                        hovertemplate=(
                            f'<b>Backtest Result</b><br>' +
                            f'Days back: {days_back}<br>' +
                            f'Forecast: {forecast_horizon} ngày<br>' +
                            f'Ngày dự đoán: {prediction_date.strftime("%Y-%m-%d")}<br>' +
                            f'Giá dự đoán: {predicted_price:,.0f}₫<br>' +
                            f'Giá thực tế: {actual_price:,.0f}₫<br>' +
                            f'Sai số: {error_pct:.2f}%<br>' +
                            '<extra></extra>'
                        ),
                        showlegend=False
                    ))
                    fig.add_trace(go.Scatter(
                        x=[prediction_date, prediction_date],
                        y=[predicted_price, actual_price],
                        mode='lines',
                        line=dict(color=color, width=1, dash='dot'),
                        hoverinfo='skip',
                        showlegend=False
                    ))
                
                st.info(f" **Backtest Results:** Hiển thị {len(backtest_results)} điểm kiểm tra. "
                        f" Xuất sắc (≤5%) |  Tốt (5-10%) |  TB (10-20%) |  Kém (>20%)")
            
            fig.update_layout(
                title=f"Lịch Sử & Dự Đoán Giá - {prod.get('Shop Name', 'N/A')}",
                xaxis_title="Ngày",
                yaxis_title="Giá (₫)",
                hovermode='x unified',
                height=500,
                dragmode='zoom',
                xaxis=dict(
                    rangeslider=dict(visible=True),
                    type='date'
                )
            )
            
            config = {
                'displayModeBar': True,
                'displaylogo': False,
                'modeBarButtonsToAdd': ['drawline', 'drawopenpath', 'eraseshape'],
                'modeBarButtonsToRemove': ['lasso2d', 'select2d'],
                'scrollZoom': True
            }
            
            st.plotly_chart(fig, use_container_width=True, config=config)
            
            # Forecast metrics
            col1, col2, col3 = st.columns(3)
            
            with col1:
                avg_price = forecast_df['predicted_price'].mean()
                st.info(f"**Giá TB dự đoán:** {format_currency(avg_price)}")
            
            with col2:
                first_pred = forecast_df.iloc[0]['predicted_price']
                last_pred = forecast_df.iloc[-1]['predicted_price']
                trend = 'increasing' if last_pred > first_pred else 'decreasing'
                trend_icon = "" if trend == 'increasing' else ""
                st.info(f"**Xu hướng:** {trend_icon} {trend.upper()}")
            
            with col3:
                if isinstance(price_forecast['metrics'], dict):
                    mae_values = [m.get('mae', 0) for m in price_forecast['metrics'].values() if isinstance(m, dict)]
                    if mae_values:
                        avg_mae = sum(mae_values) / len(mae_values)
                        st.info(f"**MAE:** {format_currency(avg_mae)}")
                    else:
                        st.info(f"**Model:** Ensemble")
            
            # Price predictions
            st.write("####  Dự Đoán Cụ Thể")
            pred_col1, pred_col2, pred_col3 = st.columns(3)
            
            with pred_col1:
                price_7d = forecast_df.iloc[6]['predicted_price']
                change_7d = ((price_7d - price_stats['current_price']) / price_stats['current_price']) * 100
                st.metric(
                    "Giá sau 7 ngày",
                    format_currency(price_7d),
                    f"{change_7d:+.1f}%"
                )
            
            with pred_col2:
                price_15d = forecast_df.iloc[14]['predicted_price']
                change_15d = ((price_15d - price_stats['current_price']) / price_stats['current_price']) * 100
                st.metric(
                    "Giá sau 15 ngày",
                    format_currency(price_15d),
                    f"{change_15d:+.1f}%"
                )
            
            with pred_col3:
                price_30d = forecast_df.iloc[-1]['predicted_price']
                change_30d = ((price_30d - price_stats['current_price']) / price_stats['current_price']) * 100
                st.metric(
                    "Giá sau 30 ngày",
                    format_currency(price_30d),
                    f"{change_30d:+.1f}%"
                )
            
            # ===== Shop Pricing Strategy Insights =====
            st.write("---")
            st.write("####  Phân Tích Thói Quen Giá Của Shop")
            
            shop_insights = analyze_shop_pricing_strategy(price_history)
            
            if shop_insights:
                col1, col2 = st.columns(2)
                
                with col1:
                    st.write("**Loại Shop:**")
                    shop_type_labels = {
                        'aggressive_promoter': ' Giảm giá mạnh ngày sale',
                        'moderate_promoter': ' Giảm giá vừa phải',
                        'price_increaser': '️ Tăng giá ngày sale',
                        'stable_pricer': ' Giá ổn định',
                        'unknown': ' Chưa đủ dữ liệu'
                    }
                    st.info(shop_type_labels.get(shop_insights['shop_type'], 'Unknown'))
                    
                    st.write("**Độ Ổn Định:**")
                    stability_labels = {
                        'very_stable': ' Rất ổn định',
                        'stable': ' Khá ổn định',
                        'volatile': '️ Biến động cao',
                        'unknown': ' Chưa rõ'
                    }
                    st.info(stability_labels.get(shop_insights['price_stability'], 'Unknown'))
                
                with col2:
                    if shop_insights['sale_day_behavior']:
                        behavior = shop_insights['sale_day_behavior']
                        st.metric(
                            "Giảm giá ngày sale",
                            f"{behavior['avg_discount_pct']:.1f}%",
                            help="Mức giảm giá trung bình vào các ngày đôi và 10/20/25"
                        )
                        st.metric(
                            "Tần suất sale",
                            f"{behavior['sale_frequency']:.1f}%",
                            help="% số ngày có giá sale trong lịch sử"
                        )
                
                st.write("** Khuyến Nghị:**")
                for rec in shop_insights['recommendations']:
                    st.success(rec)
            
            # ===== Backtest Accuracy Metrics =====
            if backtest_results is not None and len(backtest_results) > 0:
                st.write("---")
                st.write("####  Đánh Giá Độ Chính Xác Model (Backtest)")
                
                avg_error = backtest_results['abs_pct_error'].mean()
                median_error = backtest_results['abs_pct_error'].median()
                best_error = backtest_results['abs_pct_error'].min()
                worst_error = backtest_results['abs_pct_error'].max()
                
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("Trung bình sai số", f"{avg_error:.2f}%")
                with col2:
                    st.metric("Trung vị sai số", f"{median_error:.2f}%")
                with col3:
                    st.metric("Tốt nhất", f"{best_error:.2f}%", delta=None)
                with col4:
                    st.metric("Tệ nhất", f"{worst_error:.2f}%", delta=None)
                
                excellent = len(backtest_results[backtest_results['abs_pct_error'] <= 5])
                good = len(backtest_results[(backtest_results['abs_pct_error'] > 5) & (backtest_results['abs_pct_error'] <= 10)])
                fair = len(backtest_results[(backtest_results['abs_pct_error'] > 10) & (backtest_results['abs_pct_error'] <= 20)])
                poor = len(backtest_results[backtest_results['abs_pct_error'] > 20])
                total = len(backtest_results)
                
                col1, col2 = st.columns([2, 1])
                
                with col1:
                    st.write("**Phân Bố Độ Chính Xác:**")
                    progress_data = {
                        'Xuất sắc (≤5%)': (excellent, '#2ecc71'),
                        'Tốt (5-10%)': (good, '#3498db'),
                        'Trung bình (10-20%)': (fair, '#f39c12'),
                        'Kém (>20%)': (poor, '#e74c3c')
                    }
                    
                    for label, (count, color) in progress_data.items():
                        pct = count / total * 100 if total > 0 else 0
                        st.markdown(f"{label}: **{count}** ({pct:.1f}%)")
                        st.progress(pct / 100)
                
                with col2:
                    st.write("**Theo Thời Gian:**")
                    for horizon in sorted(backtest_results['forecast_horizon'].unique()):
                        horizon_df = backtest_results[backtest_results['forecast_horizon'] == horizon]
                        avg_h = horizon_df['abs_pct_error'].mean()
                        st.metric(f"{horizon} ngày", f"{avg_h:.2f}%")
                
                with st.expander(" Chi Tiết Các Test"):
                    display_df = backtest_results[['days_back', 'forecast_horizon', 'actual_price', 'predicted_price', 'abs_pct_error']].copy()
                    display_df['actual_price'] = display_df['actual_price'].apply(lambda x: f"{x:,.0f}₫")
                    display_df['predicted_price'] = display_df['predicted_price'].apply(lambda x: f"{x:,.0f}₫")
                    display_df['abs_pct_error'] = display_df['abs_pct_error'].apply(lambda x: f"{x:.2f}%")
                    display_df.columns = ['Ngày Quay Lại', 'Dự Đoán (ngày)', 'Giá Thực', 'Giá Dự Đoán', 'Sai Số (%)']
                    st.dataframe(display_df, use_container_width=True)
        else:
            st.info(" Chưa có đủ dữ liệu lịch sử giá để dự đoán. Hệ thống cần ít nhất 30 điểm dữ liệu.")
    
    # ==================== TAB 2: DỰ ĐOÁN VS THỰC TẾ ====================
    with forecast_tab2:
        st.write("###  So Sánh Dự Đoán Trước Đây vs Giá Thực Tế")        
        # Load backtest results
        backtest_results = load_backtest_results_for_product(product_id)
        price_history = forecaster.load_price_history(product_id)
        
        if backtest_results is not None and len(backtest_results) > 0 and price_history is not None:
            # === SUMMARY METRICS ===
            st.write("####  Tổng Quan Hiệu Quả Mô Hình")
            
            avg_error = backtest_results['abs_pct_error'].mean()
            median_error = backtest_results['abs_pct_error'].median()
            best_error = backtest_results['abs_pct_error'].min()
            worst_error = backtest_results['abs_pct_error'].max()
            
            col1, col2, col3, col4, col5 = st.columns(5)
            
            with col1:
                st.metric(" Số lần test", f"{len(backtest_results)}")
            with col2:
                st.metric(" Sai số TB", f"{avg_error:.2f}%", 
                         delta=f"{'Tốt' if avg_error < 10 else 'Cần cải thiện'}", 
                         delta_color="normal" if avg_error < 10 else "inverse")
            with col3:
                st.metric(" Sai số trung vị", f"{median_error:.2f}%")
            with col4:
                st.metric(" Tốt nhất", f"{best_error:.2f}%")
            with col5:
                st.metric("️ Tệ nhất", f"{worst_error:.2f}%")
            
            # === DETAILED COMPARISON TABLE ===
            st.write("---")
            st.write("####  Bảng So Sánh Chi Tiết: Dự Đoán vs Thực Tế")
            
            # Prepare data for detailed view
            last_date = price_history['timestamp'].max()
            comparison_data = []
            
            for _, row in backtest_results.iterrows():
                days_back = int(row['days_back'])
                forecast_horizon = int(row['forecast_horizon'])
                
                cutoff_date = last_date - timedelta(days=days_back)
                prediction_date = cutoff_date + timedelta(days=forecast_horizon)
                
                actual_price = row['actual_price']
                predicted_price = row['predicted_price']
                error_pct = row['abs_pct_error']
                error_amount = abs(actual_price - predicted_price)
                
                # Đánh giá độ chính xác
                if error_pct <= 5:
                    accuracy = "Xuất sắc"
                    color = ""
                elif error_pct <= 10:
                    accuracy = "Tốt"
                    color = ""
                elif error_pct <= 20:
                    accuracy = "TB"
                    color = ""
                else:
                    accuracy = "Kém"
                    color = ""
                
                comparison_data.append({
                    'Ngày Dự Đoán': prediction_date.strftime("%Y-%m-%d"),
                    'Khoảng Cách': f"{forecast_horizon} ngày",
                    'Giá Dự Đoán': f"{predicted_price:,.0f}₫",
                    'Giá Thực Tế': f"{actual_price:,.0f}₫",
                    'Chênh Lệch': f"{error_amount:,.0f}₫",
                    'Sai Số %': f"{error_pct:.2f}%",
                    'Đánh Giá': f"{color} {accuracy}"
                })
            
            comparison_df = pd.DataFrame(comparison_data)
            
            # Apply styling
            st.dataframe(
                comparison_df,
                use_container_width=True,
                height=400
            )
            
            # === VISUALIZATION: PREDICTION VS ACTUAL ===
            st.write("---")
            st.write("####  Biểu Đồ So Sánh: Dự Đoán vs Thực Tế")
            
            # Create comparison chart
            fig_compare = go.Figure()
            
            # Plot historical prices (base line)
            fig_compare.add_trace(go.Scatter(
                x=price_history['timestamp'],
                y=price_history['price'],
                mode='lines',
                name='Giá Lịch Sử',
                line=dict(color='lightgray', width=1),
                opacity=0.5
            ))
            
            # Plot prediction points vs actual points
            for _, row in backtest_results.iterrows():
                days_back = int(row['days_back'])
                forecast_horizon = int(row['forecast_horizon'])
                
                cutoff_date = last_date - timedelta(days=days_back)
                prediction_date = cutoff_date + timedelta(days=forecast_horizon)
                
                actual_price = row['actual_price']
                predicted_price = row['predicted_price']
                error_pct = row['abs_pct_error']
                
                # Color based on accuracy
                if error_pct <= 5:
                    color = '#2ecc71'
                elif error_pct <= 10:
                    color = '#3498db'
                elif error_pct <= 20:
                    color = '#f39c12'
                else:
                    color = '#e74c3c'
                
                # Actual price point
                fig_compare.add_trace(go.Scatter(
                    x=[prediction_date],
                    y=[actual_price],
                    mode='markers',
                    name=f'Thực tế ({prediction_date.strftime("%Y-%m-%d")})',
                    marker=dict(size=12, color='#2c3e50', symbol='circle', line=dict(width=2, color='white')),
                    showlegend=False,
                    hovertemplate=f'<b>Giá Thực Tế</b><br>Ngày: {prediction_date.strftime("%Y-%m-%d")}<br>Giá: {actual_price:,.0f}₫<extra></extra>'
                ))
                
                # Predicted price point
                fig_compare.add_trace(go.Scatter(
                    x=[prediction_date],
                    y=[predicted_price],
                    mode='markers',
                    name=f'Dự đoán ({prediction_date.strftime("%Y-%m-%d")})',
                    marker=dict(size=12, color=color, symbol='diamond', line=dict(width=2, color='white')),
                    showlegend=False,
                    hovertemplate=f'<b>Giá Dự Đoán</b><br>Ngày: {prediction_date.strftime("%Y-%m-%d")}<br>Giá: {predicted_price:,.0f}₫<br>Sai số: {error_pct:.2f}%<extra></extra>'
                ))
                
                # Connection line showing error
                fig_compare.add_trace(go.Scatter(
                    x=[prediction_date, prediction_date],
                    y=[actual_price, predicted_price],
                    mode='lines',
                    line=dict(color=color, width=2, dash='dot'),
                    showlegend=False,
                    hoverinfo='skip'
                ))
            
            # Add legend items manually
            fig_compare.add_trace(go.Scatter(
                x=[None], y=[None],
                mode='markers',
                name=' Giá Thực Tế',
                marker=dict(size=10, color='#2c3e50', symbol='circle')
            ))
            fig_compare.add_trace(go.Scatter(
                x=[None], y=[None],
                mode='markers',
                name=' Giá Dự Đoán',
                marker=dict(size=10, color='#3498db', symbol='diamond')
            ))
            
            fig_compare.update_layout(
                title="So Sánh Trực Quan: Giá Dự Đoán vs Giá Thực Tế",
                xaxis_title="Ngày",
                yaxis_title="Giá (₫)",
                hovermode='closest',
                height=500,
                showlegend=True,
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1
                )
            )
            
            st.plotly_chart(fig_compare, use_container_width=True)
            
            # === ACCURACY DISTRIBUTION ===
            st.write("---")
            st.write("####  Phân Bố Độ Chính Xác")
            
            col1, col2 = st.columns([2, 1])
            
            with col1:
                # Histogram of errors
                fig_hist = go.Figure()
                fig_hist.add_trace(go.Histogram(
                    x=backtest_results['abs_pct_error'],
                    nbinsx=20,
                    marker=dict(
                        color=backtest_results['abs_pct_error'],
                        colorscale='RdYlGn_r',
                        showscale=True,
                        colorbar=dict(title="Sai số %")
                    ),
                    name='Phân bố sai số'
                ))
                
                fig_hist.update_layout(
                    title="Phân Bố Sai Số (%)",
                    xaxis_title="Sai Số Tuyệt Đối (%)",
                    yaxis_title="Số Lần",
                    height=300
                )
                
                st.plotly_chart(fig_hist, use_container_width=True)
            
            with col2:
                st.write("**Phân Loại Độ Chính Xác:**")
                
                excellent = len(backtest_results[backtest_results['abs_pct_error'] <= 5])
                good = len(backtest_results[(backtest_results['abs_pct_error'] > 5) & (backtest_results['abs_pct_error'] <= 10)])
                fair = len(backtest_results[(backtest_results['abs_pct_error'] > 10) & (backtest_results['abs_pct_error'] <= 20)])
                poor = len(backtest_results[backtest_results['abs_pct_error'] > 20])
                total = len(backtest_results)
                
                progress_data = [
                    ('Xuất sắc (≤5%)', excellent, '#2ecc71'),
                    ('Tốt (5-10%)', good, '#3498db'),
                    ('TB (10-20%)', fair, '#f39c12'),
                    ('Kém (>20%)', poor, '#e74c3c')
                ]
                
                for label, count, color in progress_data:
                    pct = count / total * 100 if total > 0 else 0
                    st.markdown(f"**{label}**")
                    st.markdown(f"{count} lần ({pct:.1f}%)")
                    st.progress(pct / 100)
                    st.markdown("")
            
            # === INSIGHTS ===
            st.write("---")
            st.write("####  Nhận Xét & Khuyến Nghị")
            
            if avg_error <= 5:
                st.success(" **Xuất sắc!** Mô hình có độ chính xác rất cao. Bạn có thể tin tưởng vào các dự đoán tương lai.")
            elif avg_error <= 10:
                st.success(" **Tốt!** Mô hình dự đoán khá chính xác. Phù hợp để tham khảo khi ra quyết định mua hàng.")
            elif avg_error <= 20:
                st.warning("️ **Trung bình.** Mô hình có độ chính xác ở mức chấp nhận được nhưng nên kết hợp với các yếu tố khác khi quyết định.")
            else:
                st.error(" **Cần cải thiện.** Độ chính xác thấp, có thể do dữ liệu không đủ hoặc giá biến động mạnh. Nên thận trọng khi sử dụng dự đoán.")
            
            # Specific recommendations
            if excellent / total >= 0.5:
                st.info(" Hơn 50% dự đoán đạt độ chính xác xuất sắc (≤5%). Mô hình rất đáng tin cậy!")
            
            if poor / total >= 0.3:
                st.warning("️ Có nhiều dự đoán kém chính xác (>20%). Nên xem xét các yếu tố bên ngoài như khuyến mãi, ngày lễ.")
            
        else:
            st.info(" Chưa có dữ liệu backtest để so sánh. Hệ thống cần chạy backtest trước để có dữ liệu so sánh.")
            st.write("**Để có dữ liệu backtest:**")
            st.write("1. Chạy script `run_backtest_top_products.py` để tạo dữ liệu backtest")
            st.write("2. Dữ liệu sẽ được lưu trong thư mục `outputs/evaluation/`")
            st.write("3. Dashboard sẽ tự động hiển thị kết quả so sánh")
    
    # ==================== TAB 3: PHÂN TÍCH NHU CẦU ====================
    with forecast_tab3:
            st.write("###  Phân Tích & Dự Đoán Nhu Cầu")
            
            # Merge matched_products with full product data to get all columns
            # Only select columns that exist in products_df
            available_cols = ['ID', 'Đã bán', 'Giá', 'Số sao', 'Shop Mall']
            merged_for_demand = matched_products.merge(
                products_df[available_cols],
                left_on='product_id',
                right_on='ID',
                how='left'
            )
            merged_for_demand['matched_device'] = device_name
            
            # Demand prediction with insights (using ml_models utility function)
            demand_prediction = predict_demand_with_insights(
                merged_for_demand, 
                device_name
            )
            
            if demand_prediction:
                curr = demand_prediction['current_metrics']
                pred = demand_prediction['predictions']
                
                # Current metrics
                st.write("####  Thống Kê Hiện Tại")
                col1, col2, col3, col4 = st.columns(4)
                col1.metric(" Tổng Đã Bán", f"{curr['total_sold']:,.0f}")
                col2.metric(" Số Listings", f"{curr['num_listings']}")
                col3.metric(" Rating TB", f"{curr['avg_rating']:.2f}")
                col4.metric(" Shop Mall", f"{curr['mall_ratio']*100:.0f}%")
                
                st.markdown("")
                
                # Demand predictions
                st.write("####  Dự Đoán Nhu Cầu")
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric(
                        " Velocity (đơn/ngày)",
                        f"{demand_prediction['velocity']['daily_adjusted']:.1f}",
                        help="Số lượng bán trung bình mỗi ngày (điều chỉnh)"
                    )
                
                with col2:
                    st.metric(
                        "30 Ngày Tới",
                        f"{pred['next_30_days']:,.0f} đơn"
                    )
                
                with col3:
                    st.metric(
                        "90 Ngày Tới",
                        f"{pred['next_90_days']:,.0f} đơn"
                    )
                
                # Confidence meter
                st.write("####  Độ Tin Cậy Dự Đoán")
                confidence_pct = demand_prediction['confidence'] * 100
                
                if confidence_pct >= 70:
                    color = 'green'
                    label = 'Cao'
                elif confidence_pct >= 40:
                    color = 'orange'
                    label = 'Trung Bình'
                else:
                    color = 'red'
                    label = 'Thấp'
                
                st.progress(demand_prediction['confidence'])
                st.markdown(f"**Độ tin cậy:** :{color}[{confidence_pct:.0f}% - {label}]")
                
                # Demand chart
                st.write("####  Biểu Đồ Dự Đoán Nhu Cầu")
                
                demand_chart_data = pd.DataFrame({
                    'Thời Gian': ['Hiện Tại (30d)', '30 Ngày Tới', '60 Ngày Tới', '90 Ngày Tới'],
                    'Số Đơn Hàng': [
                        curr['total_sold'],
                        pred['next_30_days'],
                        pred['next_60_days'],
                        pred['next_90_days']
                    ]
                })
                
                fig_demand = px.bar(
                    demand_chart_data,
                    x='Thời Gian',
                    y='Số Đơn Hàng',
                    color='Số Đơn Hàng',
                    color_continuous_scale='Blues',
                    text='Số Đơn Hàng'
                )
                fig_demand.update_traces(texttemplate='%{text:,.0f}', textposition='outside')
                fig_demand.update_layout(height=400, showlegend=False)
                st.plotly_chart(fig_demand, use_container_width=True)
                
                # Insights
                st.write("####  Nhận Xét & Khuyến Nghị")
                for insight in demand_prediction['insights']:
                    st.info(insight)
                
                # Price analysis
                st.write("####  Phân Tích Giá")
                col1, col2 = st.columns(2)
                
                with col1:
                    st.metric("Giá Trung Bình", format_currency(curr['avg_price']))
                    st.caption(f"Độ biến động: ±{format_currency(curr['price_std'])}")
                
                with col2:
                    # Calculate price competitiveness
                    if curr['avg_price'] < 5000000:
                        competitiveness = "Cạnh tranh cao (phân khúc giá rẻ)"
                    elif curr['avg_price'] < 10000000:
                        competitiveness = "Cạnh tranh trung bình (phân khúc tầm trung)"
                    else:
                        competitiveness = "Cạnh tranh thấp (phân khúc cao cấp)"
                    
                    st.info(f"**Mức độ cạnh tranh:** {competitiveness}")
            else:
                st.warning("️ Không có đủ dữ liệu để phân tích nhu cầu")
    
    # ==================== TAB 4: CẢNH BÁO GIÁ ====================
    with forecast_tab4:
        st.write("###  Cảnh Báo & Khuyến Nghị Giá")
        st.info("Tab này hiển thị cảnh báo giá cho sản phẩm đã chọn. Đang phát triển...")


# Main app
try:
    products_df, unique_products_df, matching_review_df, stats = load_data()
    devices_detail_df = load_device_details()
    
    if 'selected_device' not in st.session_state:
        st.session_state.selected_device = None
    if 'selected_device_key' not in st.session_state:
        st.session_state.selected_device_key = None
    
    if st.session_state.selected_device:
        show_device_detail(st.session_state.selected_device, st.session_state.selected_device_key, 
                          products_df, unique_products_df, devices_detail_df)
    else:
        st.title(" Dashboard Phân Tích Dữ Liệu Sản Phẩm Điện Thoại")
        st.markdown("---")
        
        # Sidebar - Bộ lọc
        with st.sidebar:
            st.header(" Bộ Lọc")
            
            # Lọc theo brand
            brands = ["Tất cả"] + sorted(products_df['brand'].dropna().unique().tolist())
            selected_brand = st.selectbox("Chọn thương hiệu", brands)
            
            # Lọc theo price tier
            price_tiers = ["Tất cả"] + sorted(products_df['price_tier'].dropna().unique().tolist())
            selected_tier = st.selectbox("Chọn phân khúc giá", price_tiers)
            
            # Lọc theo condition
            conditions = ["Tất cả"] + sorted(products_df['condition'].dropna().unique().tolist())
            selected_condition = st.selectbox("Chọn tình trạng", conditions)
            
            # Áp dụng bộ lọc
            filtered_df = products_df.copy()
            if selected_brand != "Tất cả":
                filtered_df = filtered_df[filtered_df['brand'] == selected_brand]
            if selected_tier != "Tất cả":
                filtered_df = filtered_df[filtered_df['price_tier'] == selected_tier]
            if selected_condition != "Tất cả":
                filtered_df = filtered_df[filtered_df['condition'] == selected_condition]
        
        # Metrics
        st.header(" Tổng Quan")
        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Tổng SP", f"{stats['total_products']:,}")
        col2.metric("Giá TB", f"{stats['avg_price']:,.0f}₫")
        col3.metric("Rating TB", f"{stats['avg_rating']:.2f}")
        col4.metric("Shop Mall", f"{stats['mall_products']:,}")
        col5.metric("Đã match", f"{stats['specs_matched']:,}")
        
        st.markdown("---")
        
        # Row 1: Biểu đồ phân phối thương hiệu và phân khúc giá
        # st.header(" Phân Bố Thương Hiệu & Phân Khúc")
        # col1, col2 = st.columns(2)
        
        # with col1:
        #     st.subheader(" Phân Bố Theo Thương Hiệu")
        #     brands_df = pd.DataFrame(list(stats['brands'].items()), columns=['Brand', 'Count'])
        #     brands_df = brands_df.sort_values('Count', ascending=False)
            
        #     fig_brands = px.bar(
        #         brands_df, 
        #         x='Brand', 
        #         y='Count',
        #         color='Count',
        #         color_continuous_scale='Blues',
        #         labels={'Count': 'Số lượng', 'Brand': 'Thương hiệu'}
        #     )
        #     fig_brands.update_layout(showlegend=False, height=400)
        #     st.plotly_chart(fig_brands, use_container_width=True)
        
        # with col2:
        #     st.subheader(" Phân Khúc Giá")
        #     tiers_df = pd.DataFrame(list(stats['price_tiers'].items()), columns=['Tier', 'Count'])
            
        #     fig_tiers = px.pie(
        #         tiers_df, 
        #         values='Count', 
        #         names='Tier',
        #         color_discrete_sequence=px.colors.qualitative.Set3,
        #         hole=0.4
        #     )
        #     fig_tiers.update_traces(textposition='inside', textinfo='percent+label')
        #     fig_tiers.update_layout(height=400)
        #     st.plotly_chart(fig_tiers, use_container_width=True)
        
        # st.markdown("---")
        
        # # Row 2: Tình trạng và Nguồn gốc
        # col1, col2 = st.columns(2)
        
        # with col1:
        #     st.subheader(" Tình Trạng Sản Phẩm")
        #     conditions_df = pd.DataFrame(list(stats['conditions'].items()), columns=['Condition', 'Count'])
            
        #     fig_conditions = px.bar(
        #         conditions_df,
        #         x='Condition',
        #         y='Count',
        #         color='Condition',
        #         color_discrete_sequence=px.colors.qualitative.Pastel,
        #         labels={'Count': 'Số lượng', 'Condition': 'Tình trạng'}
        #     )
        #     fig_conditions.update_layout(showlegend=False, height=400)
        #     st.plotly_chart(fig_conditions, use_container_width=True)
        
        # with col2:
        #     st.subheader(" Nguồn Gốc Sản Phẩm")
        #     origins_df = pd.DataFrame(list(stats['origins'].items()), columns=['Origin', 'Count'])
        #     origins_df = origins_df.sort_values('Count', ascending=False)
            
        #     fig_origins = px.pie(
        #         origins_df,
        #         values='Count',
        #         names='Origin',
        #         color_discrete_sequence=px.colors.qualitative.Pastel,
        #     )
        #     fig_origins.update_traces(textposition='inside', textinfo='percent+label')
        #     fig_origins.update_layout(height=400)
        #     st.plotly_chart(fig_origins, use_container_width=True)
        
        # st.markdown("---")
        
        # # Row 3: Phân tích giá và rating theo brand
        # st.header(" Phân Tích Chi Tiết (Theo Bộ Lọc)")
        
        # col1, col2 = st.columns(2)
        
        # with col1:
        #     st.subheader(" Giá Trung Bình Theo Thương Hiệu")
        #     price_by_brand = filtered_df.groupby('brand')['Giá'].agg(['mean', 'count']).reset_index()
        #     price_by_brand = price_by_brand[price_by_brand['count'] >= 5].sort_values('mean', ascending=False).head(10)
            
        #     fig_price = px.bar(
        #         price_by_brand,
        #         x='brand',
        #         y='mean',
        #         color='mean',
        #         color_continuous_scale='Viridis',
        #         labels={'mean': 'Giá TB (₫)', 'brand': 'Thương hiệu'}
        #     )
        #     fig_price.update_layout(showlegend=False, height=400)
        #     st.plotly_chart(fig_price, use_container_width=True)
        
        # with col2:
        #     st.subheader(" Đánh Giá TB Theo Thương Hiệu")
        #     rating_by_brand = filtered_df.groupby('brand')['Số sao'].agg(['mean', 'count']).reset_index()
        #     rating_by_brand = rating_by_brand[rating_by_brand['count'] >= 5].sort_values('mean', ascending=False).head(10)
            
        #     fig_rating = px.bar(
        #         rating_by_brand,
        #         x='brand',
        #         y='mean',
        #         color='mean',
        #         color_continuous_scale='RdYlGn',
        #         labels={'mean': 'Rating TB', 'brand': 'Thương hiệu'}
        #     )
        #     fig_rating.update_layout(showlegend=False, height=400)
        #     st.plotly_chart(fig_rating, use_container_width=True)
        
        # # Scatter plot
        # st.subheader(" Mối Quan Hệ Giá - Đánh Giá - Số Lượng Bán")
        
        # scatter_data = filtered_df[filtered_df['Giá'] > 0].copy()
        # scatter_data['Đã bán'] = pd.to_numeric(scatter_data['Đã bán'], errors='coerce')
        # scatter_data = scatter_data.dropna(subset=['Số sao', 'Đã bán'])
        
        # fig_scatter = px.scatter(
        #     scatter_data,
        #     x='Giá',
        #     y='Số sao',
        #     size='Đã bán',
        #     color='brand',
        #     hover_data=['Tên sản phẩm', 'Đã bán'],
        #     labels={'Giá': 'Giá (₫)', 'Số sao': 'Đánh giá'},
        #     opacity=0.6
        # )
        # fig_scatter.update_layout(height=500)
        # st.plotly_chart(fig_scatter, use_container_width=True)
        
        # st.markdown("---")
        
        # Top sản phẩm
        st.header(" Top Sản Phẩm (Theo Bộ Lọc)")
        
        tab1, tab2, tab3, tab4 = st.tabs([" Bán chạy", " Rating cao", " Giá cao", " Phổ biến"])
        
        with tab1:
            top_sold = filtered_df.nlargest(10, 'Đã bán')[['Tên sản phẩm', 'brand', 'Giá', 'Đã bán', 'Số sao']]
            st.dataframe(top_sold, use_container_width=True, hide_index=True)
        
        with tab2:
            top_rated = filtered_df.nlargest(10, 'Số sao')[['Tên sản phẩm', 'brand', 'Giá', 'Số sao', 'Đã bán']]
            st.dataframe(top_rated, use_container_width=True, hide_index=True)
        
        with tab3:
            top_price = filtered_df.nlargest(10, 'Giá')[['Tên sản phẩm', 'brand', 'Giá', 'Số sao', 'Đã bán']]
            st.dataframe(top_price, use_container_width=True, hide_index=True)
        
        with tab4:
            top_popular = filtered_df.nlargest(10, 'popularity_score')[['Tên sản phẩm', 'brand', 'Giá', 'Số sao', 'popularity_score']]
            st.dataframe(top_popular, use_container_width=True, hide_index=True)
        
        st.markdown("---")
        
        # Bestselling devices
        st.header(" Mẫu Điện Thoại Bán Chạy Nhất")
        device_stats, matched_devices_df = analyze_bestselling_devices(products_df, unique_products_df)
        
        # Metrics về matching
        total_matched = len(matched_devices_df)
        unique_devices = len(device_stats)
        total_sold_matched = device_stats['Tổng đã bán'].sum()
        
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("SP đã match", f"{total_matched:,}")
        col2.metric("Mẫu máy unique", f"{unique_devices:,}")
        col3.metric("Tổng đã bán", f"{total_sold_matched:,.0f}")
        col4.metric("Tỷ lệ match", f"{total_matched / len(unique_products_df) * 100:.1f}%")
        
        st.markdown("")
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            top_20 = device_stats.head(20)
            fig = px.bar(top_20, y='Mẫu điện thoại', x='Tổng đã bán', orientation='h',
                        color='Tổng đã bán', color_continuous_scale='Blues',
                        hover_data=['Số listing', 'Giá TB', 'Rating TB'])
            fig.update_layout(height=600, yaxis={'categoryorder': 'total ascending'})
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            st.subheader("Top 10 Chi Tiết")
            for idx, row in device_stats.head(10).iterrows():
                device_img = devices_detail_df[devices_detail_df['key'] == row['matched_key']]
                
                with st.container():
                    col_img, col_info = st.columns([1, 2])
                    
                    with col_img:
                        if not device_img.empty and pd.notna(device_img.iloc[0].get('device_image')):
                            st.image(device_img.iloc[0]['device_image'], width=100)
                    
                    with col_info:
                        st.write(f"**{row['Mẫu điện thoại']}**")
                        c1, c2, c3 = st.columns(3)
                        c1.caption(f" {row['Tổng đã bán']:,.0f}")
                        c2.caption(f" {row['Số listing']}")
                        c3.caption(f" {row['Rating TB']:.2f}")
                    
                    if st.button(" Xem chi tiết & Nơi mua", key=f"btn_{idx}", use_container_width=True, type="primary"):
                        st.session_state.selected_device = row['Mẫu điện thoại']
                        st.session_state.selected_device_key = row['matched_key']
                        st.session_state.scroll_to_top = True
                        st.rerun()
                    st.divider()
        
        # Tabs cho các thống kê device khác
        st.markdown("---")
        st.subheader(" Phân Tích Mẫu Máy Chi Tiết")
        
        tab1, tab2, tab3, tab4 = st.tabs([" Nhiều listing", " Rating cao", " Giá cao", " Confidence"])
        
        with tab1:
            top_listings = device_stats.nlargest(15, 'Số listing')[
                ['Mẫu điện thoại', 'Số listing', 'Tổng đã bán', 'Giá TB', 'Rating TB', 'matched_key']
            ].copy()
            top_listings['Giá TB'] = top_listings['Giá TB'].round(0)
            top_listings['Rating TB'] = top_listings['Rating TB'].round(2)
            
            st.write(" **Click vào tên điện thoại để xem chi tiết**")
            for idx, row in top_listings.iterrows():
                col1, col2, col3, col4, col5, col6 = st.columns([3, 1, 1, 1, 1, 1])
                col1.write(f"**{row['Mẫu điện thoại']}**")
                col2.write(row['Số listing'])
                col3.write(f"{row['Tổng đã bán']:,.0f}")
                col4.write(f"{row['Giá TB']:,.0f}₫")
                col5.write(f"{row['Rating TB']:.2f}")
                if col6.button("️", key=f"view_listing_{idx}"):
                    st.session_state.selected_device = row['Mẫu điện thoại']
                    st.session_state.selected_device_key = row['matched_key']
                    st.rerun()
        
        with tab2:
            top_rating = device_stats[device_stats['Số listing'] >= 3].nlargest(15, 'Rating TB')[
                ['Mẫu điện thoại', 'Rating TB', 'Tổng đã bán', 'Số listing', 'Giá TB', 'matched_key']
            ].copy()
            top_rating['Giá TB'] = top_rating['Giá TB'].round(0)
            top_rating['Rating TB'] = top_rating['Rating TB'].round(2)
            
            st.write(" **Click vào tên điện thoại để xem chi tiết**")
            for idx, row in top_rating.iterrows():
                col1, col2, col3, col4, col5, col6 = st.columns([3, 1, 1, 1, 1, 1])
                col1.write(f"**{row['Mẫu điện thoại']}**")
                col2.write(f"{row['Rating TB']:.2f}")
                col3.write(f"{row['Tổng đã bán']:,.0f}")
                col4.write(row['Số listing'])
                col5.write(f"{row['Giá TB']:,.0f}₫")
                if col6.button("️", key=f"view_rating_{idx}"):
                    st.session_state.selected_device = row['Mẫu điện thoại']
                    st.session_state.selected_device_key = row['matched_key']
                    st.rerun()
        
        with tab3:
            top_price_device = device_stats.nlargest(15, 'Giá TB')[
                ['Mẫu điện thoại', 'Giá TB', 'Tổng đã bán', 'Số listing', 'Rating TB', 'matched_key']
            ].copy()
            top_price_device['Giá TB'] = top_price_device['Giá TB'].round(0)
            top_price_device['Rating TB'] = top_price_device['Rating TB'].round(2)
            
            st.write(" **Click vào tên điện thoại để xem chi tiết**")
            for idx, row in top_price_device.iterrows():
                col1, col2, col3, col4, col5, col6 = st.columns([3, 1, 1, 1, 1, 1])
                col1.write(f"**{row['Mẫu điện thoại']}**")
                col2.write(f"{row['Giá TB']:,.0f}₫")
                col3.write(f"{row['Tổng đã bán']:,.0f}")
                col4.write(row['Số listing'])
                col5.write(f"{row['Rating TB']:.2f}")
                if col6.button("️", key=f"view_price_{idx}"):
                    st.session_state.selected_device = row['Mẫu điện thoại']
                    st.session_state.selected_device_key = row['matched_key']
                    st.rerun()
        
        with tab4:
            top_confidence = device_stats.nlargest(15, 'Confidence TB')[
                ['Mẫu điện thoại', 'Confidence TB', 'Tổng đã bán', 'Số listing', 'Rating TB', 'matched_key']
            ].copy()
            top_confidence['Confidence TB'] = top_confidence['Confidence TB'].round(3)
            top_confidence['Rating TB'] = top_confidence['Rating TB'].round(2)
            
            st.write(" **Click vào tên điện thoại để xem chi tiết**")
            for idx, row in top_confidence.iterrows():
                col1, col2, col3, col4, col5, col6 = st.columns([3, 1, 1, 1, 1, 1])
                col1.write(f"**{row['Mẫu điện thoại']}**")
                col2.write(f"{row['Confidence TB']:.3f}")
                col3.write(f"{row['Tổng đã bán']:,.0f}")
                col4.write(row['Số listing'])
                col5.write(f"{row['Rating TB']:.2f}")
                if col6.button("️", key=f"view_conf_{idx}"):
                    st.session_state.selected_device = row['Mẫu điện thoại']
                    st.session_state.selected_device_key = row['matched_key']
                    st.rerun()
        
        # Phân tích theo thương hiệu từ matched devices
        st.markdown("---")
        st.subheader(" Thống Kê Theo Thương Hiệu")
        
        matched_devices_df['brand_from_device'] = matched_devices_df['matched_device'].str.split().str[0]
        brand_device_stats = matched_devices_df.groupby('brand_from_device').agg({
            'Đã bán': 'sum',
            'product_id': 'count'
        }).reset_index()
        brand_device_stats.columns = ['Thương hiệu', 'Tổng đã bán', 'Số listings']
        brand_device_stats = brand_device_stats.sort_values('Tổng đã bán', ascending=False).head(15)
        
        col1, col2 = st.columns(2)
        
        with col1:
            fig_brand_sales = px.bar(
                brand_device_stats,
                x='Thương hiệu',
                y='Tổng đã bán',
                color='Tổng đã bán',
                color_continuous_scale='Viridis',
                title="Tổng Đã Bán Theo Brand"
            )
            fig_brand_sales.update_layout(showlegend=False, height=400)
            st.plotly_chart(fig_brand_sales, use_container_width=True)
        
        with col2:
            fig_brand_listings = px.pie(
                brand_device_stats,
                values='Số listings',
                names='Thương hiệu',
                title="Phân Bố Listings Theo Brand",
                hole=0.4
            )
            fig_brand_listings.update_traces(textposition='inside', textinfo='percent+label')
            fig_brand_listings.update_layout(height=400)
            st.plotly_chart(fig_brand_listings, use_container_width=True)
        
        st.markdown("---")
        
        # Matching statistics
        st.header(" Thống Kê Matching GSMArena")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader(" Độ Tin Cậy Matching")
            match_stats = unique_products_df['match_confidence'].describe()
            st.write(match_stats)
            
            fig_hist = px.histogram(
                unique_products_df,
                x='match_confidence',
                nbins=20,
                labels={'match_confidence': 'Độ tin cậy', 'count': 'Số lượng'},
                color_discrete_sequence=['#636EFA']
            )
            fig_hist.update_layout(height=300)
            st.plotly_chart(fig_hist, use_container_width=True)
        
        with col2:
            st.subheader(" Phương Pháp Matching")
            match_methods = unique_products_df['match_method'].value_counts().head(10)
            
            fig_methods = px.bar(
                x=match_methods.index,
                y=match_methods.values,
                labels={'x': 'Phương pháp', 'y': 'Số lượng'},
                color=match_methods.values,
                color_continuous_scale='Teal'
            )
            fig_methods.update_layout(showlegend=False, height=300)
            st.plotly_chart(fig_methods, use_container_width=True)
        
        # Footer
        st.markdown("---")
        st.caption(f" Dữ liệu được xử lý: {stats.get('processed_at', 'N/A')}")
        st.caption(" Dashboard tự động cập nhật khi dữ liệu thay đổi")
        st.caption(" Tip: Sử dụng sidebar để lọc theo brand, price tier, condition")

except FileNotFoundError as e:
    st.error(f" Không tìm thấy file: {e}")
except Exception as e:
    st.error(f" Lỗi: {e}")
    st.exception(e)
