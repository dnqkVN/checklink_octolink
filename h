// ==UserScript==
// @name         AOV Map PiP Max Keepalive Attempt
// @namespace    http://tampermonkey.net/
// @version      1.8
// @description  Thử giữ luồng video từ canvas + MediaSession khi chuyển ứng dụng
// @author       qk.developer
// @match        *://map.aovcheat.com/*
// @grant        none
// ==/UserScript==

(function() {
    'use strict';

    const FPS = 15;
    const INTERVAL_MS = Math.round(1000 / FPS);

    const style = document.createElement('style');
    style.textContent = `
        #aov-pip-btn {
            position: fixed;
            bottom: 72px;
            right: 16px;
            z-index: 2147483647;
            background: #050816;
            color: #00e5ff;
            border: 1.5px solid #00e5ff;
            border-radius: 999px;
            padding: 9px 16px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            box-shadow: 0 4px 14px rgba(0, 229, 255, 0.25);
        }
        #aov-pip-log {
            position: fixed;
            bottom: 114px;
            right: 16px;
            max-width: 260px;
            z-index: 2147483647;
            background: rgba(5, 8, 22, 0.92);
            color: #e2e8f0;
            border: 1px solid #1e293b;
            border-radius: 8px;
            padding: 6px 10px;
            font-size: 11px;
            display: none;
        }
    `;
    document.head.appendChild(style);

    const btn = document.createElement('button');
    btn.id = 'aov-pip-btn';
    btn.type = 'button';
    btn.textContent = '▶ Thử Chiếu PiP';
    document.body.appendChild(btn);

    const logBox = document.createElement('div');
    logBox.id = 'aov-pip-log';
    document.body.appendChild(logBox);

    const videoEl = document.createElement('video');
    videoEl.playsInline = true;
    videoEl.autoplay = true;
    videoEl.style.position = 'fixed';
    videoEl.style.width = '1px';
    videoEl.style.height = '1px';
    videoEl.style.opacity = '0.01';
    videoEl.style.pointerEvents = 'none';
    videoEl.style.bottom = '0';
    videoEl.style.right = '0';
    document.body.appendChild(videoEl);

    let outCanvas = null;
    let outCtx = null;
    let timer = null;

    function log(msg) {
        logBox.textContent = msg;
        logBox.style.display = 'block';
    }

    function getBestCanvas() {
        const canvases = Array.from(document.querySelectorAll('canvas'));
        let best = null;
        let maxArea = 0;
        for (const c of canvases) {
            if (c === outCanvas) continue;
            const r = c.getBoundingClientRect();
            const area = r.width * r.height;
            if (area > maxArea && r.width >= 120 && r.height >= 120) {
                maxArea = area;
                best = c;
            }
        }
        return best;
    }

    function syncFrame() {
        if (!outCanvas || !outCtx) return;
        const src = getBestCanvas();
        if (!src || !src.width || !src.height) return;

        const w = Math.min(src.width, 320);
        const h = Math.max(1, Math.round((src.height / src.width) * w));
        if (outCanvas.width !== w || outCanvas.height !== h) {
            outCanvas.width = w;
            outCanvas.height = h;
        }
        outCtx.clearRect(0, 0, w, h);
        try {
            outCtx.drawImage(src, 0, 0, w, h);
        } catch (_) {}
    }

    function setupMediaSession() {
        if ('mediaSession' in navigator && typeof MediaMetadata !== 'undefined') {
            try {
                navigator.mediaSession.metadata = new MediaMetadata({
                    title: 'AOV Map Stream',
                    artist: 'map.aovcheat.com'
                });
                navigator.mediaSession.playbackState = 'playing';
            } catch (_) {}
        }
    }

    btn.addEventListener('click', async () => {
        const src = getBestCanvas();
        if (!src || typeof HTMLCanvasElement.prototype.captureStream !== 'function') {
            log('Không có canvas hỗ trợ captureStream.');
            return;
        }

        outCanvas = document.createElement('canvas');
        outCanvas.width = 320;
        outCanvas.height = 180;
        outCtx = outCanvas.getContext('2d');
        syncFrame();

        const stream = outCanvas.captureStream(FPS);
        if (timer) clearInterval(timer);
        timer = setInterval(syncFrame, INTERVAL_MS);

        try {
            videoEl.srcObject = stream;
            await videoEl.play();
            setupMediaSession();

            if (document.pictureInPictureEnabled && videoEl.requestPictureInPicture) {
                if (document.pictureInPictureElement) {
                    await document.exitPictureInPicture();
                }
                await videoEl.requestPictureInPicture();
                log('Đã bật PiP (nếu out app bị đứng là do máy đóng băng tab).');
            } else {
                log('Trình duyệt không hỗ trợ PiP.');
            }
        } catch (err) {
            log('Lỗi: ' + (err && err.message ? err.message : 'Bị chặn'));
        }
    });
})();
