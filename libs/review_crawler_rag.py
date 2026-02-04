"""
Review Crawler & RAG System
Cào bài review điện thoại từ các trang báo công nghệ, chunking và lưu vào vector database

Các bước:
1. Crawl bài review từ các nguồn (Tinhte, FPTShop, CellphoneS, TheGioiDiDong, ...)
2. Text chunking - chia nhỏ bài viết thành các đoạn phù hợp
3. Tạo embeddings và lưu vào ChromaDB
4. Query để tìm kiếm thông tin review
"""

import os
import re
import json
import hashlib
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
import pandas as pd

# Vector database
try:
    import chromadb
    from chromadb.config import Settings
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False
    print("️ ChromaDB not installed. Run: pip install chromadb")

# Embeddings
try:
    from sentence_transformers import SentenceTransformer
    SBERT_AVAILABLE = True
except ImportError:
    SBERT_AVAILABLE = False
    print("️ Sentence Transformers not installed. Run: pip install sentence-transformers")


# ============================================================
# DATA CLASSES
# ============================================================

@dataclass
class ReviewArticle:
    """Bài review gốc từ web"""
    url: str
    title: str
    source: str  # tinhte, fptshop, cellphones, ...
    phone_model: str
    author: str
    publish_date: str
    content: str  # Full text
    summary: str  # Tóm tắt nếu có
    images: List[str]
    crawled_at: str


@dataclass 
class TextChunk:
    """Một chunk text sau khi chia nhỏ"""
    chunk_id: str
    article_id: str
    article_url: str
    article_title: str
    phone_model: str
    source: str
    chunk_index: int
    total_chunks: int
    content: str
    section: str  # Phần của bài viết: intro, design, display, camera, battery, ...
    word_count: int


# ============================================================
# TEXT CHUNKING
# ============================================================

