// Сырой сбор постов из X без аккаунта и без ключей.
// 1) Открывает профиль в безголовом Chromium (как браузер без входа) и берёт ссылки на видимые посты (обычно 5).
// 2) По номеру каждого поста забирает полный дословный текст и точное время публикации.
// Отбор по персонам, темам и правилам делает модель по брифу, скрипт ничего не фильтрует, только помечает репосты.
//
// Запуск: node x_feed.js @файл_со_списком | handle1 handle2 ...  > posts.json
const fs = require('fs');
const { execSync } = require('child_process');
let pw;
try { pw = require('playwright'); } catch { pw = require(execSync('npm root -g').toString().trim() + '/playwright'); }

const sleep = ms => new Promise(r => setTimeout(r, ms));
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36';

function handlesFromArgs(args) {
  return args.flatMap(a => a.startsWith('@')
    ? fs.readFileSync(a.slice(1), 'utf8').split('\n').map(s => s.trim()).filter(s => s && !s.startsWith('#'))
    : [a]);
}

function toMsk(iso) {
  const d = new Date(new Date(iso).getTime() + 3 * 3600 * 1000);
  return d.toISOString().replace('T', ' ').slice(0, 19) + ' мск';
}

// Полный текст по номеру поста: fxtwitter отдаёт длинные посты целиком, CDN встраивания X как запасной вариант.
async function fetchPost(id) {
  try {
    const r = await fetch(`https://api.fxtwitter.com/status/${id}`, { headers: { 'user-agent': UA } });
    if (r.ok) {
      const t = (await r.json()).tweet;
      return {
        author: t.author?.screen_name, text: t.text, lang: t.lang,
        created_utc: new Date(t.created_timestamp * 1000).toISOString(),
        replying_to: t.replying_to || null,
        quote: t.quote ? { author: t.quote.author?.screen_name, url: t.quote.url, text: t.quote.text } : null,
        text_source: 'fxtwitter',
      };
    }
  } catch {}
  try {
    const r = await fetch(`https://cdn.syndication.twimg.com/tweet-result?id=${id}&token=a`, { headers: { 'user-agent': UA } });
    const d = await r.json();
    return { author: d.user?.screen_name, text: d.text, lang: d.lang, created_utc: new Date(d.created_at).toISOString(),
      text_source: 'x-syndication', text_may_be_truncated: Boolean(d.note_tweet) };
  } catch (e) {
    return { error: String(e) };
  }
}

(async () => {
  const handles = handlesFromArgs(process.argv.slice(2));
  const browser = await pw.chromium.launch({
    channel: 'chromium',
    proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY } : undefined,
    args: ['--disable-blink-features=AutomationControlled'],
  });
  const ctx = await browser.newContext({ userAgent: UA, locale: 'en-US', viewport: { width: 1280, height: 3000 } });
  const result = { collected_utc: new Date().toISOString(), accounts: [] };

  for (const handle of handles) {
    const page = await ctx.newPage();
    let ids = [], error = null;
    try {
      await page.goto(`https://x.com/${handle}`, { waitUntil: 'load', timeout: 60000 });
      await page.waitForSelector('article', { timeout: 30000 });
      await sleep(2000);
      ids = await page.$$eval('article', as => as
        .map(a => [...a.querySelectorAll('a')].map(x => x.href).find(h => /\/status\/\d+$/.test(h)))
        .filter(Boolean).map(h => h.match(/status\/(\d+)/)[1]));
    } catch (e) {
      error = String(e).split('\n')[0];
    }
    await page.close();

    const posts = [];
    for (const id of [...new Set(ids)]) {
      const p = await fetchPost(id);
      const own = p.author && p.author.toLowerCase() === handle.toLowerCase();
      posts.push({
        id, url: `https://x.com/${p.author || handle}/status/${id}`,
        repost: p.author ? !own : null,
        created_msk: p.created_utc ? toMsk(p.created_utc) : null,
        ...p,
      });
    }
    posts.sort((a, b) => (b.created_utc || '').localeCompare(a.created_utc || ''));
    result.accounts.push({ handle, error, posts });
    console.error(`${handle}: ${posts.length}${error ? ' ОШИБКА ' + error : ''}`);
    await sleep(1500);
  }

  await browser.close();
  console.log(JSON.stringify(result, null, 1));
})();
