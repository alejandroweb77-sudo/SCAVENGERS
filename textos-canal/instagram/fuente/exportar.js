const { chromium } = require('playwright');
const base = '/Users/alejandroalvarez/Work/SCAVENGERS-pr2/textos-canal/instagram/';
(async () => {
  const b = await chromium.launch({ channel: 'chrome' });
  const p = await b.newPage({ viewport: { width: 1200, height: 2000 }, deviceScaleFactor: 1 });
  await p.goto('file://' + base + 'fuente/placas.html');
  await p.waitForTimeout(1500);
  const ids = await p.$$eval('section.placa', els => els.map(e => e.id));
  for (const id of ids) {
    const dir = id.startsWith('carrusel') ? 'carrusel/' : id.startsWith('posteo') ? 'posteos/' : 'historias/';
    const el = await p.$('#' + id);
    await el.screenshot({ path: base + dir + id + '.png' });
    console.log(dir + id);
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
