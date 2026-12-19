/* Paste into the browser console on the model page.
   Saves tripo_sources.json to Downloads: page text, image URLs, storage keys.
   Nothing is uploaded anywhere. */
(() => {
  const imgs = [...document.querySelectorAll('img')]
    .map(i => ({ src: i.currentSrc || i.src, w: i.naturalWidth, h: i.naturalHeight }))
    .filter(o => o.src && !o.src.startsWith('data:') && o.w >= 128);

  const data = {
    url: location.href,
    title: document.title,
    savedAt: new Date().toISOString(),
    text: document.body.innerText,
    textContent: document.body.textContent,
    images: imgs,
    inputs: [...document.querySelectorAll('input,textarea')].map(e => e.value).filter(Boolean),
    meta: {}
  };

  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    const v = localStorage.getItem(k) || '';
    data.meta[k] = v.slice(0, 4000);
  }

  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  a.download = 'page_sources.json';
  a.click();
  console.log('saved page_sources.json:', data.text.length, 'chars,', imgs.length, 'images');
})();
