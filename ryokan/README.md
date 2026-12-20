# 아타미 가성비 료칸 최저가 달력

가족탕 + 석식 + 조식을 갖춘 숙소만 골라, 2인 1실 1박 기준 1인당 최저가를 날짜별 달력으로 보여주는 사이트.

## 구조

| 파일 | 하는 일 |
|---|---|
| `data/hotels.json` | 직접 고른 숙소 목록 (가족탕 여부는 API로 못 거르므로 여기서 관리) |
| `data/manual.json` | 자란 등 API 없는 사이트에서 직접 확인한 가격 |
| `scripts/update.py` | 위 두 파일 + 라쿠텐 API 결과를 합쳐 `data/prices.json` 생성 |
| `index.html` | `data/prices.json`을 읽어 달력 표시 (GitHub Pages) |
| `.github/workflows/update.yml` | 매일 06:13(JST) 자동 갱신 후 커밋 |

## 설정

1. 이 폴더를 GitHub 공개 저장소로 올리고 Settings → Pages에서 main 브랜치 루트를 켠다.
2. 라쿠텐 웹서비스 앱을 등록한다. "허용된 웹사이트"에 GitHub Pages 주소(예: `https://아이디.github.io`)를 넣는다.
   - 2026년 11월 9일부터 관리 화면(UI 포털)이 멈춰 있어 새 앱 등록이 안 된다. 복구 공지는 https://rakuten-webservice.tumblr.com/ 에서 확인.
3. 저장소 Settings → Secrets and variables → Actions:
   - Secrets: `RAKUTEN_APP_ID`, `RAKUTEN_ACCESS_KEY`, (선택) `RAKUTEN_AFFILIATE_ID`
   - Variables: `SITE_URL` = 2번에 넣은 주소
4. Actions 탭에서 `update-prices`를 수동 실행(Run workflow)해 첫 데이터를 받는다.

키가 없어도 워크플로는 돌아가고, `manual.json`의 가격만으로 달력이 만들어진다.

## 숙소 추가

`data/hotels.json`에 한 줄 추가. `rakutenNo`는 라쿠텐 트래블 숙소 페이지 주소의 숫자
(`travel.rakuten.co.jp/HOTEL/32113/` → `32113`).

## 로컬 실행

```
python -m unittest discover -s tests
python scripts/update.py          # 키 없으면 manual.json만 반영
python -m http.server             # http://localhost:8000 에서 확인
```

## API 사용량

날짜 하나당 요청 1번(숙소 15곳까지 한 번에). 2~3월 59일이면 하루 59번, 요청 간격 1.1초라 약 1분.
라쿠텐 API는 applicationId당 초당 1회 제한, 무료.

## 주의

- 공휴일은 `index.html`의 `HOLIDAYS`에 2027년 2~3월만 들어 있다. 다른 달을 추가하면 같이 늘릴 것.
- 페이지 하단의 "Supported by Rakuten Developers" 표기는 라쿠텐 웹서비스 이용 조건이라 지우지 말 것.
