({boyut, kenarlar}) => {
  const main = document.querySelector('main');
  if (!main) return ['Kadraj için main öğesi gerekli.'];
  const kare = main.getBoundingClientRect();
  const [w, h] = boyut;
  if (Math.abs(kare.width - w) > 1 || Math.abs(kare.height - h) > 1 ||
      Math.abs(kare.x) > 1 || Math.abs(kare.y) > 1) {
    return [`main, ${w}×${h} kadrajını doldurmalı (${kare.width.toFixed(1)}×${kare.height.toFixed(1)}, x=${kare.x.toFixed(1)}, y=${kare.y.toFixed(1)}).`];
  }
  const [ust, sag, alt, sol] = kenarlar;
  const hatalar = new Set();
  const disarida = r => (r.left < sol - 1 || r.right > w - sag + 1 ||
                         r.top < ust - 1 || r.bottom > h - alt + 1);
  const kesen = /^(hidden|clip|scroll|auto)$/;
  const gorunurKutu = (el, r) => {
    let left = r.left, right = r.right, top = r.top, bottom = r.bottom;
    for (let ebeveyn = el.parentElement; ebeveyn && ebeveyn !== main; ebeveyn = ebeveyn.parentElement) {
      const stil = getComputedStyle(ebeveyn);
      const kx = kesen.test(stil.overflowX);
      const ky = kesen.test(stil.overflowY);
      if (!kx && !ky) continue;
      const c = ebeveyn.getBoundingClientRect();
      if (kx) {
        left = Math.max(left, c.left);
        right = Math.min(right, c.right);
      }
      if (ky) {
        top = Math.max(top, c.top);
        bottom = Math.min(bottom, c.bottom);
      }
    }
    if (right - left <= .5 || bottom - top <= .5) return null;
    return {left, right, top, bottom};
  };
  const gorunur = el => {
    if (el.closest('script,style,template,noscript,[data-dekor]')) return false;
    if (getComputedStyle(el).visibility !== 'visible') return false;
    for (let ebeveyn = el; ebeveyn; ebeveyn = ebeveyn.parentElement) {
      const stil = getComputedStyle(ebeveyn);
      if (stil.display === 'none' || Number(stil.opacity) <= .01) return false;
    }
    return true;
  };
  const ad = el => (el.getAttribute('aria-label') || el.textContent.trim() || el.localName).slice(0, 50);

  for (const el of main.querySelectorAll('[data-okunur], [data-onemli]')) {
    if (!gorunur(el)) continue;
    if (el.hasAttribute('data-onemli')) {
      const kutu = gorunurKutu(el, el.getBoundingClientRect());
      if (kutu && disarida(kutu)) {
        hatalar.add(`Önemli görsel güvenli alanın dışında: ${ad(el)}`);
      }
    }
    const stil = getComputedStyle(el);
    if ((stil.overflowX !== 'visible' && el.scrollWidth > el.clientWidth + 1) ||
        (stil.overflowY !== 'visible' && el.scrollHeight > el.clientHeight + 1)) {
      hatalar.add(`İçerik kutuya sığmıyor: ${ad(el)}`);
    }
  }
  for (const el of main.querySelectorAll('canvas, img, svg, video')) {
    if (gorunur(el) && !el.closest('[data-onemli]')) {
      hatalar.add(`Görsel için data-onemli veya data-dekor gerekli: ${ad(el)}`);
    }
  }

  const metin = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  const aralik = document.createRange();
  for (let dugum = metin.nextNode(); dugum; dugum = metin.nextNode()) {
    const icerik = dugum.textContent.trim();
    if (!icerik || !gorunur(dugum.parentElement)) continue;
    aralik.selectNodeContents(dugum);
    for (const r of aralik.getClientRects()) {
      if (r.width <= 0 || r.height <= 0) continue;
      const kutu = gorunurKutu(dugum.parentElement, r);
      if (kutu && disarida(kutu)) {
        hatalar.add(`Metin güvenli alanın dışında: ${icerik.slice(0, 50)}`);
        break;
      }
    }
  }
  return [...hatalar];
}
