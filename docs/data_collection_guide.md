# Graph RAG 데이터 수집 가이드

네이버 쇼핑 API와 식약처 공개 데이터를 활용하여 Graph RAG 데이터를 확장하는 전체 프로세스입니다.

---

## 📋 개요

### 목표
- 현재 75개 제품 → 200+ 제품 확장
- 제품명 + 성분 + 가격 + 이미지 정보 확보

### 데이터 소스
1. **네이버 쇼핑 API** (제품 기본 정보)
   - 제품명, 브랜드, 가격, 이미지, 카테고리
   - 하루 25,000회 무료 호출
   - 합법적 사용 (공식 API)

2. **식약처 공개 데이터** (성분 정보)
   - 전성분 리스트
   - 효능/효과
   - 제품 유형

3. **Fuzzy Matching** (데이터 통합)
   - RapidFuzz를 사용한 제품명 매칭
   - 70점 이상 유사도 자동 매칭

---

## 🚀 실행 순서

### 1️⃣ 네이버 개발자센터 등록 (5분)

#### Step 1: 계정 생성 및 애플리케이션 등록
1. https://developers.naver.com/ 접속
2. 로그인 후 **Application** → **애플리케이션 등록**
3. 정보 입력:
   - 애플리케이션 이름: `cosmetic-multi-agent`
   - 사용 API: ✅ **검색** → **쇼핑**
   - 환경: ✅ **WEB 설정** → `http://localhost:8014`

4. **등록하기** 클릭

#### Step 2: API 키 저장
등록 완료 후 표시되는 **Client ID**와 **Client Secret**을 복사합니다.

#### Step 3: .env 파일 설정
프로젝트 루트에 `.env` 파일 생성 (또는 기존 파일에 추가):

```bash
# 네이버 쇼핑 API
NAVER_CLIENT_ID=your_client_id_here
NAVER_CLIENT_SECRET=your_client_secret_here
```

📖 자세한 가이드: [docs/naver_api_setup.md](./naver_api_setup.md)

---

### 2️⃣ 필요 패키지 설치

```bash
pip install requests rapidfuzz pandas openpyxl
```

또는:

```bash
pip install -r requirements.txt
```

---

### 3️⃣ 네이버 쇼핑 데이터 수집

```bash
python scripts/collect_naver_shopping.py
```

**출력**:
- `data/naver_shopping/naver_products.json`
- 예상 수집량: 1,000+ 제품

**소요 시간**: 약 2-3분

**확인 사항**:
```bash
# 수집된 데이터 확인
cat data/naver_shopping/naver_products.json | jq '. | length'
```

---

### 4️⃣ 식약처 데이터 다운로드 (수동)

#### Option A: Excel 다운로드 (즉시 사용 가능)

1. https://www.nifds.go.kr/cosmetic/ 접속
2. 메뉴:
   - **화장품 안전정보** 또는
   - **기능성화장품 정보**
3. 검색 후 **Excel 다운로드** 버튼 클릭
4. 다운로드한 파일을 `data/mfds/` 디렉토리에 저장

```bash
# 디렉토리 생성
mkdir -p data/mfds

# 파일 이동 (예시)
mv ~/Downloads/화장품제품정보_20260331.xlsx data/mfds/
```

#### Option B: API 사용 (활성화 대기 중)

MFDS API 키 활성화 대기 중. 활성화 후 자동 수집 가능.

---

### 5️⃣ 식약처 데이터 파싱

```bash
python scripts/parse_mfds_excel.py
```

**입력**: `data/mfds/*.xlsx` (또는 `.xls`)

**출력**: `data/mfds/mfds_products.json`

**주의사항**:
- Excel 파일의 컬럼명이 다를 수 있음 (스크립트가 자동 매핑 시도)
- 컬럼 매핑이 실패하면 스크립트 내 `column_mapping` 수정 필요

---

### 6️⃣ 제품 매칭 (Fuzzy Matching)

```bash
python scripts/match_products.py
```

**입력**:
- `data/naver_shopping/naver_products.json`
- `data/mfds/mfds_products.json`

**출력**: `data/matched/matched_products.json`

**매칭 알고리즘**:
- RapidFuzz `token_sort_ratio` (단어 순서 무시)
- 임계값: 70점 이상

**매칭 예시**:
```
네이버: "라로슈포제 시카플라스트 밤 B5+ 100ml"
   ↓ (매칭 점수: 85점)
식약처: "시카플라스트밤비파이브플러스"
```

**예상 매칭률**: 70-80%

---

### 7️⃣ Graph RAG 형식 변환

```bash
python scripts/convert_to_graph_rag.py
```

