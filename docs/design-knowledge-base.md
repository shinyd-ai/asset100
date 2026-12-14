# Google Design Knowledge Base (11대 공식 디자인 자료 통합 정리)

> **목적**: 웹페이지·UI, 이미지, 영상 제작 시 일관된 고품질 디자인을 구현하기 위한 Google 공식 스킬 및 가이드 통합 지식 베이스.

---

## 1. 프론트엔드 · UI (`gemini-frontend-design`)
- **출처**: `google-gemini/demolab` (`~/.agents/skills/gemini-frontend-design`)
- **핵심 원칙**:
  1. **맞춤형 시각 방향성**: 요청된 무드·스타일이 있으면 충실히 따르고, 열려 있으면 주제의 실제 소재·환경·사용자층에서 팔레트와 리듬을 도출한다. 관성적인 베이지+테라코타나 다크+네온 퍼플 조합을 피한다.
  2. **타이포그래피 규율**:
     - 프로젝트당 **최대 2개 폰트 패밀리**만 사용 (`tabular-nums`로 숫자 정렬, 3번째 monospace 폰트 남발 금지).
     - 본문 폰트 크기는 **최대 3단계**로 제한하고(`<h1>` 히어로·브랜드 워드마크 제외), 위계는 굵기·패밀리·색상으로 구분한다.
     - 본문 줄 길이는 `<= 65ch`, UI 라벨은 sentence case, Above-the-fold에 `< 13px` 텍스트 금지.
  3. **포맷에 맞는 첫 화면**:
     - 대시보드·분석 콘솔·유틸리티·문서는 `100vh` 마케팅 히어로 배너를 건너뛰고 **즉시 실제 콘텐츠·워크스페이스**로 시작한다.
     - 히어로가 필요한 랜딩/브랜드 페이지는 전형적인 **50/50 좌우 분할 템플릿을 피하고**, 뷰포트 전체 너비·깊이를 활용한다(`<h1>` + 짧은 보조 문구 `<= 25단어` + 단일 주요 CTA).

---

## 2. 브랜드 · 스타일 시스템 (`DESIGN.md` & `Atmospheric Glass` & `extract-design-md`)
- **출처**: `google-labs-code/design.md`, `google-labs-code/stitch-skills` (`~/.agents/skills/stitch-extract-design-md`)
- **`DESIGN.md` 9대 섹션 표준 구조**:
  1. **Overview / Visual Theme & Atmosphere**: 브랜드 무드, 밀도, 디자인 철학 서술
  2. **Color Palette & Roles**: 서술적 이름 + HEX 코드 + 기능적 역할(Surface, Primary, Accent, Text, Semantic)
  3. **Typography Rules**: 폰트 패밀리, 크기/행간/자간 토큰, 숫자/라벨 규칙
  4. **Component Stylings**: 버튼, 카드, 입력창, 배지, 내비게이션의 형태·반경(`border-radius`)·상태
  5. **Layout Principles**: 그리드, 여백 스케일, 반응형 브레이크포인트
  6. **Elevation & Depth**: 그림자, 테두리, 투명도 계층
  7. **Motion & Interaction**: 전환 속도, 이징, 상태 피드백
  8. **Do's and Don'ts**: 프로젝트 특화 금지·권장 패턴
- **`Atmospheric Glass` 템플릿 핵심**:
  - 반투명 유리 질감(`backdrop-filter: blur(...)`), 미세한 상단/전체 1px 하이라이트 보더(`rgba(255,255,255,0.18)`), 다층 깊이감으로 공기감 있는 UI 구현.
- **스타일 추출 (`stitch-extract-design-md`)**:
  - 기존 코드베이스(CSS/Tailwind/컴포넌트) 또는 라이브 URL(Puppeteer 계산 스타일)에서 컬러·폰트·간격 토큰을 역추출해 `DESIGN.md` 생성.

---

## 3. 프롬프트 강화 (`enhance-prompt`)
- **출처**: `google-labs-code/stitch-skills` (`~/.agents/skills/enhance-prompt`)
- **강화 파이프라인**:
  1. 입력 점검: **Platform / Page type / Structure / Visual style / Colors / Components** 중 누락 요소 식별
  2. 프로젝트 내 `DESIGN.md` 존재 시 팔레트·타이포·컴포넌트 규칙을 `DESIGN SYSTEM (REQUIRED)` 블록으로 주입
  3. 모호한 표현을 구체적 UI 컴포넌트 키워드로 치환 (예: `"상단 메뉴"` → `"로고와 메뉴 항목이 포함된 단일 행 내비게이션 바"`, `"목록"` → `"썸네일과 핵심 지표가 포함된 카드 그리드"`)

---

