from selenium import webdriver
from selenium.webdriver.edge.options import Options
from selenium.webdriver.edge.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.microsoft import EdgeChromiumDriverManager

import random
import time
from typing import Optional, List


class WebCrawler:
    """
    A reusable web crawler class using Selenium WebDriver.
    Designed for dynamic websites like Shopee that load content via JavaScript.
    """
    
    def __init__(self, 
                 headless: bool = True, 
                 page_load_timeout: int = 30,
                 wait_timeout: int = 30,
                 custom_user_agents: Optional[List[str]] = None):
        """
        Initialize the WebCrawler.
        
        Args:
            headless (bool): Run browser in headless mode (no GUI)
            page_load_timeout (int): Page load timeout in seconds
            wait_timeout (int): Element wait timeout in seconds
            custom_user_agents (List[str], optional): Custom user agent list
        """
        self.headless = headless
        self.page_load_timeout = page_load_timeout
        self.wait_timeout = wait_timeout
        self.driver = None
        
        # Default user agents (Edge focused)
        self.user_agents = custom_user_agents or [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0'
        ]
    
    def _setup_edge_options(self) -> Options:
        """Setup Edge options with anti-detection measures."""
        edge_options = Options()
        
        if self.headless:
            edge_options.add_argument("--headless")
        
        edge_options.add_argument("--no-sandbox")
        edge_options.add_argument("--disable-dev-shm-usage")
        edge_options.add_argument("--disable-blink-features=AutomationControlled")
        edge_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        edge_options.add_experimental_option('useAutomationExtension', False)
        
        # Add random user agent
        edge_options.add_argument(f"--user-agent={random.choice(self.user_agents)}")
        
        return edge_options
    
    def _init_driver(self):
        """Initialize the Edge WebDriver."""
        if self.driver is None:
            edge_options = self._setup_edge_options()
            self.driver = webdriver.Edge(
                service=Service(EdgeChromiumDriverManager().install()), 
                options=edge_options
            )
            self.driver.set_page_load_timeout(self.page_load_timeout)
            # Execute script to remove automation flags
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    
    def get_page_content(self, 
                        url: str, 
                        wait_selector: Optional[str] = None,
                        scroll_to_load: bool = True,
                        scroll_pause: int = 2) -> Optional[str]:
        """
        Get HTML content from a URL after waiting for dynamic content to load.
        
        Args:
            url (str): The URL to crawl
            wait_selector (str, optional): CSS selector to wait for before extracting content
            scroll_to_load (bool): Whether to scroll to trigger lazy loading
            scroll_pause (int): Seconds to pause after scrolling
            
        Returns:
            str or None: HTML content or None if failed
        """
        if not url.startswith('http'):
            print(f"Invalid URL: {url}")
            return None
        
        try:
            self._init_driver()
            
            # Navigate to the URL
            print(f"Loading URL: {url}")
            self.driver.get(url)
            
            # Wait for specific elements if selector provided
            if wait_selector:
                try:
                    print(f"Waiting for element: {wait_selector}")
                    WebDriverWait(self.driver, self.wait_timeout).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, wait_selector))
                    )
                    print("Target element found!")
                    print()
                except Exception as e:
                    print(f"Waiting for element '{wait_selector}' timed out: {e}")
                    print("Continuing anyway...")
            
            # Optional: scroll to trigger lazy loading
            if scroll_to_load:
                print("Scrolling to load additional content...")
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 2);")
                time.sleep(scroll_pause)
            
            # Get the page source
            content = self.driver.page_source
            print("Content extracted successfully!")
            return content
            
        except Exception as e:
            print(f"Error crawling URL {url}: {e}")
            return None
    
    def get_shopee_content(self, url: str) -> Optional[str]:
        """
        Specialized method for crawling Shopee pages.
        
        Args:
            url (str): Shopee URL to crawl
            
        Returns:
            str or None: HTML content or None if failed
        """
        return self.get_page_content(
            url=url,
            wait_selector=".shopee-search-item-result__item",
            scroll_to_load=True,
            scroll_pause=2
        )
    
    def close(self):
        """Close the WebDriver."""
        if self.driver:
            try:
                self.driver.quit()
                self.driver = None
                print("WebDriver closed successfully.")
            except Exception as e:
                print(f"Error closing WebDriver: {e}")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - automatically close driver."""
        self.close()


# Backward compatibility function
def get_content_with_selenium(url):
    """
    Backward compatibility function for existing code.
    Use Selenium to load the page and wait until it's fully rendered before extracting HTML content.
    This approach is more effective for dynamic websites like Shopee that load content via JavaScript.
    """
    with WebCrawler() as crawler:
        return crawler.get_shopee_content(url)