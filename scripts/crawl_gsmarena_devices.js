// ==UserScript==
// @name         GSMArena Device Crawler
// @namespace    http://tampermonkey.net/
// @version      1.0
// @description  Crawl device data from GSMArena maker pages
// @author       donglam1824
// @match        https://www.gsmarena.com/*-phones-*.php*
// @match        https://www.gsmarena.com/*-phones-f-*.php*
// @grant        none
// @run-at       document-end
// ==/UserScript==

(function () {
  "use strict";

  console.log("📱 [GSMArena Crawler] Script loaded successfully!");

  /*************** CONFIG ***************/
  const UI_ID = "gsmDeviceCrawlerUI";
  const STATE_KEY = "gsm_device_crawler_state_v1";
  const STATE_DEVICES_KEY = "gsm_device_crawler_devices_v1";
  const VERBOSE = true;

  let MAX_LIMIT = 10000;
  let AUTO_SCROLL = true;

  let state = loadState() || {
    running: false,
    slug: "",
    partNo: 1,
    totalExported: 0,
    pagesCrawled: 0,
    maxPages: 50,
  };

  let collected = [];
  let seenKeys = new Set();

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
    const path = location.pathname.replace(/^\//, "").replace(/\//g, "_").replace(/\.php.*$/, "");
    const page = new URLSearchParams(location.search).get("page") || "0";
    return `gsmarena_${path}_p${page}`.slice(0, 100);
  }

  function downloadBlob(content, filename) {
    const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function exportCSV(devices) {
    const headers = ["device_name", "device_image", "key"];
    let csv = headers.join(",") + "\n";

    devices.forEach((d) => {
      const row = [
        escapeCSV(d.device_name),
        escapeCSV(d.device_image),
        escapeCSV(d.key),
      ];
      csv += row.join(",") + "\n";
    });

    return UTF8_BOM + csv.replace(/\n/g, "\r\n");
  }

  function fileName(devices) {
    const now = new Date();
    const dateStr = fmtStamp(now);
    const part = String(state.partNo).padStart(2, "0");
    const maker = location.pathname.match(/\/([^\/]+)-phones/)?.[1] || "devices";
    return `gsmarena_${maker}_${dateStr}_part${part}_${devices.length}items.csv`;
  }

  function savePart(devices) {
    if (!devices.length) return;

    state.totalExported += devices.length;
    state.partNo += 1;
    saveState(state);
  }

  function saveFile(devices) {
    if (!devices.length) return;
    const name = fileName(devices);
    const payload = exportCSV(devices);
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
    localStorage.removeItem(STATE_DEVICES_KEY);
  }

  function saveDevices(devices) {
    try {
      localStorage.setItem(STATE_DEVICES_KEY, JSON.stringify(devices));
    } catch (err) {
      console.error("Error saving devices to localStorage:", err);
    }
  }

  function loadDevices() {
    try {
      const data = localStorage.getItem(STATE_DEVICES_KEY);
      return data ? JSON.parse(data) : [];
    } catch {
      return [];
    }
  }

  /*************** PAGINATION ***************/
  function getCurrentPage() {
    const url = new URL(window.location.href);
    const page = url.searchParams.get("page");
    return page ? parseInt(page) : 0;
  }

  function hasNextPage() {
    // Tìm link "Next page" hoặc nút phân trang
    const nextLinks = document.querySelectorAll('a.prevnextbutton');
    for (let link of nextLinks) {
      if (link.textContent.includes('Next page') || link.title.includes('Next')) {
        return true;
      }
    }
    
    // Kiểm tra navigation pages
    const navPages = document.querySelector('.nav-pages');
    if (navPages) {
      const strongPage = navPages.querySelector('strong');
      if (strongPage) {
        const currentPageNum = parseInt(strongPage.textContent);
        const allLinks = navPages.querySelectorAll('a');
        for (let link of allLinks) {
          const pageNum = parseInt(link.textContent);
          if (pageNum > currentPageNum) {
            return true;
          }
        }
      }
    }
    
    return false;
  }

  function goToNextPage() {
    // Tìm link "Next page"
    const nextLinks = document.querySelectorAll('a.prevnextbutton');
    for (let link of nextLinks) {
      if (link.textContent.includes('Next page') || link.title.includes('Next')) {
        console.log("➡️ Đang chuyển sang trang kế tiếp");
        window.location.href = link.href;
        return true;
      }
    }

    // Fallback: tìm số trang kế tiếp
    const navPages = document.querySelector('.nav-pages');
    if (navPages) {
      const strongPage = navPages.querySelector('strong');
      if (strongPage) {
        const currentPageNum = parseInt(strongPage.textContent);
        const allLinks = navPages.querySelectorAll('a');
        for (let link of allLinks) {
          const pageNum = parseInt(link.textContent);
          if (pageNum === currentPageNum + 1) {
            console.log(`➡️ Chuyển đến trang ${pageNum}`);
            window.location.href = link.href;
            return true;
          }
        }
      }
    }

    console.log("✅ Không còn trang kế tiếp");
    return false;
  }

  /*************** EXTRACTION ***************/
  function extractDevices() {
    // Tìm tất cả các <li> trong div.makers ul
    const deviceItems = document.querySelectorAll('.makers ul li');
    if (!deviceItems.length) {
      console.log("⚠️ No device items found");
      return [];
    }

    console.log(`📦 Found ${deviceItems.length} device items`);

    const result = [];
    const currentPage = getCurrentPage();

    deviceItems.forEach((item, idx) => {
      try {
        if (VERBOSE) {
          console.debug(`[extract] processing item #${idx}`);
        }

        const itemLink = item.querySelector("a[href]");
        if (!itemLink) {
          console.warn(`[extract][${idx}] no <a[href]> found - skipping`);
          return;
        }

        const href = itemLink.getAttribute("href") || "";
        
        // Lấy key từ href (bỏ .php)
        const key = href.replace('.php', '');
        
        if (!key || key === '') {
          console.warn(`[extract][${idx}] empty key - skipping`);
          return;
        }

        if (seenKeys.has(key)) {
          if (VERBOSE) console.debug(`[extract][${idx}] already seen key=${key} - skip`);
          return;
        }
        seenKeys.add(key);

        // Lấy image
        const imgElement = item.querySelector("img[src]");
        let device_image = "";
        if (imgElement) {
          device_image = imgElement.getAttribute("src") || "";
          // Đảm bảo URL đầy đủ
          if (device_image && !device_image.startsWith('http')) {
            device_image = 'https://fdn2.gsmarena.com' + device_image;
          }
        }

        // Lấy device_name từ title attribute
        let device_name = "";
        if (imgElement) {
          const title = imgElement.getAttribute("title") || "";
          if (title) {
            // Lấy phần đầu tiên trước "Android smartphone" hoặc "Android tablet" hoặc "Android watch"
            const match = title.match(/^(.+?)\s+Android\s+(smartphone|tablet|watch)/i);
            if (match) {
              device_name = match[1].trim();
            } else {
              // Fallback: lấy toàn bộ title nếu không match pattern
              device_name = title.split('.')[0].trim();
            }
          }
        }

        // Fallback: lấy từ span bên trong strong
        if (!device_name) {
          const spanElement = item.querySelector("strong span");
          if (spanElement) {
            device_name = spanElement.textContent.trim();
          }
        }

        if (!device_name) {
          console.warn(`[extract][${idx}] empty device_name for key=${key} - skipping`);
          return;
        }

        const deviceObj = {
          device_name,
          device_image,
          key,
          page: currentPage,
        };

        if (VERBOSE) console.debug(`[extract][${idx}] parsed device:`, deviceObj);

        result.push(deviceObj);

        if (result.length >= MAX_LIMIT) return;
      } catch (err) {
        console.error("❌ Error extracting device:", err, "item idx:", idx);
      }
    });

    console.log(`✅ Extracted ${result.length} devices`);
    return result;
  }

  /*************** LOADER ***************/
  function ensureLoader() {
    let ld = document.getElementById("gsmLoader");
    if (ld) return ld;
    ld = document.createElement("div");
    ld.id = "gsmLoader";
    ld.style.cssText = `
      position: fixed; right: 20px; bottom: 120px; z-index: 1000000;
      display:none; align-items: center; gap:10px;
      background: #fff; border: 2px solid #1a73e8; border-radius: 12px;
      padding: 10px 14px; box-shadow: 0 8px 24px rgba(26,115,232,.25);
      font: 12px/1.4 Arial,sans-serif; color:#333;
    `;
    ld.innerHTML = `
      <div style="width:18px;height:18px;border-radius:50%;border:3px solid #a8d1ff;border-top-color:#1a73e8;animation: gsmSpin 0.9s linear infinite;"></div>
      <div id="gsmLoaderText">Đang chạy…</div>
      <style>@keyframes gsmSpin{to{transform:rotate(360deg)}}</style>
    `;
    document.body.appendChild(ld);
    return ld;
  }

  function showLoader(text) {
    const ld = ensureLoader();
    const txt = ld.querySelector("#gsmLoaderText");
    if (txt && text) txt.textContent = text;
    ld.style.display = "flex";
  }

  function hideLoader() {
    const ld = document.getElementById("gsmLoader");
    if (ld) ld.style.display = "none";
  }

  /*************** AUTO SCROLL ***************/
  async function autoScroll(maxScrolls = 3) {
    if (!AUTO_SCROLL) return;

    showLoader("Đang tự cuộn để load thêm thiết bị...");

    const scrollStep = 800;
    const scrollDelay = 1000;
    let lastHeight = document.body.scrollHeight;
    let unchanged = 0;
    let scrolls = 0;

    while (scrolls < maxScrolls && unchanged < 2) {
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

      if (scrolls % 2 === 0) {
        showLoader(`Đang tự cuộn... (${scrolls}/${maxScrolls})`);
      }
    }

    window.scrollTo(0, 0);
    await sleep(1000);
    hideLoader();
  }

  /*************** MAIN ***************/
  async function runCrawler(updateProgress) {
    showLoader("Đang chuẩn bị...");

    await autoScroll(3);

    showLoader("Đang trích xuất dữ liệu thiết bị...");
    const devices = extractDevices();

    if (devices.length) {
      collected.push(...devices);
      saveDevices(collected); // Lưu vào localStorage
      updateProgress();

      savePart(devices);
      state.pagesCrawled++;
      saveState(state);

      console.log(
        `Đã thu thập ${collected.length} thiết bị (trang ${getCurrentPage() + 1})`
      );
    } else {
      alert(`ℹ️ Không tìm thấy thiết bị nào trên trang này.`);
    }

    if (state.running && hasNextPage() && state.pagesCrawled < state.maxPages) {
      showLoader("Chuyển sang trang tiếp theo...");
      await sleep(2000);
      if (goToNextPage()) {
        console.log("Đợi trang mới load...");
        // Không cần await ở đây vì goToNextPage() sẽ chuyển trang
      }
    } else {
      state.running = false;
      saveState(state);
      hideLoader();
      
      if (collected.length) {
        console.log(`💾 Lưu toàn bộ ${collected.length} thiết bị`);
        saveFile(collected);
        // Xóa dữ liệu đã lưu sau khi hoàn thành
        localStorage.removeItem(STATE_DEVICES_KEY);
        
        // Thông báo hoàn thành
        const reason = state.pagesCrawled >= state.maxPages 
          ? `Đã đạt số trang tối đa (${state.maxPages} trang)` 
          : !hasNextPage() 
            ? "Đã hết trang" 
            : "Đã dừng";
        alert(`✅ Hoàn thành!\n\n${reason}\nĐã thu thập: ${collected.length} thiết bị\nĐã lưu file CSV`);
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
      background:#fff; border:2px solid #1a73e8; border-radius:12px;
      padding:14px; min-width:380px; font:12px/1.4 Arial,sans-serif;
      box-shadow:0 8px 24px rgba(26,115,232,.25);
    `;
    ui.innerHTML = `
      <div style="font-weight:700;margin-bottom:8px;color:#1a73e8">📱 GSMArena Device Crawler v1.0</div>

      <div style="display:flex;gap:8px;margin-bottom:8px;">
        <label style="display:flex;align-items:center;gap:6px;flex:1">
          <span>Max thiết bị:</span>
          <input id="maxInp" type="number" min="50" max="10000" value="${MAX_LIMIT}" style="width:80px;padding:4px;border:1px solid #ddd;border-radius:6px">
        </label>
        <label style="display:flex;align-items:center;gap:6px">
          <input id="scrollCbx" type="checkbox" ${AUTO_SCROLL ? "checked" : ""}>
          <span>Tự cuộn</span>
        </label>
      </div>

      <div style="display:flex;gap:8px;margin-bottom:8px;align-items:center">
        <label style="display:flex;align-items:center;gap:6px;flex:1">
          <span>Max trang:</span>
          <input id="maxPageInp" type="number" min="1" max="100" value="${state.maxPages}" style="width:50px;padding:4px;border:1px solid #ddd;border-radius:6px">
        </label>
      </div>

      <div style="display:flex;gap:8px;margin-bottom:8px;">
        <button id="startBtn" style="flex:1;padding:10px;background:#1a73e8;color:#fff;border:none;border-radius:8px;font-weight:700;cursor:pointer">🚀 BẮT ĐẦU</button>
        <button id="stopBtn" style="padding:10px;background:#9e9e9e;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:16px">⏹</button>
        <button id="resetBtn" style="padding:10px;background:#795548;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:16px">🔄</button>
      </div>

      <div style="background:#f5f5f5;border-radius:6px;padding:8px;margin-bottom:8px">
        <div id="progressBox" style="background:#ddd;border-radius:4px;height:6px;overflow:hidden">
          <div id="progressBar" style="width:0%;height:100%;background:#1a73e8;transition:width 0.25s;"></div>
        </div>
      </div>

      <div id="stBox" style="color:#666;font-size:11px;text-align:center;">
        Đã xuất: ${state.totalExported} | Trang: ${state.pagesCrawled}/${state.maxPages}
      </div>
    `;
    document.body.appendChild(ui);
    console.log("✅ UI created successfully!");

    ensureLoader();

    const currentSlug = getSlug();
    if (state.slug && state.slug !== currentSlug) {
      state.partNo = 1;
      state.pagesCrawled = 0;
      saveState(state);
    }
    state.slug = currentSlug;
    saveState(state);

    const stBox = document.getElementById("stBox");
    const progressBar = document.getElementById("progressBar");
    const updateProgress = () => {
      const percent = Math.min(100, (collected.length / MAX_LIMIT) * 100);
      progressBar.style.width = `${percent}%`;
      stBox.innerHTML = `Thiết bị: ${collected.length}/${MAX_LIMIT} | Đã xuất: ${state.totalExported} | Trang: ${state.pagesCrawled}/${state.maxPages}`;
    };

    document.getElementById("maxInp").onchange = (e) => {
      MAX_LIMIT = Math.max(
        50,
        Math.min(10000, parseInt(e.target.value || "1000", 10))
      );
      updateProgress();
    };

    document.getElementById("scrollCbx").onchange = (e) => {
      AUTO_SCROLL = e.target.checked;
    };

    document.getElementById("maxPageInp").onchange = (e) => {
      state.maxPages = Math.max(
        1,
        Math.min(100, parseInt(e.target.value || "50", 10))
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

      // Chỉ reset nếu bắt đầu mới hoàn toàn
      if (state.pagesCrawled === 0) {
        collected = [];
        seenKeys.clear();
        localStorage.removeItem(STATE_DEVICES_KEY);
      }

      updateProgress();

      await runCrawler(updateProgress);
    };

    document.getElementById("stopBtn").onclick = () => {
      state.running = false;
      saveState(state);
      hideLoader();
      
      // Lưu dữ liệu đã thu thập
      if (collected.length) {
        console.log(`💾 Lưu ${collected.length} thiết bị đã thu thập`);
        saveFile(collected);
        // Xóa dữ liệu sau khi lưu
        localStorage.removeItem(STATE_DEVICES_KEY);
      }
      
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
        clearState();
        saveState(state);
        collected = [];
        seenKeys.clear();
        updateProgress();
        stBox.innerHTML = "Đã reset!";
      }
    };
  }

  function isOnMakerPage() {
    return (
      window.location.href.includes("-phones-") &&
      window.location.href.includes(".php") &&
      document.querySelector('.makers ul li') !== null
    );
  }

  function init() {
    console.log('🔍 Checking if on maker page...');
    console.log('URL:', window.location.href);

    if (isOnMakerPage()) {
      console.log('✅ On maker page, creating UI...');
      setTimeout(() => {
        createUI();
        
        // Nếu crawler đang chạy thì tự động tiếp tục
        const s = loadState();
        if (s && s.running) {
          console.log("🚀 Auto-resume crawler after page load");
          state = s;
          
          // Khôi phục dữ liệu đã thu thập từ localStorage
          const savedDevices = loadDevices();
          if (savedDevices.length > 0) {
            collected = savedDevices;
            savedDevices.forEach(d => seenKeys.add(d.key));
            console.log(`📦 Đã khôi phục ${collected.length} thiết bị từ localStorage`);
          }
          
          const progressBar = document.getElementById("progressBar");
          const stBox = document.getElementById("stBox");
          const updateProgress = () => {
            const percent = Math.min(100, (collected.length / MAX_LIMIT) * 100);
            if (progressBar) progressBar.style.width = `${percent}%`;
            if (stBox) stBox.innerHTML = `Thiết bị: ${collected.length}/${MAX_LIMIT} | Đã xuất: ${state.totalExported} | Trang: ${state.pagesCrawled}/${state.maxPages}`;
          };
          runCrawler(updateProgress);
        }
      }, 1500);
    } else {
      console.log('❌ Not on maker page');
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