**입력**:
- `data/matched/matched_products.json`
- `data/graph_rag_unified_cleaned.json` (기존 Graph RAG)

**출력**:
- `data/graph_rag_unified_cleaned.json` (업데이트됨)
- `data/backups/graph_rag_backup_YYYYMMDD.json` (백업)

**작업 내용**:
1. 기존 Graph RAG 백업
2. 새 제품 노드 추가 (`review_products`)
3. 새 성분 노드 추가 (없는 경우만)
4. 제품 → 성분 엣지 추가 (`CONTAINS_INGREDIENT`)
5. 메타데이터 업데이트

---

### 8️⃣ 백엔드 재시작

```bash
# Docker Compose 사용 시
docker compose restart api

# 또는 직접 실행 시
# (FastAPI 서버를 재시작하여 새 데이터 로드)
```

---

### 9️⃣ 테스트

프론트엔드에서 새로운 제품이 추천되는지 확인:

```
사용자: "세럼 추천해줘"
→ 새로 추가된 제품들이 포함된 추천 결과 확인
```

---

## 📊 예상 결과

| 항목 | 실행 전 | 실행 후 | 증가량 |
|------|---------|---------|--------|
| 제품 수 | 75개 | 200-300개 | +125-225개 |
| 성분 수 | 75개 | 100-150개 | +25-75개 |
| 엣지 수 | 976개 | 2,000-3,000개 | +1,024-2,024개 |

**매칭 통계 예시**:
```
전체 제품: 1,234개
매칭 성공: 876개 (71.0%)
매칭 실패: 358개 (29.0%)

평균 매칭 점수: 83.5점
```

---

## ⚠️ 주의사항

### API 사용량
- 네이버 쇼핑 API: 하루 25,000회 제한
- 현재 스크립트: 약 1,500-2,000회 호출 (여유 있음)

### 데이터 품질
- 네이버 쇼핑 데이터는 정확하지 않을 수 있음 (판매자 입력)
- 식약처 데이터는 공식 데이터로 신뢰도 높음
- Fuzzy Matching 점수가 낮으면 (70-79점) 수동 검증 권장

### 백업
- Graph RAG 변환 전 자동 백업됨 (`data/backups/`)
- 문제 발생 시 백업 파일로 복원 가능

---

## 🔧 트러블슈팅

### 네이버 API 403 에러
```
❌ API 요청 실패: 403 Forbidden
```

**해결**:
- `.env` 파일에 API 키가 올바르게 설정되었는지 확인
- 네이버 개발자센터에서 애플리케이션 상태 확인
- API 사용량 초과 여부 확인

### Excel 파일 파싱 실패
```
❌ '제품명' 컬럼을 찾을 수 없습니다.
```

**해결**:
- Excel 파일의 컬럼명 확인 (첫 행)
- `scripts/parse_mfds_excel.py`의 `column_mapping` 수정

### 매칭률이 낮음 (<50%)
```
매칭 성공: 123개 (12.3%)
```

**해결**:
- `scripts/match_products.py`의 `MATCH_THRESHOLD` 값 낮추기 (70 → 60)
- 제품명 정규화 로직 개선 (브랜드명 제거, 용량 제거 등)

### Graph RAG 로드 실패
```
❌ 기존 Graph RAG 데이터가 없습니다.
```

**해결**:
- `data/graph_rag_unified_cleaned.json` 파일 존재 확인
- 백업에서 복원: `cp data/backups/graph_rag_backup_*.json data/graph_rag_unified_cleaned.json`

---

## 📝 스크립트 파일 목록

| 스크립트 | 설명 | 입력 | 출력 |
|----------|------|------|------|
| `collect_naver_shopping.py` | 네이버 쇼핑 API 데이터 수집 | 없음 | `naver_products.json` |
| `parse_mfds_excel.py` | 식약처 Excel 파싱 | `*.xlsx` | `mfds_products.json` |
| `match_products.py` | Fuzzy Matching | 위 2개 | `matched_products.json` |
| `convert_to_graph_rag.py` | Graph RAG 변환 | `matched_products.json` | `graph_rag_unified_cleaned.json` |

---

## 🎯 다음 단계

데이터 수집 완료 후:

1. **데이터 품질 검증**
   - 추천 결과 수동 테스트
   - 성분 정보 정확성 확인

2. **추가 데이터 소스**
   - 올리브영 API (파트너 신청)
   - 쿠팡 파트너스 API
   - 화해 API (공식 제공 시)

3. **자동화**
   - 주기적 데이터 업데이트 (cron job)
   - API 활성화 시 자동 수집 스크립트

---

**작성일**: 2026-03-31
**버전**: 1.0
