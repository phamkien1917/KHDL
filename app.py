# app.py
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go # Thêm import này cho Heatmap
import folium
from streamlit_folium import st_folium
import os
import numpy as np
import time # Thêm import time

# Import các helper class
from helpers.scraper import RealEstateScraper, save_raw_data
from helpers.processor import DataProcessor, save_processed_data, save_for_dashboard

# --- Cấu hình trang ---
st.set_page_config(
    page_title="Phân tích BĐS Toàn Quốc",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- CSS tùy chỉnh ---
st.markdown("""
<style>
    .stMetric {
        border: 1px solid #4A5568;
        border-radius: 0.5rem;
        padding: 1rem;
        background-color: #2D3748;
    }
</style>
""", unsafe_allow_html=True)


# --- Hàm lấy và xử lý dữ liệu (có cache) ---
@st.cache_data(ttl=3600*6) # Cache dữ liệu trong 6 giờ
def load_and_process_data(scrape_new=False, max_pages=10):
    """
    Tải dữ liệu đã xử lý (TOÀN QUỐC) nếu có, hoặc cào mới và xử lý.
    """
    processed_file = "data/processed_real_estate_all.csv"
    raw_file = "data/raw_nhadat247_muaban_ci38.csv"

    if not scrape_new and os.path.exists(processed_file):
        try:
            print(f"Đang tải dữ liệu đã xử lý từ: {processed_file}")
            df_processed = pd.read_csv(processed_file)
            if 'scraped_time' in df_processed.columns:
                 df_processed['scraped_time'] = pd.to_datetime(df_processed['scraped_time'], errors='coerce')
            # THÊM: Đọc posted_date
            if 'posted_date' in df_processed.columns:
                 df_processed['posted_date'] = pd.to_datetime(df_processed['posted_date'], errors='coerce')

            # --- Khôi phục Categorical Dtypes ---
            price_labels = ['< 2 tỷ', '2 - 5 tỷ', '5 - 10 tỷ', '10 - 20 tỷ', '> 20 tỷ']
            area_labels = ['Nhỏ (<50m²)', 'TB (50-100m²)', 'Lớn (100-200m²)', 'Rất lớn (>200m²)']

            if 'price_category' in df_processed.columns:
                valid_price_cats = df_processed['price_category'].dropna().unique()
                actual_price_categories = [label for label in price_labels if label in valid_price_cats]
                if actual_price_categories:
                    df_processed['price_category'] = pd.Categorical(
                        df_processed['price_category'],
                        categories=actual_price_categories,
                        ordered=True
                    )

            if 'area_category' in df_processed.columns:
                valid_area_cats = df_processed['area_category'].dropna().unique()
                actual_area_categories = [label for label in area_labels if label in valid_area_cats]
                if actual_area_categories:
                    df_processed['area_category'] = pd.Categorical(
                        df_processed['area_category'],
                        categories=actual_area_categories,
                        ordered=True
                    )

            print("Tải thành công dữ liệu Toàn Quốc đã xử lý.")
            return df_processed
        except Exception as e:
            print(f"Lỗi khi tải file Toàn Quốc đã xử lý: {e}. Cào mới.")
            scrape_new = True

    # --- Phần cào mới (Toàn quốc) ---
    st.info(f"Đang chuẩn bị cào dữ liệu mới Toàn Quốc (tối đa {max_pages} trang)...")
    progress_bar = st.progress(0, text="Bắt đầu cào...")
    def update_progress(fraction, text): progress_bar.progress(fraction, text=text)
    
    scraper = RealEstateScraper()
    df_raw = scraper.run_scraper(max_pages=max_pages, progress_callback=update_progress)
    progress_bar.progress(1.0, text="Hoàn tất cào!")
    if df_raw.empty:
        st.error("Không cào được dữ liệu.")
        progress_bar.empty()
        return pd.DataFrame()
    save_raw_data(df_raw, raw_file)

    with st.spinner("Đang xử lý dữ liệu..."):
        processor = DataProcessor(df_raw=df_raw, filepath=raw_file)
        df_processed = processor.process_data()
    if df_processed.empty:
        st.error("Xử lý dữ liệu thất bại.")
        progress_bar.empty()
        return pd.DataFrame()

    save_processed_data(df_processed, processed_file)
    save_for_dashboard(df_processed, "data/dashboard_data_all.json")

    progress_bar.empty()
    st.success("Cào và xử lý dữ liệu Toàn Quốc thành công!")
    return df_processed

# --- Sidebar ---
st.sidebar.title("🏠 Dashboard BĐS Toàn Quốc")
st.sidebar.markdown("Phân tích dữ liệu từ Nhadat247 (Toàn quốc)")
st.sidebar.header("Cập nhật dữ liệu")
max_pages_to_scrape = st.sidebar.slider("Số trang muốn cào:", 1, 30, 10, step=1)
if st.sidebar.button("Cào dữ liệu mới", key="scrape_button"):
    st.cache_data.clear()
    df = load_and_process_data(scrape_new=True, max_pages=max_pages_to_scrape)
else:
    df = load_and_process_data(scrape_new=False, max_pages=max_pages_to_scrape)

st.sidebar.header("Bộ lọc")
if df.empty:
    st.error("Không có dữ liệu để hiển thị. Vui lòng thử 'Cào dữ liệu mới'.")
    st.stop()

# --- SỬA BỘ LỌC: DÙNG CỘT 'province' ---
provinces = ['Tất cả'] + sorted([p for p in df['province'].unique() if pd.notna(p) and p != 'Tỉnh khác'])
types = ['Tất cả'] + sorted([t for t in df['type'].unique() if pd.notna(t)])

price_cats = ['Tất cả']
# Sửa lỗi DeprecationWarning
if 'price_category' in df.columns and isinstance(df['price_category'].dtype, pd.CategoricalDtype):
    price_cats.extend([cat for cat in df['price_category'].cat.categories if cat in df['price_category'].unique()])
elif 'price_category' in df.columns:
     price_cats.extend(sorted([pc for pc in df['price_category'].dropna().unique() if pd.notna(pc)]))

area_cats = ['Tất cả']
# Sửa lỗi DeprecationWarning
if 'area_category' in df.columns and isinstance(df['area_category'].dtype, pd.CategoricalDtype):
    area_cats.extend([cat for cat in df['area_category'].cat.categories if cat in df['area_category'].unique()])
elif 'area_category' in df.columns:
     area_cats.extend(sorted([ac for ac in df['area_category'].dropna().unique() if pd.notna(ac)]))

# --- Hiển thị bộ lọc mới ---
selected_province = st.sidebar.selectbox("Chọn Tỉnh/Thành:", options=provinces)
selected_type = st.sidebar.selectbox("Chọn Loại hình:", options=types)
selected_price_cat = st.sidebar.selectbox("Chọn Khoảng giá:", options=price_cats)
selected_area_cat = st.sidebar.selectbox("Chọn Khoảng diện tích:", options=area_cats)

# --- Lọc dữ liệu theo Tỉnh/Thành ---
df_filtered = df.copy()
if selected_province != 'Tất cả':
    df_filtered = df_filtered[df_filtered['province'] == selected_province]
else:
     df_filtered = df_filtered[df_filtered['province'] != 'Tỉnh khác']
if selected_type != 'Tất cả': df_filtered = df_filtered[df_filtered['type'] == selected_type]
if selected_price_cat != 'Tất cả' and 'price_category' in df_filtered.columns:
     df_filtered = df_filtered[df_filtered['price_category'] == selected_price_cat]
if selected_area_cat != 'Tất cả' and 'area_category' in df_filtered.columns:
     df_filtered = df_filtered[df_filtered['area_category'] == selected_area_cat]

# --- Main Content ---
st.title("Phân Tích Dữ Liệu Bất Động Sản Toàn Quốc")

if not df_filtered.empty:
    total_count = len(df_filtered)
    avg_price = df_filtered['price'].mean()
    avg_area = df_filtered['area'].mean()
    avg_price_m2 = df_filtered['price_per_m2'].mean()
    median_price_m2 = df_filtered['price_per_m2'].median()

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("📊 Số tin", f"{total_count:,}")
    col2.metric("💰 Giá TB", f"{avg_price:,.0f} tr")
    col3.metric("📐 DT TB", f"{avg_area:,.1f} m²")
    col4.metric("💵 Giá/m² TB", f"{avg_price_m2:,.1f} tr")
    col5.metric("⚖️ Giá/m² TV", f"{median_price_m2:,.1f} tr")
else:
    st.warning("Không có dữ liệu phù hợp với bộ lọc hiện tại.")

st.markdown("---")

# --- THÊM TABS MỚI CHO ĐỦ YÊU CẦU ---
tab_titles = [
    "📈 Tổng quan (Histogram/Pie)",
    "🎯 Phân tích chi tiết (Scatter/Box)",
    "🌳 Phân cấp (Treemap)",
    "🗺️ Bản đồ (Folium)",
    "📉 Xu hướng (Line/Area)",
    "🔥 Heatmap Tương Quan",
    "☁️ WordCloud",
    "📋 Dữ liệu"
]
tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs(tab_titles)

with tab1: # Tổng quan
    st.subheader("Phân bố và Tỷ lệ")
    if not df_filtered.empty:
        col1, col2 = st.columns(2)
        with col1: # Histogram
             fig_hist_price = px.histogram(df_filtered.dropna(subset=['price']), x="price", nbins=50, title="Phân bố giá (triệu VNĐ)", labels={'price': 'Giá (triệu VNĐ)'})
             fig_hist_price.update_layout(bargap=0.1)
             st.plotly_chart(fig_hist_price, use_container_width=True)
        with col2: # Pie
             type_counts = df_filtered.dropna(subset=['type'])['type'].value_counts().reset_index()
             if not type_counts.empty:
                 fig_pie_type = px.pie(type_counts, names='type', values='count', title="Tỷ lệ các loại hình BĐS", hole=0.4)
                 st.plotly_chart(fig_pie_type, use_container_width=True)
             else: st.info("Không đủ dữ liệu loại hình.")

        st.markdown("---")
        st.subheader("Giá trị trung bình theo Tỉnh/Thành")
        if selected_province == 'Tất cả':
            df_province_agg = df_filtered.dropna(subset=['price_per_m2', 'province'])
            df_province_agg = df_province_agg[df_province_agg['province'] != 'Tỉnh khác']
            if not df_province_agg.empty:
                 province_counts = df_province_agg['province'].value_counts()
                 valid_provinces = province_counts[province_counts > 5].index # Lọc tỉnh có ít nhất 5 tin
                 df_province_agg = df_province_agg[df_province_agg['province'].isin(valid_provinces)]

                 if not df_province_agg.empty:
                     grouped_province = df_province_agg.groupby('province')['price_per_m2'].agg(['mean', 'median']).reset_index()
                     grouped_province = grouped_province.sort_values('median', ascending=False)
                     fig_bar_price_m2 = px.bar(grouped_province, x='province', y='median',
                                               title="Giá/m² Trung vị theo Tỉnh/Thành (Top tỉnh có > 5 tin)",
                                               labels={'province': 'Tỉnh/Thành', 'median': 'Giá/m² Trung vị (triệu)'},
                                               text_auto='.1f', hover_data=['mean'])
                     fig_bar_price_m2.update_traces(textangle=0)
                     st.plotly_chart(fig_bar_price_m2, use_container_width=True)
                 else: st.info("Không có tỉnh thành nào có đủ (>5) tin đăng để hiển thị.")
            else: st.info("Không đủ dữ liệu tỉnh thành hợp lệ để vẽ biểu đồ.")
        else: st.info("Biểu đồ giá theo tỉnh thành chỉ hiển thị khi chọn 'Tất cả Tỉnh/Thành'.")
    else: st.warning("Không có dữ liệu để vẽ biểu đồ tổng quan.")

with tab2: # Phân tích chi tiết
    st.subheader("Tương quan và Phân bố chi tiết")
    if not df_filtered.empty:
         df_scatter = df_filtered.dropna(subset=['area', 'price', 'province', 'price_per_m2'])
         if not df_scatter.empty:
             # --- THÊM HỒI QUY (trendline='ols') ---
             fig_scatter = px.scatter(df_scatter, x="area", y="price",
                                      color="province",
                                      hover_name="title", size='price_per_m2', size_max=15,
                                      title="Tương quan Giá và Diện tích (Có đường hồi quy)",
                                      labels={'area': 'Diện tích (m²)', 'price': 'Giá (triệu VNĐ)', 'province': 'Tỉnh/Thành'},
                                      trendline="ols", # Thêm đường hồi quy
                                      trendline_scope="overall", # Một đường cho tất cả
                                      trendline_color_override="white" # Màu đường hồi quy
                                      )
             st.plotly_chart(fig_scatter, use_container_width=True)
         else: st.info("Không đủ dữ liệu hợp lệ để vẽ biểu đồ Scatter.")
         
         st.markdown("---")
         df_box = df_filtered.dropna(subset=['type', 'price'])
         if not df_box.empty: # Boxplot
             fig_box_price_type = px.box(df_box, x='type', y='price', title="Phân bố Giá theo Loại hình BĐS", labels={'type': 'Loại hình', 'price': 'Giá (triệu VNĐ)'}, color='type', points="outliers")
             st.plotly_chart(fig_box_price_type, use_container_width=True)
    else: st.warning("Không có dữ liệu để vẽ biểu đồ chi tiết.")

with tab3: # Phân cấp (Treemap)
    st.subheader("Phân cấp dữ liệu")
    if not df_filtered.empty:
         df_tree = df_filtered.dropna(subset=['province', 'type', 'price', 'price_per_m2'])
         df_tree = df_tree[df_tree['province'] != 'Tỉnh khác']
         if not df_tree.empty:
             fig_tree = px.treemap(df_tree, path=[px.Constant("Việt Nam"), 'province', 'type'], # Đổi district -> province
                                 values='price', color='price_per_m2',
                                 color_continuous_scale='Viridis',
                                 title='Treemap Phân cấp Giá trị BĐS (Tỉnh/Thành -> Loại hình)',
                                 hover_data=['area', 'price', 'price_per_m2'])
             st.plotly_chart(fig_tree, use_container_width=True)
         else: st.warning("Không có dữ liệu tỉnh thành hợp lệ để vẽ Treemap.")
    else: st.warning("Không có dữ liệu để vẽ Treemap.")

with tab4: # Bản đồ
    st.subheader("Bản đồ Phân bố Bất động sản")
    if not df_filtered.empty and 'lat' in df_filtered.columns and 'lon' in df_filtered.columns:
         df_map_valid_coords = df_filtered.dropna(subset=['lat', 'lon', 'type', 'province', 'price', 'area', 'price_per_m2'])
         if not df_map_valid_coords.empty:
             if selected_province != 'Tất cả':
                 center_lat = df_map_valid_coords['lat'].mean()
                 center_lon = df_map_valid_coords['lon'].mean()
                 zoom_level = 11
             else:
                 center_lat = 16.047 # Trung tâm VN (Đà Nẵng)
                 center_lon = 108.206
                 zoom_level = 6 # Zoom rộng

             m = folium.Map(location=[center_lat, center_lon], zoom_start=zoom_level)
             marker_cluster = folium.plugins.MarkerCluster().add_to(m)
             df_map_sample = df_map_valid_coords.sample(min(1000, len(df_map_valid_coords))) # Tăng mẫu
             for _, row in df_map_sample.iterrows():
                 popup_html = f"""
                 <b>{row.get('type','N/A')}</b><br>
                 Tỉnh: {row.get('province','N/A')}<br>
                 Giá: {row.get('price','N/A'):,.0f} tr<br>
                 DT: {row.get('area','N/A'):.0f} m²<br>
                 Giá/m²: {row.get('price_per_m2','N/A'):.1f} tr
                 """
                 tooltip_text = f"{row.get('type','N/A')} - {row.get('price','N/A'):,.0f} tr"
                 folium.Marker(
                     location=[row['lat'], row['lon']], # Đảm bảo đúng thứ tự
                     popup=folium.Popup(popup_html, max_width=250),
                     tooltip=tooltip_text
                 ).add_to(marker_cluster)
             st_folium(m, width=None, height=600, returned_objects=[]) # Sửa use_container_width
         else: st.warning("Không có dữ liệu tọa độ hợp lệ để vẽ bản đồ.")
    elif 'lat' not in df_filtered.columns or 'lon' not in df_filtered.columns:
        st.warning("Thiếu dữ liệu tọa độ (lat/lon) để vẽ bản đồ.")
    else:
        st.warning("Không có dữ liệu để vẽ bản đồ.")

# --- TAB 5 MỚI: XU HƯỚNG (LINE/AREA) ---
with tab5:
    st.subheader("Xu hướng đăng tin theo thời gian")
    if not df_filtered.empty and 'posted_date' in df_filtered.columns:
        df_trend = df_filtered.copy()
        df_trend['posted_date'] = pd.to_datetime(df_trend['posted_date'])
        
        # Đếm số tin đăng theo ngày
        daily_counts = df_trend.groupby(df_trend['posted_date'].dt.date).size().reset_index(name='count')
        daily_counts = daily_counts.sort_values('posted_date')
        
        if not daily_counts.empty:
            fig_line = px.line(daily_counts, x='posted_date', y='count',
                               title='Số lượng tin đăng theo ngày (giả lập 30 ngày qua)',
                               labels={'posted_date': 'Ngày đăng', 'count': 'Số lượng tin'},
                               markers=True)
            st.plotly_chart(fig_line, use_container_width=True)
        else:
            st.info("Không có dữ liệu ngày đăng để vẽ biểu đồ line.")

        # Area chart: Giá/m² trung bình theo ngày
        daily_price_m2 = df_trend.dropna(subset=['price_per_m2']).groupby(df_trend['posted_date'].dt.date)['price_per_m2'].mean().reset_index()
        daily_price_m2 = daily_price_m2.sort_values('posted_date')
        
        if not daily_price_m2.empty:
            fig_area = px.area(daily_price_m2, x='posted_date', y='price_per_m2',
                               title='Giá/m² trung bình theo ngày (giả lập 30 ngày qua)',
                               labels={'posted_date': 'Ngày đăng', 'price_per_m2': 'Giá/m² TB (triệu)'},
                               markers=True)
            st.plotly_chart(fig_area, use_container_width=True)
        else:
            st.info("Không có dữ liệu giá/m² để vẽ biểu đồ area.")

    elif 'posted_date' not in df_filtered.columns:
        st.warning("Thiếu dữ liệu 'posted_date' (được giả lập trong processor) để vẽ biểu đồ xu hướng.")
    else:
        st.warning("Không có dữ liệu để vẽ biểu đồ xu hướng.")

# --- TAB 6 MỚI: HEATMAP ---
with tab6:
    st.subheader("Heatmap tương quan giữa các biến số")
    if not df_filtered.empty:
        # Chọn các cột số để tính tương quan
        numeric_cols = ['price', 'area', 'price_per_m2', 'bedrooms', 'bathrooms']
        df_corr = df_filtered[numeric_cols].dropna() # Bỏ NaN để tính corr
        
        if not df_corr.empty and len(df_corr) > 2: # Cần ít nhất 2 dòng để tính
            corr_matrix = df_corr.corr()
            
            # Sử dụng Plotly Graph Objects (go) cho heatmap chi tiết
            fig_heatmap = go.Figure(data=go.Heatmap(
                               z=corr_matrix.values,
                               x=corr_matrix.columns,
                               y=corr_matrix.columns,
                               colorscale='Viridis', # Bảng màu
                               zmin=-1, zmax=1, # Chuẩn hóa thang màu
                               text=corr_matrix.values, # Hiển thị số
                               texttemplate="%{text:.2f}" # Format số
                           ))
            fig_heatmap.update_layout(
                title='Ma trận tương quan (Heatmap)',
                height=600
            )
            st.plotly_chart(fig_heatmap, use_container_width=True)
        else:
            st.info("Không đủ dữ liệu số (giá, diện tích, phòng ngủ...) để tính toán tương quan.")
    else:
        st.warning("Không có dữ liệu để vẽ heatmap.")

# --- TAB 7 MỚI: WORDCLOUD ---
# --- TAB 7 MỚI: WORDCLOUD ---
with tab7:
    st.subheader("Các từ khóa nổi bật trong Tiêu đề")
    st.markdown("WordCloud này được tạo từ các tiêu đề tin đăng (đã lọc bỏ các từ phổ biến như 'bán', 'gấp', 'chính chủ'...)")
    
    wordcloud_path = "data/wordcloud.png"
    if os.path.exists(wordcloud_path):
        try:
            # SỬA LỖI [Errno 22]: Đọc file ảnh dưới dạng bytes
            # thay vì truyền đường dẫn có chứa query string
            with open(wordcloud_path, "rb") as f:
                image_bytes = f.read()
            
            # SỬA CẢNH BÁO: Đổi 'use_column_width' (đã cũ) thành 'use_container_width'
            st.image(image_bytes, use_container_width=True)
            
        except Exception as e:
            st.error(f"Lỗi khi đọc file ảnh wordcloud: {e}")
            
    else:
        st.warning(f"Không tìm thấy file '{wordcloud_path}'.")
        st.info("Bấm 'Cào dữ liệu mới', file này sẽ được tạo bởi `processor.py` (nếu có đủ dữ liệu).")

# --- TAB 8 (Dữ liệu) ---
with tab8:
    st.subheader("Dữ liệu chi tiết (đã lọc)")
    st.dataframe(df_filtered, use_container_width=True)
    
    @st.cache_data
    def convert_df_to_csv(df_to_convert):
        return df_to_convert.to_csv(index=False, encoding='utf-8-sig').encode('utf-8-sig')
    
    csv_data = convert_df_to_csv(df_filtered)
    st.download_button(
        label="📥 Tải xuống dữ liệu (CSV)",
        data=csv_data,
        file_name='filtered_real_estate_all.csv',
        mime='text/csv'
    )

