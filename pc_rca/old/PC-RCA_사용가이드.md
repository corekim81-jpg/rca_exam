# PC-RCA 버전 사용 가이드

## 📋 개요

**`analyze_with_groups_pcrca.py`**는 기존 Granger-RCA 대신 **PC 알고리즘(constraint-based causal discovery)**을 사용하여 이상 그룹의 근본 원인을 분석합니다.

---

## 🔄 Granger-RCA vs PC-RCA

| 특징 | Granger-RCA | PC-RCA |
|------|-------------|--------|
| **알고리즘** | Granger Causality Test | PC Algorithm |
| **기반** | 시간적 선행성 (Temporal precedence) | 조건부 독립성 (Conditional independence) |
| **출력** | 시간 지연(lag)과 함께 인과관계 | 인과 그래프 (DAG) |
| **강점** | 시계열 데이터에 특화, lag 정보 제공 | 일반적 인과관계, 복잡한 관계 발견 |
| **약점** | 선형 관계만 탐지 | 많은 샘플 필요, 계산 비용 높음 |
| **사용 케이스** | 시간 순서가 중요한 경우 | 복잡한 인과 구조 파악 |

---

## 🚀 설치 및 실행

### 1. 필요한 패키지 설치

```bash
pip install pandas numpy matplotlib seaborn causal-learn openpyxl
```

**중요**: `causal-learn`은 PC 알고리즘 구현을 제공합니다.

### 2. 패키지 확인

```bash
python -c "import causallearn; print('causal-learn 설치 완료!')"
```

### 3. 실행

```bash
# 프로젝트 루트에서
python analyze_with_groups_pcrca.py

# 또는 rca_analyze 폴더에서
cd rca_analyze
python ../analyze_with_groups_pcrca.py
```

---

## 📁 출력 파일

```
outputs/
└── anomaly_groups_pcrca/
    ├── anomaly_group_001.png     ← 그룹 1 상세 그래프
    ├── anomaly_group_002.png     ← 그룹 2 상세 그래프
    ├── ...
    ├── anomaly_group_NNN.png
    ├── anomaly_groups_summary.txt    ← 텍스트 요약
    └── anomaly_groups_summary.xlsx   ← Excel 요약
```

---

## 🔬 PC 알고리즘 동작 원리

### 1. 조건부 독립성 테스트

PC 알고리즘은 변수들 간의 조건부 독립성을 테스트하여 인과 그래프를 학습합니다.

```
X와 Y가 독립인가?
X와 Y가 Z를 조건으로 독립인가? (Z를 통제했을 때)
```

### 2. 그래프 구축 과정

1. **완전 연결 그래프**로 시작 (모든 변수 쌍이 연결됨)
2. **조건부 독립성 테스트**로 엣지 제거
3. **방향 결정** (collider 패턴 식별 등)
4. 최종 **인과 그래프(DAG)** 생성

### 3. 근본 원인 식별

```
타겟 변수(anomaly 메트릭)로 향하는 엣지를 가진 변수들 = 근본 원인
```

예:
```
CPU -> Disk I/O -> Response Time (anomaly)
     ↗

CPU와 Disk I/O가 Response Time anomaly의 근본 원인
```

---

## ⚙️ 주요 파라미터

### PC_RCA 클래스

```python
PC_RCA(
    alpha=0.05,         # 독립성 테스트 유의수준 (낮을수록 엄격)
    indep_test='fisherz'  # 독립성 테스트 방법
)
```

**alpha 조정**:
- `0.01` → 엄격 (더 적은 엣지, 확실한 인과관계만)
- `0.05` → 기본 (균형)
- `0.10` → 완화 (더 많은 엣지, 약한 관계도 포함)

### 메인 함수 파라미터

```python
# 메트릭 선택
select_important_metrics(data, n_metrics=15)

# PC 알고리즘
run_pc_rca(data, anomaly_indices, alpha=0.05)

# 그룹 분석
analyze_all_anomaly_groups(
    ...,
    max_gap=3,          # 그룹 묶는 최대 간격 (분)
    context_window=50,  # 전후 맥락 윈도우 크기
    top_k=5            # 표시할 최대 근본 원인 개수
)
```

---

## 📊 결과 해석

### 그래프 구성

각 anomaly 그룹마다 PNG 파일이 생성되며, 다음을 포함합니다:

1. **타겟 변수** (anomaly 발생 메트릭)
   - 빨간 영역: 이상 구간
   
2. **모든 메트릭 (정규화)**
   - 전체적인 패턴 확인
   
3. **근본 원인 메트릭들** (Top 5)
   - PC 알고리즘으로 식별된 원인들
   - 순서는 알파벳 순 (PC는 강도 점수를 제공하지 않음)

### TXT/Excel 요약

