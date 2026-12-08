// 播放器: 换图换字, 自动往下走.
//   点中间: 暂停 / 继续      点右侧: 下一句      点左侧: 上一句
//   底下一排, 从左到右: 句号, "第 N 集", 速度档 (点了换档)
//   进度条: 拖到这一集的任意一句 (拖着只预览字, 松手才跳)      点 "第 N 集": 开目录, 换集
//   键盘 (电脑上): 空格 暂停, ← → 跳句, Esc 收起目录
//   地址末尾写 #57 跳到这一集的第 57 句, #ep02 跳到那一集的开头, #ep02-57 两样一起
//
// 数据都在 data/ 下, 由 tools/exports/export_json.py 生成:
//   index.json   {"episodes": ["ep01", "ep02", ...]}         有哪几集; 按这个顺序连着演
//   epNN.json    {"lines": [{zh, img, type, ...}, ...]}      一集的台词
// 一句的 type: 没有 = 普通台词;  "card" = 黑底白字的字卡;  "still" = 没有台词、只放图的画面;
//              "full" = 也是只放图, 但露出整帧, 连字幕带那一截 (骰子板之类, 字就在图里);
//              "cont" = 接着上一句: 话还没说完, 画面换了. 字和上一句一样, 只换图, 字不灭.

const LANG = 'zh';
const SPEEDS = [0.75, 1, 1.5, 2];
const RUN_MS = 700;                              // 只放图或者"续"的行, 表里"时长"不超过这么多毫秒的, 算连续帧里的一帧 (见 isFrame)
const BLINK = 150;                               // 相邻两句的字一模一样时, 换句之间字先灭这么久 (毫秒)
const AHEAD = 8;                                 // 往后先取几张图. 连点右侧时图跟得上, 靠的就是这个数; 一张约 30 KB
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
const seek = document.getElementById('seek');       // 集内进度条
const tocBtn = document.getElementById('tocBtn');   // 写着 "第 N 集" 的钮, 点了开目录
const toc = document.getElementById('toc');         // 目录: 盖住整屏的一层

let episodes = [];       // 集数清单
let cur = 0;             // 现在是第几集 (从 0 数)
let lines = [];          // 这一集的台词
let i = 0;               // 现在是第几句 (从 0 数)
let paused = false, timer = null, wakeLock = null;
let shown = '', blinkTimer = null;               // 屏幕上现在是哪一句 (集:句); 字灭掉之后再亮起来的闹钟
let onStage = '';                                // 台上真正显示着的是哪张图 (文件名); 取到了才算, 见 fit()
let ahead = new Map();                           // 先取回来备着的图: 文件名 -> Image. 拿在手里, 免得还没用上就被浏览器收走
let speed = SPEEDS.includes(parseFloat(get(KEY_SPEED))) ? parseFloat(get(KEY_SPEED)) : 1;

function get(k) { try { return localStorage.getItem(k); } catch (err) { return null; } }
function set(k, v) { try { localStorage.setItem(k, v); } catch (err) {} }

// 是不是整部的最后一句
function atEnd() {
  return i >= lines.length - 1 && cur >= episodes.length - 1;
}

// 一句停多久 (毫秒)
function dwell(line) {
  if (line.ms) return line.ms / speed;                                 // 表里"时长"一列指定了的, 照它
  const byLength = 600 + line[LANG].length * 90;                       // 按字数算
  if (line.type === 'card') return Math.max(byLength, 4000) / speed;   // 字卡至少 4 秒
  if (line.type === 'still' || line.type === 'full') return 2000 / speed;   // 只放图的 2 秒
  return byLength / speed;
}

// 进度条走过的那一段画到哪里: 把圆钮的位置 (0 最左, 1 最右) 写进 --f, style.css 照着画
function fill() {
  seek.style.setProperty('--f', (seek.value - 1) / Math.max(1, seek.max - 1));
}

// 整帧 (不裁字幕带) 露不露: 这一句是整帧, 而且它的图已经真的显示在台上了, 才露.
// 图是要花时间取的. 网慢或者跳得快的时候, 句子已经走到整帧这一句, 台上却还是前面某一句的图;
// 这时候要是照着句子的类型就把裁切放开, 露出来的是那张旧图底下的硬字幕. 所以新图没到之前不放开.
function fit() {
  const line = lines[i];
  if (line.type !== 'full') screenEl.classList.remove('full');         // 不是整帧的句子: 裁着
  else if (line.img === onStage) screenEl.classList.add('full');       // 整帧, 图也到了: 放开
  // 整帧, 图还没到: 台子先保持现在的样子. 上一句是普通台词, 就接着裁着;
  // 上一句也是整帧 (两块骰子板挨着), 就接着露着, 不缩回去再弹开.
}

