// Desenhos próprios do episódio 2: conta de Ford, decreto, mapas, copas e colheita.
// Os JPG já estão em assets/ep002-fordlandia/. Só é preciso rodar para mudar um desenho,
// em um computador com Node, Playwright, d3-geo, topojson-client e world-atlas:
//   node ferramentas/desenhos/ep002-fordlandia.js <pasta com node_modules> <pasta de saída>
// Contornos dos mapas: Natural Earth, domínio público.
const path = require('path');
const [, , base, saida] = process.argv;
const usar = m => require(require.resolve(m, { paths: [path.resolve(base)] }));
const { chromium } = require('playwright');
const { geoNaturalEarth1, geoPath, geoInterpolate } = usar('d3-geo');
const { feature } = usar('topojson-client');
const terra = usar('world-atlas/land-50m.json');
const C = { fundo: '#0B1118', preto: '#14191F', ouro: '#C6A15B', branco: '#F1EBDD', cinza: '#A6ADB5' };

const pagina = corpo => `<style>*{margin:0;box-sizing:border-box}body{width:1920px;height:1080px;background:
radial-gradient(ellipse at 50% 40%,#17212c,${C.fundo} 75%);font-family:'DejaVu Serif',serif;color:${C.branco};position:relative;overflow:hidden}
.t{position:absolute;left:0;right:0;text-align:center}.o{color:${C.ouro}}.c{color:${C.cinza}}</style>${corpo}`;

// A conta de Ford: as linhas se acumulam ao longo do episódio
const LINHAS = [['1927', 'Previsto', 'menos de US$ 2 milhões'], ['1929', 'Gasto até aqui', 'US$ 1,5 milhão'],
  ['1945', 'Gasto total', 'US$ 20 milhões'], ['1945', 'Recebido na venda', 'US$ 250 mil']];
const conta = n => pagina(`<div class="t o" style="top:120px;font-size:64px;font-weight:bold;letter-spacing:6px">A CONTA DE FORD</div>
<div style="position:absolute;left:300px;right:300px;top:225px;height:3px;background:${C.ouro}"></div>
${LINHAS.slice(0, n).map((l, i) => { const f = i === n - 1; return `<div style="position:absolute;left:300px;right:300px;top:${265 + i * 125}px;height:110px;display:flex;align-items:center;border-bottom:1px solid #A6ADB555;color:${f ? C.branco : C.cinza}">
<span style="width:190px;font-size:38px" class="o">${l[0]}</span><span style="flex:1;font-size:42px">${l[1]}</span><span style="font-size:${f ? 60 : 44}px;font-weight:bold">${l[2]}</span></div>`; }).join('')}`);

const decreto = destaque => pagina(`<div style="position:absolute;left:330px;right:330px;top:70px;height:800px;background:${C.branco};color:${C.preto};padding:60px 90px;box-shadow:0 20px 80px #000">
<div style="text-align:center;font-size:40px;font-weight:bold">DECRETO-LEI Nº 8.440</div>
<div style="text-align:center;font-size:26px;margin-top:10px">24 de dezembro de 1945</div><div style="width:160px;height:3px;background:${C.ouro};margin:28px auto"></div>
${destaque === 1 ? `<p style="font-size:34px;line-height:1.55">Art. 2º A aquisição será feita livre e desembaraçada de qualquer crédito de terceiros [...] e efetuada pelo preço já ajustado de</p><p style="font-size:66px;font-weight:bold;text-align:center;margin-top:36px;background:#C6A15B66">Cr$ 5.000.000,00</p>`
  : `<p style="font-size:34px;line-height:1.55">Art. 10. Parágrafo único. [...] correrão as despesas, até o máximo de</p><p style="font-size:66px;font-weight:bold;text-align:center;margin:30px 0;background:#C6A15B66">Cr$ 24.300.000,00</p><p style="font-size:34px;line-height:1.55">[...] com o custeio, durante dois anos, do acervo adquirido da Companhia Ford Industrial do Brasil.</p>`}
<div style="position:absolute;left:0;right:0;bottom:36px;text-align:center;font-size:22px;color:#555">Transcrição do texto publicado pela Câmara dos Deputados</div></div>`);

