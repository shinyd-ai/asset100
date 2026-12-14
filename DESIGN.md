# DESIGN.md — 개인 금융 관리 (Asset100) 디자인 시스템

## 1. Visual Theme & Atmosphere
- **컨셉**: 신뢰감 있고 명쾌한 개인 금융·자산 관리 워크스페이스 (Clean Financial Workspace).
- **원칙**: 장식적 요소를 줄이고 수치 가독성, 명확한 계층 구조, 빠른 분류·편집 흐름에 집중한다. 대시보드와 작업 화면은 마케팅 히어로 없이 즉시 라이브 데이터로 진입한다.

## 2. Color Palette & Roles
| Role | Token / Value | Usage |
| :--- | :--- | :--- |
| **Primary Brand** | `#1565C0` | 주요 액션 버튼, 활성 탭 테두리, 섹션 강조선 |
| **Primary Deep** | `#0D47A1` | 사이드바 그라데이션 하단, 포커스/호버 강조 |
| **Page Canvas** | `#F0F2F5` | 기본 페이지 배경 |
| **Mobile Surface** | `#F4F6F8` | 모바일 거래내역 워크스페이스 배경 |
| **Card Surface** | `#FFFFFF` | 카드, 테이블, 바텀 시트, 저장 바 |
| **Primary Text** | `#17212B` | 제목, 가맹점명, 주요 금액 |
| **Muted Text (AA)** | `#52606D` | 보조 라벨, 날짜, 메타 텍스트 (4.5:1 이상 대비) |
| **Border Subtle** | `#E7EBEF` / `#DEE2E6` | 카드·리스트 구분선 |
| **Semantic Status** | Success `#198754` / Warning `#E65100` / Danger `#DC3545` | 수입·연결완료 / 자금그룹 / 지출·삭제 |

## 3. Typography Rules
- **Font Family**: `'Pretendard', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif` (최대 1개 산세리프 패밀리).
- **Tabular Numbers**: 모든 금액, 잔액, KPI, 합계, 테이블 숫자 열에 `font-variant-numeric: tabular-nums` 필수 적용.
- **Scale & Legibility**:
  - 본문/카드 제목: `0.9rem ~ 1rem`, 보조/메타 텍스트 최소 `0.8125rem` (`13px`) 이상 권장.
  - UI 라벨은 sentence case 유지, 과도한 자간(`ALL CAPS`) 지양.

## 4. Component Stylings
- **Cards**: `border-radius: 12px`, `border: 0`, `box-shadow: 0 1px 3px rgba(0,0,0,0.06)`.
- **Workspace Tabs**: `.card-workspace-nav` (`min-height: 68px`, `border-radius: 12px`, 활성 시 `#EAF3FF` 배경 + `#1565C0` 테두리).
- **Badges**: 밝은 배경(`bg-*-subtle`) 위에는 반드시 고대비 텍스트(`text-*-emphasis`)를 사용해 WCAG AA 대비를 확보한다.
- **Mobile Bottom Sheet & Save Bar**:
  - 터치 타겟 최소 `44px ~ 48px` (`.mobile-tx-touch`).
  - 하단 고정 저장 바(`#mobileTxSaveBar`) 노출 시 플로팅 메뉴 버튼(`#mobileNavToggle`)과 겹치지 않도록 자동 상단 이동.

## 5. Layout & Responsive Breakpoints
- **Desktop (`>= 769px`)**: 좌측 `240px` 고정 사이드바 + 우측 유동 메인 콘텐츠, 카드 거래내역은 11열 인라인 편집 테이블 사용.
- **Tablet & Mobile (`<= 768px`)**: 사이드바를 오프캔버스 드로어로 전환해 본문 폭 확보.
- **Mobile Card View (`<= 767.98px`)**: 데스크톱 테이블을 숨기고 카드형 리스트(`.mobile-tx-list`) + 바텀 시트(`#mobileTxEditSheet`)로 전환.

## 6. Do's and Don'ts
- **Do**: 금액 열과 KPI에 항상 `tabular-nums` 적용. 배지에는 `text-info-emphasis` 사용. 모바일 필터 바에 `flex-wrap` 적용.
- **Don't**: 모바일 고정 요소(`#mobileNavToggle`, `#mobileTxSaveBar`)를 같은 모서리에 겹쳐 배치하지 않는다.
