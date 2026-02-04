// ==UserScript==
// @name         Shopee Review Crawler - DOM One-Click (Max 1000, Date Range, BOM CSV/TXT, Media, Buyer Rating, Usage, Seller Reply) + Star Filters + Loader v4.6
// @namespace    http://tampermonkey.net/
// @version      4.6
// @description  DOM-only. One click chạy ngay. Lọc theo sao (multi-select), chạy lần lượt từng tab sao. Loader hiển thị khi chạy và tự ẩn khi xong. Crawl newest->oldest, date range optional, CSV/TXT UTF-8 BOM, link media xuống dòng, tên file NEWEST--OLDEST + stars. Thêm trường Công dụng và Phản hồi Người bán. Hoạt động trên product page & buyer rating page.
// @match        https://shopee.vn/*
// @grant        none
// ==/UserScript==

(function () {
  'use strict';

  /*************** CONFIG ***************/
  const UI_ID       = 'shpOneClickUI';
  const STATE_KEY   = 'shp_oneclick_state_v46';
  const VERBOSE     = false;

  let MAX_LIMIT     = 1000;   // tối đa mỗi lần chạy (mỗi tab sao)
  let EXPORT_FORMAT = 'csv';  // csv | txt
  let INCLUDE_MEDIA = true;   // xuất link ảnh/video

  // State bền qua trang/reload
  let state = loadState() || {
    running: false,
    slug: '',
    partNo: 1,
    totalExported: 0,
    startDateISO: null,
    endDateISO: null,
    cursorEndISO: null,
    starSelection: { all: true, s5: false, s4: false, s3: false, s2: false, s1: false }
  };

  // Trong phiên
  let collected = [];
  let seenIds = new Set();

  const UTF8_BOM = '\uFEFF';
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));

  /*************** HELPERS ***************/
  const reviewRoot = () =>
    document.querySelector('.shopee-product-comment-list') ||
    document.querySelector('.product-ratings__list') ||
    document.querySelector('.product-ratings') ||
    document;

  const norm = (s) => (s||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');

  function parseShopeeDate(dateStr) {
    if (!dateStr) return null;
    try {
      const s = dateStr.trim();
      if (/^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}$/.test(s)) return new Date(s.replace(' ','T') + ':00');
      if (/^\d{1,2}\/\d{1,2}\/\d{4}$/.test(s)) {
        const [d,m,y] = s.split('/').map(n=>parseInt(n,10));
        return new Date(y, m-1, d);
      }
      const vn = s.match(/(\d{1,2})\s*Th(\d{1,2})\s*(\d{4})/i);
      if (vn) return new Date(parseInt(vn[3],10), parseInt(vn[2],10)-1, parseInt(vn[1],10));
      const direct = new Date(s);
      if (!isNaN(direct.getTime())) return direct;
    } catch {}
    return null;
  }

  function toCRLF(s) { return s.replace(/\r?\n/g, '\r\n'); }
  function escapeCSV(text) {
    if (text == null) return '';
    text = text.toString();
    if (/[",\n]/.test(text)) text = '"' + text.replace(/"/g, '""') + '"';
    return text;
  }
  function pad2(n){return String(n).padStart(2,'0');}
  function fmtStamp(dt){
    const d = new Date(dt);
    return `${d.getFullYear()}-${pad2(d.getMonth()+1)}-${pad2(d.getDate())}_${pad2(d.getHours())}${pad2(d.getMinutes())}`;
  }

  function getSlug() {
    const path = location.pathname.replace(/^\//,'').replace(/\/+/g,'_');
    const qsShop = new URLSearchParams(location.search).get('shop_id');
    const title = document.title || 'shopee';
    const cleanTitle = title.toLowerCase()
      .replace(/[^a-z0-9\u00C0-\u1EF9]+/gi,'-')
      .replace(/-+/g,'-').replace(/^-|-$/g,'');
    const part = qsShop ? `shop_${qsShop}` : (path || 'page');
    return `${part}-${cleanTitle}`.slice(0,120);
  }

  function downloadBlob(content, filename) {
    const mime = filename.endsWith('.csv') ? 'text/csv;charset=utf-8' : 'text/plain;charset=utf-8';
    const blob = new Blob([content], { type: mime });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function exportCSV(rows) {
    const headers = [
      'Trang','Tên khách hàng','Sao','Ngày','Tên sản phẩm','Phân loại',
      'Nội dung','Công dụng','Phản hồi Người bán','Số ảnh','Số video','Link ảnh','Link video'
    ];
    let csv = headers.join(',') + '\n';
    rows.forEach(r => {
      const row = [
        r.page,
        escapeCSV(r.username),
        r.rating,
        escapeCSV(r.date),
        escapeCSV(r.productName || ''),
        escapeCSV(r.variant || ''),
        escapeCSV(r.content),
        escapeCSV(r.usage || ''),
        escapeCSV(r.sellerReply || ''),
        r.images.length,
        r.videos.length,
        escapeCSV(r.images.join('\n')),
        escapeCSV(r.videos.join('\n'))
      ];
      csv += row.join(',') + '\n';
    });
    return UTF8_BOM + toCRLF(csv);
  }

  function exportTXT(rows) {
    let out = `SHOPEE REVIEWS EXPORT
Time: ${new Date().toLocaleString('vi-VN')}
URL: ${location.href}
Part: ${state.partNo}
Count: ${rows.length}
${'='.repeat(72)}\n\n`;
    rows.forEach((r, i) => {
      out += `#${i+1}
Trang: ${r.page}
Tên khách hàng: ${r.username}
Sao: ${'★'.repeat(r.rating)} (${r.rating}/5)
Ngày: ${r.date}
Tên sản phẩm: ${r.productName || '—'}
Phân loại: ${r.variant || '—'}
Nội dung:
${r.content || '[Trống]'}
`;
      if (r.usage) out += `Công dụng: ${r.usage}\n`;
      if (r.sellerReply) out += `Phản hồi Người bán:\n${r.sellerReply}\n`;

      if (INCLUDE_MEDIA) {
        if (r.images.length) out += `ẢNH (${r.images.length}):\n${r.images.map((u,idx)=>`  ${idx+1}. ${u}`).join('\n')}\n`;
        if (r.videos.length) out += `VIDEO (${r.videos.length}):\n${r.videos.map((u,idx)=>`  ${idx+1}. ${u}`).join('\n')}\n`;
      }
      out += `${'-'.repeat(60)}\n\n`;
    });
    return UTF8_BOM + toCRLF(out);
  }

  // Tên file theo khoảng NEWEST--OLDEST + stars
  function fileName(rows, starLabel) {
    const times = rows.map(r => r.dt.getTime());
    const newestDt = new Date(Math.max(...times));
    const oldestDt = new Date(Math.min(...times));
    const fromStr = fmtStamp(newestDt);
    const toStr   = fmtStamp(oldestDt);
    const part    = String(state.partNo).padStart(2,'0');
    const starsTag= starLabel ? `stars-${starLabel}` : 'stars-ALL';
    return `shopee_${fromStr}--${toStr}_${starsTag}_part${part}_count${String(rows.length).padStart(4,'0')}.${EXPORT_FORMAT}`;
  }

  function savePart(rows, starLabel) {
    if (!rows.length) return;
    const name = fileName(rows, starLabel);
    const payload = (EXPORT_FORMAT === 'csv') ? exportCSV(rows) : exportTXT(rows);
    downloadBlob(payload, name);

    state.totalExported += rows.length;
    state.partNo += 1;

    // Dịch cursor về 1 giây trước review cũ nhất của lô này
    const oldest = rows.reduce((min, r) => r.dt < min ? r.dt : min, rows[0].dt);
    const nextCursor = new Date(oldest.getTime() - 1000);
    state.cursorEndISO = nextCursor.toISOString();

    saveState(state);
  }

  function loadState() { try { return JSON.parse(localStorage.getItem(STATE_KEY)); } catch { return null; } }
  function saveState(s) { localStorage.setItem(STATE_KEY, JSON.stringify(s)); }
  function clearState() { localStorage.removeItem(STATE_KEY); }

  /*************** PAGINATION ***************/
  function getCurrentPage() {
    const active = document.querySelector('[aria-current="page"]');
    if (active && /^\d+$/.test((active.textContent||'').trim())) return parseInt(active.textContent.trim(),10);
    const btn = document.querySelector('.shopee-button-solid--primary');
    const t = btn?.textContent?.trim();
    if (/^\d+$/.test(t || '')) return parseInt(t, 10);
    return 1;
  }

  function hasNextPage() {
    const nextButton =
      document.querySelector('.shopee-icon-button--right') ||
      document.querySelector('[aria-label*="Next"], [aria-label*="Tiếp"]') ||
      Array.from(document.querySelectorAll('button, a')).find(b => /^(next|ti?p)$/i.test(norm(b.textContent)));
    if (!nextButton) return false;
    if (nextButton.disabled) return false;
    const cls = nextButton.classList || { contains(){return false;} };
    if (cls.contains('shopee-button-outline--disabled') || cls.contains('shopee-icon-button--disabled')) return false;
    return true;
  }

  async function waitForReviewListChange(prevFirstId, timeoutMs = 2200) {
    return new Promise((resolve) => {
      const list = reviewRoot();
      let done = false;
      const timer = setTimeout(() => { if (!done) { done = true; obs.disconnect(); resolve(false); } }, timeoutMs);
      const obs = new MutationObserver(() => {
        const first = list.querySelector('[data-cmtid], .q2b7Oq');
        const nowId = first?.getAttribute('data-cmtid') || '';
        if (nowId && nowId !== prevFirstId) {
          if (!done) { done = true; clearTimeout(timer); obs.disconnect(); resolve(true); }
        }
      });
      obs.observe(list, { childList: true, subtree: true });
    });
  }

  async function clickNextPage() {
    const nextBtn =
      document.querySelector('.shopee-icon-button--right') ||
      document.querySelector('[aria-label*="Next"], [aria-label*="Tiếp"]') ||
      Array.from(document.querySelectorAll('button, a')).find(b => /^(next|ti?p)$/i.test(norm(b.textContent)));
    if (!nextBtn || !hasNextPage()) return false;
    const first = reviewRoot().querySelector('[data-cmtid], .q2b7Oq');
    const prevId = first?.getAttribute('data-cmtid') || '';
    nextBtn.click();
    const ok = await waitForReviewListChange(prevId, 2400);
    if (!ok) await sleep(250);
    return true;
  }

  async function goToFirstPage() {
    const listRoot = reviewRoot();
    const btn1 = Array.from(document.querySelectorAll('.shopee-button-no-outline, .shopee-button-solid--primary, [aria-current="page"], button, a'))
      .find(b => /^\s*1\s*$/.test((b.textContent || '').trim()));
    if (btn1 && !btn1.classList?.contains?.('shopee-button-solid--primary')) {
      const first = listRoot.querySelector('[data-cmtid], .q2b7Oq');
      const prevId = first?.getAttribute('data-cmtid') || '';
      btn1.click();
      await waitForReviewListChange(prevId, 2000);
      return;
    }
    let tries = 0;
    while (tries++ < 10) {
      const left =
        document.querySelector('.shopee-icon-button--left') ||
        document.querySelector('[aria-label*="Previous"], [aria-label*="Trước"]');
      if (!left || left.classList?.contains?.('shopee-icon-button--disabled')) break;
      const first = listRoot.querySelector('[data-cmtid], .q2b7Oq');
      const prevId = first?.getAttribute('data-cmtid') || '';
      left.click();
      await waitForReviewListChange(prevId, 1200);
    }
  }

  // ===== Star filter handling =====
  function getFilterContainer() {
    return (
      document.querySelector('.product-rating-overview__filters') ||
      document.querySelector('.product-rating-overviewfilters') || // biến thể bạn gửi
      document.querySelector('[class*="product-rating-overview"][class*="filter"]') ||
      document
    );
  }

  function findStarTabs() {
    const cont = getFilterContainer();
    const items = Array.from(cont.querySelectorAll(
      '.product-rating-overview__filter, .product-rating-overviewfilter, [class*="rating-overview"][class*="filter"] > * , [class*="filter"] > *'
    ));
    const map = { all: null, s5: null, s4: null, s3: null, s2: null, s1: null };
    items.forEach(el => {
      const t = norm(el.textContent);
      if (!t) return;
      if (t.includes('tat ca') || t.includes('tất cả') || /^all$/.test(t)) map.all = el;
      else if (t.startsWith('5 sao')) map.s5 = el;
      else if (t.startsWith('4 sao')) map.s4 = el;
      else if (t.startsWith('3 sao')) map.s3 = el;
      else if (t.startsWith('2 sao')) map.s2 = el;
      else if (t.startsWith('1 sao')) map.s1 = el;
    });
    return map;
  }

  async function ensureStarTab(key) {
    // key: 'all' | 's5' | 's4' | 's3' | 's2' | 's1'
    const tabs = findStarTabs();
    const target = tabs[key] || tabs.all;
    if (!target) return;

    // Nếu đã active thì thôi
    const isActive = target.classList.contains('product-rating-overview__filter--active') ||
                     target.classList.contains('product-rating-overviewfilter--active') ||
                     target.getAttribute('aria-selected') === 'true';
    if (isActive) return;

    const first = reviewRoot().querySelector('[data-cmtid], .q2b7Oq');
    const prevId = first?.getAttribute('data-cmtid') || '';
    target.click();
    await waitForReviewListChange(prevId, 2200);
  }

  /*************** EXTRACT ***************/
  function getMedia(box) {
    if (!INCLUDE_MEDIA) return { images: [], videos: [] };
    const media = { images: [], videos: [] };
    try {
      const wrap = box.querySelector('.rating-media-list, .ZBCPg1, [class*="rating-media"]');
      if (!wrap) return media;
      wrap.querySelectorAll('video, [data-testid*="video"]').forEach(v => {
        const src = v.getAttribute('src') || v.querySelector('source')?.getAttribute('src');
        if (src) media.videos.push(src);
      });
      wrap.querySelectorAll('img').forEach(img => {
        let src = img.getAttribute('src') || img.getAttribute('data-src');
        if (!src) {
          const ss = img.getAttribute('srcset');
          if (ss) src = ss.split(',')[0].trim().split(' ')[0];
        }
        if (src && !/placeholder|loading/i.test(src)) media.images.push(src);
      });
      wrap.querySelectorAll('[style*="background-image"]').forEach(el => {
        const style = el.getAttribute('style') || '';
        const m = style.match(/background-image:\s*url\(['"]?(.*?)['"]?\)/i);
        if (m && m[1] && !/placeholder|loading/i.test(m[1])) media.images.push(m[1]);
      });
    } catch {}
    media.images = [...new Set(media.images)];
    media.videos = [...new Set(media.videos)];
    return media;
  }

  // Lấy thông tin "Công dụng"
  function getUsage(box) {
    try {
      if (VERBOSE) console.log('[DEBUG] Searching for usage in box:', box);

      // Phương pháp 1: Tìm trong container .meQyXP
      const meQyXPContainer = box.querySelector('.meQyXP');
      if (meQyXPContainer) {
        if (VERBOSE) console.log('[DEBUG] Found .meQyXP container:', meQyXPContainer);

        // Tìm tất cả span.K5v3lN trong container này
        const usageSpans = meQyXPContainer.querySelectorAll('span.K5v3lN');
        for (const span of usageSpans) {
          const text = span.textContent?.trim().toLowerCase() || '';
          if (VERBOSE) console.log('[DEBUG] Found span.K5v3lN:', text);

          if (text.includes('công dụng')) {
            const valueSpan = span.nextElementSibling;
            if (valueSpan) {
              const value = valueSpan.textContent?.trim() || '';
              if (VERBOSE) console.log('[DEBUG] Found usage value:', value);
              if (value) return value;
            }
          }
        }
      }

      // Phương pháp 2: Tìm trực tiếp tất cả span.K5v3lN trong box
      const allUsageSpans = box.querySelectorAll('span.K5v3lN');
      if (VERBOSE) console.log('[DEBUG] Found total span.K5v3lN:', allUsageSpans.length);

      for (const span of allUsageSpans) {
        const text = span.textContent?.trim().toLowerCase() || '';
        if (VERBOSE) console.log('[DEBUG] Checking span text:', text);

        if (text.includes('công dụng')) {
          const valueSpan = span.nextElementSibling;
          if (valueSpan) {
            const value = valueSpan.textContent?.trim() || '';
            if (VERBOSE) console.log('[DEBUG] Found usage value (direct):', value);
            if (value) return value;
          }
        }
      }

      // Phương pháp 3: Tìm qua text content (dự phòng)
      const allSpans = box.querySelectorAll('span');
      for (let i = 0; i < allSpans.length - 1; i++) {
        const span = allSpans[i];
        const text = span.textContent?.trim().toLowerCase() || '';
        if (text.includes('công dụng')) {
          const nextSpan = allSpans[i + 1];
          if (nextSpan) {
            const value = nextSpan.textContent?.trim() || '';
            if (value && !value.toLowerCase().includes('công dụng')) {
              if (VERBOSE) console.log('[DEBUG] Found usage value (fallback):', value);
              return value;
            }
          }
        }
      }

      if (VERBOSE) console.log('[DEBUG] No usage found in box');
    } catch (e) {
      if (VERBOSE) console.log('[DEBUG] Error in getUsage:', e);
    }
    return '';
  }

  // Lấy phản hồi của người bán
  function getSellerReply(box) {
    try {
      // Tìm phần "phản hồi của Người Bán"
      const replyHeader = Array.from(box.querySelectorAll('.rFzVcr, [class*="reply"], [class*="response"]'))
        .find(el => norm(el.textContent).includes('phản hồi') && norm(el.textContent).includes('người bán'));

      if (replyHeader) {
        // Tìm nội dung phản hồi - thường là element tiếp theo
        const replyContent = replyHeader.nextElementSibling ||
                           replyHeader.parentElement?.querySelector('.QSiE2A, [class*="content"], [class*="text"]');
        if (replyContent) {
          return replyContent.textContent?.trim() || '';
        }
      }

      // Phương án dự phòng: tìm trực tiếp qua class QSiE2A
      const directReply = box.querySelector('.QSiE2A');
      if (directReply) {
        return directReply.textContent?.trim() || '';
      }
    } catch {}
    return '';
  }

  function shouldKeepByDate(dt) {
    const t = dt.getTime();
    if (state.endDateISO)   { const endT   = new Date(state.endDateISO).getTime();   if (t > endT)   return false; }
    if (state.cursorEndISO) { const curEndT= new Date(state.cursorEndISO).getTime(); if (t > curEndT) return false; }
    if (state.startDateISO) { const startT = new Date(state.startDateISO).getTime(); if (t < startT) return false; }
    return true;
  }

  function extractPage() {
    let boxes = Array.from(reviewRoot().querySelectorAll('.q2b7Oq, [data-cmtid]'));
    if (!boxes.length) {
      boxes = Array.from(reviewRoot().querySelectorAll('[data-testid*="comment"], [data-testid*="rating"], [class*="comment-item"], [class*="rating-item"]'));
    }
    const page = getCurrentPage();
    const result = [];

    const pickText = (root, sels) => {
      for (const sel of sels) {
        const el = root.querySelector(sel);
        const txt = el?.textContent?.trim();
        if (txt) return txt;
      }
      return '';
    };

    for (const box of boxes) {
      const id  = box.getAttribute('data-cmtid') || '';
      const usr = pickText(box, ['.InK5kS', '[data-testid*="author"]', '[class*="name"], [class*="author"], [class*="user"]']) || 'Unknown';
      let star  = 0;
      try {
        star = box.querySelectorAll('.rGdC5O svg.icon-rating-solid, svg.shopee-rating-stars__primary-star, svg.icon-rating-solid').length;
      } catch {}

      const txt  = pickText(box, ['.YNedDV', '[data-testid*="content"]', '[class*="content"], [class*="comment"], [class*="text"]']);
      const meta = pickText(box, ['.XYk98l', '[data-testid*="time"]', '[class*="time"], [class*="date"], [class*="sub"], [class*="extra"]']);

      let date = '';
      let purchasedVariant = '';
      if (meta) {
        const parts = meta.split('|').map(s => s.trim());
        date = parts[0] || '';
        purchasedVariant = parts.slice(1).join(' | ');
      }
      const nameDom = box.querySelector('.tCMGjl .EQ3yLe, [data-testid*="product-name"], [class*="product-name"]');
      const varDom  = box.querySelector('.tCMGjl .TaSogz, [data-testid*="variant"], [class*="variation"], [class*="sku"]');
      const product = (nameDom?.textContent || '').trim();
      let variant   = (varDom?.textContent || '').trim() || purchasedVariant || '';
      if (variant.toLowerCase().startsWith('phân loại hàng:')) {
        variant = variant.split(':').slice(1).join(':').trim();
      }

      const dt = parseShopeeDate(date);
      if (!dt) continue;

      const media = getMedia(box);
      const usage = getUsage(box);
      const sellerReply = getSellerReply(box);
      const key = id || `${usr}||${date}||${txt}`.toLowerCase().trim();

      result.push({
        id: key, username: usr, rating: star, content: txt, date, dt,
        productName: product, variant, usage, sellerReply,
        images: media.images, videos: media.videos, page
      });
    }
    return result;
  }

  function limitReached() {
    return collected.length >= MAX_LIMIT;
  }

  /*************** LOADER (spinner khi chạy) ***************/
  function ensureLoader() {
    let ld = document.getElementById('shpLoader');
    if (ld) return ld;
    ld = document.createElement('div');
    ld.id = 'shpLoader';
    ld.style.cssText = `
      position: fixed; right: 20px; bottom: 120px; z-index: 1000000;
      display:none; align-items: center; gap:10px;
      background: #fff; border: 2px solid #ff6b35; border-radius: 12px;
      padding: 10px 14px; box-shadow: 0 8px 24px rgba(255,107,53,.25);
      font: 12px/1.4 Arial,sans-serif; color:#333;
    `;
    ld.innerHTML = `
      <div class="shp-spinner" style="
        width:18px;height:18px;border-radius:50%;
        border:3px solid #ffd2c2;border-top-color:#ff6b35;
        animation: shpSpin 0.9s linear infinite;
      "></div>
      <div id="shpLoaderText">Đang chạy…</div>
      <style>
        @keyframes shpSpin { from{transform:rotate(0)} to{transform:rotate(360deg)} }
      </style>
    `;
    document.body.appendChild(ld);
    return ld;
  }
  function showLoader(text) {
    const ld = ensureLoader();
    const txt = ld.querySelector('#shpLoaderText');
    if (txt && text) txt.textContent = text;
    ld.style.display = 'flex';
  }
  function hideLoader() {
    const ld = ensureLoader();
    ld.style.display = 'none';
  }

  /*************** MAIN (One-Click cho 1 tab sao) ***************/
  async function runOneShotForStar(starKey, updateProgress) {
    showLoader(`Đang chạy… (tab ${starKey === 'all' ? 'Tất cả' : starKey.replace('s','') + ' sao'})`);

    // Chọn tab sao
    await ensureStarTab(starKey);

    // Scroll nhẹ để Shopee render khối đánh giá
    (document.querySelector('.product-rating-overview') ||
     document.querySelector('.product-ratings__list'))?.scrollIntoView({ behavior: 'instant', block: 'start' });
    await sleep(120);
    await goToFirstPage();

    collected = [];
    seenIds.clear();

    let emptyPageStreak = 0;

    while (state.running) {
      const list = extractPage();

      let added = 0;
      for (const r of list) {
        if (seenIds.has(r.id)) continue;
        if (!shouldKeepByDate(r.dt)) continue;
        seenIds.add(r.id);
        collected.push(r);
        added++;
        if (VERBOSE) console.log(`[ADD ${starKey}]`, r.date, r.id);
        if (limitReached()) break;
      }

      if (updateProgress) updateProgress();

      if (limitReached()) break;

      if (added === 0) emptyPageStreak++; else emptyPageStreak = 0;
      if (emptyPageStreak >= 5) break;

      if (!hasNextPage()) break;
      const moved = await clickNextPage();
      if (!moved) break;
      await sleep(100 + Math.random()*120);
    }

    // Xuất ngay cả khi chưa đủ MAX_LIMIT (nếu có bản ghi)
    if (collected.length) {
      const label = (starKey==='all') ? 'ALL' : starKey.replace('s','');
      savePart(collected.slice(), label);
      alert(`✅ Tab ${label}: lấy ${collected.length} review (tối đa ${MAX_LIMIT}).`);
    } else {
      const label = (starKey==='all') ? 'ALL' : starKey.replace('s','');
      alert(`ℹ️ Tab ${label}: không tìm thấy review phù hợp.`);
    }
  }

  /*************** UI ***************/
  function createUI() {
    if (document.getElementById(UI_ID)) return;
    const ui = document.createElement('div');
    ui.id = UI_ID;
    ui.style.cssText = `
      position:fixed; right:20px; bottom:20px; z-index:999999;
      background:#fff; border:2px solid #ff6b35; border-radius:12px;
      padding:14px; min-width:380px; font:12px/1.4 Arial,sans-serif;
      box-shadow:0 8px 24px rgba(255,107,53,.25);
    `;
    ui.innerHTML = `
      <div style="font-weight:700;margin-bottom:8px">🧠 Shopee Crawler v4.6 (DOM One-Click — Max 1000) + Star Filters + Usage + Seller Reply</div>

      <div style="display:flex;gap:8px;margin-bottom:8px;">
        <label style="display:flex;align-items:center;gap:6px">
          <span>Max</span>
          <input id="maxInp" type="number" min="100" max="1000" value="${MAX_LIMIT}" style="width:80px;padding:4px;border:1px solid #ddd;border-radius:6px">
        </label>
        <label style="display:flex;align-items:center;gap:6px">
          <span>Media</span>
          <input id="mediaCbx" type="checkbox" ${INCLUDE_MEDIA?'checked':''}>
        </label>
        <select id="fmtSel" style="padding:6px;border:1px solid #ddd;border-radius:6px">
          <option value="csv" ${EXPORT_FORMAT==='csv'?'selected':''}>CSV</option>
          <option value="txt" ${EXPORT_FORMAT==='txt'?'selected':''}>TXT</option>
        </select>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
        <label style="display:flex;flex-direction:column;gap:4px">
          <span>Newest (bắt đầu, <=)</span>
          <input id="endDateInp" type="date" style="padding:4px;border:1px solid #ddd;border-radius:6px">
        </label>
        <label style="display:flex;flex-direction:column;gap:4px">
          <span>Oldest (kết thúc, >=)</span>
          <input id="startDateInp" type="date" style="padding:4px;border:1px solid #ddd;border-radius:6px">
        </label>
      </div>

      <div style="margin-bottom:8px;">
        <div style="font-weight:700;margin-bottom:4px">Bộ lọc sao:</div>
        <div id="starGroup" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
          <label><input type="checkbox" id="starAll"> Tất cả</label>
          <label><input type="checkbox" id="star5"> 5 sao</label>
          <label><input type="checkbox" id="star4"> 4 sao</label>
          <label><input type="checkbox" id="star3"> 3 sao</label>
          <label><input type="checkbox" id="star2"> 2 sao</label>
          <label><input type="checkbox" id="star1"> 1 sao</label>
        </div>
        <div style="color:#666;font-size:11px;margin-top:4px;">Chọn "Tất cả" hoặc chọn nhiều sao (ví dụ 5+4+3). Nếu chọn sao khác, "Tất cả" sẽ tự bỏ.</div>
      </div>

      <div style="display:flex;gap:8px;margin-bottom:8px;">
        <button id="startBtn" style="flex:1;padding:10px;background:#ff6b35;color:#fff;border:none;border-radius:8px;font-weight:700;cursor:pointer">🚀 BẮT ĐẦU</button>
        <button id="stopBtn" style="padding:10px;background:#9e9e9e;color:#fff;border:none;border-radius:8px;cursor:pointer">⏹ Dừng</button>
        <button id="clearBtn" title="Xoá start/end/cursor" style="padding:10px;background:#795548;color:#fff;border:none;border-radius:8px;cursor:pointer">🧹 Xoá bộ lọc/ngày</button>
      </div>

      <div id="progressBox" style="margin-top:8px;background:#eee;border-radius:4px;height:8px;">
        <div id="progressBar" style="width:0%;height:100%;background:#ff6b35;transition:width 0.25s;"></div>
      </div>
      <div id="stBox" style="margin-top:4px;color:#444;font-size:11px;text-align:center;" aria-live="polite">0 / ${MAX_LIMIT} (đã xuất: ${state.totalExported}, part: ${state.partNo})</div>
    `;
    document.body.appendChild(ui);

    // Loader container
    ensureLoader();

    // Slug & reset cursorEndISO khi đổi trang
    const currentSlug = getSlug();
    if (state.slug && state.slug !== currentSlug) {
      state.cursorEndISO = null;
      state.partNo = 1;
      saveState(state);
    }
    state.slug = currentSlug;
    saveState(state);

    const stBox = document.getElementById('stBox');
    const progressBar = document.getElementById('progressBar');
    const setStatus = (s) => stBox.innerHTML = s;
    const updateProgress = () => {
      const percent = Math.min(100, (collected.length / MAX_LIMIT) * 100);
      progressBar.style.width = `${percent}%`;
      setStatus(`${collected.length} / ${MAX_LIMIT} (đã xuất: ${state.totalExported}, part: ${state.partNo})`);
    };

    // hydrate UI
    document.getElementById('maxInp').onchange = (e) => {
      MAX_LIMIT = Math.max(100, Math.min(1000, parseInt(e.target.value || '1000', 10)));
      updateProgress();
    };
    document.getElementById('mediaCbx').onchange = (e) => { INCLUDE_MEDIA = !!e.target.checked; };
    document.getElementById('fmtSel').onchange = (e) => { EXPORT_FORMAT = e.target.value; };

    if (state.startDateISO) document.getElementById('startDateInp').value = new Date(state.startDateISO).toISOString().slice(0,10);
    if (state.endDateISO)   document.getElementById('endDateInp').value   = new Date(state.endDateISO).toISOString().slice(0,10);

    document.getElementById('startDateInp').onchange = (e) => {
      state.startDateISO = e.target.value ? new Date(e.target.value).toISOString() : null;
      saveState(state);
      updateProgress();
    };
    document.getElementById('endDateInp').onchange = (e) => {
      state.endDateISO = e.target.value ? new Date(e.target.value).toISOString() : null;
      // Nếu người dùng chọn EndDate → đặt cursor = EndDate; nếu xoá EndDate → bỏ cursor luôn
      state.cursorEndISO = state.endDateISO || null;
      saveState(state);
      updateProgress();
    };

    // Stars hydrate
    const chkAll = document.getElementById('starAll');
    const chk5 = document.getElementById('star5');
    const chk4 = document.getElementById('star4');
    const chk3 = document.getElementById('star3');
    const chk2 = document.getElementById('star2');
    const chk1 = document.getElementById('star1');

    const applyStarsToUI = () => {
      chkAll.checked = state.starSelection.all;
      chk5.checked = state.starSelection.s5;
      chk4.checked = state.starSelection.s4;
      chk3.checked = state.starSelection.s3;
      chk2.checked = state.starSelection.s2;
      chk1.checked = state.starSelection.s1;
    };
    const saveStarsFromUI = () => {
      state.starSelection = {
        all: chkAll.checked,
        s5: chk5.checked,
        s4: chk4.checked,
        s3: chk3.checked,
        s2: chk2.checked,
        s1: chk1.checked
      };
      saveState(state);
    };
    const uncheckAllIfOthers = () => {
      if (chk5.checked || chk4.checked || chk3.checked || chk2.checked || chk1.checked) {
        chkAll.checked = false;
      }
    };
    const clearOthersIfAll = () => {
      if (chkAll.checked) {
        chk5.checked = chk4.checked = chk3.checked = chk2.checked = chk1.checked = false;
      }
    };

    applyStarsToUI();

    chkAll.addEventListener('change', () => { clearOthersIfAll(); saveStarsFromUI(); });
    [chk5, chk4, chk3, chk2, chk1].forEach(chk => {
      chk.addEventListener('change', () => { uncheckAllIfOthers(); saveStarsFromUI(); });
    });

    document.getElementById('clearBtn').onclick = () => {
      state.startDateISO = null;
      state.endDateISO = null;
      state.cursorEndISO = null;
      document.getElementById('startDateInp').value = '';
      document.getElementById('endDateInp').value = '';
      // reset star -> All
      state.starSelection = { all: true, s5: false, s4: false, s3: false, s2: false, s1: false };
      applyStarsToUI();
      saveState(state);
      setStatus(`✅ Đã xoá start/end/cursor & đặt lại sao = Tất cả. Lần chạy tới sẽ lấy full.`);
    };

    // ONE-CLICK (chạy lần lượt các sao đã chọn)
    document.getElementById('startBtn').onclick = async () => {
      if (state.running) { alert('Crawler đang chạy.'); return; }
      // Nếu KHÔNG có EndDate thì không áp trần: bỏ cursor để tránh loại nhầm review mới
      if (!state.endDateISO) state.cursorEndISO = null;

      // Tập sao cần chạy
      const sel = state.starSelection;
      let queue = [];
      if (sel.all || (!sel.s5 && !sel.s4 && !sel.s3 && !sel.s2 && !sel.s1)) {
        queue = ['all'];
      } else {
        if (sel.s5) queue.push('s5');
        if (sel.s4) queue.push('s4');
        if (sel.s3) queue.push('s3');
        if (sel.s2) queue.push('s2');
        if (sel.s1) queue.push('s1');
      }

      // Bật loader ngay khi bắt đầu
      state.running = true;
      saveState(state);
      showLoader('Đang chạy…');

      for (const starKey of queue) {
        if (!state.running) break; // nếu người dùng bấm Dừng
        // Mỗi tab sao nên reset cursor (để lấy đúng newest của tab đó) nếu EndDate không đặt
        if (!state.endDateISO) state.cursorEndISO = null;
        saveState(state);

        // reset tiến độ thanh bar
        collected = [];
        updateProgress();

        await runOneShotForStar(starKey, updateProgress);
      }

      // Kết thúc: tắt running & ẩn loader
      state.running = false;
      saveState(state);
      hideLoader();
      updateProgress();
    };

    document.getElementById('stopBtn').onclick = () => {
      state.running = false;
      saveState(state);
      hideLoader();
      setStatus(`Đã dừng. Đã xuất: ${state.totalExported} | part kế: ${state.partNo}`);
    };
  }

  // init
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { createUI(); ensureLoader(); });
  } else {
    createUI();
    ensureLoader();
  }
})();