# UI/UX 디자인 가이드

**마지막 업데이트**: 2026-03-31

## 개요

이 문서는 **일관된 사용자 경험**을 위한 UI/UX 디자인 가이드입니다.

**목적**:
- 디자인 시스템 정의
- 일관된 시각적 언어
- 개발-디자인 협업 촉진

**대상**:
- 프론트엔드 개발자
- UI/UX 디자이너
- 제품 매니저

---

## 1. 디자인 원칙 (Design Principles)

### 1.1 핵심 원칙

1. **명확성** (Clarity)
   - 사용자가 무엇을 해야 하는지 즉시 알 수 있어야 함
   - 모호한 레이블, 아이콘 사용 금지

2. **일관성** (Consistency)
   - 같은 요소는 같은 방식으로 작동
   - 플랫폼 규칙 준수 (iOS HIG, Material Design)

3. **효율성** (Efficiency)
   - 최소 클릭으로 목표 달성
   - 자주 사용하는 기능은 쉽게 접근

4. **피드백** (Feedback)
   - 모든 액션에 즉각적 피드백
   - 로딩 상태 명확히 표시

5. **용서** (Forgiveness)
   - 실수를 쉽게 되돌릴 수 있어야 함
   - 파괴적 액션 전 확인 요청

---

## 2. 색상 시스템 (Color System)

### 2.1 브랜드 색상

```css
/* Primary - 주요 액션, 브랜드 아이덴티티 */
--primary-50:  #eff6ff;
--primary-100: #dbeafe;
--primary-500: #3b82f6;  /* 주 색상 */
--primary-600: #2563eb;
--primary-700: #1d4ed8;

/* Secondary - 보조 요소 */
--secondary-50:  #f5f3ff;
--secondary-500: #8b5cf6;
--secondary-700: #6d28d9;

/* Accent - 강조, CTA */
--accent-500: #ec4899;  /* 핑크/자홍 */
--accent-600: #db2777;
```

**사용 가이드**:
- **Primary**: 주요 버튼, 링크, 아이콘
- **Secondary**: 태그, 배지, 보조 버튼
- **Accent**: CTA 버튼, 중요 알림, 하이라이트

---

### 2.2 의미론적 색상 (Semantic Colors)

```css
/* Success - 성공, 긍정 */
--success-50:  #f0fdf4;
--success-500: #22c55e;
--success-700: #15803d;

/* Warning - 주의, 경고 */
--warning-50:  #fffbeb;
--warning-500: #f59e0b;
--warning-700: #b45309;

/* Error - 오류, 위험 */
--error-50:  #fef2f2;
--error-500: #ef4444;
--error-700: #b91c1c;

/* Info - 정보 */
--info-50:  #eff6ff;
--info-500: #3b82f6;
--info-700: #1d4ed8;
```

**사용 예시**:
```tsx
// Success 메시지
<Alert variant="success">
  추천이 완료되었습니다!
</Alert>

// Error 메시지
<Alert variant="error">
  이미지 업로드에 실패했습니다.
</Alert>
```

---

### 2.3 중립 색상 (Neutral Colors)

```css
/* Gray Scale */
--gray-50:  #f9fafb;
--gray-100: #f3f4f6;
--gray-200: #e5e7eb;
--gray-300: #d1d5db;
--gray-400: #9ca3af;
--gray-500: #6b7280;
--gray-600: #4b5563;
--gray-700: #374151;
--gray-800: #1f2937;
--gray-900: #111827;
```

**사용 가이드**:
- **50-100**: 배경 (라이트 모드)
- **200-300**: 구분선, 비활성 상태
- **400-600**: 보조 텍스트, 아이콘
- **700-900**: 주 텍스트 (라이트 모드)

---

### 2.4 다크 모드 (Dark Mode)

```css
/* Dark Mode Palette */
--dark-bg-primary:   #0f172a;  /* 주 배경 */
--dark-bg-secondary: #1e293b;  /* 카드, 패널 */
--dark-bg-tertiary:  #334155;  /* 호버 상태 */

--dark-text-primary:   #f1f5f9;  /* 주 텍스트 */
--dark-text-secondary: #cbd5e1;  /* 보조 텍스트 */
--dark-text-tertiary:  #94a3b8;  /* 비활성 텍스트 */
```