// 一张图取到了、换上台了: 记下是哪一张, 再看要不要放开裁切
img.addEventListener('load', () => {
  onStage = decodeURIComponent(img.currentSrc.split('/').pop());
  if (lines.length) fit();
});

// 把第 i 句放上屏幕. 换了句、暂停了、换了速度档, 都走这里; 四件事各归各的, 要加新花样就加在对应的那一个里
function show() {
  showLine();                                                          // 台上的图, 底下的字
  showStatus();                                                        // 最底下那一排
  set(keyOf(episodes[cur]), i);                                        // 记下这一集看到第几句
  preload();                                                           // 后面的图先取回来
}

// 第 i 句的图和字
function showLine() {
  const line = lines[i];
  screenEl.classList.toggle('card', line.type === 'card');             // 字卡的样子在 style.css 里
  fit();                                                               // 整帧露不露, 看台上真正显示着的是哪张图
  // 换了一句, 字却和屏幕上的一模一样 (几个人先后说同一句话): 字先灭一瞬, 再连图带字一起亮, 看得出是新的一句.
  // "cont" 的行除外: 那是同一句话底下换了画面, 字留着不动
  const key = cur + ':' + i;
  const repeat = key !== shown && line.type !== 'cont' && line[LANG] !== '' && text.textContent === line[LANG];
  shown = key;
  clearTimeout(blinkTimer);
  if (repeat) { text.textContent = ''; blinkTimer = setTimeout(putLine, BLINK, line); }
  else putLine(line);
}

// 换图换字
function putLine(line) {
  if (line.img && !img.src.endsWith('img/' + line.img)) img.src = 'img/' + line.img;
  text.textContent = line[LANG];
}

// 最底下那一排: 提示语、句号、第几集、进度条、速度档
function showStatus() {
  hint.textContent = paused ? '暂停 · 点中间继续' : '';
  count.textContent = (i + 1) + ' / ' + lines.length;
  tocBtn.textContent = '第 ' + (cur + 1) + ' 集';                        // 第几集写在目录钮上
  seek.max = lines.length;                                             // 进度条跟着走: 先定上限, 再定位置
  seek.value = i + 1;
  fill();
  speedBtn.textContent = speed + '×';
}

// 把后面 AHEAD 张不一样的图先取回来, 换图时不闪, 连点右侧时也跟得上.
// 只留眼前这一窗: 已经在取的接着用, 不重取; 走过去了的放手 (浏览器自己的缓存里还有, 退回去不用再下).
function preload() {
  const keep = new Map();
  for (let k = i + 1; k < lines.length && keep.size < AHEAD; k++) {
    const f = lines[k].img;
    if (!f || f === lines[i].img || keep.has(f)) continue;
    let im = ahead.get(f);
    if (!im) { im = new Image(); im.src = 'img/' + f; }
    keep.set(f, im);
  }
  ahead = keep;
}

// 定闹钟: 到点走下一句
function schedule() {
  clearTimeout(timer);
  if (paused || document.hidden || !toc.hidden || atEnd()) return;     // 目录开着的时候也不往下走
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

// 第 k 句是不是连续帧里的一帧: 只放图 (画面 / 整帧) 或者"续", 表里"时长"填了, 而且很短.
// 这种行是一个动作拆出来的, 一帧只停一两百毫秒.
// "续"的那种: 一句话说着的时候画面一直在动 (人走近、头像往边上退), 字留着, 底下的图一帧一帧换.
function isFrame(k) {
  const line = lines[k];
  return !!line && (line.type === 'still' || line.type === 'full' || line.type === 'cont') && line.ms > 0 && line.ms <= RUN_MS;
}

// 读者亲手往后跳 (点右侧 / →). 正放着连续帧: 剩下的整段跳过, 落到它后面那一句.
// 从前一句点进来不算 —— 那是走到这一段的第一帧, 动作照常放.
// 暂停着的时候不跳, 一帧一帧走, 好停下来细看.
function stepNext() {
  if (paused || !isFrame(i)) { next(); return; }
  let k = i;
  while (isFrame(k)) k++;
  if (k < lines.length) go(k);
  else if (cur < episodes.length - 1) openEpisode(cur + 1, 0);
  else go(lines.length - 1);
}

// 读者亲手往回跳 (点左侧 / ←). 连续帧当成一整段:
//   上一句是一段连续帧 (刚看完它): 回到这一段的第一帧, 从头再放一遍;
//   正放着连续帧: 整段退过去, 落到这一段前面那一句.
// 退到当中某一帧上是没有用的: 它只停一百来毫秒, 手还没点第二下, 就又自己走回来了.
// 暂停着的时候不跳, 一帧一帧退.
function stepPrev() {
  if (paused) { prev(); return; }
  let k = i - 1;
  while (k >= 0 && isFrame(k)) k--;                                    // k: 这一段前面那一句 (上一句不是连续帧的话, 就是上一句)
  // 这一段要是"续"的帧, 带着字的那一句 (k) 是它的头一帧, 算在这一段里: 重放从它起, 退过去要再往前一句
  if (k >= 0 && lines[k + 1].type === 'cont' && isFrame(k + 1)) k--;
  if (!isFrame(i) && k < i - 1) go(k + 1);                             // 刚看完一段: 从它的第一帧重放
  else if (k >= 0) go(k);
  else if (cur > 0) openEpisode(cur - 1, -1);                          // 这一集开头就是连续帧 (或者本来就在第一句): 退回上一集
  else if (i > 0) go(0);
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
  if (x < 0.3) stepPrev();
  else if (x > 0.7) stepNext();
  else togglePause();
});