```
그룹 #1
----------------------------------------------------------------------
  시작 시간: 2025-04-26 01:50:00
  종료 시간: 2025-04-26 01:50:00
  지속 시간: 1분
  타겟 변수: net__load_bytes_recv
  Z-score: 8.45
  
  근본 원인 (Top 5):
    1. cpu__user (강도: 1.000)
    2. disk__busy (강도: 1.000)
    3. io__iops (강도: 1.000)
```

**해석**:
- PC 알고리즘은 방향성만 제공 (있음/없음)
- 강도는 모두 1.000 (단순히 인과 관계 존재를 의미)
- Granger와 달리 시간 지연(lag) 정보는 없음

---

## 🔧 커스터마이징

### 1. CSV 파일 변경

```python
# main() 함수 내에서
csv_path = project_root / 'data' / '다른파일.csv'
```

### 2. Alpha 값 조정

```python
# 더 엄격하게 (확실한 관계만)
pcrca = run_pc_rca(selected_data, anomaly_indices, alpha=0.01)

# 더 완화하게 (약한 관계도 포함)
pcrca = run_pc_rca(selected_data, anomaly_indices, alpha=0.10)
```

### 3. 메트릭 개수 변경

```python
selected_data, selected_cols = select_important_metrics(data, n_metrics=20)
```

### 4. Top K 개수 변경

```python
results, groups = analyze_all_anomaly_groups(..., top_k=10)
```

---

## ⚠️ 주의사항

### 1. 샘플 크기

PC 알고리즘은 **충분한 샘플**이 필요합니다:
- 최소: 변수 개수의 5-10배
- 권장: 100+ 샘플

샘플이 적으면 인과 그래프가 불안정할 수 있습니다.

### 2. 계산 시간

PC 알고리즘은 **O(n × p²)** 복잡도를 가집니다:
- n: 샘플 개수
- p: 변수 개수

변수가 많으면 계산 시간이 길어질 수 있습니다.

### 3. 선형성 가정

기본 독립성 테스트(`fisherz`)는 **선형 관계**를 가정합니다.
비선형 관계는 탐지하기 어려울 수 있습니다.

---

## 🆚 언제 어떤 방법을 사용할까?

### Granger-RCA 사용 권장

- ✅ 시간 순서가 중요한 경우
- ✅ lag 정보가 필요한 경우 (몇 분 전부터 영향?)
- ✅ 빠른 실행 속도 필요
- ✅ 선형 시계열 분석

### PC-RCA 사용 권장

- ✅ 복잡한 인과 구조 파악
- ✅ 동시적 관계 중요
- ✅ 간접 원인도 고려
- ✅ 더 일반적인 인과 관계 필요

### 둘 다 사용 (추천!)

```bash
# 1. Granger-RCA 실행
python analyze_with_groups_fixed.py

# 2. PC-RCA 실행
python analyze_with_groups_pcrca.py

# 3. 결과 비교
# - Granger: 시간적 선행 관계 + lag 정보
# - PC: 전반적인 인과 구조
```

---

## 🐛 문제 해결

### causal-learn 설치 오류

```bash
# Python 버전 확인 (3.7 이상 필요)
python --version

# 재설치
pip uninstall causal-learn
pip install causal-learn
```

### 메모리 부족

변수 개수를 줄이세요:
```python
select_important_metrics(data, n_metrics=10)  # 15 → 10
```

### 실행 시간이 너무 길 때

1. Alpha 값을 높여서 (0.05 → 0.10)
2. 변수 개수를 줄여서
3. 샘플 개수를 줄여서 (주의: 정확도 감소)

---

## 📚 추가 자료

### PC 알고리즘 논문

- Spirtes, P., Glymour, C., & Scheines, R. (2000). *Causation, Prediction, and Search*

### causal-learn 문서

- https://causal-learn.readthedocs.io/

### 인과 추론 입문

- Pearl, J. (2009). *Causality: Models, Reasoning, and Inference*

---

## ✅ 체크리스트

실행 전 확인:
- [ ] Python 3.7 이상
- [ ] `causal-learn` 설치됨
- [ ] CSV 파일 존재
- [ ] 충분한 샘플 (100+ 권장)

실행:
```bash
python analyze_with_groups_pcrca.py
```

성공 확인:
```bash
ls outputs/anomaly_groups_pcrca/
# PNG 파일들, TXT, Excel 확인
```

---

## 🎯 요약

| 항목 | 설명 |
|------|------|
| **파일명** | `analyze_with_groups_pcrca.py` |
| **알고리즘** | PC (constraint-based causal discovery) |
| **입력** | CSV (시계열 서버 메트릭) |
| **출력** | PNG 그래프 + TXT + Excel 요약 |
| **장점** | 복잡한 인과 구조, 일반적 인과관계 |
| **단점** | 많은 샘플 필요, 계산 비용 높음 |

**Granger-RCA와 병행 사용을 권장합니다!** 🚀
