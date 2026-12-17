// ==UserScript==

// @name Wren Auto Step

// @namespace http://tampermonkey.net/

// @version 2.0

// @description Auto steps

// @match *://*/*

// @grant none

// ==/UserScript==

(function () {

'use strict';

// ================== SAFE FAKE GOOGLE REFERRER ==================

Object.defineProperty(document, 'referrer', {

 get: () => "https://www.google.com/"

});

// ================== ANTI DETECT ==================

Object.defineProperty(document, 'hidden', { value: false });

Object.defineProperty(document, 'visibilityState', { value: 'visible' });

document.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);

window.addEventListener('blur', e => e.stopImmediatePropagation(), true);

document.hasFocus = () => true;

setInterval(() => window.focus(), 1000);

window.requestAnimationFrame = (cb) => setTimeout(cb, 16);

// ================== STYLE ==================

const style = document.createElement('style');

style.innerHTML = `

 button:hover, a:hover, #countdownBtn:hover {

 color: inherit !important;

 }

`;

document.head.appendChild(style);

// ================== UTILS ==================

function rand(min, max) {

 return Math.floor(Math.random() * (max - min + 1)) + min;

}

function sleep(ms) {

 return new Promise(resolve => setTimeout(resolve, ms));

}

function simulateRealClick(element) {

 if (!element) return;

 const rect = element.getBoundingClientRect();

 const eventInit = {

 view: window,

 bubbles: true,

 cancelable: true,

 clientX: rect.left + rect.width / 2,

 clientY: rect.top + rect.height / 2,

 buttons: 1

 };

 ['mouseover', 'mouseenter', 'mousemove', 'mousedown', 'mouseup', 'click']

 .forEach(type => {

 element.dispatchEvent(new MouseEvent(type, eventInit));

 });

 element.click();

}

// ================== 🔥 THÊM FORCE CLICK (KHÔNG XÓA GỐC) ==================

function forceClick(element) {

 if (!element) return;

 const rect = element.getBoundingClientRect();

 const x = rect.left + rect.width / 2;

 const y = rect.top + rect.height / 2;

 const target = document.elementFromPoint(x, y) || element;

 ["pointerdown","mousedown","pointerup","mouseup","click","touchstart","touchend"]

 .forEach(type => {

 target.dispatchEvent(new Event(type, { bubbles: true, cancelable: true }));

 });

 element.click();

}

// ================== 🔥 FIX POPUP OVERLAY ==================

function removeBlockingElements() {

 const elements = document.querySelectorAll("*");

 elements.forEach(el => {

 const style = window.getComputedStyle(el);

 const isOverlay =

 style.position === "fixed" &&

 parseInt(style.zIndex) > 999 &&

 el.offsetWidth > window.innerWidth * 0.5 &&

 el.offsetHeight > window.innerHeight * 0.5;

 if (isOverlay) {

 el.remove();

 }

 });

 document.body.style.overflow = "auto";

}

// ================== FINAL SMART CLICK ==================

let finalClicked = false;

async function smartFinalClick(btn) {

 if (finalClicked) return;

 finalClicked = true;

 console.log("🔥 FINAL SAFE CLICK");

 removeBlockingElements();

 const currentBtn = document.querySelector("#countdownBtn");

 const textEl = document.querySelector(".countdown");

 if (!currentBtn || !textEl) return;

 const text = textEl.innerText.trim();

 if (!text.includes("NHẤN ĐỂ TIẾP TỤC")) return;

 currentBtn.removeAttribute("disabled");

 currentBtn.classList.remove("disabled");

 currentBtn.style.pointerEvents = "auto";

 currentBtn.scrollIntoView({ block: "center" });

 simulateRealClick(currentBtn);

 forceClick(currentBtn);

 console.log("✅ CLICK FINAL 1 LẦN (ANTI LOOP)");

}

// ================== MAIN LOOP ==================

async function run() {

 while (true) {

 const btn = document.querySelector("#countdownBtn");

 const textEl = document.querySelector(".countdown");

 if (!btn || !textEl) {

 await sleep(400);

 continue;

 }

 const text = textEl.innerText.trim();

 console.log("Step:", text);

 // STEP

 if (text.includes("STEP") || text.includes("LẤY MÃ")) {

 for (let i = 0; i < rand(4, 8); i++) {

 simulateRealClick(btn);

 await sleep(rand(120, 250));

 }

 }

 // COUNTDOWN

 else if (text.includes("Đợi") || text.includes("Vui Lòng Đợi")) {

 await sleep(rand(1200, 2000));

 }

 // RELOAD

 else if (text.includes("NHẤN LINK BẤT KỲ")) {

 await sleep(500);

 location.reload();

 return;

 }

 // FINAL (ĐÃ FIX)

 else if (text.includes("NHẤN ĐỂ TIẾP TỤC")) {

 await smartFinalClick(btn);

 return;

 }

 await sleep(rand(300, 600));

 }

}

// ================== OBSERVER ==================

const observer = new MutationObserver(() => {

 const btn = document.querySelector("#countdownBtn");

 const textEl = document.querySelector(".countdown");

 if (!btn || !textEl) return;

 const text = textEl.innerText.trim();

 if (text.includes("NHẤN ĐỂ TIẾP TỤC")) {

 console.log("Observer bắt FINAL");

 smartFinalClick(btn);

 }

});

observer.observe(document.body, { childList: true, subtree: true });

// ================== START ==================

setTimeout(run, rand(800, 1500));

})();
