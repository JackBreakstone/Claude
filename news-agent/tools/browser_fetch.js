// Fetch pages through real Chromium; args: outdir url1 url2 ... (name=url)
const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim()+'/playwright');
const fs=require('fs');
(async()=>{
  const [out,...items]=process.argv.slice(2);
  const b=await chromium.launch({channel:'chromium',proxy:{server:process.env.HTTPS_PROXY},args:['--disable-blink-features=AutomationControlled']});
  const ctx=await b.newContext({userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36',locale:'en-US'});
  for(const it of items){const i=it.indexOf('=');const name=it.slice(0,i),url=it.slice(i+1);
    const p=await ctx.newPage(); let st='';
    try{const r=await p.goto(url,{waitUntil:'domcontentloaded',timeout:60000}); st=r&&r.status(); await p.waitForTimeout(6000); fs.writeFileSync(`${out}/${name}.html`,await p.content());}catch(e){st='ERR '+String(e).slice(0,80)}
    console.log(name,st,(fs.existsSync(`${out}/${name}.html`)?fs.statSync(`${out}/${name}.html`).size:0)); await p.close();}
  await b.close();
})();
