/* 비밀번호 잠금 (제미나이 대시보드·Claude 정성분석 대시보드 공용)
 *
 * 왜 이렇게 하나: 이 저장소는 공개라서 화면에 비밀번호 창만 띄우면 원고 파일은 누구나 주소로 읽을 수 있다.
 * 그래서 원고 파일 자체를 암호화해 올리고, 비밀번호를 아는 사람의 브라우저에서만 푼다.
 *
 * 구조(공개키 방식):
 *  - lock/key.json: 공개키(pub) + 비밀번호로 잠근 개인키(priv). 비밀번호는 어디에도 저장하지 않는다.
 *  - 원고 파일(claude/qual/<코드>.json, claude/queue.json, qual/<코드>.json)은 {"drlock":1,...} 암호문.
 *    공개키만 있으면 누구나(예: 원고를 쓰는 Claude) 암호화할 수 있지만, 푸는 것은 비밀번호로만 된다.
 *  - 암호: 비밀번호 → PBKDF2-SHA256 60만 회 → AES-GCM으로 개인키 풀기. 파일마다 임시 ECDH P-256 키 →
 *    HKDF-SHA256 → AES-GCM-256, 본문은 gzip 후 암호화. 같은 형식으로 tools/seal.mjs(Node)가 암호화한다.
 *  - 푼 개인키는 기본으로 이 탭의 메모리에만 둔다. '이 기기에서 기억하기'를 고르면 꺼낼 수 없는(non-extractable)
 *    키로 이 브라우저 IndexedDB에 둔다. '잠그기'를 누르면 지운다.
 * key.json이 아직 없으면 비밀번호 만들기 화면을 보여 준다(만든 글자는 key.json에 넣을 공개 자료라 공유해도 된다).
 */
