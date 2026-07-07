# 성분 정보 수집 워크플로우

네이버 쇼핑 제품의 상품정보제공고시 표를 수동 캡처 + Gemma 4 OCR로 수집하여 Graph RAG를 구축하는 프로세스입니다.

**최종 업데이트**: 2026-04-17  
**현재 등록 제품 수**: 185개 (전부 성분 완비)

---

## 개요

### 왜 수동 캡처인가?

네이버 스마트스토어 상품정보제공고시 표는 JavaScript SPA로 렌더링되며, Naver 서버가 헤드리스 브라우저를 적극 탐지·차단(CAPTCHA / 490 응답)합니다. Selenium stealth, Playwright, undetected-chromedriver 모두 동일하게 차단됩니다. 따라서 성분 이미지는 수동 캡처, 메타데이터(제품명/가격/URL)는 Naver Shopping API로 수집하는 분리 전략을 사용합니다.

### 왜 Gemma 4인가?

기존 PaddleOCR / EasyOCR 파이프라인은 오타율이 높았습니다 ("콜라건"→"콜라겐", "판테늘"→"판테놀"). Gemma 4:26b (Ollama)의 Vision 기능이 맥락 이해 기반 추출로 오타가 거의 없고, `key_ingredients` / `skin_type` / `features` / `product_type` / `volume` 을 한 번에 구조화해 반환합니다.

### 전체 흐름

```
Naver Shopping API
      ↓ (키워드 검색, smartstore.naver.com만 필터)
data/collection_targets.json  ←  제품 메타데이터 288개
      ↓ (수동: 상품정보제공고시 표 캡처)
data/new-cature/{ID}.jpg      ←  성분 캡처 이미지 (ID 기반 파일명)
      ↓
scripts/process_new_images.py (Gemma 4 via Ollama)
      ↓
data/all_processed_products.json  ←  185개 통합 (성분 완비)
      ↓
scripts/integrate_to_graph_rag.py --clean-start
      ↓
data/graph_rag_unified_cleaned.json  ←  추천 시스템에서 직접 사용
```

---

## 현재 데이터 구성

| 소스 | 제품 수 | 설명 |
|------|---------|------|
| `checklist` | 112개 | 기존 124개 수집분, Gemma 4 재처리 (12개 성분 추출 실패 → 제거) |
| `collection_targets` | 64개 | 신규 캡처 (new-cature/) |
| `1111_manual` | 9개 | 수동 수집 제품 (1111-cature/) |
| **합계** | **185개** | 전부 key_ingredients 완비 |

### Graph RAG 통계

```
제품 노드:      185개
성분 노드:      155개
엣지:          1,462개
  CONTAINS_INGREDIENT:  660개
  RECOMMENDED_FOR:      226개
  HAS_EFFECT:           200개
  HAS_USAGE_TIP:        175개
  기타:                 201개
파일 크기: 353.7 KB (data/graph_rag_unified_cleaned.json)
```

---

## 제품 노드 구조

Graph RAG의 `review_products` 노드에 포함되는 필드:

```json
{
  "id": "prod_11",
  "name": "살림백서 제로 PDRN 105 바쿠치올 세럼 30ml",
  "brand": "브랜드 미상",
  "category": "세럼",
  "description": "화이트닝, 피부진정, 주름케어, 피부탄력, 안티에이징",
  "price": 7500,
  "image_url": "https://shopping-phinf.pstatic.net/...",
  "product_link": "https://smartstore.naver.com/...",
  "volume": "30ml",
  "source_file": "naver_shopping_ocr",
  "mention_count": 1
}
```

> **브랜드**: 네이버 쇼핑 API의 brand 필드가 대부분 비어 있어 현재 "브랜드 미상" 상태. 향후 제품명에서 파싱 가능.

---

## 신규 제품 추가 방법

### 1단계: 수집 대상 확인

```bash
# collection_targets.json에서 아직 캡처 안 한 제품 확인
python3 -c "
import json
with open('data/collection_targets.json') as f:
    d = json.load(f)
not_done = [p for p in d['products'] if not p.get('collected')]
print(f'미수집: {len(not_done)}개')
for p in not_done[:10]:
    print(f'  ID {p[\"id\"]}: {p[\"product_name\"][:50]}')
    print(f'    {p[\"product_link\"]}')
"
```

### 2단계: 상품정보제공고시 표 캡처

1. `product_link` URL을 브라우저에서 열기
2. 스크롤 내려 상품정보제공고시 표 찾기
3. **파일명 규칙**: `{ID}.jpg` (예: `100.jpg`)
4. **저장 위치**: `data/new-cature/`

### 3단계: Gemma 4로 처리

```bash
# 새 이미지 처리 (collection_targets 기반)
python scripts/process_new_images.py
```

스크립트가 자동으로:
- `new-cature/` 이미지 → `collection_targets.json` ID 매칭
- `1111-cature/` 이미지 → 제품명 기반 신규 entry 생성
- `naver_products_checklist.json` (기존 124개) 병합
- `data/all_processed_products.json` 저장

### 4단계: Graph RAG 재구축

```bash
python scripts/integrate_to_graph_rag.py \
  --input data/all_processed_products.json \
  --output data/graph_rag_unified_cleaned.json \
  --clean-start
```

### 5단계: API 재시작

```bash
docker compose restart api
```

---

## 별도 경로(1111) 제품 추가

`collection_targets.json`에 없는 제품을 직접 추가할 때:

1. 성분 캡처 이미지 → `data/1111-cature/{제품명}.jpg`
2. 제품 이미지 (선택) → `data/1111/{제품명}.jpg`
3. `scripts/process_new_images.py` 실행

> 이 경로로 추가된 제품은 `price: 0`, `product_link: ""`으로 저장됩니다.

---

## 관련 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/process_new_images.py` | new-cature + 1111-cature 처리 후 통합 JSON 생성 |
| `scripts/process_images_gemma4.py` | checklist 기존 이미지 Gemma 4 재처리 (배치) |
| `scripts/integrate_to_graph_rag.py` | 통합 JSON → Graph RAG 변환 |
| `scripts/collect_products_with_info.py` | Naver API로 신규 수집 대상 URL 목록 생성 |

---

## 트러블슈팅

### key_ingredients 빈 배열
Gemma 4가 이미지에서 성분을 읽지 못한 경우. 주로:
- 성분표가 아닌 다른 이미지 (제품 사진, 효능 설명 이미지 등)
- 텍스트가 너무 작거나 흐린 이미지

→ 성분표가 보이는 화면을 다시 캡처하여 교체.

### Ollama 연결 오류
```bash
# Ollama 상태 확인
curl http://localhost:11113/api/tags
# 또는
docker compose logs ollama | tail -20
```

### 타임아웃 (90초 초과)
고해상도 이미지나 Ollama GPU 부하 시 발생. `process_new_images.py`의 `timeout` 값을 120으로 늘리거나 이미지를 압축.