## 4. 인터랙션 · 최신 웹 플랫폼 (`modern-web-guidance`)
- **출처**: `GoogleChrome/modern-web-guidance` (`~/.agents/skills/modern-web-guidance`)
- **필수 규칙**: HTML/CSS/클라이언트 JS 작업 시작 전 `npx.cmd -y modern-web-guidance@latest` 또는 내장 `guides/` 검색을 먼저 수행해 구식 패턴 대신 최신 표준 웹 API 적용.
- **핵심 영역**:
  - Scroll-driven animations, View Transitions API
  - CSS Container Queries, `:has()`, Anchor Positioning, `interpolate-size`
  - 네이티브 `<dialog>` / Popover API (`light dismiss`), 접근성 높은 커스텀 `<select>`
  - Core Web Vitals (LCP, INP, CLS), `content-visibility`, `fetchpriority`

---

## 5. 웹 접근성 · 사용성 (`a11y-debugging`)
- **출처**: `ChromeDevTools/chrome-devtools-mcp` (`~/.agents/skills/a11y-debugging`)
- **핵심 감사 체크리스트**:
  1. **명도 대비**: 일반 텍스트 WCAG AA `4.5:1` 이상, 큰 텍스트/UI 요소 `3:1` 이상
  2. **터치 타겟**: 최소 `48×48px` 크기 및 인접 요소 간 충분한 간격 확보
  3. **시맨틱 구조**: `h1 → h2 → h3` 순차 계층(레벨 건너뛰기 금지), DOM 순서와 시각적 읽기 순서 일치
  4. **폼·이미지**: 모든 입력 필드에 연결된 `<label>`(고아 입력 방지), 아이콘 전용 버튼에 `aria-label`, 이미지 `alt` 제공
  5. **키보드 내비게이션**: `Tab` / `Shift+Tab` 이동 순서, 모달 포커스 트랩, 명확한 `:focus-visible` 상태

---

## 6. 이미지 생성 (`Nano Banana` 공식 가이드)
- **출처**: Google Cloud Blog — *The ultimate prompting guide for Nano Banana*
- **핵심 프롬프트 공식**:
  - **문장형 자연어 서술** 사용 (나열식 태그 수프 `realistic, 4k, masterpiece` 금지)
  - **구조**: `[주체(Subject)] + [배경/환경·시간대(Setting)] + [행동(Action)] + [구도·카메라·조명(Framing & Lighting)] + [비율(Aspect Ratio)]`
  - **텍스트 삽입**: 렌더링할 정확한 문구는 반드시 큰따옴표(`"..."`)로 감싸고 폰트 스타일/색상(HEX) 명시
  - **부분 수정 시 `Keep Clause` 필수**: 변경할 단일 요소만 명확히 지목하고, 나머지 유지 대상을 끝부분에 명시 (예: *"...but keep the subject's face, pose, and lighting exactly the same"*)
  - **반복 개선(Branching)**: 거의 완성된 결과는 새로 생성하지 않고 대화형 후속 턴으로 부분 보정 후 최종 업스케일

---

## 7. 영상 생성 (`Veo 3.1` 공식 가이드)
- **출처**: Google Cloud Blog — *Ultimate prompting guide for Veo 3.1*
- **5단 감독 공식**:
  - **`[카메라 구도/움직임] + [피사체] + [행동/모션] + [배경/시간대·조명] + [영상 스타일]`**
  - + **오디오 큐(Audio Cues)**: 배경음, 효과음, 대사 싱크 명시
- **실전 연출 원칙**:
  - **클립 단위 사고**: 4초·6초·8초 단위 고밀도 샷으로 설계하고, 긴 시퀀스는 클립 체이닝으로 구성
  - **구체적 물리·렌즈 용어**: `shallow depth of field`, `dolly zoom`, `eye-level tracking shot`, `macro lens`, `over-the-shoulder` 등 명시
  - **일관성 유지**: Reference-to-Video(최대 3장 레퍼런스 이미지)로 인물·제품 외형 고정

---

## 8. 디자인 철학 · 반응형 기초 (`Google AI Visual Identity` & `Learn Responsive Design`)
- **Google AI Era Visual Identity**:
  - **Energy 메타포**: 정적인 UI가 아니라 반투명 레이어, 반응형 그라데이션, 빛나는 색조(hue-shifted luminous colors)로 AI의 활성·추론·대기 상태를 표현
  - **단일 색조(Single-Hue) 아이콘**: 모든 아이콘에 다색을 쓰지 않고 기능별 단일 주조 색상을 부여해 인지 속도 향상(내부 테스트 기준 20% 개선)
  - **유연한 타이포그래피**: 가변 폰트 기반의 명확성과 동적 표면 적응력
- **Learn Responsive Design (`web.dev/learn/design`)**:
  - **Macro / Micro 레이아웃**: 페이지 골격(CSS Grid)과 컴포넌트 내부(Flexbox)의 유연한 조합
  - **유동적 타이포그래피**: `clamp(min, preferred, max)`로 뷰포트에 비례하는 가독성 확보
  - **논리적 CSS 속성**: `margin-inline`, `padding-block` 등 국제화 대응
  - **입력 장치 적응**: 화면 크기가 아닌 `pointer: coarse` / `pointer: fine` 미디어 쿼리로 터치/마우스 인터랙션 분기
  - **반응형 이미지**: `max-width: 100%`, `srcset`, `<picture>`로 해상도·대역폭 최적화
