"""
Module để duyệt qua tất cả các file CSV trong thư mục data/products 
và lấy ra các sản phẩm duy nhất (mỗi sản phẩm chỉ xuất hiện 1 lần).
"""

import os
import pandas as pd
from pathlib import Path
from typing import List, Dict
import logging

# Cấu hình logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ProductDeduplicator:
    """Class để xử lý việc deduplication các sản phẩm từ nhiều file CSV"""
    
    def __init__(self, products_dir: str = None, output_dir: str = None):
        """
        Khởi tạo ProductDeduplicator
        
        Args:
            products_dir: Đường dẫn đến thư mục chứa các file sản phẩm
            output_dir: Đường dẫn đến thư mục lưu kết quả
        """
        if products_dir is None:
            # Lấy đường dẫn gốc của project
            project_root = Path(__file__).parent.parent
            products_dir = project_root / "data" / "products"
        
        if output_dir is None:
            project_root = Path(__file__).parent.parent
            output_dir = project_root / "data" / "processed"
        
        self.products_dir = Path(products_dir)
        self.output_dir = Path(output_dir)
        
        # Tạo thư mục output nếu chưa có
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def get_all_product_files(self) -> List[Path]:
        """
        Lấy danh sách tất cả các file CSV trong thư mục products
        
        Returns:
            List[Path]: Danh sách các đường dẫn file CSV
        """
        if not self.products_dir.exists():
            logger.error(f"Thư mục {self.products_dir} không tồn tại!")
            return []
        
        csv_files = list(self.products_dir.glob("*.csv"))
        logger.info(f"Tìm thấy {len(csv_files)} file CSV trong {self.products_dir}")
        
        return csv_files
    
    def load_all_products(self) -> pd.DataFrame:
        """
        Đọc tất cả các file CSV và gộp lại thành một DataFrame
        
        Returns:
            pd.DataFrame: DataFrame chứa tất cả sản phẩm
        """
        csv_files = self.get_all_product_files()
        
        if not csv_files:
            logger.warning("Không tìm thấy file CSV nào!")
            return pd.DataFrame()
        
        all_products = []
        
        for csv_file in csv_files:
            try:
                logger.info(f"Đang đọc file: {csv_file.name}")
                df = pd.read_csv(csv_file)
                all_products.append(df)
            except Exception as e:
                logger.error(f"Lỗi khi đọc file {csv_file.name}: {str(e)}")
                continue
        
        if not all_products:
            logger.warning("Không đọc được file CSV nào!")
            return pd.DataFrame()
        
        # Gộp tất cả DataFrame lại
        combined_df = pd.concat(all_products, ignore_index=True)
        logger.info(f"Tổng số sản phẩm (có trùng lặp): {len(combined_df)}")
        
        return combined_df
    
    def deduplicate_products(self, df: pd.DataFrame, key_column: str = 'ID') -> pd.DataFrame:
        """
        Loại bỏ các sản phẩm trùng lặp dựa trên cột key
        
        Args:
            df: DataFrame chứa sản phẩm
            key_column: Tên cột dùng làm key để xác định trùng lặp (mặc định là 'ID')
        
        Returns:
            pd.DataFrame: DataFrame chỉ chứa các sản phẩm duy nhất
        """
        if df.empty:
            return df
        
        # Kiểm tra xem cột key có tồn tại không
        if key_column not in df.columns:
            logger.error(f"Cột '{key_column}' không tồn tại trong DataFrame!")
            logger.info(f"Các cột có sẵn: {df.columns.tolist()}")
            return df
        
        # Loại bỏ các hàng trùng lặp, giữ lại hàng đầu tiên
        deduplicated_df = df.drop_duplicates(subset=[key_column], keep='first')
        
        num_duplicates = len(df) - len(deduplicated_df)
        logger.info(f"Đã loại bỏ {num_duplicates} sản phẩm trùng lặp")
        logger.info(f"Số sản phẩm duy nhất: {len(deduplicated_df)}")
        
        return deduplicated_df
    
    def save_unique_products(self, df: pd.DataFrame, output_filename: str = "unique_products.csv") -> str:
        """
        Lưu các sản phẩm duy nhất vào file CSV
        
        Args:
            df: DataFrame chứa sản phẩm duy nhất
            output_filename: Tên file output
        
        Returns:
            str: Đường dẫn đến file đã lưu
        """
        if df.empty:
            logger.warning("DataFrame rỗng, không có gì để lưu!")
            return ""
        
        output_path = self.output_dir / output_filename
        
        try:
            df.to_csv(output_path, index=False, encoding='utf-8-sig')
            logger.info(f"Đã lưu {len(df)} sản phẩm duy nhất vào: {output_path}")
            return str(output_path)
        except Exception as e:
            logger.error(f"Lỗi khi lưu file: {str(e)}")
            return ""
    
    def get_statistics(self, df: pd.DataFrame) -> Dict:
        """
        Lấy thống kê về các sản phẩm
        
        Args:
            df: DataFrame chứa sản phẩm
        
        Returns:
            Dict: Dictionary chứa các thống kê
        """
        if df.empty:
            return {}
        
        stats = {
            'total_products': len(df),
            'unique_shops': df['Shop ID'].nunique() if 'Shop ID' in df.columns else 0,
            'products_with_sales': len(df[df['Đã bán'] > 0]) if 'Đã bán' in df.columns else 0,
            'mall_shops': len(df[df['Shop Mall'] == 'Có']) if 'Shop Mall' in df.columns else 0,
        }
        
        # Thống kê giá
        if 'Giá' in df.columns:
            stats['avg_price'] = df['Giá'].mean()
            stats['min_price'] = df['Giá'].min()
            stats['max_price'] = df['Giá'].max()
        
        # Thống kê số sao
        if 'Số sao' in df.columns:
            stats['avg_rating'] = df['Số sao'].mean()
        
        return stats
    
    def process(self, key_column: str = 'ID', output_filename: str = "unique_products.csv") -> Dict:
        """
        Xử lý toàn bộ quy trình: đọc, deduplicate và lưu sản phẩm
        
        Args:
            key_column: Tên cột dùng làm key để xác định trùng lặp
            output_filename: Tên file output
        
        Returns:
            Dict: Dictionary chứa kết quả và thống kê
        """
        logger.info("=" * 60)
        logger.info("BẮT ĐẦU QUÁ TRÌNH DEDUPLICATION SẢN PHẨM")
        logger.info("=" * 60)
        
        # Đọc tất cả sản phẩm
        all_products_df = self.load_all_products()
        
        if all_products_df.empty:
            return {
                'success': False,
                'message': 'Không đọc được dữ liệu từ các file CSV'
            }
        
        # Loại bỏ trùng lặp
        unique_products_df = self.deduplicate_products(all_products_df, key_column)
        
        # Lưu kết quả
        output_path = self.save_unique_products(unique_products_df, output_filename)
        
        # Lấy thống kê
        stats = self.get_statistics(unique_products_df)
        
        logger.info("=" * 60)
        logger.info("HOÀN THÀNH QUÁ TRÌNH DEDUPLICATION")
        logger.info("=" * 60)
        
        return {
            'success': True,
            'output_path': output_path,
            'total_before': len(all_products_df),
            'total_after': len(unique_products_df),
            'duplicates_removed': len(all_products_df) - len(unique_products_df),
            'statistics': stats
        }


