# helpers/scraper.py
import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import random
from datetime import datetime
import re
import os

class RealEstateScraper:
    def __init__(self):
        """Khởi tạo scraper với headers và session."""
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
            'Referer': 'https://www.google.com/',
            'Connection': 'keep-alive',
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        # Không cần bộ lọc địa điểm, cào toàn quốc

    def clean_price(self, price_text):
        """Chuyển đổi giá về đơn vị triệu VNĐ, trả về None nếu không hợp lệ."""
        if not price_text or 'thỏa thuận' in str(price_text).lower():
             return None
        price_text = str(price_text).lower().replace(',', '').replace('.', '')
        price_text = re.split(r'\s*/', price_text)[0] # Xử lý "/tháng"
        numbers = re.findall(r'\d+(?:\.\d+)?', price_text)
        if not numbers: return None
        price = float(numbers[0])
        if 'tỷ' in price_text: price *= 1000
        elif 'nghìn' in price_text or 'ngàn' in price_text or 'k' in price_text: price /= 1000
        elif 'triệu' not in price_text:
             if price < 0.1: return None
        return round(price, 1) if 0.1 <= price < 1000000 else None

    def clean_area(self, area_text):
        """Lấy diện tích (m2), trả về None nếu không hợp lệ."""
        if not area_text: return None
        numbers = re.findall(r'\d+(?:\.\d+)?', str(area_text).lower().split('m')[0])
        area = float(numbers[0]) if numbers else None
        return area if area and 1 <= area < 100000 else None
    
    def clean_bed_bath(self, text):
        """Lấy số phòng ngủ/wc từ text (ví dụ: '6pn' -> 6)"""
        if not text: return None
        numbers = re.findall(r'(\d+)', text)
        return int(numbers[0]) if numbers else None

    def scrape_nhadat247_category(self, max_pages=10, progress_callback=None):
        """Cào dữ liệu từ trang danh mục Mua Bán Nhà Đất ci38."""
        print(f"\n🔍 Bắt đầu cào Nhadat247 - Mục Mua Bán ci38 ({max_pages} trang)...")
        base_url = "https://nhadat247.com.vn/mua-ban-nha-dat-ci38.html" # URL gốc
        scraped_data = []
        processed_urls = set()

        for page in range(1, max_pages + 1):
            if progress_callback:
                progress_callback(page / max_pages, f"Đang cào trang {page}/{max_pages}...")
            print(f"   Đang cào trang {page}/{max_pages}...")

            url_page = page - 1 
            url = f"{base_url}?pi={url_page}"

            print(f"   URL: {url}")

            try:
                response = self.session.get(url, timeout=25)
                response.raise_for_status()

                soup = BeautifulSoup(response.content, 'html.parser')

                # Tìm vùng chứa danh sách tin chính
                list_container = soup.find('div', class_='re__srp-list')
                if not list_container:
                    print(f"   ⚠️ Không tìm thấy list_container (div.re__srp-list) ở trang {page}. Dừng.")
                    break 

                # Tìm tất cả tin đăng bên trong vùng đó
                listings = list_container.find_all('div', class_='js__card')
                # --- KẾT THÚC SỬA SELECTOR ---

                print(f"   ✓ Trang {page}: Tìm thấy {len(listings)} thẻ listing.")
                if not listings:
                     print(f"   ⚠️ Không tìm thấy tin đăng nào ở trang {page}. Dừng cào.")
                     break

                page_added_count = 0
                for listing in listings:
                    try:
                        # --- CẬP NHẬT SELECTOR BÊN TRONG TIN ĐĂNG ---
                        card_info = listing.find('div', class_='re__card-info')
                        if not card_info: continue

                        title_tag = card_info.find('h3', class_='re__card-title')
                        link_tag = title_tag.find('a', href=True) if title_tag else None
                        if not link_tag: continue

                        listing_url = link_tag['href']
                        if not listing_url.startswith('http'):
                             listing_url = 'https://nhadat247.com.vn' + listing_url
                        if listing_url in processed_urls: continue
                        processed_urls.add(listing_url)

                        # Lấy tiêu đề từ span bên trong link
                        title = link_tag.find('span', itemprop='name').get_text(strip=True) if link_tag.find('span', itemprop='name') else link_tag.get_text(strip=True)

                        # Lấy giá
                        price_tag = card_info.find('span', class_='re__card-config-price')
                        price = self.clean_price(price_tag.get_text(strip=True) if price_tag else None)


                        area_tag = card_info.find('span', class_='re__card-config-area')
                        area = self.clean_area(area_tag.get_text(strip=True) if area_tag else None)
                        
                        bedrooms = None
                        bathrooms = None
                        all_configs = card_info.find_all('span', class_='re__card-config-area')
                        if len(all_configs) > 1: # Cái đầu tiên là diện tích
                            for config in all_configs[1:]:
                                text = config.get_text(strip=True).lower()
                                if 'pn' in text: bedrooms = self.clean_bed_bath(text)
                                if 'wc' in text: bathrooms = self.clean_bed_bath(text)

                        address_tag = card_info.find('div', class_='re__card-location')
                        address = address_tag.get_text(strip=True, separator=', ') if address_tag else 'Chưa rõ'

                        if price is None or area is None:
                            continue

                        scraped_data.append({
                            'source': 'Nhadat247_ci38',
                            'title': title,
                            'price': price,
                            'area': area,
                            'price_per_m2': round(price / area, 1),
                            'address': address,
                            'bedrooms': bedrooms,
                            'bathrooms': bathrooms,
                            'scraped_time': datetime.now()
                        })
                        page_added_count += 1
                    except Exception as e_inner:
                        continue

                print(f"   ✓ Trang {page}: Thêm được {page_added_count} tin hợp lệ.")
                if page_added_count == 0 and len(listings) > 0:
                     print("   ⚠️ Không trích xuất được tin nào. Cấu trúc HTML bên trong tin đăng có thể đã thay đổi.")
                time.sleep(random.uniform(1.5, 3.0))

            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 404:
                     print(f"   ❌ Trang {page} không tồn tại (404). Dừng cào.")
                else:
                     print(f"   ❌ Lỗi HTTP trang {page}: {e.response.status_code}. Dừng cào.")
                break
            except requests.exceptions.RequestException as e:
                print(f"   ❌ Lỗi kết nối trang {page}: {e}. Chờ...")
                time.sleep(5)
            except Exception as e:
                print(f"   ❌ Lỗi không xác định trang {page}: {e}")

        print(f"✅ Hoàn tất cào Nhadat247 - Mục Mua Bán ci38. Tổng cộng {len(scraped_data)} tin.")
        return pd.DataFrame(scraped_data)

    def run_scraper(self, max_pages=10, progress_callback=None):

        df = self.scrape_nhadat247_category(max_pages, progress_callback)
        if df.empty:
            print("⚠️ Không cào được dữ liệu nào.")
            return pd.DataFrame()

        rows_before_dedup = len(df)
        df = df.drop_duplicates(subset=['title', 'price', 'area', 'address'], keep='first')
        rows_after_dedup = len(df)
        print(f"📊 Dữ liệu sau khi bỏ trùng lặp: {rows_after_dedup} tin (đã loại bỏ {rows_before_dedup - rows_after_dedup} tin trùng).")
        return df

def save_raw_data(df, filename="data/raw_nhadat247_muaban_ci38.csv"):

    if df.empty: return None
    try:
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"💾 Đã lưu dữ liệu thô vào: {filename}")
        return filename
    except Exception as e:
        print(f"❌ Lỗi khi lưu file dữ liệu thô '{filename}': {e}")
        return None

if __name__ == '__main__':
    print("--- Chạy Scraper Test Mục Mua Bán ci38 (1 trang) ---")
    scraper_test = RealEstateScraper()
    raw_df_test = scraper_test.run_scraper(max_pages=1)
    if not raw_df_test.empty:
        print("\n--- Dữ liệu cào được (5 dòng đầu) ---")
        print(raw_df_test.head())
        save_raw_data(raw_df_test, "data/test_raw_nhadat247_muaban_ci38.csv")
    else:
        print("\n--- Không cào được dữ liệu trong lần chạy test ---")
    print("--- Kết thúc Scraper Test ---")

