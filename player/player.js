// 换图换字, 自动往下走.
// 点中间: 暂停 / 继续.  点右侧: 下一句.  点左侧: 上一句.  右下角: 速度档.
// 键盘(电脑上): 空格 暂停, ← → 跳句.
const EP = 'ep01';
const LANG = 'zh';
const SPEEDS = [0.75, 1, 1.5, 2];
const KEY_I = 'yukkuri.' + EP + '.i';     // 进度, 只记在读者自己的浏览器里
const KEY_SPEED = 'yukkuri.speed';        // 速度档, 选过就记住

const img = document.getElementById('img');
const text = document.getElementById('text');
const hint = document.getElementById('hint');
const count = document.getElementById('count');
const speedBtn = document.getElementById('speed');
const screenEl = document.getElementById('screen');

let lines = [], i = 0, paused = false, timer = null, wakeLock = null;
let speed = SPEEDS.includes(parseFloat(get(KEY_SPEED))) ? parseFloat(get(KEY_SPEED)) : 1;

function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

// 每句停留时间按字数算
function dwell(line) {
  const ms = 600 + line[LANG].length * 90;
  if (line.layer === '字卡') return Math.max(ms, 4000) / speed;
  if (line.layer === '画面') return 2000 / speed;            // 没有台词的画面, 停两秒
  return ms / speed;
}

function show() {
  const line = lines[i];
  const card = line.layer === '字卡';          // 黑底白字的字卡, 不配图
  screenEl.classList.toggle('card', card);
  if (!card) {
    const src = 'img/' + line.img;
    if (!img.src.endsWith(src)) img.src = src;
  }
  text.textContent = line[LANG];
  hint.textContent = paused ? '暂停 · 点中间继续' : '';
  count.textContent = (i + 1) + ' / ' + lines.length;
  speedBtn.textContent = speed + '×';
  set(KEY_I, i);
  // 先把下一张图取回来, 换图时不闪
  const next = lines[i + 1];
  if (next && next.img && next.img !== line.img) new Image().src = 'img/' + next.img;
}

function schedule() {
  clearTimeout(timer);
  if (paused || document.hidden || i >= lines.length - 1) return;
  timer = setTimeout(() => { i++; show(); schedule(); }, dwell(lines[i]));
}

function go(n) {                          // 跳到第 n 句, 这一句从头计时
  i = Math.max(0, Math.min(lines.length - 1, n));
  show();
  schedule();
}

function togglePause() {
  if (i >= lines.length - 1) { paused = false; go(0); return; }   // 演完了再点, 从头来
  paused = !paused;
  show();
  schedule();
  keepAwake();
}

// 播放时屏幕不熄. 只在 https 或 localhost 下有效; 浏览器不支持就算了.
async function keepAwake() {
  try {
    if (paused) { if (wakeLock) { await wakeLock.release(); wakeLock = null; } return; }
    if (!wakeLock && navigator.wakeLock && !document.hidden) {
      wakeLock = await navigator.wakeLock.request('screen');
      wakeLock.addEventListener('release', () => { wakeLock = null; });
    }
  } catch (e) {}
}

screenEl.addEventListener('click', (e) => {
  if (!lines.length) return;
  const box = screenEl.getBoundingClientRect();
  const x = (e.clientX - box.left) / box.width;
  if (x < 0.3) go(i - 1);
  else if (x > 0.7) go(i + 1);
  else togglePause();
});

speedBtn.addEventListener('click', (e) => {
  e.stopPropagation();                    // 不算在点屏幕里
  speed = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
  set(KEY_SPEED, speed);
  show();
  schedule();
});

document.addEventListener('keydown', (e) => {
  if (!lines.length) return;
  if (e.key === 'ArrowLeft') go(i - 1);
  else if (e.key === 'ArrowRight') go(i + 1);
  else if (e.key === ' ') { e.preventDefault(); togglePause(); }
});

// 切走时停表, 回来停在原处接着走
window.addEventListener('hashchange', () => { const n = parseInt(location.hash.slice(1), 10); if (n >= 1 && lines.length) go(n - 1); });

document.addEventListener('visibilitychange', () => { schedule(); keepAwake(); });

fetch('data/' + EP + '.json?v=' + (window.BUILD || ''))   // 指纹由导出脚本写进 index.html
  .then(r => r.json())
  .then(d => {
    lines = d.lines;
    // 地址末尾写 #句号 可以直接跳到那一句, 例如 …/#1 回到开头
    const jump = parseInt(location.hash.slice(1), 10);
    i = Math.min(jump >= 1 ? jump - 1 : (parseInt(get(KEY_I), 10) || 0), lines.length - 1);
    show();
    schedule();
    keepAwake();
  })
  .catch(() => { text.textContent = '读不到台词数据。'; });