**구현**:
```css
@media (prefers-color-scheme: dark) {
  :root {
    --bg-primary: var(--dark-bg-primary);
    --text-primary: var(--dark-text-primary);
  }
}
```

---

## 3. 타이포그래피 (Typography)

### 3.1 폰트 패밀리

```css
/* 기본 폰트 */
--font-sans: 'Pretendard', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;

/* 코드/숫자 */
--font-mono: 'JetBrains Mono', 'Fira Code', monospace;
```

**로드 방법**:
```html
<!-- index.html -->
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css" />
```

---

### 3.2 타입 스케일 (Type Scale)

| 레벨 | 크기 | 용도 | 클래스명 |
|------|------|------|----------|
| **Display** | 3rem (48px) | 랜딩 페이지 헤더 | `text-5xl` |
| **H1** | 2rem (32px) | 페이지 제목 | `text-3xl` |
| **H2** | 1.5rem (24px) | 섹션 제목 | `text-2xl` |
| **H3** | 1.25rem (20px) | 카드 제목 | `text-xl` |
| **Body** | 1rem (16px) | 본문 | `text-base` |
| **Small** | 0.875rem (14px) | 보조 텍스트 | `text-sm` |
| **Caption** | 0.75rem (12px) | 캡션, 라벨 | `text-xs` |

**예시**:
```tsx
<h1 className="text-3xl font-bold text-gray-900">
  내 피부에 맞는 화장품 찾기
</h1>
<p className="text-base text-gray-600">
  AI가 당신의 피부를 분석하고 추천해드립니다.
</p>
```

---

### 3.3 폰트 웨이트 (Font Weight)

| 웨이트 | 값 | 용도 | 클래스명 |
|--------|-----|------|----------|
| Regular | 400 | 본문 | `font-normal` |
| Medium | 500 | 강조 텍스트 | `font-medium` |
| Semibold | 600 | 버튼, 링크 | `font-semibold` |
| Bold | 700 | 제목 | `font-bold` |

---

### 3.4 줄 높이 (Line Height)

| 용도 | 값 | 클래스명 |
|------|-----|----------|
| 제목 | 1.2 | `leading-tight` |
| 본문 | 1.6 | `leading-relaxed` |
| 캡션 | 1.4 | `leading-normal` |

---

## 4. 간격 시스템 (Spacing System)

### 4.1 간격 스케일 (8px 기반)

| 레벨 | 크기 | 용도 | 클래스명 |
|------|------|------|----------|
| 0 | 0px | 간격 없음 | `m-0`, `p-0` |
| 1 | 4px | 아이콘-텍스트 | `m-1`, `p-1` |
| 2 | 8px | 버튼 내부 | `m-2`, `p-2` |
| 3 | 12px | 카드 내부 | `m-3`, `p-3` |
| 4 | 16px | 컴포넌트 간 | `m-4`, `p-4` |
| 6 | 24px | 섹션 간 | `m-6`, `p-6` |
| 8 | 32px | 큰 섹션 | `m-8`, `p-8` |
| 12 | 48px | 페이지 여백 | `m-12`, `p-12` |

**예시**:
```tsx
// 카드 내부 간격
<div className="p-4 space-y-3">
  <h3 className="text-xl font-semibold">제품명</h3>
  <p className="text-sm text-gray-600">설명</p>
</div>

// 섹션 간 간격
<section className="space-y-6">
  <div>섹션 1</div>
  <div>섹션 2</div>
</section>
```

---

## 5. 컴포넌트 가이드

### 5.1 버튼 (Button)

#### Variants

**Primary** - 주요 액션
```tsx
<Button variant="primary" size="md">
  추천 받기
</Button>
```
- 색상: `bg-primary-500`, `hover:bg-primary-600`
- 텍스트: `text-white`, `font-semibold`