class TextChunker:
    """
    Chia văn bản thành các chunks nhỏ hơn
    
    Strategies:
    1. Fixed size: Chia theo số từ cố định
    2. Semantic: Chia theo đoạn văn/section
    3. Sliding window: Overlap giữa các chunks
    """
    
    def __init__(
        self,
        chunk_size: int = 500,      # Số từ mỗi chunk
        chunk_overlap: int = 50,    # Số từ overlap giữa chunks
        min_chunk_size: int = 100,  # Chunk tối thiểu
        respect_sentences: bool = True  # Không cắt giữa câu
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.respect_sentences = respect_sentences
        
        # Patterns để nhận diện sections trong bài review
        self.section_patterns = {
            'design': r'(thiết kế|ngoại hình|kiểu dáng|vẻ ngoài|chất liệu|khung viền)',
            'display': r'(màn hình|display|hiển thị|độ sáng|tần số quét|refresh rate)',
            'camera': r'(camera|chụp ảnh|quay video|chụp đêm|portrait|zoom)',
            'performance': r'(hiệu năng|chip|cpu|gpu|antutu|benchmark|gaming|chơi game)',
            'battery': r'(pin|battery|sạc|charging|thời lượng pin|dung lượng pin)',
            'software': r'(phần mềm|giao diện|android|ios|oneui|miui|coloros)',
            'audio': r'(âm thanh|loa|speaker|tai nghe|dolby)',
            'connectivity': r'(kết nối|5g|wifi|bluetooth|nfc)',
            'conclusion': r'(kết luận|tổng kết|đánh giá chung|nên mua|có nên mua)',
            'price': r'(giá|giá bán|chi phí|đáng tiền|giá trị)',
            'intro': r'(giới thiệu|tổng quan|mở hộp|unbox)',
        }
    
    def chunk_article(self, article: ReviewArticle) -> List[TextChunk]:
        """Chia bài viết thành các chunks"""
        
        # Clean text
        text = self._clean_text(article.content)
        
        # Split thành paragraphs
        paragraphs = self._split_paragraphs(text)
        
        # Group paragraphs thành chunks
        chunks = self._create_chunks(paragraphs)
        
        # Tạo TextChunk objects
        article_id = hashlib.md5(article.url.encode()).hexdigest()[:12]
        result = []
        
        for i, (chunk_text, section) in enumerate(chunks):
            chunk = TextChunk(
                chunk_id=f"{article_id}_{i:03d}",
                article_id=article_id,
                article_url=article.url,
                article_title=article.title,
                phone_model=article.phone_model,
                source=article.source,
                chunk_index=i,
                total_chunks=len(chunks),
                content=chunk_text,
                section=section,
                word_count=len(chunk_text.split())
            )
            result.append(chunk)
        
        return result
    
    def _clean_text(self, text: str) -> str:
        """Làm sạch text"""
        # Remove multiple whitespace
        text = re.sub(r'\s+', ' ', text)
        # Remove special characters nhưng giữ dấu tiếng Việt
        text = re.sub(r'[^\w\s.,!?;:\-\'\"àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]', ' ', text, flags=re.IGNORECASE)
        return text.strip()
    
    def _split_paragraphs(self, text: str) -> List[str]:
        """Tách thành các đoạn văn"""
        # Split by double newline hoặc patterns như "###", "**"
        paragraphs = re.split(r'\n\n+|\n(?=[A-Z0-9])|(?<=\.)\s*\n', text)
        
        # Filter empty paragraphs
        paragraphs = [p.strip() for p in paragraphs if p.strip() and len(p.strip()) > 20]
        
        return paragraphs
    
    def _detect_section(self, text: str) -> str:
        """Nhận diện section của đoạn văn"""
        text_lower = text.lower()
        
        for section, pattern in self.section_patterns.items():
            if re.search(pattern, text_lower):
                return section
        
        return 'general'
    
    def _create_chunks(self, paragraphs: List[str]) -> List[Tuple[str, str]]:
        """Gom paragraphs thành chunks"""
        chunks = []
        current_chunk = []
        current_word_count = 0
        current_section = 'intro'
        
        for para in paragraphs:
            para_words = len(para.split())
            section = self._detect_section(para)
            
            # Nếu section thay đổi và chunk hiện tại đủ lớn, tạo chunk mới
            if section != current_section and current_word_count >= self.min_chunk_size:
                if current_chunk:
                    chunks.append((' '.join(current_chunk), current_section))
                current_chunk = [para]
                current_word_count = para_words
                current_section = section
            
            # Nếu chunk đạt size tối đa
            elif current_word_count + para_words > self.chunk_size:
                if current_chunk:
                    chunks.append((' '.join(current_chunk), current_section))
                current_chunk = [para]
                current_word_count = para_words
                current_section = section
            
            else:
                current_chunk.append(para)
                current_word_count += para_words
                if section != 'general':
                    current_section = section
        
        # Chunk cuối cùng
        if current_chunk:
            chunks.append((' '.join(current_chunk), current_section))
        
        return chunks
    
    def chunk_text_simple(self, text: str, source: str = "unknown") -> List[Dict]:
        """
        Chunking đơn giản cho text thuần
        Trả về list of dicts
        """
        text = self._clean_text(text)
        paragraphs = self._split_paragraphs(text)
        chunks_data = self._create_chunks(paragraphs)
        
        result = []
        text_id = hashlib.md5(text[:100].encode()).hexdigest()[:12]
        
        for i, (chunk_text, section) in enumerate(chunks_data):
            result.append({
                'chunk_id': f"{text_id}_{i:03d}",
                'chunk_index': i,
                'total_chunks': len(chunks_data),
                'content': chunk_text,
                'section': section,
                'word_count': len(chunk_text.split()),
                'source': source
            })
        
        return result


# ============================================================
# WEB CRAWLER
# ============================================================

class ReviewCrawler:
    """
    Crawler để lấy bài review từ các trang công nghệ Việt Nam
    """
    
    def __init__(self, output_dir: str = "data/reviews"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
        })
        
        # Crawled URLs tracking
        self.crawled_file = self.output_dir / "crawled_urls.json"
        self.crawled_urls = self._load_crawled_urls()
    
    def _load_crawled_urls(self) -> set:
        """Load danh sách URLs đã crawl"""
        if self.crawled_file.exists():
            with open(self.crawled_file, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        return set()
    
    def _save_crawled_urls(self):
        """Lưu danh sách URLs đã crawl"""
        with open(self.crawled_file, 'w', encoding='utf-8') as f:
            json.dump(list(self.crawled_urls), f, ensure_ascii=False)
    
    def fetch_page(self, url: str) -> Optional[BeautifulSoup]:
        """Fetch và parse một trang"""
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return BeautifulSoup(response.content, 'html.parser')
        except Exception as e:
            print(f" Error fetching {url}: {e}")
            return None
    
    def crawl_tinhte(self, url: str) -> Optional[ReviewArticle]:
        """Crawl bài từ Tinhte.vn"""
        soup = self.fetch_page(url)
        if not soup:
            return None
        
        try:
            # Title
            title_elem = soup.find('h1', class_='thread-title') or soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else ""
            
            # Author
            author_elem = soup.find('a', class_='username')
            author = author_elem.get_text(strip=True) if author_elem else "Tinhte"
            
            # Date
            date_elem = soup.find('time')
            publish_date = date_elem.get('datetime', '') if date_elem else ""
            
            # Content
            content_elem = soup.find('article') or soup.find('div', class_='message-body')
            if content_elem:
                # Remove unwanted elements
                for tag in content_elem.find_all(['script', 'style', 'iframe', 'aside']):
                    tag.decompose()
                content = content_elem.get_text(separator='\n', strip=True)
            else:
                content = ""
            
            # Images
            images = []
            for img in soup.find_all('img', src=True):
                src = img['src']
                if 'tinhte' in src and ('jpg' in src or 'png' in src or 'webp' in src):
                    images.append(src)
            
            # Extract phone model from title
            phone_model = self._extract_phone_model(title)
            
            return ReviewArticle(
                url=url,
                title=title,
                source='tinhte',
                phone_model=phone_model,
                author=author,
                publish_date=publish_date,
                content=content,
                summary="",
                images=images[:10],
                crawled_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            print(f" Error parsing Tinhte article: {e}")
            return None
    
    def crawl_fptshop(self, url: str) -> Optional[ReviewArticle]:
        """Crawl bài từ FPTShop blog"""
        soup = self.fetch_page(url)
        if not soup:
            return None
        
        try:
            title_elem = soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else ""
            
            content_elem = soup.find('div', class_='content-detail') or soup.find('article')
            if content_elem:
                for tag in content_elem.find_all(['script', 'style', 'iframe']):
                    tag.decompose()
                content = content_elem.get_text(separator='\n', strip=True)
            else:
                content = ""
            
            phone_model = self._extract_phone_model(title)
            
            return ReviewArticle(
                url=url,
                title=title,
                source='fptshop',
                phone_model=phone_model,
                author='FPTShop',
                publish_date="",
                content=content,
                summary="",
                images=[],
                crawled_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            print(f" Error parsing FPTShop article: {e}")
            return None
    
    def crawl_cellphones(self, url: str) -> Optional[ReviewArticle]:
        """Crawl bài từ CellphoneS"""
        soup = self.fetch_page(url)
        if not soup:
            return None
        
        try:
            title_elem = soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else ""
            
            content_elem = soup.find('div', class_='cps-container') or soup.find('article')
            if content_elem:
                for tag in content_elem.find_all(['script', 'style', 'iframe']):
                    tag.decompose()
                content = content_elem.get_text(separator='\n', strip=True)
            else:
                content = ""
            
            phone_model = self._extract_phone_model(title)
            
            return ReviewArticle(
                url=url,
                title=title,
                source='cellphones',
                phone_model=phone_model,
                author='CellphoneS',
                publish_date="",
                content=content,
                summary="",
                images=[],
                crawled_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            print(f" Error parsing CellphoneS article: {e}")
            return None
    
    def crawl_thegioididong(self, url: str) -> Optional[ReviewArticle]:
        """Crawl bài từ Thế Giới Di Động"""
        soup = self.fetch_page(url)
        if not soup:
            return None
        
        try:
            title_elem = soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else ""
            
            content_elem = soup.find('div', class_='content') or soup.find('article')
            if content_elem:
                for tag in content_elem.find_all(['script', 'style', 'iframe']):
                    tag.decompose()
                content = content_elem.get_text(separator='\n', strip=True)
            else:
                content = ""
            
            phone_model = self._extract_phone_model(title)
            
            return ReviewArticle(
                url=url,
                title=title,
                source='thegioididong',
                phone_model=phone_model,
                author='Thế Giới Di Động',
                publish_date="",
                content=content,
                summary="",
                images=[],
                crawled_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            print(f" Error parsing TGDD article: {e}")
            return None
    
    def crawl_generic(self, url: str) -> Optional[ReviewArticle]:
        """Crawl bài từ trang bất kỳ"""
        soup = self.fetch_page(url)
        if not soup:
            return None
        
        try:
            # Title
            title_elem = soup.find('h1')
            title = title_elem.get_text(strip=True) if title_elem else ""
            
            # Try to find main content
            content_elem = (
                soup.find('article') or 
                soup.find('div', class_=re.compile(r'content|article|post|entry')) or
                soup.find('main')
            )
            
            if content_elem:
                for tag in content_elem.find_all(['script', 'style', 'iframe', 'nav', 'header', 'footer', 'aside']):
                    tag.decompose()
                content = content_elem.get_text(separator='\n', strip=True)
            else:
                # Fallback: get all paragraphs
                paragraphs = soup.find_all('p')
                content = '\n'.join([p.get_text(strip=True) for p in paragraphs])
            
            # Detect source from URL
            domain = urlparse(url).netloc.replace('www.', '')
            source = domain.split('.')[0]
            
            phone_model = self._extract_phone_model(title)
            
            return ReviewArticle(
                url=url,
                title=title,
                source=source,
                phone_model=phone_model,
                author=source,
                publish_date="",
                content=content,
                summary="",
                images=[],
                crawled_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            print(f" Error parsing article: {e}")
            return None
    
    def crawl_url(self, url: str) -> Optional[ReviewArticle]:
        """Auto-detect source và crawl"""
        if url in self.crawled_urls:
            print(f"️ Already crawled: {url}")
            return None
        
        domain = urlparse(url).netloc.lower()
        
        if 'tinhte.vn' in domain:
            article = self.crawl_tinhte(url)
        elif 'fptshop.com.vn' in domain:
            article = self.crawl_fptshop(url)
        elif 'cellphones.com.vn' in domain:
            article = self.crawl_cellphones(url)
        elif 'thegioididong.com' in domain:
            article = self.crawl_thegioididong(url)
        else:
            article = self.crawl_generic(url)
        
        if article:
            self.crawled_urls.add(url)
            self._save_crawled_urls()
        
        return article
    
    def _extract_phone_model(self, title: str) -> str:
        """Trích xuất tên model điện thoại từ title"""
        # Patterns phổ biến
        patterns = [
            # iPhone
            r'(iPhone\s*\d+\s*(?:Pro\s*Max|Pro|Plus|Mini)?)',
            # Samsung
            r'(Galaxy\s*(?:S|A|M|Z\s*(?:Fold|Flip))?\s*\d+\s*(?:Ultra|Plus|\+|FE|5G)?)',
            # Xiaomi
            r'((?:Xiaomi|Redmi|POCO)\s*(?:Note\s*)?\d+[A-Za-z]?\s*(?:Pro|Ultra|5G)?)',
            # Oppo
            r'((?:OPPO|Oppo)\s*(?:Reno|Find|A)\s*\d+\s*(?:Pro|Plus|5G)?)',
            # Vivo
            r'(Vivo\s*(?:V|Y|X|iQOO)\s*\d+\s*(?:Pro|5G)?)',
            # Realme
            r'(Realme\s*(?:GT|C|Narzo)?\s*\d+\s*(?:Pro|5G)?)',
            # Google
            r'(Pixel\s*\d+\s*(?:Pro|a)?)',
            # OnePlus
            r'(OnePlus\s*\d+\s*(?:Pro|T)?)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, title, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        return "Unknown"
    
    def crawl_multiple(self, urls: List[str], delay: float = 2.0) -> List[ReviewArticle]:
        """Crawl nhiều URLs"""
        articles = []
        
        for i, url in enumerate(urls, 1):
            print(f" [{i}/{len(urls)}] Crawling: {url}")
            article = self.crawl_url(url)
            
            if article:
                articles.append(article)
                print(f"    {article.title[:50]}...")
            
            if i < len(urls):
                time.sleep(delay)
        
        return articles
    
    def save_articles(self, articles: List[ReviewArticle], filename: str = "reviews.json"):
        """Lưu articles ra file"""
        output_file = self.output_dir / filename
        
        data = [asdict(article) for article in articles]
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        print(f" Saved {len(articles)} articles to {output_file}")
        return output_file


# ============================================================
# VECTOR DATABASE
# ============================================================

class ReviewVectorDB:
    """
    Vector database cho review articles
    Sử dụng ChromaDB + Sentence Transformers
    """
    
    def __init__(
        self,
        persist_dir: str = "data/review_vectors",
        embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        collection_name: str = "phone_reviews"
    ):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        
        # Initialize components
        self.embedding_model = None
        self.chroma_client = None
        self.collection = None
        
        if SBERT_AVAILABLE:
            print(f" Loading embedding model: {embedding_model}")
            self.embedding_model = SentenceTransformer(embedding_model)
            print(" Embedding model loaded")
        
        if CHROMA_AVAILABLE:
            self.chroma_client = chromadb.PersistentClient(
                path=str(self.persist_dir),
                settings=Settings(anonymized_telemetry=False)
            )
            self._get_or_create_collection()
            print(f" ChromaDB initialized at: {self.persist_dir}")
    
    def _get_or_create_collection(self):
        """Get hoặc tạo collection"""
        try:
            self.collection = self.chroma_client.get_or_create_collection(
                name=self.collection_name,
                metadata={"description": "Phone review articles chunks"}
            )
            print(f" Collection '{self.collection_name}' ready ({self.collection.count()} documents)")
        except Exception as e:
            print(f" Error with collection: {e}")
    
    def add_chunks(self, chunks: List[TextChunk], batch_size: int = 100):
        """Thêm chunks vào vector database"""
        if not self.embedding_model or not self.collection:
            print(" Required components not available")
            return False
        
        print(f" Adding {len(chunks)} chunks to vector database...")
        
        # Process in batches
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i+batch_size]
            
            ids = [chunk.chunk_id for chunk in batch]
            texts = [chunk.content for chunk in batch]
            metadatas = [
                {
                    'article_id': chunk.article_id,
                    'article_url': chunk.article_url,
                    'article_title': chunk.article_title,
                    'phone_model': chunk.phone_model,
                    'source': chunk.source,
                    'section': chunk.section,
                    'chunk_index': chunk.chunk_index,
                    'total_chunks': chunk.total_chunks,
                    'word_count': chunk.word_count
                }
                for chunk in batch
            ]
            
            # Generate embeddings
            embeddings = self.embedding_model.encode(texts).tolist()
            
            # Add to ChromaDB
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas
            )
            
            print(f"   Added batch {i//batch_size + 1}/{(len(chunks)-1)//batch_size + 1}")
        
        print(f" Total documents in collection: {self.collection.count()}")
        return True
    
    def search(
        self,
        query: str,
        n_results: int = 5,
        phone_model: str = None,
        section: str = None,
        source: str = None
    ) -> List[Dict]:
        """
        Tìm kiếm chunks liên quan đến query
        
        Args:
            query: Câu truy vấn
            n_results: Số kết quả
            phone_model: Lọc theo model điện thoại
            section: Lọc theo section (camera, battery, ...)
            source: Lọc theo nguồn (tinhte, fptshop, ...)
        """
        if not self.embedding_model or not self.collection:
            print(" Required components not available")
            return []
        
        # Build filter
        where_filter = None
        conditions = []
        
        if phone_model:
            conditions.append({"phone_model": {"$eq": phone_model}})
        if section:
            conditions.append({"section": {"$eq": section}})
        if source:
            conditions.append({"source": {"$eq": source}})
        
        if len(conditions) == 1:
            where_filter = conditions[0]
        elif len(conditions) > 1:
            where_filter = {"$and": conditions}
        
        # Create query embedding
        query_embedding = self.embedding_model.encode(query).tolist()
        
        # Search
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"]
        )
        
        # Format results
        formatted = []
        if results and results['ids'] and results['ids'][0]:
            for i, chunk_id in enumerate(results['ids'][0]):
                formatted.append({
                    'chunk_id': chunk_id,
                    'content': results['documents'][0][i],
                    'metadata': results['metadatas'][0][i],
                    'distance': results['distances'][0][i],
                    'score': 1 - results['distances'][0][i]
                })
        
        return formatted
    
    def get_stats(self) -> Dict:
        """Lấy thống kê về database"""
        if not self.collection:
            return {}
        
        count = self.collection.count()
        
        # Sample to get stats
        if count > 0:
            sample = self.collection.get(limit=min(count, 1000), include=['metadatas'])
            
            sources = {}
            models = {}
            sections = {}
            
            for meta in sample['metadatas']:
                source = meta.get('source', 'unknown')
                model = meta.get('phone_model', 'unknown')
                section = meta.get('section', 'unknown')
                
                sources[source] = sources.get(source, 0) + 1
                models[model] = models.get(model, 0) + 1
                sections[section] = sections.get(section, 0) + 1
            
            return {
                'total_chunks': count,
                'sources': sources,
                'phone_models': models,
                'sections': sections
            }
        
        return {'total_chunks': 0}
    
    def delete_by_source(self, source: str):
        """Xóa tất cả chunks từ một source"""
        if not self.collection:
            return
        
        self.collection.delete(where={"source": {"$eq": source}})
        print(f"️ Deleted chunks from source: {source}")
    
    def clear_all(self):
        """Xóa toàn bộ collection"""
        if self.chroma_client:
            try:
                self.chroma_client.delete_collection(self.collection_name)
                self._get_or_create_collection()
                print("️ Collection cleared")
            except:
                pass


# ============================================================
# MAIN PIPELINE
# ============================================================

class ReviewRAGPipeline:
    """
    Pipeline hoàn chỉnh: Crawl  Chunk  Index  Search
    """
    
    def __init__(self):
        self.crawler = ReviewCrawler()
        self.chunker = TextChunker(chunk_size=500, chunk_overlap=50)
        self.vector_db = ReviewVectorDB()
    
    def process_urls(self, urls: List[str]) -> int:
        """
        Xử lý danh sách URLs: crawl, chunk, và index
        
        Returns: Số chunks đã thêm
        """
        # 1. Crawl
        print("\n" + "="*60)
        print(" STEP 1: Crawling articles...")
        print("="*60)
        articles = self.crawler.crawl_multiple(urls)
        print(f" Crawled {len(articles)} articles")
        
        if not articles:
            return 0
        
        # 2. Chunk
        print("\n" + "="*60)
        print("️ STEP 2: Chunking articles...")
        print("="*60)
        all_chunks = []
        for article in articles:
            chunks = self.chunker.chunk_article(article)
            all_chunks.extend(chunks)
            print(f"   {article.title[:40]}...  {len(chunks)} chunks")
        
        print(f" Total chunks: {len(all_chunks)}")
        
        # 3. Index
        print("\n" + "="*60)
        print(" STEP 3: Indexing to vector database...")
        print("="*60)
        self.vector_db.add_chunks(all_chunks)
        
        # 4. Save articles to JSON
        self.crawler.save_articles(articles)
        
        return len(all_chunks)
    
    def process_text(self, text: str, title: str = "Manual Input", source: str = "manual") -> int:
        """
        Xử lý text thủ công (copy-paste)
        """
        # Tạo article giả
        article = ReviewArticle(
            url=f"manual://{hashlib.md5(text[:50].encode()).hexdigest()[:8]}",
            title=title,
            source=source,
            phone_model=self.crawler._extract_phone_model(title),
            author="Manual",
            publish_date=datetime.now().isoformat(),
            content=text,
            summary="",
            images=[],
            crawled_at=datetime.now().isoformat()
        )
        
        # Chunk
        chunks = self.chunker.chunk_article(article)
        print(f"️ Created {len(chunks)} chunks from text")
        
        # Index
        self.vector_db.add_chunks(chunks)
        
        return len(chunks)
    
    def search(self, query: str, **kwargs) -> List[Dict]:
        """Tìm kiếm trong database"""
        return self.vector_db.search(query, **kwargs)
    
    def get_stats(self) -> Dict:
        """Lấy thống kê"""
        return self.vector_db.get_stats()


# ============================================================
# CLI & DEMO
# ============================================================

def demo():
    """Demo sử dụng hệ thống"""
    print("="*60)
    print(" PHONE REVIEW RAG SYSTEM - DEMO")
    print("="*60)
    
    pipeline = ReviewRAGPipeline()
    
    # Demo với text mẫu
    sample_review = """
    Đánh giá chi tiết iPhone 15 Pro Max sau 1 tháng sử dụng
    
    Thiết kế và ngoại hình:
    iPhone 15 Pro Max năm nay có sự thay đổi đáng kể về thiết kế. Khung viền được làm từ titanium, 
    nhẹ hơn và bền hơn so với thép không gỉ của thế hệ trước. Cầm máy cảm giác nhẹ nhàng hơn hẳn.
    Các góc bo tròn hơn giúp máy cầm thoải mái hơn trong thời gian dài.
    
    Màn hình:
    Màn hình Super Retina XDR 6.7 inch vẫn là một trong những màn hình đẹp nhất trên smartphone.
    Độ sáng tối đa 2000 nits ngoài trời giúp hiển thị rõ ràng dưới ánh nắng. 
    ProMotion 120Hz mang lại trải nghiệm mượt mà khi cuộn trang.
    
    Camera:
    Hệ thống camera 48MP mới với sensor lớn hơn cho chất lượng ảnh vượt trội.
    Chế độ chụp đêm được cải thiện đáng kể, ảnh sáng hơn và ít noise hơn.
    Portrait mode với khả năng chỉnh focus sau khi chụp là tính năng rất hay.
    Quay video 4K ProRes vẫn là điểm mạnh của iPhone so với đối thủ.
    
    Hiệu năng:
    Chip A17 Pro là con chip mạnh nhất từ Apple. AnTuTu đạt trên 1.5 triệu điểm.
    Chơi game nặng như Genshin Impact ở setting cao vẫn mượt mà.
    Đa nhiệm không gặp bất cứ vấn đề gì, mở nhiều app vẫn giữ trong RAM.
    
    Pin và sạc:
    Thời lượng pin đủ dùng cả ngày với cường độ sử dụng cao.
    Sạc 20W vẫn là điểm yếu so với đối thủ Android có sạc nhanh 100W+.
    Tuy nhiên sạc MagSafe rất tiện lợi khi sử dụng.
    
    Kết luận:
    iPhone 15 Pro Max là chiếc flagship hoàn thiện nhất của Apple. 
    Thiết kế titanium mới, camera xuất sắc, hiệu năng mạnh mẽ.
    Điểm trừ duy nhất là giá bán cao và sạc vẫn chậm.
    Nên mua nếu bạn cần một chiếc điện thoại tốt nhất và có ngân sách.
    """
    
    print("\n Processing sample review...")
    chunks_count = pipeline.process_text(sample_review, "Đánh giá iPhone 15 Pro Max", "demo")
    
    # Stats
    print("\n Database Stats:")
    stats = pipeline.get_stats()
    print(f"   Total chunks: {stats.get('total_chunks', 0)}")
    
    # Demo search
    print("\n Demo Search:")
    queries = [
        "camera chụp đêm như thế nào",
        "hiệu năng chơi game",
        "thời lượng pin có tốt không"
    ]
    
    for query in queries:
        print(f"\n   Query: '{query}'")
        results = pipeline.search(query, n_results=2)
        for r in results:
            print(f"    [{r['metadata']['section']}] Score: {r['score']:.2f}")
            print(f"      {r['content'][:100]}...")


def main():
    """Main function"""
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == 'demo':
            demo()
        
        elif command == 'crawl' and len(sys.argv) > 2:
            urls = sys.argv[2:]
            pipeline = ReviewRAGPipeline()
            pipeline.process_urls(urls)
        
        elif command == 'search' and len(sys.argv) > 2:
            query = ' '.join(sys.argv[2:])
            pipeline = ReviewRAGPipeline()
            results = pipeline.search(query)
            print(f"\n Results for: '{query}'")
            for r in results:
                print(f"\n[{r['metadata']['phone_model']}] - {r['metadata']['section']}")
                print(f"Score: {r['score']:.2f}")
                print(f"Source: {r['metadata']['source']}")
                print(r['content'][:300])
        
        elif command == 'stats':
            pipeline = ReviewRAGPipeline()
            stats = pipeline.get_stats()
            print("\n Database Statistics:")
            print(f"Total chunks: {stats.get('total_chunks', 0)}")
            print(f"\nSources: {stats.get('sources', {})}")
            print(f"\nPhone models: {stats.get('phone_models', {})}")
            print(f"\nSections: {stats.get('sections', {})}")
        
        else:
            print("Usage:")
            print("  python review_crawler_rag.py demo              - Run demo")
            print("  python review_crawler_rag.py crawl <urls...>   - Crawl URLs")
            print("  python review_crawler_rag.py search <query>    - Search")
            print("  python review_crawler_rag.py stats             - Show stats")
    
    else:
        demo()


if __name__ == "__main__":
    main()
