// ==UserScript==
// @name         Auto Link Crawler - Fixed Version
// @namespace    http://tampermonkey.net/
// @version      2.0
// @description  Tự động crawl thông tin sản phẩm với khả năng lưu trạng thái giữa các lần reload
// @match        https://*/*
// @match        http://*/*
// @grant        GM_setClipboard
// @grant        GM_notification
// @grant        unsafeWindow
// @grant        GM_setValue
// @grant        GM_getValue
// @grant        GM_deleteValue
// ==/UserScript==

(function() {
    'use strict';

    // ============= CẤU HÌNH =============
    const CONFIG = {
        STORAGE_KEY: 'auto_crawler_state',
        DELAY_BETWEEN_CRAWLS: 3000,
        PAGE_LOAD_WAIT: 3000, // Thời gian chờ trang load
        
        SELECTORS: {
            shopee: {
                productName: 'h1, [data-testid="pdp-product-title"], .product-name',
                price: '.pqTWkA, [class*="price"]',
                originalPrice: '.mLCiHZ, [class*="original"]',
                rating: '.flex.items-center .text-xs, [class*="rating"]',
                sold: '[class*="sold"], [class*="Sold"]',
                shopName: '[class*="shop"], [class*="seller"]',
                description: '[data-testid="pdp-product-description"], .product-description',
                images: '.slider-list img, [class*="product-image"] img'
            }
        }
    };

    // ============= QUẢN LÝ TRẠNG THÁI =============
    class CrawlerState {
        static save(state) {
            try {
                localStorage.setItem(CONFIG.STORAGE_KEY, JSON.stringify(state));
            } catch (e) {
                console.error('Lỗi lưu trạng thái:', e);
            }
        }

        static load() {
            try {
                const data = localStorage.getItem(CONFIG.STORAGE_KEY);
                return data ? JSON.parse(data) : null;
            } catch (e) {
                console.error('Lỗi tải trạng thái:', e);
                return null;
            }
        }

        static clear() {
            localStorage.removeItem(CONFIG.STORAGE_KEY);
        }

        static isRunning() {
            const state = this.load();
            return state && state.isActive;
        }
    }

    // ============= TẠO GIAO DIỆN =============
    function createUI() {
        // Xóa UI cũ nếu có
        const oldUI = document.getElementById('auto-crawler-ui');
        if (oldUI) oldUI.remove();

        const ui = document.createElement('div');
        ui.id = 'auto-crawler-ui';
        ui.style.cssText = `
            position: fixed;
            top: 10px;
            right: 10px;
            width: 350px;
            background: #fff;
            border: 2px solid #007bff;
            border-radius: 8px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
            z-index: 999999;
            font-family: Arial, sans-serif;
            padding: 15px;
            font-size: 12px;
        `;

        ui.innerHTML = `
            <div style="background: #007bff; color: white; margin: -15px -15px 10px -15px; padding: 10px; border-radius: 6px 6px 0 0;">
                <h3 style="margin: 0; font-size: 14px;">🔄 Auto Link Crawler v2.0</h3>
            </div>
            
            <div style="margin-bottom: 10px;">
                <label style="font-weight: bold;">📝 Danh sách link:</label>
                <textarea id="links-input" style="width: 100%; height: 100px; margin: 5px 0; padding: 5px; border: 1px solid #ccc; border-radius: 4px; font-size: 11px;" placeholder="Nhập link, mỗi dòng một link"></textarea>
            </div>

            <div style="margin-bottom: 10px; display: flex; gap: 10px; align-items: center;">
                <div>
                    <label>⏱️ Delay (giây):</label>
                    <input type="number" id="delay-input" value="3" min="2" max="30" style="width: 50px; padding: 2px;">
                </div>
                <div>
                    <label>⏳ Chờ load (giây):</label>
                    <input type="number" id="load-wait-input" value="3" min="2" max="10" style="width: 50px; padding: 2px;">
                </div>
            </div>

            <div style="margin-bottom: 10px; display: flex; gap: 5px; flex-wrap: wrap;">
                <button id="start-crawl" style="background: #28a745; color: white; border: none; padding: 8px 12px; border-radius: 4px; cursor: pointer; font-weight: bold;">▶️ Bắt đầu</button>
                <button id="stop-crawl" style="background: #dc3545; color: white; border: none; padding: 8px 12px; border-radius: 4px; cursor: pointer;">⏹️ Dừng</button>
                <button id="export-csv" style="background: #17a2b8; color: white; border: none; padding: 8px 12px; border-radius: 4px; cursor: pointer;">📥 CSV</button>
                <button id="export-json" style="background: #6c757d; color: white; border: none; padding: 8px 12px; border-radius: 4px; cursor: pointer;">📥 JSON</button>
                <button id="clear-data" style="background: #ffc107; color: black; border: none; padding: 8px 12px; border-radius: 4px; cursor: pointer;">🗑️ Xóa</button>
            </div>

            <div id="status" style="background: #f8f9fa; border: 1px solid #dee2e6; border-radius: 4px; padding: 8px; min-height: 80px; max-height: 150px; overflow-y: auto; font-size: 11px; line-height: 1.4;"></div>

            <div style="margin-top: 10px; padding: 5px; background: #e9ecef; border-radius: 4px;">
                <div style="display: flex; justify-content: space-between; font-size: 11px;">
                    <span>Đã crawl: <strong id="crawl-count">0</strong></span>
                    <span>Tổng: <strong id="total-count">0</strong></span>
                    <span>Lỗi: <strong id="error-count">0</strong></span>
                </div>
            </div>
        `;

        document.body.appendChild(ui);
        setupEventListeners();
        loadSavedData();
    }

    // ============= THIẾT LẬP SỰ KIỆN =============
    function setupEventListeners() {
        document.getElementById('start-crawl').addEventListener('click', startCrawling);
        document.getElementById('stop-crawl').addEventListener('click', stopCrawling);
        document.getElementById('export-csv').addEventListener('click', () => exportData('csv'));
        document.getElementById('export-json').addEventListener('click', () => exportData('json'));
        document.getElementById('clear-data').addEventListener('click', clearAllData);
        document.getElementById('links-input').addEventListener('input', updateTotalCount);
    }

    // ============= LOAD DỮ LIỆU ĐÃ LƯU =============
    function loadSavedData() {
        const state = CrawlerState.load();
        
        if (state) {
            // Hiển thị links đã lưu
            if (state.links && state.links.length > 0) {
                document.getElementById('links-input').value = state.links.join('\n');
            }
            
            // Hiển thị số lượng đã crawl
            if (state.crawledData) {
                document.getElementById('crawl-count').textContent = state.crawledData.length;
            }
            
            if (state.errorCount) {
                document.getElementById('error-count').textContent = state.errorCount;
            }
            
            updateTotalCount();
            
            // Nếu đang trong quá trình crawl
            if (state.isActive) {
                updateStatus('🔄 Tiếp tục crawl...', 'info');
                continueAutoCrawl();
            } else if (state.crawledData && state.crawledData.length > 0) {
                updateStatus(`✅ Đã có ${state.crawledData.length} sản phẩm đã crawl`, 'success');
            }
        }
    }

    // ============= BẮT ĐẦU CRAWL =============
    function startCrawling() {
        const linksText = document.getElementById('links-input').value.trim();
        if (!linksText) {
            updateStatus('❌ Vui lòng nhập danh sách link!', 'error');
            return;
        }

        const links = linksText.split('\n').filter(l => l.trim());
        if (links.length === 0) {
            updateStatus('❌ Không có link hợp lệ!', 'error');
            return;
        }

        const delay = parseInt(document.getElementById('delay-input').value) * 1000;
        const loadWait = parseInt(document.getElementById('load-wait-input').value) * 1000;

        // Khởi tạo state mới
        const state = {
            isActive: true,
            links: links,
            currentIndex: 0,
            crawledData: [],
            errorCount: 0,
            delay: delay,
            loadWait: loadWait,
            startTime: new Date().toISOString()
        };

        CrawlerState.save(state);
        updateStatus(`🚀 Bắt đầu crawl ${links.length} links...`, 'info');
        
        // Chuyển đến link đầu tiên
        setTimeout(() => {
            window.location.href = links[0];
        }, 500);
    }

    // ============= TIẾP TỤC CRAWL TỰ ĐỘNG =============
    function continueAutoCrawl() {
        const state = CrawlerState.load();
        
        if (!state || !state.isActive) {
            return;
        }

        const currentUrl = window.location.href;
        const expectedUrl = state.links[state.currentIndex];

        // Kiểm tra xem đã load đúng trang chưa
        if (!currentUrl.includes(expectedUrl.split('?')[0].split('#')[0])) {
            updateStatus('⏳ Đang chờ trang load...', 'info');
            return;
        }

        updateStatus(`📄 Đang crawl trang ${state.currentIndex + 1}/${state.links.length}...`, 'info');

        // Chờ trang load hoàn toàn
        setTimeout(() => {
            crawlCurrentPage(state);
        }, state.loadWait || 3000);
    }

    // ============= CRAWL TRANG HIỆN TẠI =============
    function crawlCurrentPage(state) {
        try {
            const data = extractDataFromPage(state.links[state.currentIndex]);
            state.crawledData.push(data);
            
            updateStatus(`✅ Crawl thành công: ${data.title.substring(0, 50)}...`, 'success');
            document.getElementById('crawl-count').textContent = state.crawledData.length;

            // Chuyển sang link tiếp theo
            state.currentIndex++;
            
            if (state.currentIndex < state.links.length) {
                CrawlerState.save(state);
                updateStatus(`⏳ Chờ ${state.delay/1000}s trước khi crawl tiếp...`, 'info');
                
                setTimeout(() => {
                    window.location.href = state.links[state.currentIndex];
                }, state.delay);
            } else {
                // Hoàn thành
                state.isActive = false;
                CrawlerState.save(state);
                updateStatus(`🎉 HOÀN THÀNH! Đã crawl ${state.crawledData.length} sản phẩm`, 'success');
            }

        } catch (error) {
            state.errorCount = (state.errorCount || 0) + 1;
            document.getElementById('error-count').textContent = state.errorCount;
            updateStatus(`❌ Lỗi: ${error.message}`, 'error');
            
            // Vẫn tiếp tục với link tiếp theo
            state.currentIndex++;
            if (state.currentIndex < state.links.length) {
                CrawlerState.save(state);
                setTimeout(() => {
                    window.location.href = state.links[state.currentIndex];
                }, state.delay);
            } else {
                state.isActive = false;
                CrawlerState.save(state);
            }
        }
    }

    // ============= LẤY DỮ LIỆU TỪ TRANG =============
    function extractDataFromPage(url) {
        const data = {
            url: url,
            timestamp: new Date().toISOString(),
            title: '',
            price: '',
            originalPrice: '',
            rating: '',
            sold: '',
            shopName: '',
            description: '',
            images: []
        };

        try {
            const domain = new URL(url).hostname;
            
            if (domain.includes('shopee')) {
                const sel = CONFIG.SELECTORS.shopee;
                
                data.title = getTextContent(sel.productName) || document.title;
                data.price = getTextContent(sel.price);
                data.originalPrice = getTextContent(sel.originalPrice);
                data.rating = getTextContent(sel.rating);
                data.sold = getTextContent(sel.sold);
                data.shopName = getTextContent(sel.shopName);
                data.description = getTextContent(sel.description);
                data.images = getImageUrls(sel.images);
            } else {
                // Crawl chung
                data.title = document.title;
                data.description = document.querySelector('meta[name="description"]')?.content || '';
                data.images = getImageUrls('img[src]');
            }

        } catch (error) {
            console.error('Lỗi extract data:', error);
        }

        return data;
    }

    // ============= HÀM HỖ TRỢ =============
    function getTextContent(selector) {
        try {
            const element = document.querySelector(selector);
            return element ? element.textContent.trim() : '';
        } catch {
            return '';
        }
    }

    function getImageUrls(selector) {
        try {
            const images = document.querySelectorAll(selector);
            return Array.from(images)
                .map(img => img.src)
                .filter(src => src && src.startsWith('http'))
                .slice(0, 5); // Giới hạn 5 ảnh
        } catch {
            return [];
        }
    }

    function updateTotalCount() {
        const links = document.getElementById('links-input').value.trim().split('\n').filter(l => l.trim());
        document.getElementById('total-count').textContent = links.length;
    }

    function updateStatus(message, type = 'info') {
        const status = document.getElementById('status');
        const time = new Date().toLocaleTimeString();
        const icon = type === 'success' ? '✅' : type === 'error' ? '❌' : type === 'warning' ? '⚠️' : 'ℹ️';
        
        const msg = document.createElement('div');
        msg.innerHTML = `<span style="color: #666;">[${time}]</span> ${icon} ${message}`;
        status.appendChild(msg);
        status.scrollTop = status.scrollHeight;
    }

    // ============= DỪNG CRAWL =============
    function stopCrawling() {
        const state = CrawlerState.load();
        if (state) {
            state.isActive = false;
            CrawlerState.save(state);
            updateStatus('⏹️ Đã dừng crawl', 'warning');
        }
    }

    // ============= XÓA DỮ LIỆU =============
    function clearAllData() {
        if (confirm('Xóa tất cả dữ liệu đã crawl?')) {
            CrawlerState.clear();
            document.getElementById('crawl-count').textContent = '0';
            document.getElementById('error-count').textContent = '0';
            document.getElementById('status').innerHTML = '';
            updateStatus('🗑️ Đã xóa tất cả dữ liệu', 'info');
        }
    }

    // ============= XUẤT DỮ LIỆU =============
    function exportData(format) {
        const state = CrawlerState.load();
        if (!state || !state.crawledData || state.crawledData.length === 0) {
            updateStatus('❌ Không có dữ liệu để xuất!', 'error');
            return;
        }

        try {
            let content, filename, mimeType;

            if (format === 'csv') {
                content = createCSV(state.crawledData);
                filename = `shopee_products_${Date.now()}.csv`;
                mimeType = 'text/csv;charset=utf-8;';
            } else {
                content = JSON.stringify(state.crawledData, null, 2);
                filename = `shopee_products_${Date.now()}.json`;
                mimeType = 'application/json;charset=utf-8;';
            }

            const blob = new Blob(['\ufeff' + content], { type: mimeType });
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = filename;
            link.click();

            updateStatus(`📥 Đã xuất ${state.crawledData.length} sản phẩm (${format.toUpperCase()})`, 'success');
        } catch (error) {
            updateStatus(`❌ Lỗi xuất file: ${error.message}`, 'error');
        }
    }

    function createCSV(data) {
        const headers = ['URL', 'Timestamp', 'Title', 'Price', 'Original Price', 'Rating', 'Sold', 'Shop Name', 'Description', 'Images'];
        const rows = [headers];

        data.forEach(item => {
            rows.push([
                item.url || '',
                item.timestamp || '',
                (item.title || '').replace(/"/g, '""'),
                item.price || '',
                item.originalPrice || '',
                item.rating || '',
                item.sold || '',
                item.shopName || '',
                (item.description || '').substring(0, 200).replace(/"/g, '""'),
                (item.images || []).join(' | ')
            ]);
        });

        return rows.map(row => row.map(field => `"${field}"`).join(',')).join('\n');
    }

    // ============= KHỞI TẠO =============
    function init() {
        // Đợi DOM load
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => {
                setTimeout(createUI, 1000);
            });
        } else {
            setTimeout(createUI, 1000);
        }

        console.log('✅ Auto Link Crawler v2.0 loaded!');
    }

    init();

})();