**Secondary** - 보조 액션
```tsx
<Button variant="secondary" size="md">
  취소
</Button>
```
- 색상: `bg-gray-100`, `hover:bg-gray-200`
- 텍스트: `text-gray-700`

**Ghost** - 최소 강조
```tsx
<Button variant="ghost" size="md">
  더보기
</Button>
```
- 색상: `bg-transparent`, `hover:bg-gray-100`
- 텍스트: `text-gray-600`

#### Sizes

| 크기 | 높이 | 패딩 | 폰트 크기 | 클래스명 |
|------|------|------|-----------|----------|
| sm | 32px | 8px 12px | 14px | `size="sm"` |
| md | 40px | 10px 16px | 16px | `size="md"` |
| lg | 48px | 12px 20px | 18px | `size="lg"` |

---

### 5.2 입력 필드 (Input)

```tsx
<Input
  type="text"
  placeholder="피부 고민을 입력하세요"
  disabled={false}
  error="올바른 형식이 아닙니다"
/>
```

**상태**:
- **Default**: `border-gray-300`, `focus:border-primary-500`
- **Error**: `border-error-500`, `focus:ring-error-500`
- **Disabled**: `bg-gray-100`, `cursor-not-allowed`

---

### 5.3 카드 (Card)

```tsx
<Card className="p-6">
  <CardHeader>
    <h3 className="text-xl font-semibold">제품명</h3>
  </CardHeader>
  <CardContent>
    <p className="text-gray-600">설명...</p>
  </CardContent>
  <CardFooter>
    <Button>상세 보기</Button>
  </CardFooter>
</Card>
```

**스타일**:
- 배경: `bg-white`
- 테두리: `border border-gray-200`, `rounded-lg`
- 그림자: `shadow-sm`, `hover:shadow-md`
- 전환: `transition-shadow duration-200`

---

### 5.4 알림 (Alert)

```tsx
<Alert variant="success" dismissible>
  <AlertIcon />
  <AlertTitle>성공</AlertTitle>
  <AlertDescription>
    추천이 완료되었습니다.
  </AlertDescription>
</Alert>
```

**Variants**:
- **Success**: `bg-success-50`, `border-success-500`, `text-success-700`
- **Warning**: `bg-warning-50`, `border-warning-500`, `text-warning-700`
- **Error**: `bg-error-50`, `border-error-500`, `text-error-700`
- **Info**: `bg-info-50`, `border-info-500`, `text-info-700`

---

### 5.5 뱃지 (Badge)

```tsx
<Badge variant="success" size="sm">
  민감성 피부 적합
</Badge>
```

**Variants**:
- **Default**: `bg-gray-100`, `text-gray-700`
- **Primary**: `bg-primary-100`, `text-primary-700`
- **Success**: `bg-success-100`, `text-success-700`
- **Warning**: `bg-warning-100`, `text-warning-700`

---

## 6. 인터랙션 패턴 (Interaction Patterns)

### 6.1 호버 상태 (Hover)

**원칙**:
- 모든 클릭 가능한 요소는 호버 상태 제공
- 색상 변경 또는 그림자 추가

**예시**:
```css
/* 버튼 */
.button:hover {
  background-color: var(--primary-600);
  transform: translateY(-1px);
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

/* 카드 */
.card:hover {
  box-shadow: 0 10px 15px rgba(0, 0, 0, 0.1);
}
```

---

### 6.2 포커스 상태 (Focus)

**원칙**:
- 키보드 네비게이션 지원
- 명확한 포커스 링 (ring)

**예시**:
```css
.input:focus {
  outline: none;
  border-color: var(--primary-500);
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
}
```

---

### 6.3 로딩 상태 (Loading)

**스켈레톤 UI** - 콘텐츠 로드 중
```tsx
<Skeleton className="h-24 w-full rounded-lg" />
```

**스피너** - 액션 실행 중
```tsx
<Button disabled>
  <Spinner className="mr-2" />
  처리 중...
</Button>
```

**프로그레스 바** - 진행 상황
```tsx
<Progress value={60} max={100} />
```