def main():
    """Hàm main để chạy script"""
    # Tạo instance của ProductDeduplicator
    deduplicator = ProductDeduplicator()
    
    # Xử lý deduplication
    result = deduplicator.process(
        key_column='ID',
        output_filename='unique_products.csv'
    )
    
    # In kết quả
    if result['success']:
        print("\n" + "=" * 60)
        print("KẾT QUẢ DEDUPLICATION")
        print("=" * 60)
        print(f"Tổng số sản phẩm ban đầu: {result['total_before']:,}")
        print(f"Số sản phẩm duy nhất: {result['total_after']:,}")
        print(f"Số sản phẩm trùng lặp đã loại bỏ: {result['duplicates_removed']:,}")
        print(f"File kết quả: {result['output_path']}")
        
        if result['statistics']:
            print("\n" + "-" * 60)
            print("THỐNG KÊ")
            print("-" * 60)
            stats = result['statistics']
            print(f"Số shop duy nhất: {stats.get('unique_shops', 'N/A'):,}")
            print(f"Sản phẩm có doanh số: {stats.get('products_with_sales', 'N/A'):,}")
            print(f"Shop Mall: {stats.get('mall_shops', 'N/A'):,}")
            
            if 'avg_price' in stats:
                print(f"\nGiá trung bình: {stats['avg_price']:,.0f} VNĐ")
                print(f"Giá thấp nhất: {stats['min_price']:,.0f} VNĐ")
                print(f"Giá cao nhất: {stats['max_price']:,.0f} VNĐ")
            
            if 'avg_rating' in stats:
                print(f"\nĐánh giá trung bình: {stats['avg_rating']:.2f} sao")
        
        print("=" * 60)
    else:
        print(f"Lỗi: {result['message']}")


if __name__ == "__main__":
    main()
