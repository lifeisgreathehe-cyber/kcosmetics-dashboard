// 방문자 집계(GoatCounter, 무료·쿠키 없음). 모든 대시보드가 nav.js를 통해 자동으로 불러온다.
// 집계 결과 보기: https://kdash.goatcounter.com (GoatCounter 가입 때 코드 kdash로 만든 사이트)
// 코드를 바꿔야 하면 아래 CODE 한 줄만 고치면 된다.
(function(){
  var CODE='kdash';
  if(window.__gcLoaded) return; window.__gcLoaded=true;
  if(!/github\.io$/.test(location.hostname)) return; // 로컬 미리보기는 세지 않음
  var g=document.createElement('script');
  g.async=true; g.src='https://gc.zgo.at/count.js';
  g.setAttribute('data-goatcounter','https://'+CODE+'.goatcounter.com/count');
  document.head.appendChild(g);
})();
