# helpers/processor.py
import pandas as pd
import numpy as np
from datetime import datetime
import os
import random
import re
import matplotlib.pyplot as plt
from wordcloud import WordCloud # Thêm thư viện WordCloud

class DataProcessor:
    def __init__(self, df_raw=None, filepath='data/raw_nhadat247_muaban_ci38.csv'): # Đọc file raw toàn quốc
        if df_raw is not None and not df_raw.empty:
             self.df = df_raw.copy()
             print("📂 Đã nhận DataFrame thô để xử lý.")
        else:
             try:
                 self.df = pd.read_csv(filepath)
                 print(f"📂 Đã load {len(self.df)} bản ghi thô từ {filepath}")
             except FileNotFoundError:
                 print(f"❌ Lỗi: Không tìm thấy file {filepath}")
                 print("Vui lòng chạy scraper trước.")
                 self.df = pd.DataFrame()

        # Danh sách tỉnh thành phố lớn
        self.provinces = [
            'Hà Nội', 'TP HCM', 'Đà Nẵng', 'Hải Phòng', 'Cần Thơ',
            'Bình Dương', 'Đồng Nai', 'Khánh Hòa', 'Quảng Ninh', 'Bà Rịa Vũng Tàu',
            'Long An', 'Bắc Ninh', 'Hưng Yên', 'Hải Dương', 'Lâm Đồng', 'Thanh Hóa',
            'Nghệ An', 'Bình Thuận', 'Bình Phước', 'Tây Ninh', 'An Giang', 'Kiên Giang'
        ]

    def process_data(self):
        """Thực hiện toàn bộ quy trình xử lý dữ liệu"""
        if self.df.empty:
            print("⚠️ DataFrame đầu vào rỗng, không thể xử lý.")
            return self.df

        print("\n⚙️ Bắt đầu xử lý dữ liệu...")
        self.normalize_types()
        self.handle_missing()
        self.enhance_data() # Sẽ bao gồm trích xuất tỉnh thành
        self.create_features()
        self.remove_outliers(factor=4.0)
        self.create_wordcloud()
        print("✅ Hoàn tất xử lý dữ liệu.")
        return self.df

    def normalize_types(self):
        """Chuẩn hóa kiểu dữ liệu"""
        print("   Normalizing data types...")
        numeric_cols = ['price', 'area', 'price_per_m2', 'bedrooms', 'bathrooms']
        for col in numeric_cols:
            if col in self.df.columns:
                self.df[col] = pd.to_numeric(self.df[col], errors='coerce')
        if 'scraped_time' in self.df.columns:
            self.df['scraped_time'] = pd.to_datetime(self.df['scraped_time'], errors='coerce')
        
        # Thêm posted_date (từ enhance_data)
        if 'posted_date' in self.df.columns:
             self.df['posted_date'] = pd.to_datetime(self.df['posted_date'], errors='coerce')

        rows_before = len(self.df)
        self.df.dropna(subset=['price', 'area'], inplace=True) # Bỏ tin thiếu giá hoặc diện tích
        rows_after = len(self.df)
        if rows_before > rows_after:
            print(f"   Removed {rows_before - rows_after} rows with invalid price/area.")

    def handle_missing(self):
        """Xử lý giá trị thiếu đơn giản"""
        print("   Handling missing values...")
        self.df['address'] = self.df['address'].fillna('Chưa rõ')
        self.df['title'] = self.df['title'].fillna('N/A')
        # Điền NaN cho phòng ngủ/tắm nếu < 0 hoặc 0 (do clean_bed_bath)
        for col in ['bedrooms', 'bathrooms']:
            if col in self.df.columns:
                self.df[col] = self.df[col].replace(0, np.nan)


    def enhance_data(self):
        """Làm giàu dữ liệu: đoán Tỉnh/Thành, Loại hình, thêm thông tin giả lập"""
        print("   Enhancing data (determining province, type, adding simulated info)...")

        # --- Đoán Tỉnh/Thành ---
        def get_province(address):
            address_lower = str(address).lower()
            if any(k in address_lower for k in ['tp hcm', 'hcm', 'hồ chí minh', 'sài gòn']):
                return 'TP.HCM'
            for province in self.provinces:
                if province.lower() in address_lower:
                    return province
            return 'Tỉnh khác'
        self.df['province'] = self.df['address'].apply(get_province)
        print(f"   Distribution of provinces found:\n{self.df['province'].value_counts().head(5)}")

        # --- Đoán Loại hình ---
        def get_type(title):
            title_lower = str(title).lower()
            if 'chung cư' in title_lower or 'căn hộ' in title_lower: return 'Căn hộ chung cư'
            if 'biệt thự' in title_lower or 'villa' in title_lower: return 'Biệt thự'
            if 'mặt tiền' in title_lower or 'mặt phố' in title_lower: return 'Nhà mặt tiền'
            if 'đất nền' in title_lower or 'đất thổ cư' in title_lower: return 'Đất nền'
            if 'nhà riêng' in title_lower or 'nhà trong hẻm' in title_lower: return 'Nhà riêng'
            return 'Khác'
        self.df['type'] = self.df['title'].apply(get_type)

        # --- Thêm thông tin giả lập ---
        # Giữ lại số phòng đã cào, chỉ điền NaN cho đất
        self.df.loc[self.df['type'].isin(['Đất nền', 'Khác']), ['bedrooms', 'bathrooms']] = np.nan
        
        # Giả lập Lat/Lon
        province_coords = {
            'TP.HCM': (10.7769, 106.7009), 'Hà Nội': (21.0285, 105.8542), 'Đà Nẵng': (16.0545, 108.2022),
            'Lâm Đồng': (11.9404, 108.4583), 'Bình Dương': (11.1392, 106.6525), 'Đồng Nai': (10.9429, 106.8243),
            'Hưng Yên': (20.8430, 106.0510), 'Khánh Hòa': (12.2388, 109.1967), 'Bà Rịa Vũng Tàu': (10.3473, 107.0737),
            'Tỉnh khác': (15.9132, 107.9623)
        }
        def get_lat(province):
            center = province_coords.get(province, province_coords['Tỉnh khác'])
            return center[0] + np.random.uniform(-0.15, 0.15)
        def get_lon(province):
            center = province_coords.get(province, province_coords['Tỉnh khác'])
            return center[1] + np.random.uniform(-0.15, 0.15)
        
        if 'province' in self.df.columns:
            self.df['lat'] = self.df['province'].apply(get_lat)
            self.df['lon'] = self.df['province'].apply(get_lon)
        else: # Fallback
             self.df['lat'] = province_coords['Tỉnh khác'][0] + np.random.uniform(-0.15, 0.15, size=len(self.df))
             self.df['lon'] = province_coords['Tỉnh khác'][1] + np.random.uniform(-0.15, 0.15, size=len(self.df))

        # --- SỬA LỖI GIẢ LẬP NGÀY ĐĂNG (Line chart) ---
        np.random.seed(42) # Đảm bảo ngày giả lập nhất quán
        days_ago = np.random.randint(0, 30, size=len(self.df))
        # Sử dụng phương pháp vectorized của Pandas để tránh lỗi
        base_timestamp = pd.Timestamp.now().floor('D') # Lấy 00:00:00 hôm nay
        timedelta_array = pd.to_timedelta(days_ago, unit='d') # Chuyển mảng số nguyên sang Timedelta
        self.df['posted_date'] = base_timestamp - timedelta_array # Trừ trực tiếp
        # --- KẾT THÚC SỬA LỖI ---


    def create_features(self):
        """Tạo các cột đặc trưng mới"""
        print("   Creating new features (price/area categories)...")
        price_bins = [0, 2000, 5000, 10000, 20000, np.inf]
        price_labels = ['< 2 tỷ', '2 - 5 tỷ', '5 - 10 tỷ', '10 - 20 tỷ', '> 20 tỷ']
        self.df['price_category'] = pd.cut(self.df['price'], bins=price_bins, labels=price_labels, right=False)

        area_bins = [0, 50, 100, 200, np.inf]
        area_labels = ['Nhỏ (<50m²)', 'TB (50-100m²)', 'Lớn (100-200m²)', 'Rất lớn (>200m²)']
        self.df['area_category'] = pd.cut(self.df['area'], bins=area_bins, labels=area_labels, right=False)

    def remove_outliers(self, factor=3.0):
        """Loại bỏ outliers dùng IQR"""
        print(f"   Removing outliers using IQR factor {factor}...")
        rows_before = len(self.df)
        cols_to_clean = ['price', 'area', 'price_per_m2']
        
        for col in cols_to_clean:
            if col in self.df.columns and pd.api.types.is_numeric_dtype(self.df[col]):
                if self.df[col].isnull().all(): continue
                Q1 = self.df[col].quantile(0.25)
                Q3 = self.df[col].quantile(0.75)
                IQR = Q3 - Q1
                if IQR > 0:
                    lower_bound = Q1 - factor * IQR
                    upper_bound = Q3 + factor * IQR
                    col_rows_before = len(self.df)
                    self.df = self.df[(self.df[col].isnull()) | ((self.df[col] >= lower_bound) & (self.df[col] <= upper_bound))]
                    col_rows_after = len(self.df)
                    if col_rows_before > col_rows_after:
                         print(f"   Removed {col_rows_before - col_rows_after} outliers based on '{col}'.")
        
        rows_after_total = len(self.df)
        if rows_before > rows_after_total:
            print(f"   Total outliers removed: {rows_before - rows_after_total}.")

    def create_wordcloud(self, output_file="data/wordcloud.png"):
        """Tạo WordCloud từ tiêu đề và lưu ra file ảnh"""
        if self.df.empty or 'title' not in self.df.columns:
            print("   ⚠️ Không có dữ liệu 'title' để tạo WordCloud.")
            return
        print("\n☁️ Đang tạo WordCloud...")

        stopwords = set(['bán', 'gấp', 'chính', 'chủ', 'giá', 'rẻ', 'cần', 'nhà', 'đất', 'tại', 'khu', 'vực',
                         'hẻm', 'mặt', 'tiền', 'đường', 'phố', 'quận', 'huyện', 'tp', 'hcm', 'hà', 'nội',
                         'triệu', 'tỷ', 'm2', 'shr', 'full', 'nội', 'thất', 'ô', 'tô', 'xe', 'hơi',
                         'và', 'của', 'các', 'có', 'trong', 'cho', 'với', 'khi', 'để', 'bị', 'được', 'về', 'ở', 'từ', 'đã', 'một'])

        text = ' '.join(self.df['title'].dropna().astype(str))
        text = text.lower()
        words = re.findall(r'\b[a-zA-Zàáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳýỵỷỹ]+\b', text)
        filtered_words = [word for word in words if word not in stopwords and len(word) > 2]
        processed_text = ' '.join(filtered_words)

        if not processed_text.strip():
            print("   ⚠️ Không có đủ từ (sau khi lọc) để tạo WordCloud.")
            return

        try:
            os.makedirs(os.path.dirname(output_file), exist_ok=True)
            wordcloud = WordCloud(
                width=1200, height=600, background_color='#1E293B',
                colormap='viridis', max_words=150,
                collocations=False,
            ).generate(processed_text)
            
            plt.figure(figsize=(16, 8), facecolor='#1E293B')
            plt.imshow(wordcloud, interpolation='bilinear')
            plt.axis('off')
            plt.tight_layout(pad=0)
            
            plt.savefig(output_file, dpi=200, facecolor='#1E293B')
            print(f"✅ Đã lưu WordCloud vào: {output_file}")
            plt.close()
        except Exception as e:
            print(f"   ❌ Lỗi khi tạo WordCloud: {e}")


