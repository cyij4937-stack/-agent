// 스킨밤 겨울 캐러셀 (4:5, 1080x1350) 렌더러. 실행: node render.js
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const dir = __dirname;
const img = (f) => 'data:image/png;base64,' + fs.readFileSync(path.join(dir, 'src', f)).toString('base64');
const MODEL = img('model_clean.png');
const OUT = path.join(dir, 'cards');
fs.mkdirSync(OUT, { recursive: true });

const base = `
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&family=Noto+Serif+KR:wght@600;900&display=swap" rel="stylesheet">
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{width:1080px;height:1350px;overflow:hidden;position:relative;font-family:'Noto Sans KR',sans-serif;color:#3B2A2A;background:#FBF3EE}
.serif{font-family:'Noto Serif KR',serif}
.page{position:absolute;bottom:48px;right:64px;font-size:24px;letter-spacing:2px;color:#B58E86;font-weight:500}
.brand{position:absolute;bottom:48px;left:64px;font-size:24px;letter-spacing:6px;color:#B58E86;font-weight:700}
</style>`;

const cards = [
  // 1. 표지: 광채 피부 모델
  `${base}<style>
  .photo{position:absolute;inset:0;background:url(${MODEL}) center 30%/cover}
  .shade{position:absolute;left:0;right:0;top:0;height:640px;background:linear-gradient(180deg,rgba(251,243,238,.96) 0%,rgba(251,243,238,.85) 55%,rgba(251,243,238,0) 100%)}
  .txt{position:absolute;top:96px;left:72px;right:72px}
  .tag{display:inline-block;font-size:28px;font-weight:700;color:#fff;background:#C9776B;border-radius:40px;padding:10px 28px;margin-bottom:34px}
  h1{font-size:84px;line-height:1.22;font-weight:900;color:#3B2A2A}
  h1 em{font-style:normal;color:#C9776B}
  p{margin-top:26px;font-size:36px;font-weight:500;color:#6B4F4B}
  .page{color:#fff}
  </style>
  <div class="photo"></div><div class="shade"></div>
  <div class="txt"><span class="tag">❄ WINTER CARE</span>
  <h1 class="serif">겨울엔<br><em>저분자 콜라겐</em> 덩어리<br>크림 하나면 끝</h1>
  <p>바르는 순간, 촉촉한 보습 광채</p></div>
  <div class="page">01 / 03</div>`,

  // 2. 임상 결과 (제품 이미지 없이 타이포만)
  `${base}<style>
  .wrap{position:absolute;inset:0;padding:110px 72px}
  .tag{font-size:28px;font-weight:700;color:#C9776B;letter-spacing:3px}
  h2{margin-top:22px;font-size:66px;line-height:1.3;font-weight:900}
  .ring{position:absolute;left:50%;top:470px;transform:translateX(-50%);width:640px;height:640px;border-radius:50%;background:radial-gradient(circle,#fff 0%,#F6E3DC 72%);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
  .ring small{font-size:32px;font-weight:700;color:#6B4F4B}
  .num{font-size:230px;font-weight:900;color:#C9776B;line-height:1;letter-spacing:-8px;margin:6px 0}
  .num span{font-size:100px;letter-spacing:0}
  .ring b{font-size:50px;font-weight:900}
  .note{position:absolute;left:72px;right:72px;bottom:120px;font-size:22px;line-height:1.6;color:#9C7F79}
  </style>
  <div class="wrap"><div class="tag">CLINICAL TEST</div>
  <h2>콜라겐으로 채워<br>촉촉하게, 환하게</h2></div>
  <div class="ring"><small>인체적용시험 결과</small><div class="num">112<span>%</span></div><b>보습 개선*</b></div>
  <div class="note">* 피엔케이피부임상연구센타㈜ 인체적용시험 결과이며, 개인에 따라 차이가 있을 수 있습니다.</div>
  <div class="brand">SKIN BALM</div><div class="page">02 / 03</div>`,

  // 3. 사용법 + CTA
  `${base}<style>
  .wrap{position:absolute;inset:0;padding:120px 72px}
  .tag{font-size:28px;font-weight:700;color:#C9776B;letter-spacing:3px}
  h2{margin-top:22px;font-size:68px;line-height:1.3;font-weight:900}
  ol{list-style:none;margin-top:70px}
  li{display:flex;gap:30px;align-items:flex-start;margin-bottom:46px}
  li i{flex:none;width:76px;height:76px;border-radius:50%;background:#C9776B;color:#fff;font-style:normal;font-size:36px;font-weight:900;display:flex;align-items:center;justify-content:center}
  li div{font-size:38px;line-height:1.45;font-weight:500;padding-top:10px}
  li div b{font-weight:900}
  .cta{position:absolute;left:72px;right:72px;bottom:150px;background:#3B2A2A;color:#fff;border-radius:28px;padding:40px 48px;font-size:38px;font-weight:700;line-height:1.5}
  .cta span{color:#F2B8AC}
  </style>
  <div class="wrap"><div class="tag">HOW TO USE</div>
  <h2 class="serif">겨울 보습 루틴,<br>이렇게 바르세요</h2>
  <ol>
  <li><i>1</i><div><b>세안 후 마지막 단계</b><br>적당량을 덜어 얼굴 전체에</div></li>
  <li><i>2</i><div><b>가볍게 두드려 흡수</b><br>손바닥 온기로 감싸 주기</div></li>
  <li><i>3</i><div><b>건조한 부위는 한 번 더</b><br>볼·입가에 얇게 덧바르기</div></li>
  </ol></div>
  <div class="cta">올겨울 보습템, 저장해 두고<br><span>내 피부에 광채 채우기 ✨</span></div>
  <div class="brand">SKIN BALM</div><div class="page">03 / 03</div>`,
];

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1350 } });
  for (let i = 0; i < cards.length; i++) {
    await page.setContent(`<!doctype html><html><head><meta charset="utf-8"></head><body>${cards[i]}</body></html>`, { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    const out = path.join(OUT, `card_${String(i + 1).padStart(2, '0')}.png`);
    await page.screenshot({ path: out });
    console.log('saved', out);
  }
  await browser.close();
})();
