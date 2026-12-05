// 133 ta bayroqni SVG dan 1280px PNG ga chizish (Playwright + Chromium). SVG: github.com/hampusborgos/country-flags/svg/<kod>.svg
// Ishlatish: kodlar /tmp/fl/yangi.txt da, SVG lar /tmp/fl/svg/ da; natija /tmp/flr/*.png va nisbat.json -> repo bayroqlar/ ga ko'chiriladi.
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ deviceScaleFactor: 1 });
  const kodlar = fs.readFileSync('/tmp/fl/yangi.txt', 'utf8').trim().split(/\s+/);
  const nis = {};
  for (const k of kodlar) {
    const svg = fs.readFileSync(`/tmp/fl/svg/${k}.svg`, 'utf8');
    await p.setContent(`<html><body style="margin:0;background:#fff"><img id="i" src="data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}"></body></html>`);
    await p.waitForFunction(() => document.getElementById('i').complete);
    const [w, h] = await p.evaluate(() => { const i = document.getElementById('i'); return [i.naturalWidth, i.naturalHeight]; });
    const W = 1280, H = Math.round(W * h / w);
    await p.setViewportSize({ width: W, height: H });
    await p.evaluate(([W, H]) => { const i = document.getElementById('i'); i.style.width = W + 'px'; i.style.height = H + 'px'; i.style.display='block'; }, [W, H]);
    await p.screenshot({ path: `/tmp/flr/${k}.png`, clip: { x: 0, y: 0, width: W, height: H } });
    nis[k] = w / h;
  }
  fs.writeFileSync('/tmp/flr/nisbat.json', JSON.stringify(nis));
  await b.close();
})();