# --- Các hàm lưu file (Đổi tên file) ---
def save_processed_data(df, filename="data/processed_real_estate_all.csv"):
    if df.empty: return None
    try:
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"💾 Đã lưu dữ liệu đã xử lý vào: {filename}")
        return filename
    except Exception as e:
        print(f"❌ Lỗi khi lưu file đã xử lý '{filename}': {e}")
        return None

def save_for_dashboard(df, filename="data/dashboard_data_all.json"):
    if df.empty: return None
    try:
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        df_copy = df.copy()
        if 'scraped_time' in df_copy.columns:
            df_copy['scraped_time'] = df_copy['scraped_time'].dt.strftime('%Y-%m-%d %H:%M:%S')
        if 'posted_date' in df_copy.columns:
            # Chuyển đổi sang string, xử lý NaT (Not a Time) nếu có
            df_copy['posted_date'] = df_copy['posted_date'].dt.strftime('%Y-%m-%d')
            
        for col in ['price_category', 'area_category']:
             if col in df_copy.columns and isinstance(df_copy[col].dtype, pd.CategoricalDtype):
                  df_copy[col] = df_copy[col].astype(str)
        
        if 'district' in df_copy.columns: # Xóa cột 'district' cũ nếu còn
             df_copy = df_copy.drop(columns=['district'])

        df_copy.to_json(filename, orient='records', force_ascii=False, default_handler=str)
        print(f"💾 Đã lưu dữ liệu cho dashboard vào: {filename}")
        return filename
    except Exception as e:
        print(f"❌ Lỗi khi lưu file JSON '{filename}': {e}")
        return None