(function () {
  'use strict';
  const C = crypto.subtle;
  const te = new TextEncoder(); const td = new TextDecoder();
  const b64 = (buf) => { const a = new Uint8Array(buf); let s = ''; for (let i = 0; i < a.length; i += 0x8000) s += String.fromCharCode.apply(null, a.subarray(i, i + 0x8000)); return btoa(s); };
  const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  const ITER = 600000;
  const INFO = te.encode('drlock-v1');
  const base = (document.currentScript && document.currentScript.src) ? new URL('./', document.currentScript.src) : new URL('lock/', location.href);
  const root = new URL('../', base);

  async function gz(bytes, how) {
    const s = new Blob([bytes]).stream().pipeThrough(how === 'c' ? new CompressionStream('gzip') : new DecompressionStream('gzip'));
    return new Uint8Array(await new Response(s).arrayBuffer());
  }
  async function pwKey(pw, salt, iter) {
    const k = await C.importKey('raw', te.encode(pw.normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
    return C.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: iter }, k, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }
  async function fileKey(priv, pub, salt, use) {
    const bits = await C.deriveBits({ name: 'ECDH', public: pub }, priv, 256);
    const h = await C.importKey('raw', bits, 'HKDF', false, ['deriveKey']);
    return C.deriveKey({ name: 'HKDF', hash: 'SHA-256', salt, info: INFO }, h, { name: 'AES-GCM', length: 256 }, false, [use]);
  }
  const EC = { name: 'ECDH', namedCurve: 'P-256' };

  // ---------- 상태 ----------
  let KEYFILE = null; let PRIV = null; let PUB = null;
  let resolveReady; const ready = new Promise((r) => { resolveReady = r; });

  // ---------- IndexedDB(기억하기) ----------
  function idb() { return new Promise((res, rej) => { const q = indexedDB.open('drlock', 1); q.onupgradeneeded = () => q.result.createObjectStore('k'); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); }); }
  async function idbDo(mode, fn) { const db = await idb(); return new Promise((res, rej) => { const t = db.transaction('k', mode); const st = t.objectStore('k'); const q = fn(st); t.oncomplete = () => res(q && q.result); t.onerror = () => rej(t.error); }); }
  const idbGet = () => idbDo('readonly', (st) => st.get('priv')).catch(() => null);
  const idbPut = (v) => idbDo('readwrite', (st) => st.put(v, 'priv')).catch(() => null);
  const idbDel = () => idbDo('readwrite', (st) => st.delete('priv')).catch(() => null);

  // ---------- 풀기·잠그기 ----------
  async function unlockWith(pw) {
    const k = KEYFILE;
    const aes = await pwKey(pw, unb64(k.salt), k.iter || ITER);
    let jwk;
    try { jwk = JSON.parse(td.decode(await C.decrypt({ name: 'AES-GCM', iv: unb64(k.priv.iv) }, aes, unb64(k.priv.ct)))); }
    catch (e) { return null; }
    return jwk;
  }
  const impPriv = (jwk) => C.importKey('jwk', jwk, EC, false, ['deriveBits']);
  // 기억하지 않을 때: 이 탭(sessionStorage)에만 둔다. 같은 탭에서 다른 대시보드로 옮겨 가도 다시 묻지 않고, 탭을 닫으면 사라진다.
  const SS = 'drlock:s';
  const ssGet = () => { try { return JSON.parse(sessionStorage.getItem(SS) || 'null'); } catch (e) { return null; } };
  const ssPut = (v) => { try { sessionStorage.setItem(SS, JSON.stringify(v)); } catch (e) {} };
  const ssDel = () => { try { sessionStorage.removeItem(SS); } catch (e) {} };
  async function open(obj) {
    if (!obj || obj.drlock !== 1) return obj;
    if (!PRIV) await ready;
    const epk = await C.importKey('jwk', obj.epk, EC, false, []);
    const salt = unb64(obj.salt);
    const key = await fileKey(PRIV, epk, salt, 'decrypt');
    const plain = await C.decrypt({ name: 'AES-GCM', iv: unb64(obj.iv) }, key, unb64(obj.ct));
    return JSON.parse(td.decode(obj.z ? await gz(plain, 'd') : new Uint8Array(plain)));
  }
  async function seal(value) {
    if (!PUB) throw new Error('잠금 공개키가 없어요');
    const eph = await C.generateKey(EC, true, ['deriveBits']);
    const salt = crypto.getRandomValues(new Uint8Array(16)); const iv = crypto.getRandomValues(new Uint8Array(12));
    const key = await fileKey(eph.privateKey, PUB, salt, 'encrypt');
    const z = await gz(te.encode(JSON.stringify(value)), 'c');
    const ct = await C.encrypt({ name: 'AES-GCM', iv }, key, z);
    return { drlock: 1, v: 1, z: 1, epk: await C.exportKey('jwk', eph.publicKey), salt: b64(salt), iv: b64(iv), ct: b64(ct) };
  }
  async function lockNow() { PRIV = null; ssDel(); await idbDel(); location.reload(); }

  // ---------- 화면 ----------
  const css = `
  html.drlocked body > *:not(#drlock){display:none !important}
  #drlock{position:fixed;inset:0;z-index:99999;background:#f4f6fa;display:flex;align-items:center;justify-content:center;font-family:inherit;padding:16px}
  #drlock .box{background:#fff;border:1px solid #d8dee9;border-radius:12px;max-width:440px;width:100%;padding:26px 24px;box-shadow:0 6px 24px rgba(20,30,60,.08)}
  #drlock h2{margin:0 0 6px;font-size:20px} #drlock p{margin:6px 0;color:#555;font-size:14px;line-height:1.6}
  #drlock input[type=password]{width:100%;box-sizing:border-box;font-size:16px;padding:10px 12px;margin:8px 0;border:1px solid #c5ccd8;border-radius:8px}
  #drlock button{font-size:15px;padding:9px 16px;border-radius:8px;border:0;background:#2456d6;color:#fff;cursor:pointer;margin-top:6px}
  #drlock button.sub{background:#e8ecf4;color:#223}
  #drlock label{font-size:13px;color:#444;display:block;margin:6px 0}
  #drlock .err{color:#c0262d;font-size:14px;min-height:20px} #drlock .ok{color:#137a3a}
  #drlock textarea{width:100%;box-sizing:border-box;height:120px;font-size:12px;font-family:monospace;margin:8px 0}
  .drlock-btn{position:fixed;right:12px;bottom:12px;z-index:9999;font-size:12px;text-decoration:none;padding:6px 10px;border-radius:16px;border:1px solid #c5ccd8;background:#fff;color:#334;cursor:pointer}`;
  function style() { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); }
  function el(html) { const d = document.createElement('div'); d.id = 'drlock'; d.innerHTML = '<div class="box">' + html + '</div>'; document.body.appendChild(d); return d; }
  const $ = (id) => document.getElementById(id);

  function showUnlock() {
    const d = el(`<h2>🔒 비밀번호를 넣어 주세요</h2>
      <p>주인만 볼 수 있는 화면이에요. 한 번 넣으면 다른 대시보드도 모두 열려요.</p>
      <form id="drlForm" autocomplete="off"><input id="drlPw" type="password" autocomplete="current-password" placeholder="비밀번호" autofocus>
      <label><input id="drlRemember" type="checkbox" checked> 이 기기에서 기억하기 (내 컴퓨터·휴대폰에서만 켜 두세요. 끄면 이 탭을 닫을 때까지만 열려요)</label>
      <div id="drlErr" class="err"></div><button type="submit">열기</button></form>`);
    $('drlPw').focus();
    $('drlForm').addEventListener('submit', async (ev) => {
      ev.preventDefault(); const pw = $('drlPw').value; if (!pw) return;
      $('drlErr').className = 'err'; $('drlErr').textContent = '확인 중…';
      const jwk = await unlockWith(pw);
      if (!jwk) { $('drlErr').textContent = '비밀번호가 맞지 않아요.'; $('drlPw').select(); return; }
      $('drlPw').value = '';
      const k = await impPriv(jwk);
      if ($('drlRemember').checked) await idbPut({ k, x: KEYFILE.pub.x }); else ssPut({ jwk, x: KEYFILE.pub.x });
      done(k); d.remove();
    });
  }

  function showSetup(change) {
    const d = el(`<h2>🔑 비밀번호 ${change ? '바꾸기' : '만들기'}</h2>
      <p>${change ? '새로 쓸 비밀번호를 정해 주세요. 지금 비밀번호는 Claude가 새 열쇠를 넣을 때까지 그대로 쓰여요.' : '아직 비밀번호가 없어요. 앞으로 쓸 비밀번호를 정해 주세요.'} <b>10글자 이상</b>, 다른 곳에서 쓰지 않는 문장형을 권해요(예: 띄어쓰기 섞인 짧은 문장).</p>
      <p>비밀번호는 이 화면 밖으로 나가지 않아요. 잊어버리면 되찾을 수 없으니 따로 적어 두세요.</p>
      <form id="drlSet" autocomplete="off"><input id="drlP1" type="password" autocomplete="new-password" placeholder="새 비밀번호">
      <input id="drlP2" type="password" autocomplete="new-password" placeholder="한 번 더"><div id="drlErr" class="err"></div>
      <button type="submit">만들기</button></form><div id="drlOut"></div>`);
    $('drlSet').addEventListener('submit', async (ev) => {
      ev.preventDefault(); const a = $('drlP1').value, b = $('drlP2').value; const e = $('drlErr');
      if (a.length < 10) { e.textContent = '10글자 이상으로 정해 주세요.'; return; }
      if (a !== b) { e.textContent = '두 칸이 달라요.'; return; }
      e.className = 'err'; e.textContent = '만드는 중…';
      const kp = await C.generateKey(EC, true, ['deriveBits']);
      const salt = crypto.getRandomValues(new Uint8Array(16)); const iv = crypto.getRandomValues(new Uint8Array(12));
      const aes = await pwKey(a, salt, ITER);
      const privJwk = await C.exportKey('jwk', kp.privateKey);
      const ct = await C.encrypt({ name: 'AES-GCM', iv }, aes, te.encode(JSON.stringify(privJwk)));
      const out = { drlock_key: 1, made: new Date().toISOString().slice(0, 10), iter: ITER, salt: b64(salt), pub: await C.exportKey('jwk', kp.publicKey), priv: { iv: b64(iv), ct: b64(ct) } };
      $('drlP1').value = ''; $('drlP2').value = ''; $('drlSet').style.display = 'none';
      const txt = JSON.stringify(out);
      $('drlOut').innerHTML = `<p class="ok"><b>다 됐어요.</b> 아래 글자를 모두 복사해 Claude에게 보내 주세요.</p>
        <p>이 글자는 비밀번호로 잠긴 열쇠라서 보내도 괜찮아요. <b>비밀번호 자체는 절대 보내지 마세요.</b></p>
        <textarea id="drlTxt" readonly></textarea><button id="drlCopy" type="button">복사하기</button>`;
      $('drlTxt').value = txt;
      $('drlCopy').addEventListener('click', async () => { try { await navigator.clipboard.writeText(txt); } catch (x) { $('drlTxt').select(); document.execCommand('copy'); } $('drlCopy').textContent = '복사했어요'; });
    });
  }

  function done(k) {
    PRIV = k; document.documentElement.classList.remove('drlocked');
    const b = document.createElement('button'); b.className = 'drlock-btn'; b.type = 'button'; b.textContent = '🔒 잠그기'; b.title = '이 기기에 기억한 열쇠를 지우고 잠가요';
    b.addEventListener('click', lockNow); document.body.appendChild(b);
    const c = document.createElement('a'); c.className = 'drlock-btn'; c.style.right = '96px'; c.textContent = '🔑 비밀번호 바꾸기';
    const u = new URL(location.href); u.searchParams.set('setpw', '1'); c.href = u.toString(); document.body.appendChild(c);
    resolveReady(true);
  }

  async function start() {
    try {
      const r = await fetch(new URL('key.json?v=' + Date.now(), base), { cache: 'no-store' });
      if (r.ok) { const k = await r.json(); if (k && k.drlock_key === 1) KEYFILE = k; }
    } catch (e) {}
    if (!KEYFILE || new URLSearchParams(location.search).has('setpw')) { showSetup(!!KEYFILE); return; }
    PUB = await C.importKey('jwk', KEYFILE.pub, EC, true, []);
    const saved = await idbGet();
    if (saved && saved.k && saved.x === KEYFILE.pub.x) { done(saved.k); return; }
    if (saved) await idbDel();  // 비밀번호를 새로 만든 뒤 남은 옛 열쇠
    const ss = ssGet();
    if (ss && ss.jwk && ss.x === KEYFILE.pub.x) { try { done(await impPriv(ss.jwk)); return; } catch (e) {} }
    if (ss) ssDel();
    showUnlock();
  }

  document.documentElement.classList.add('drlocked'); style();
  window.DRLock = { ready, open, seal, lock: lockNow, hasKey: () => !!PUB };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