const L = { tapajos: [-55, -2.8, 'Tapajós'], londres: [-0.3, 51.5, 'Londres'], ceilao: [80.7, 7, 'Ceilão'], singapura: [103.8, 1.3, 'Singapura'], santos: [-46.3, -24, 'Santos'] };
const mapa = (titulo, sub, rotas, pontos) => {
  const p = geoNaturalEarth1().rotate([-22, 0]).scale(385).translate([960, 660]), g = geoPath(p);
  const linha = ([a, b]) => { const f = geoInterpolate(L[a], L[b]); return g({ type: 'LineString', coordinates: Array.from({ length: 60 }, (_, i) => f(i / 59)) }); };
  return pagina(`<svg width="1920" height="1080" style="position:absolute;left:0;top:0"><defs><marker id="s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" fill="${C.ouro}"/></marker></defs>
<path d="${g(feature(terra, terra.objects.land))}" fill="#2a3440" stroke="#4b5763" stroke-width="1"/>
${rotas.map(r => `<path d="${linha(r)}" fill="none" stroke="${C.ouro}" stroke-width="6" stroke-dasharray="16 10" marker-end="url(#s)"/>`).join('')}
${pontos.map(k => { const [x, y] = p(L[k]); return `<circle cx="${x}" cy="${y}" r="11" fill="${C.branco}" stroke="${C.fundo}" stroke-width="4"/><text x="${x}" y="${y + (k === 'londres' ? -26 : 52)}" text-anchor="middle" font-size="36" font-weight="bold" fill="${C.branco}" stroke="${C.fundo}" stroke-width="8" paint-order="stroke">${L[k][2]}</text>`; }).join('')}</svg>
<div style="position:absolute;left:0;right:0;top:0;height:210px;background:linear-gradient(${C.fundo} 55%,transparent)"></div>
<div class="t o" style="top:48px;font-size:62px;font-weight:bold">${titulo}</div><div class="t" style="top:132px;font-size:34px">${sub}</div><div class="t c" style="top:835px;font-size:24px">Trajeto ilustrativo</div>`);
};

// Copas vistas de cima: a mesma área, com 7 ou 200 seringueiras
const copas = (qtd, doente) => {
  let s = 7; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647, W = 1300, H = 590; let c = '';
  const copa = (x, y, r, cor) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${cor}" stroke="#0B1118" stroke-width="3"/><circle cx="${x}" cy="${y}" r="${r * 0.35}" fill="#0B111855"/>`;
  if (qtd === 7) {
    for (let i = 0; i < 420; i++) c += copa(rnd() * W, rnd() * H, 28 + rnd() * 26, ['#1f3a2e', '#274636', '#1a3228', '#2d4a36'][i % 4]);
    for (const [x, y] of [[140, 130], [470, 420], [660, 110], [900, 330], [1180, 120], [210, 480], [1140, 500]]) c += copa(x, y, 42, C.ouro);
  } else for (let i = 0; i < 20; i++) for (let j = 0; j < 10; j++) {
    const d = Math.hypot(i - 6, j - 4), mal = doente && d < 7.5 + rnd() * 3;
    c += copa(32.5 + i * 65, 29.5 + j * 59, 33, mal ? (d < 4 ? '#4a3a2c' : '#7a5a35') : C.ouro);
  }
  const [t, u] = qtd === 7 ? ['Na mata: 7 seringueiras', 'Entre centenas de outras árvores, cada uma longe da outra'] : doente ? ['O fungo passa de copa em copa', 'As folhas caem e as árvores definham'] : ['Em Fordlândia: 200 seringueiras', 'No mesmo espaço, copa encostada em copa'];
  return pagina(`<div class="t o" style="top:46px;font-size:60px;font-weight:bold">${t}</div><div class="t" style="top:128px;font-size:34px">${u}</div>
<svg width="${W}" height="${H}" style="position:absolute;left:310px;top:205px;border:3px solid ${C.ouro};background:#14251d">${c}</svg><div class="t c" style="top:812px;font-size:26px">Desenho ilustrativo de um acre visto de cima</div>`);
};

const colheita = pagina(`<div class="t o" style="top:90px;font-size:62px;font-weight:bold">A colheita de 1942</div>
<div style="position:absolute;left:260px;top:270px;font-size:38px">Produzido</div><div style="position:absolute;left:260px;top:330px;width:${Math.round(1400 * 750 / 38000)}px;height:110px;background:${C.ouro}"></div><div style="position:absolute;left:320px;top:352px;font-size:52px;font-weight:bold">750 toneladas</div>
<div style="position:absolute;left:260px;top:530px;font-size:38px">Necessário por ano</div><div style="position:absolute;left:260px;top:590px;width:1400px;height:110px;background:#4b5763"></div><div style="position:absolute;left:320px;top:612px;font-size:52px;font-weight:bold">38 mil toneladas</div>`);