# Khối chạy test độc lập
if __name__ == '__main__':
    print("--- Chạy Processor Test với dữ liệu Toàn Quốc (mẫu) ---")
    sample_data = {
         'source': ['Nhadat247_ci38', 'Nhadat247_ci38', 'Nhadat247_ci38'],
         'title': ['Bán nhà Quận 1 giá rẻ', 'Bán đất Hà Đông', 'Biệt thự Đà Nẵng'],
         'price': [5000, 20000, 15000], 'area': [50, 100, 200], 'price_per_m2': [100, 200, 75],
         'address': ['Quận 1, TP HCM', 'Hà Đông, Hà Nội', 'Quận Sơn Trà, Đà Nẵng'],
         'bedrooms': [4, np.nan, 5], 'bathrooms': [3, np.nan, 5],
         'scraped_time': [datetime.now(), datetime.now(), datetime.now()]
    }
    test_df = pd.DataFrame(sample_data)

    processor_test = DataProcessor(test_df)
    processed_df_test = processor_test.process_data()
    print("\n--- Processed DataFrame (Sample) ---")
    if not processed_df_test.empty:
        print(processed_df_test.head())
        print(processed_df_test.info())
        save_processed_data(processed_df_test, "data/test_processed_all.csv")
        save_for_dashboard(processed_df_test, "data/test_dashboard_all.json")
    else:
         print("   (Không có dữ liệu mẫu để xử lý)")
    print("--- Kết thúc Processor Test ---")

