// ==UserScript==
// @name         Shopee Product Data Crawler - Fixed
// @namespace    http://tampermonkey.net/
// @version      1.1
// @description  Crawl product data from Shopee search results with filters
// @author       donglam1824
// @match        https://shopee.vn/*
// @grant        none
// @run-at       document-end
// ==/UserScript==

(function () {
  "use strict";

  console.log("🛍️ [Shopee Crawler] Script loaded successfully!");

  /*************** CONFIG ***************/
  const UI_ID = "shpProductCrawlerUI";
  const STATE_KEY = "shp_product_crawler_state_v1";
  const VERBOSE = true;

  let MAX_LIMIT = 1000;
  let EXPORT_FORMAT = "csv";
  let AUTO_SCROLL = true;

  let state = loadState() || {
    running: false,
    slug: "",
    partNo: 1,
    totalExported: 0,
    pagesCrawled: 0,
    maxPages: 10,
  };

  let collected = [];
  let seenIds = new Set();

  const UTF8_BOM = "\uFEFF";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  /*************** HELPERS ***************/
  function escapeCSV(text) {
    if (text == null) return "";
    text = text.toString();
    if (/[",\n]/.test(text)) text = '"' + text.replace(/"/g, '""') + '"';
    return text;
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function fmtStamp(dt) {
    const d = new Date(dt);
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(
      d.getDate()
    )}_${pad2(d.getHours())}${pad2(d.getMinutes())}`;
  }

  function getSlug() {
    const path = location.pathname.replace(/^\//, "").replace(/\/+/g, "_");
    const searchParams = new URLSearchParams(location.search);
    const price = `${searchParams.get("minPrice") || "0"}-${
      searchParams.get("maxPrice") || "max"
    }`;
    const page = searchParams.get("page") || "0";
    return `shopee_${path}_${price}_p${page}`.slice(0, 100);
  }

  function downloadBlob(content, filename) {
    const mime = filename.endsWith(".csv")
      ? "text/csv;charset=utf-8"
      : "text/plain;charset=utf-8";
    const blob = new Blob([content], { type: mime });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function exportCSV(products) {
    const headers = [
      "ID",
      "Shop ID",
      "Tên sản phẩm",
      "Giá",
      "Giá gốc",
      "Đã bán",
      "Số sao",
      "Địa điểm",
      "Link sản phẩm",
      "Link hình ảnh",
      "Shop Mall",
    ];
    let csv = headers.join(",") + "\n";

    products.forEach((p) => {
      const row = [
        escapeCSV(p.id),
        escapeCSV(p.shopId),
        escapeCSV(p.name),
        p.price,
        p.originalPrice,
        p.sold,
        p.rating,
        escapeCSV(p.location),
        escapeCSV(p.productUrl),
        escapeCSV(p.imageUrl),
        p.isMall ? "Có" : "Không",
      ];
      csv += row.join(",") + "\n";
    });

    return UTF8_BOM + csv.replace(/\n/g, "\r\n");
  }

  function exportTXT(products) {
    let out = `SHOPEE PRODUCTS EXPORT
Time: ${new Date().toLocaleString("vi-VN")}
URL: ${location.href}
Part: ${state.partNo}
Count: ${products.length}
${"=".repeat(72)}\n\n`;

    products.forEach((p, i) => {
      out += `#${i + 1}
ID: ${p.id}
Shop ID: ${p.shopId}
Tên: ${p.name}
Giá gốc: ${p.originalPrice.toLocaleString("vi-VN")}đ
Giá bán: ${p.price.toLocaleString("vi-VN")}đ
Đã bán: ${p.sold.toLocaleString("vi-VN")}
Đánh giá: ${p.reviewCount} (${p.rating}/5 sao)
Địa điểm: ${p.location}
Link: ${p.productUrl}
Hình ảnh: ${p.imageUrl}
Shop Mall: ${p.isMall}
${"-".repeat(60)}\n\n`;
    });

    return UTF8_BOM + out.replace(/\n/g, "\r\n");
  }

  function fileName(products) {
    const now = new Date();
    const dateStr = fmtStamp(now);
    const part = String(state.partNo).padStart(2, "0");
    return `shopee_products_${dateStr}_part${part}_${products.length}items.${EXPORT_FORMAT}`;
  }

  function savePart(products) {
    if (!products.length) return;
    // const name = fileName(products);
    // const payload =
    //   EXPORT_FORMAT === "csv" ? exportCSV(products) : exportTXT(products);
    // downloadBlob(payload, name);

    state.totalExported += products.length;
    state.partNo += 1;
    saveState(state);
  }

  function saveFile(products) {
    if (!products.length) return;
    const name = fileName(products);
    const payload =
      EXPORT_FORMAT === "csv" ? exportCSV(products) : exportTXT(products);
    downloadBlob(payload, name);
  }

  function loadState() {
    try {
      return JSON.parse(localStorage.getItem(STATE_KEY));
    } catch {
      return null;
    }
  }

  function saveState(s) {
    localStorage.setItem(STATE_KEY, JSON.stringify(s));
  }

  function clearState() {
    localStorage.removeItem(STATE_KEY);
  }

  /*************** PAGINATION ***************/
  function getCurrentPage() {
    const url = new URL(window.location.href);
    const page = url.searchParams.get("page");
    return page ? parseInt(page) : 0;
  }

  function hasNextPage() {
    const nextButtons = document.querySelectorAll(".shopee-icon-button--right");
    if (nextButtons.length === 0) return false;
    const lastButton = nextButtons[nextButtons.length - 1];
    return (
      !lastButton.disabled &&
      !lastButton.classList.contains("shopee-button-outline--disabled") &&
      !lastButton.classList.contains("shopee-icon-button--disabled")
    );
  }

  function goToNextPage() {
    // Tìm phần tử SVG của nút mũi tên phải
    const nextSvg = document.querySelector(
      "svg.shopee-svg-icon.icon-arrow-right"
    );
    if (!nextSvg) {
      console.warn("⚠️ Không tìm thấy nút chuyển trang (mũi tên phải)!");
      return false;
    }

    // Tìm phần tử nút cha của SVG (thường là <button> hoặc <a>)
    const nextBtn = nextSvg.closest("button, a, div");
    if (!nextBtn) {
      console.warn("⚠️ Không tìm thấy phần tử bao quanh nút kế tiếp!");
      return false;
    }

    // Kiểm tra nếu bị vô hiệu hóa (disabled)
    if (
      nextBtn.classList.contains("disabled") ||
      nextBtn.getAttribute("aria-disabled") === "true"
    ) {
      console.log("✅ Hết trang hoặc nút kế tiếp bị vô hiệu.");
      return false;
    }

    console.log("➡️ Đang chuyển sang trang kế tiếp bằng click()");
    nextBtn.click(); // ✅ Giả lập bấm nút
    return true;
  }

  /*************** EXTRACTION ***************/
  function extractProducts() {
    const productItems = document.querySelectorAll('[data-sqe="item"]');
    if (!productItems.length) {
      console.log("⚠️ No product items found");
      return [];
    }

    console.log(`📦 Found ${productItems.length} product items`);

    const result = [];
    const currentPage = getCurrentPage();

    productItems.forEach((item, idx) => {
      try {
        if (VERBOSE) {
          console.debug(`[extract] processing item #${idx}`);
        }

        const itemLink = item.querySelector("a[href]");
        if (!itemLink) {
          console.warn(`[extract][${idx}] no <a[href]> found - skipping. snippet: ${String(item.innerText || '').slice(0,120)}`);
          return;
        }

        const href = itemLink?.getAttribute("href") || "";
        const idMatch = href.match(/i\.(\d+)\.(\d+)/);
        const id = idMatch
          ? `${idMatch[1]}_${idMatch[2]}`
          : `unknown_${Date.now()}_${idx}`;

        const shopId = id.split("_")[0];

        if (seenIds.has(id)) {
          if (VERBOSE) console.debug(`[extract][${idx}] already seen id=${id} - skip`);
          return;
        }
        seenIds.add(id);

        const productUrl = href.startsWith("http")
          ? href
          : `https://shopee.vn${href}`;

        // Lấy tên sản phẩm - từ div có class line-clamp-2
        const name =
          item.querySelector(".line-clamp-2")?.innerText?.trim() || "N/A";

        // Lấy giá - từ span truncate text-base/5
        let price = 0;
        let originalPrice = 0;
        const priceElement = item.querySelector(".truncate.text-base\\/5");
        if (priceElement) {
          const priceText = priceElement.textContent.replace(/\./g, "").trim();
          price = parseInt(priceText, 10) || 0;
        } else {
          if (VERBOSE) console.debug(`[extract][${idx}] price element not found for id=${id}`);
        }

        // Lấy % giảm giá để tính giá gốc
        const discountElement = item.querySelector(
          ".text-shopee-primary.font-medium.bg-shopee-pink"
        );
        if (discountElement) {
          const discountText = discountElement.textContent.replace(/[-%]/g, "");
          const discountPercent = parseInt(discountText, 10) || 0;
          if (discountPercent > 0 && price > 0) {
            originalPrice = Math.round(price / (1 - discountPercent / 100));
          }
        } else {
          originalPrice = price;
        }

        // Lấy rating - từ div có icon rating và text
        let rating = 0;
        const ratingDiv = item.querySelector(
          ".flex.items-center.space-x-0\\.5 .text-xs\\/sp14"
        );
        if (ratingDiv) {
          const ratingText = ratingDiv.textContent.trim();
          rating = parseFloat(ratingText) || 0;
        }

        // Lấy số lượng đã bán
        let sold = 0;
        const soldElement = item.querySelector(
          ".truncate.text-shopee-black87.text-xs"
        );
        if (soldElement) {
          const soldText = soldElement.textContent || "";
          const soldMatch = soldText.match(/Đã bán\s+(\d+[.,]?\d*[kK]?)/i);
          if (soldMatch) {
            const soldStr = soldMatch[1].toLowerCase();
            if (soldStr.includes("k")) {
              sold = Math.round(parseFloat(soldStr.replace("k", "")) * 1000);
            } else {
              sold = parseInt(soldStr.replace(/[.,]/g, ""), 10) || 0;
            }
          }
        }

        // Lấy location - từ span trong div location
        let location = "";
        const locationSpan = item.querySelector(
          '[data-testid="a11y-label"][aria-label*="location-"]'
        );
        if (locationSpan) {
          const ariaLabel = locationSpan.getAttribute("aria-label") || "";
          const locationMatch = ariaLabel.match(/location-(.+)/);
          if (locationMatch) {
            location = locationMatch[1];
          }
        }
        // Fallback: lấy từ span có chứa text location
        if (!location) {
          const locationDiv = item.querySelector(
            ".text-shopee-black54.font-extralight.text-sp10 span.align-middle"
          );
          if (locationDiv) {
            location = locationDiv.textContent.trim();
          }
        }

        // Lấy image URL
        let imageUrl = "";
        const imgElement = item.querySelector("img[src]");
        if (imgElement) {
          imageUrl = imgElement.getAttribute("src") || "";
        }

        // Đánh dấu là Mall
        let isMall = false;
        const mallBadge = item.querySelector('img[alt="flag-label"]');
        if (mallBadge) {
          isMall = true;
        }

        const productObj = {
          id,
          shopId,
          name,
          price,
          originalPrice,
          sold,
          rating,
          shop: shopId,    // explicit value (was previously an undefined "shop")
          location,
          productUrl,
          imageUrl,
          isMall,
          page: currentPage,
        };

        if (VERBOSE) console.debug(`[extract][${idx}] parsed product:`, productObj);

        result.push(productObj);

        if (result.length >= MAX_LIMIT) return;
      } catch (err) {
        console.error("❌ Error extracting product:", err, "item idx:", idx, "snippet:", String(item && item.innerText).slice(0,200));
      }
    });

    console.log(`✅ Extracted ${result.length} products`);
    return result;
  }

  /*************** LOADER ***************/
  function ensureLoader() {
    let ld = document.getElementById("shpLoader");
    if (ld) return ld;
    ld = document.createElement("div");
    ld.id = "shpLoader";
    ld.style.cssText = `
            position: fixed; right: 20px; bottom: 120px; z-index: 1000000;
            display:none; align-items: center; gap:10px;
            background: #fff; border: 2px solid #ee4d2d; border-radius: 12px;
            padding: 10px 14px; box-shadow: 0 8px 24px rgba(238,77,45,.25);
            font: 12px/1.4 Arial,sans-serif; color:#333;
        `;
    ld.innerHTML = `
            <div style="width:18px;height:18px;border-radius:50%;border:3px solid #ffd2c2;border-top-color:#ee4d2d;animation: shpSpin 0.9s linear infinite;"></div>
            <div id="shpLoaderText">Đang chạy…</div>
            <style>@keyframes shpSpin{to{transform:rotate(360deg)}}</style>
        `;
    document.body.appendChild(ld);
    return ld;
  }

  function showLoader(text) {
    const ld = ensureLoader();
    const txt = ld.querySelector("#shpLoaderText");
    if (txt && text) txt.textContent = text;
    ld.style.display = "flex";
  }

  function hideLoader() {
    const ld = document.getElementById("shpLoader");
    if (ld) ld.style.display = "none";
  }

  /*************** AUTO SCROLL ***************/
  async function autoScroll(maxScrolls = 5) {
    if (!AUTO_SCROLL) return;

    showLoader("Đang tự cuộn để load thêm sản phẩm...");

    const scrollStep = 800;
    const scrollDelay = 1500;
    let lastHeight = document.body.scrollHeight;
    let unchanged = 0;
    let scrolls = 0;

    while (scrolls < maxScrolls && unchanged < 3) {
      window.scrollBy(0, scrollStep);
      await sleep(scrollDelay);

      scrolls++;
      const newHeight = document.body.scrollHeight;

      if (newHeight === lastHeight) {
        unchanged++;
      } else {
        unchanged = 0;
        lastHeight = newHeight;
      }

      if (scrolls % 3 === 0) {
        showLoader(`Đang tự cuộn... (${scrolls}/${maxScrolls})`);
      }
    }

    window.scrollTo(0, 0);
    await sleep(1500);
    hideLoader();
  }

  /*************** MAIN ***************/
  async function runCrawler(updateProgress) {
    showLoader("Đang chuẩn bị...");

    // collected = [];
    // seenIds.clear();

    await autoScroll(5);

    showLoader("Đang trích xuất dữ liệu sản phẩm...");
    const products = extractProducts();

    if (products.length) {
      collected.push(...products);
      updateProgress();

      savePart(products);
      state.pagesCrawled++;
      saveState(state);

      console.log(
        `Đã lưu ${collected.length} sản phẩm (trang ${getCurrentPage() + 1})`
      );
    } else {
      alert(`ℹ️ Không tìm thấy sản phẩm nào trên trang này.`);
    }

    if (state.running && hasNextPage() && state.pagesCrawled < state.maxPages) {
      showLoader("Chuyển sang trang tiếp theo...");
      await sleep(2000);
      if (goToNextPage()) {
        console.log("Đợi trang mới load...");
        await sleep(5000); // đợi Shopee load nội dung mới
      }
    } else {
      state.running = false;
      saveState(state);
      hideLoader();
    }
    if (
      !state.running ||
      !hasNextPage() ||
      state.pagesCrawled >= state.maxPages
    ) {
      if (collected.length) {
        console.log(`💾 Lưu toàn bộ ${collected.length} sản phẩm sau cùng`);
        saveFile(collected);
      }
    }
  }

  /*************** UI ***************/
  function createUI() {
    if (document.getElementById(UI_ID)) {
      console.log("⚠️ UI already exists");
      return;
    }

    console.log("🎨 Creating UI...");

    const ui = document.createElement("div");
    ui.id = UI_ID;
    ui.style.cssText = `
            position:fixed; right:20px; bottom:20px; z-index:999999;
            background:#fff; border:2px solid #ee4d2d; border-radius:12px;
            padding:14px; min-width:380px; font:12px/1.4 Arial,sans-serif;
            box-shadow:0 8px 24px rgba(238,77,45,.25);
        `;
    ui.innerHTML = `
            <div style="font-weight:700;margin-bottom:8px;color:#ee4d2d">🛍️ Shopee Product Crawler v1.1</div>

            <div style="display:flex;gap:8px;margin-bottom:8px;">
                <label style="display:flex;align-items:center;gap:6px;flex:1">
                    <span>Max SP:</span>
                    <input id="maxInp" type="number" min="50" max="1000" value="${MAX_LIMIT}" style="width:70px;padding:4px;border:1px solid #ddd;border-radius:6px">
                </label>
                <select id="fmtSel" style="padding:6px;border:1px solid #ddd;border-radius:6px">
                    <option value="csv" ${
                      EXPORT_FORMAT === "csv" ? "selected" : ""
                    }>CSV</option>
                    <option value="txt" ${
                      EXPORT_FORMAT === "txt" ? "selected" : ""
                    }>TXT</option>
                </select>
            </div>

            <div style="display:flex;gap:8px;margin-bottom:8px;align-items:center">
                <label style="display:flex;align-items:center;gap:6px">
                    <input id="scrollCbx" type="checkbox" ${
                      AUTO_SCROLL ? "checked" : ""
                    }>
                    <span>Tự cuộn</span>
                </label>
                <label style="display:flex;align-items:center;gap:6px;flex:1">
                    <span>Max trang:</span>
                    <input id="maxPageInp" type="number" min="1" max="100" value="${
                      state.maxPages
                    }" style="width:50px;padding:4px;border:1px solid #ddd;border-radius:6px">
                </label>
            </div>

            <div style="display:flex;gap:8px;margin-bottom:8px;">
                <button id="startBtn" style="flex:1;padding:10px;background:#ee4d2d;color:#fff;border:none;border-radius:8px;font-weight:700;cursor:pointer">🚀 BẮT ĐẦU</button>
                <button id="stopBtn" style="padding:10px;background:#9e9e9e;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:16px">⏹</button>
                <button id="resetBtn" style="padding:10px;background:#795548;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:16px">🔄</button>
            </div>

            <div style="background:#f5f5f5;border-radius:6px;padding:8px;margin-bottom:8px">
                <div id="progressBox" style="background:#ddd;border-radius:4px;height:6px;overflow:hidden">
                    <div id="progressBar" style="width:0%;height:100%;background:#ee4d2d;transition:width 0.25s;"></div>
                </div>
            </div>

            <div id="stBox" style="color:#666;font-size:11px;text-align:center;">
                Đã xuất: ${state.totalExported} | Trang: ${
      state.pagesCrawled
    }/${state.maxPages}
            </div>
        `;
    document.body.appendChild(ui);
    console.log("✅ UI created successfully!");

    ensureLoader();

    const currentSlug = getSlug();
    if (state.slug && state.slug !== currentSlug) {
      state.partNo = 1;
      saveState(state);
    }
    state.slug = currentSlug;
    saveState(state);

    const stBox = document.getElementById("stBox");
    const progressBar = document.getElementById("progressBar");
    const updateProgress = () => {
      const percent = Math.min(100, (collected.length / MAX_LIMIT) * 100);
      progressBar.style.width = `${percent}%`;
      stBox.innerHTML = `SP: ${collected.length}/${MAX_LIMIT} | Đã xuất: ${state.totalExported} | Trang: ${state.pagesCrawled}/${state.maxPages}`;
    };

    document.getElementById("maxInp").onchange = (e) => {
      MAX_LIMIT = Math.max(
        50,
        Math.min(1000, parseInt(e.target.value || "500", 10))
      );
      updateProgress();
    };

    document.getElementById("fmtSel").onchange = (e) => {
      EXPORT_FORMAT = e.target.value;
    };

    document.getElementById("scrollCbx").onchange = (e) => {
      AUTO_SCROLL = e.target.checked;
    };

    document.getElementById("maxPageInp").onchange = (e) => {
      state.maxPages = Math.max(
        1,
        Math.min(100, parseInt(e.target.value || "10", 10))
      );
      saveState(state);
      updateProgress();
    };

    document.getElementById("startBtn").onclick = async () => {
      if (state.running) {
        alert("Crawler đang chạy.");
        return;
      }

      state.running = true;
      saveState(state);

      collected = []; // reset dữ liệu 1 lần duy nhất ở đây
      seenIds.clear();

      updateProgress();

      await runCrawler(updateProgress);
    };

    document.getElementById("stopBtn").onclick = () => {
      state.running = false;
      saveState(state);
      hideLoader();
      stBox.innerHTML = `Đã dừng | Đã xuất: ${state.totalExported} | Trang: ${state.pagesCrawled}/${state.maxPages}`;
    };

    document.getElementById("resetBtn").onclick = () => {
      if (confirm("Reset tất cả số liệu?")) {
        state = {
          running: false,
          slug: getSlug(),
          partNo: 1,
          totalExported: 0,
          pagesCrawled: 0,
          maxPages: state.maxPages,
        };
        saveState(state);
        updateProgress();
        stBox.innerHTML = "Đã reset!";
      }
    };
  }

  function isOnProductSearchPage() {
    return (
      window.location.href.includes("/cat.") ||
      window.location.href.includes("search") ||
      document.querySelector('[data-sqe="item"]') !== null
    );
  }

  function init() {
    // console.log('🔍 Checking if on product page...');
    // console.log('URL:', window.location.href);

    // if (isOnProductSearchPage()) {
    //     console.log('✅ On product page, creating UI...');
    //     setTimeout(() => {
    //         createUI();
    //     }, 1000);
    // } else {
    //     console.log('❌ Not on product page');
    // }
    createUI();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
  // Theo dõi thay đổi URL trong SPA (Shopee dùng pushState)
  let lastUrl = location.href;
  new MutationObserver(() => {
    const currentUrl = location.href;
    if (currentUrl !== lastUrl) {
      lastUrl = currentUrl;
      console.log("🔄 URL changed, re-initializing crawler...");
      setTimeout(() => {
        init();
        // Nếu crawler đang chạy thì tự chạy tiếp
        const s = loadState();
        if (s && s.running) {
          console.log("🚀 Auto-resume crawler after page change");
          const progressBar = document.getElementById("progressBar");
          const stBox = document.getElementById("stBox");
          const updateProgress = () => {
            const percent = Math.min(100, (collected.length / MAX_LIMIT) * 100);
            progressBar.style.width = `${percent}%`;
            stBox.innerHTML = `SP: ${collected.length}/${MAX_LIMIT} | Đã xuất: ${state.totalExported} | Trang: ${state.pagesCrawled}/${state.maxPages}`;
          };
          runCrawler(updateProgress);
        }
      }, 1500); // đợi trang mới load xong nội dung
    }
  }).observe(document, { subtree: true, childList: true });
})();