const D = {
  'conta-1': conta(1), 'conta-2': conta(2), 'conta-3': conta(3), 'conta-4': conta(4), 'decreto-preco': decreto(1), 'decreto-custeio': decreto(2),
  'mapa-ida': mapa('1876: a árvore vai embora', 'Do Tapajós a Londres, e de lá para a Ásia', [['tapajos', 'londres'], ['londres', 'ceilao'], ['londres', 'singapura']], ['tapajos', 'londres', 'ceilao', 'singapura']),
  'mapa-volta': mapa('A árvore volta, como importada', 'Enxertos do Oriente chegam ao Tapajós', [['singapura', 'tapajos']], ['tapajos', 'singapura']),
  'mapa-1951': mapa('Maio de 1951', 'Borracha de Singapura chega a Santos', [['singapura', 'santos']], ['tapajos', 'singapura', 'santos']),
  'copas-mata': copas(7), 'copas-fileira': copas(200), 'copas-fungo': copas(200, true), colheita,
};
// Versões verticais, para os Shorts: o alto e o pé ficam livres para o gancho e a legenda
const alto = corpo => pagina(`<style>body{width:1080px;height:1920px}</style>${corpo}`);
const decretoV = (antes, valor, depois) => alto(`<div style="position:absolute;left:60px;right:60px;top:430px;height:840px;background:${C.branco};color:${C.preto};padding:46px 56px">
<div style="text-align:center;font-size:50px;font-weight:bold">DECRETO-LEI Nº 8.440</div><div style="text-align:center;font-size:32px;margin:8px 0 24px">24 de dezembro de 1945</div>
<p style="font-size:40px;line-height:1.45">${antes}</p><p style="font-size:72px;font-weight:bold;text-align:center;margin:30px -30px;background:#C6A15B66">${valor}</p><p style="font-size:40px;line-height:1.45">${depois}</p>
<div style="position:absolute;left:0;right:0;bottom:22px;text-align:center;font-size:24px;color:#555">Transcrição do texto publicado pela Câmara</div></div>`);
const copasV = (qtd, doente) => { const svg = copas(qtd, doente).match(/<svg[\s\S]*?<\/svg>/)[0].replace(/<svg[^>]*>/, `<svg viewBox="0 0 ${qtd === 7 ? 960 : 910} ${qtd === 7 ? 590 : 590}" preserveAspectRatio="xMidYMid slice" width="1000" height="640" style="position:absolute;left:40px;top:640px;border:4px solid ${C.ouro};background:#14251d">`);
  const [t, u] = qtd === 7 ? ['Na mata', '7 seringueiras por acre, longe umas das outras'] : doente ? ['O fungo avança', 'De copa em copa'] : ['Em Fordlândia', '200 seringueiras no mesmo espaço'];
  return alto(`<div class="t o" style="top:430px;font-size:76px;font-weight:bold">${t}</div><div class="t" style="top:545px;font-size:37px">${u}</div>${svg}<div class="t c" style="top:1296px;font-size:24px">Desenho ilustrativo de parte da área, visto de cima</div>`); };
const mapaV = mapa('', '', [['tapajos', 'londres'], ['londres', 'ceilao'], ['londres', 'singapura']], ['tapajos', 'londres', 'ceilao', 'singapura']).match(/<svg[\s\S]*?<\/svg>/)[0]
  .replace(/<svg[^>]*>/, '<svg viewBox="390 210 1190 822" width="1080" height="746" style="position:absolute;left:0;top:560px">');
Object.assign(D, {
  'decreto-preco-vertical': decretoV('Art. 2º A aquisição será [...] efetuada pelo preço já ajustado de', 'Cr$ 5.000.000,00', ''),
  'decreto-custeio-vertical': decretoV('Art. 10. [...] correrão as despesas, até o máximo de', 'Cr$ 24.300.000,00', '[...] com o custeio, durante dois anos, do acervo adquirido'),
  'copas-mata-vertical': copasV(7), 'copas-fileira-vertical': copasV(200), 'copas-fungo-vertical': copasV(200, true),
  'mapa-ida-vertical': alto(`<div class="t o" style="top:430px;font-size:64px;font-weight:bold">1876: a árvore vai embora</div>${mapaV}<div class="t c" style="top:1296px;font-size:24px">Trajeto ilustrativo</div>`),
});
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
  for (const [n, h] of Object.entries(D)) { await p.setViewportSize(n.endsWith('vertical') ? { width: 1080, height: 1920 } : { width: 1920, height: 1080 }); await p.setContent(h); await p.screenshot({ path: path.join(saida, `desenho-${n}.jpg`), type: 'jpeg', quality: 88 }); }
  await b.close(); console.log(Object.keys(D).length + ' desenhos');
})();
