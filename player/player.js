// 播放器: 换图换字, 自动往下走.
//   点中间: 暂停 / 继续      点右侧: 下一句      点左侧: 上一句      右下角: 速度档
//   键盘 (电脑上): 空格 暂停, ← → 跳句
//   地址末尾写 #57 跳到这一集的第 57 句, #ep02 跳到那一集的开头, #ep02-57 两样一起
//
// 数据都在 data/ 下, 由 tools/exports/export_json.py 生成:
//   index.json   {"episodes": ["ep01", "ep02", ...]}         有哪几集; 按这个顺序连着演
//   epNN.json    {"lines": [{zh, img, type, ...}, ...]}      一集的台词
// 一句的 type: 没有 = 普通台词;  "card" = 黑底白字的字卡;  "still" = 没有台词、只放图的画面.

const LANG = 'zh';
const SPEEDS = [0.75, 1, 1.5, 2];
const BUILD = window.BUILD || '';                // 内容指纹, 导出脚本写在 index.html 里; 挂在地址后面, 防旧缓存
// 下面三样只记在读者自己的浏览器里
const KEY_SPEED = 'yukkuri.speed';               // 速度档, 选过就记住
const KEY_EP = 'yukkuri.ep';                     // 上次看的是哪一集
const keyOf = (id) => 'yukkuri.' + id + '.i';    // 每一集各自停在第几句

const img = document.getElementById('img');
const text = document.getElementById('text');
const hint = document.getElementById('hint');
const count = document.getElementById('count');
const speedBtn = document.getElementById('speed');
const screenEl = document.getElementById('screen');

let episodes = [];       // 集数清单
let cur = 0;             // 现在是第几集 (从 0 数)
let lines = [];          // 这一集的台词
let i = 0;               // 现在是第几句 (从 0 数)
let paused = false, timer = null, wakeLock = null;
let speed = SPEEDS.includes(parseFloat(get(KEY_SPEED))) ? parseFloat(get(KEY_SPEED)) : 1;

function get(k) { try { return localStorage.getItem(k); } catch (err) { return null; } }
function set(k, v) { try { localStorage.setItem(k, v); } catch (err) {} }

// 是不是整部的最后一句
function atEnd() {
  return i >= lines.length - 1 && cur >= episodes.length - 1;
}

// 一句停多久 (毫秒)
function dwell(line) {
  const byLength = 600 + line[LANG].length * 90;                       // 按字数算
  if (line.type === 'card') return Math.max(byLength, 4000) / speed;   // 字卡至少 4 秒
  if (line.type === 'still') return 2000 / speed;                      // 无字画面 2 秒
  return byLength / speed;
}

// 把第 i 句放上屏幕
function show() {
  const line = lines[i];
  screenEl.classList.toggle('card', line.type === 'card');             // 字卡的样子在 style.css 里
  if (line.img && !img.src.endsWith('img/' + line.img)) img.src = 'img/' + line.img;
  text.textContent = line[LANG];
  hint.textContent = paused ? '暂停 · 点中间继续' : '';
  count.textContent = (episodes.length > 1 ? '第 ' + (cur + 1) + ' 集 · ' : '') + (i + 1) + ' / ' + lines.length;
  speedBtn.textContent = speed + '×';
  set(keyOf(episodes[cur]), i);
  // 先把下一张图取回来, 换图时不闪
  const after = lines[i + 1];
  if (after && after.img && after.img !== line.img) new Image().src = 'img/' + after.img;
}

// 定闹钟: 到点走下一句
function schedule() {
  clearTimeout(timer);
  if (paused || document.hidden || atEnd()) return;
  timer = setTimeout(next, dwell(lines[i]));
}

// 跳到这一集的第 n 句 (从 0 数), 这一句从头计时
function go(n) {
  i = Math.max(0, Math.min(lines.length - 1, n));
  show();
  schedule();
}

// 换到第 k 集. at 是从第几句开始: 不给, 就回到这一集上次停的地方; 负数从末尾倒着数 (-1 是最后一句)
function openEpisode(k, at) {
  clearTimeout(timer);
  return fetch('data/' + episodes[k] + '.json?v=' + BUILD)
    .then((r) => r.json())
    .then((d) => {
      cur = k;
      lines = d.lines;
      set(KEY_EP, episodes[cur]);
      if (at === undefined) at = parseInt(get(keyOf(episodes[cur])), 10) || 0;
      go(at < 0 ? lines.length + at : at);
    })
    .catch(() => { text.textContent = '读不到台词数据。'; });
}

function next() {
  if (i < lines.length - 1) go(i + 1);
  else if (cur < episodes.length - 1) openEpisode(cur + 1, 0);         // 这一集演完, 接下一集
}

function prev() {
  if (i > 0) go(i - 1);
  else if (cur > 0) openEpisode(cur - 1, -1);                          // 退回上一集的最后一句
}

function togglePause() {
  if (atEnd()) { paused = false; openEpisode(0, 0); return; }          // 全部演完了再点, 从头来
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
  } catch (err) {}
}

// 地址末尾写了 #57 / #ep02 / #ep02-57 就照着跳, 返回 true; 没写返回 false
function followHash() {
  const m = location.hash.match(/^#(ep\d+)?-?(\d+)?$/);
  if (!m || (!m[1] && !m[2])) return false;
  const k = m[1] ? episodes.indexOf(m[1]) : cur;                       // 没写集, 就是当前这一集
  openEpisode(k < 0 ? cur : k, m[2] ? parseInt(m[2], 10) - 1 : 0);
  return true;
}

screenEl.addEventListener('click', (ev) => {
  if (!lines.length) return;
  const box = screenEl.getBoundingClientRect();
  const x = (ev.clientX - box.left) / box.width;
  if (x < 0.3) prev();
  else if (x > 0.7) next();
  else togglePause();
});

speedBtn.addEventListener('click', (ev) => {
  ev.stopPropagation();                                                // 不算在点屏幕里
  speed = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
  set(KEY_SPEED, speed);
  show();
  schedule();
});

document.addEventListener('keydown', (ev) => {
  if (!lines.length) return;
  if (ev.key === 'ArrowLeft') prev();
  else if (ev.key === 'ArrowRight') next();
  else if (ev.key === ' ') { ev.preventDefault(); togglePause(); }
});

window.addEventListener('hashchange', followHash);

// 切走时停表, 回来停在原处接着走
document.addEventListener('visibilitychange', () => { if (lines.length) schedule(); keepAwake(); });

// 开场: 先取集数清单, 再打开该看的那一集
fetch('data/index.json?v=' + BUILD)
  .then((r) => r.json())
  .then((d) => {
    episodes = d.episodes;
    cur = Math.max(0, episodes.indexOf(get(KEY_EP)));                  // 上次看的那一集; 没有记录就是第一集
    if (!followHash()) openEpisode(cur);
    keepAwake();
  })
  .catch(() => { text.textContent = '读不到台词数据。'; });