---

### 6.4 전환 효과 (Transitions)

**기본 전환**:
```css
.transition-default {
  transition: all 150ms cubic-bezier(0.4, 0, 0.2, 1);
}
```

**색상 전환**:
```css
.transition-colors {
  transition: color 150ms, background-color 150ms;
}
```

**변형 전환**:
```css
.transition-transform {
  transition: transform 150ms;
}
```

---

## 7. 레이아웃 (Layout)

### 7.1 그리드 시스템

**12 컬럼 그리드** (TailwindCSS)
```tsx
<div className="grid grid-cols-12 gap-4">
  <div className="col-span-12 md:col-span-8">메인 콘텐츠</div>
  <div className="col-span-12 md:col-span-4">사이드바</div>
</div>
```

---

### 7.2 컨테이너

| 크기 | Max Width | 사용처 |
|------|-----------|--------|
| sm | 640px | 모바일 |
| md | 768px | 태블릿 |
| lg | 1024px | 데스크톱 |
| xl | 1280px | 큰 화면 |

```tsx
<div className="container mx-auto px-4 max-w-7xl">
  콘텐츠
</div>
```

---

### 7.3 반응형 브레이크포인트

| 이름 | 최소 너비 | 기기 |
|------|-----------|------|
| sm | 640px | 모바일 (가로) |
| md | 768px | 태블릿 |
| lg | 1024px | 데스크톱 |
| xl | 1280px | 큰 화면 |
| 2xl | 1536px | 초대형 화면 |

**예시**:
```tsx
<div className="text-sm md:text-base lg:text-lg">
  반응형 텍스트
</div>
```

---

## 8. 아이콘 (Icons)

### 8.1 아이콘 라이브러리