speedBtn.addEventListener('click', (ev) => {
  ev.stopPropagation();                                                // 不算在点屏幕里
  speed = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
  set(KEY_SPEED, speed);
  show();
  schedule();
});

// 进度条. 拖着的时候只预览那一句的字和句号, 图不换 (一集的图有好几 MB, 拖一趟不该全取一遍); 松手才真的跳过去.
seek.addEventListener('input', () => {
  if (!lines.length) return;
  fill();
  const n = seek.value - 1;
  if (n === i) { go(i); return; }                                      // 拖回了原处: 在原处松手浏览器不报 change, 所以这里就恢复原样
  clearTimeout(timer);                                                 // 拖的时候停表
  screenEl.classList.toggle('card', lines[n].type === 'card');
  text.textContent = lines[n][LANG];
  count.textContent = (n + 1) + ' / ' + lines.length;
});

// 松手 (或者焦点在进度条上时用键盘改了位置): 跳过去
seek.addEventListener('change', () => {
  if (!lines.length) return;
  shown = cur + ':' + (seek.value - 1);                                // 字已经预览在屏幕上了, 不算"和上一句一模一样", 免得灭一下
  go(seek.value - 1);
});

// 拖到一半被系统打断 (来电话之类), 浏览器不报 change: 当作没拖过
seek.addEventListener('pointercancel', () => { if (lines.length) go(i); });

seek.addEventListener('click', (ev) => ev.stopPropagation());          // 不算在点屏幕里

// 目录: 一集一个钮, 点了就从那一集的开头演. 目录开着的时候不往下演 (见 schedule), 收起来接着走.
function buildToc() {
  episodes.forEach((id, k) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = '第 ' + (k + 1) + ' 集';
    b.addEventListener('click', (ev) => {
      ev.stopPropagation();                                            // 不算在"点空白处"里
      toc.hidden = true;
      paused = false;
      openEpisode(k, 0);
      keepAwake();
    });
    toc.appendChild(b);
  });
  tocBtn.hidden = episodes.length < 2;                                 // 只有一集就用不着目录
}

function openToc() {
  [...toc.children].forEach((b, k) => b.classList.toggle('here', k === cur));   // 标出现在这一集
  toc.hidden = false;
  toc.children[cur].scrollIntoView({ block: 'center' });               // 集数多了要滚, 先滚到现在这一集
  schedule();                                                          // 停表
}

function closeToc() {
  toc.hidden = true;
  schedule();                                                          // 接着走, 这一句从头计时
}

tocBtn.addEventListener('click', (ev) => {
  ev.stopPropagation();                                                // 不算在点屏幕里
  if (lines.length) openToc();
});

toc.addEventListener('click', closeToc);                               // 点空白处收起

document.addEventListener('keydown', (ev) => {
  if (!lines.length) return;
  if (!toc.hidden) { if (ev.key === 'Escape') closeToc(); return; }    // 目录开着: 只认 Esc
  if (ev.key === 'ArrowLeft') { ev.preventDefault(); stepPrev(); }         // preventDefault: 焦点在进度条上时, 不让它自己再挪一格
  else if (ev.key === 'ArrowRight') { ev.preventDefault(); stepNext(); }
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
    buildToc();
    cur = Math.max(0, episodes.indexOf(get(KEY_EP)));                  // 上次看的那一集; 没有记录就是第一集
    if (!followHash()) openEpisode(cur);
    keepAwake();
  })
  .catch(() => { text.textContent = '读不到台词数据。'; });