**사용**: [Lucide React](https://lucide.dev/)
```tsx
import { Heart, Share2, ShoppingCart } from 'lucide-react';

<Heart className="w-5 h-5 text-error-500" />
```

### 8.2 아이콘 크기

| 크기 | 클래스 | 용도 |
|------|--------|------|
| 16px | `w-4 h-4` | 인라인 텍스트 |
| 20px | `w-5 h-5` | 버튼 |
| 24px | `w-6 h-6` | 헤더, 네비게이션 |
| 32px | `w-8 h-8` | 대형 버튼 |

---

## 9. 모션 & 애니메이션 (Motion)

### 9.1 애니메이션 원칙

1. **의도적** - 모든 모션은 목적이 있어야 함
2. **빠름** - 150-300ms 이내
3. **자연스러움** - Easing 함수 사용

### 9.2 Framer Motion 예시

**페이드 인**:
```tsx
<motion.div
  initial={{ opacity: 0 }}
  animate={{ opacity: 1 }}
  transition={{ duration: 0.3 }}
>
  콘텐츠
</motion.div>
```

**슬라이드 인**:
```tsx
<motion.div
  initial={{ x: -20, opacity: 0 }}
  animate={{ x: 0, opacity: 1 }}
  transition={{ duration: 0.3 }}
>
  콘텐츠
</motion.div>
```

**스케일 애니메이션**:
```tsx
<motion.button
  whileHover={{ scale: 1.05 }}
  whileTap={{ scale: 0.95 }}
>
  버튼
</motion.button>
```

---

## 10. 접근성 (Accessibility)

### 10.1 키보드 네비게이션

- [ ] Tab으로 모든 인터랙티브 요소 접근 가능
- [ ] Enter/Space로 버튼 활성화
- [ ] Escape로 모달 닫기
- [ ] 포커스 순서가 논리적

### 10.2 ARIA 레이블

```tsx
// 아이콘 버튼
<button aria-label="좋아요">
  <Heart className="w-5 h-5" />
</button>

// 로딩 상태
<div role="status" aria-live="polite">
  <Spinner /> 로딩 중...
</div>

// 알림
<div role="alert" aria-live="assertive">
  오류가 발생했습니다.
</div>
```

### 10.3 색상 대비

**WCAG 2.1 기준**:
- **AA**: 4.5:1 (일반 텍스트), 3:1 (큰 텍스트)
- **AAA**: 7:1 (일반 텍스트), 4.5:1 (큰 텍스트)

**검증 도구**: [WebAIM Contrast Checker](https://webaim.org/resources/contrastchecker/)

---

## 11. 모바일 디자인

### 11.1 터치 타겟

**최소 크기**: 44×44px (Apple HIG), 48×48px (Material Design)

```tsx
<button className="min-h-[44px] min-w-[44px] p-2">
  버튼
</button>
```

### 11.2 스와이프 제스처

**예시**: 제품 카드 스와이프
```tsx
<motion.div
  drag="x"
  dragConstraints={{ left: -100, right: 100 }}
  onDragEnd={(event, info) => {
    if (info.offset.x > 100) handleSwipeRight();
    if (info.offset.x < -100) handleSwipeLeft();
  }}
>
  카드
</motion.div>
```

---

## 12. 성능 최적화

### 12.1 이미지 최적화

- **포맷**: WebP (폴백: JPEG)
- **로딩**: `loading="lazy"`
- **크기**: srcset으로 반응형 이미지

```tsx
<img
  src="product.webp"
  srcSet="product-320w.webp 320w, product-640w.webp 640w"
  sizes="(max-width: 640px) 100vw, 640px"
  alt="제품 이미지"
  loading="lazy"
/>
```

### 12.2 폰트 최적화

```html
<link
  rel="preload"
  href="/fonts/Pretendard-Regular.woff2"
  as="font"
  type="font/woff2"
  crossorigin="anonymous"
/>
```

---

## 13. 체크리스트

### 개발 전 체크리스트

- [ ] 디자인 시스템 색상, 타이포그래피 확인
- [ ] 컴포넌트 재사용 가능한지 검토
- [ ] 접근성 요구사항 파악
- [ ] 반응형 브레이크포인트 정의

### 개발 후 체크리스트

- [ ] 모든 상태 (hover, focus, disabled) 구현
- [ ] 키보드 네비게이션 테스트
- [ ] 모바일 터치 타겟 크기 확인
- [ ] 색상 대비 검증
- [ ] 로딩 상태 처리
- [ ] 에러 상태 처리

---

## 14. 디자인 도구 & 리소스

### 14.1 디자인 도구

- **Figma**: UI 디자인, 프로토타입
- **FigJam**: 사용자 여정, 플로우차트
- **Adobe Illustrator**: 아이콘, 로고

### 14.2 유용한 리소스

- [Tailwind UI](https://tailwindui.com/) - 컴포넌트 예제
- [Shadcn/ui](https://ui.shadcn.com/) - 재사용 가능한 컴포넌트
- [Lucide Icons](https://lucide.dev/) - 아이콘 라이브러리
- [Coolors](https://coolors.co/) - 색상 팔레트 생성
- [Type Scale](https://typescale.com/) - 타이포그래피 스케일

---

## 15. 브랜드 아이덴티티 (선택사항)

### 15.1 로고

**요구사항**:
- SVG 포맷 (확장 가능)
- 단색 버전 (흑백)
- 다크 모드 버전
- 최소 크기: 32×32px

### 15.2 톤 & 매너 (Tone & Manner)

**브랜드 보이스**:
- 친근하지만 전문적
- 명확하고 간결
- 긍정적이고 격려적

**예시**:
- ✅ "피부 분석이 완료되었어요! 맞춤 제품을 추천해드릴게요."
- ❌ "분석 프로세스가 종료되었습니다. 추천 알고리즘을 실행합니다."

---

## 관련 문서

- [FRONTEND.md](./FRONTEND.md) - 프론트엔드 구현 가이드
- [QUALITY_SCORE.md](./QUALITY_SCORE.md) - UI/UX 섹션
- [PRODUCT_SENSE.md](./PRODUCT_SENSE.md) - 사용자 경험 평가

---

**작성자**: ________________
**작성일**: 2026-03-31
**버전**: 1.0
**다음 업데이트**: ________________
