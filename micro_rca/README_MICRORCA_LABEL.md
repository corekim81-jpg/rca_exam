# MicroRCA - Label 기반 근본 원인 분석

## 📌 개요

CSV 파일의 **label==1로 표시된 이상 시점**에 대해 MicroRCA를 적용하여 근본 원인을 분석합니다.

```
label==0 → 정상 데이터 (모델 학습용)
label==1 → 이상 데이터 (RCA 분석 대상) ⭐
```

---

## 🎯 동작 방식

### 1. 데이터 준비
```python
# CSV 파일 구조
date, _agentname, metric1, metric2, ..., label
2024-01-01 10:00:00, server1, 50.2, 1024, ..., 0  # 정상
2024-01-01 10:05:00, server1, 85.6, 2048, ..., 1  # 이상 ⭐
2024-01-01 10:10:00, server1, 90.1, 2560, ..., 1  # 이상 ⭐
```

### 2. 학습 단계
- **label==0** (정상 데이터)만 사용
- Attributed Graph 구축 (메트릭 간 상관관계)

### 3. 분석 단계
- **label==1** (이상 시점)을 그룹으로 묶음
- 각 그룹마다 MicroRCA 적용
- 근본 원인 순위화 (Personalized PageRank)

---

## 🔧 핵심 알고리즘

### Step 1: 이상 메트릭 식별 (Label 기반)

```python
# label==1 시점의 데이터
anomaly_data = data.iloc[label==1 인덱스]

# label==0 시점의 정상 통계
normal_data = data.iloc[label==0 인덱스]
normal_stats = {
    'mean': normal_data.mean(),
    'std': normal_data.std()
}

# Z-score 계산
for metric in metrics:
    z_score = (anomaly_data[metric] - normal_mean) / normal_std
    
    if z_score > threshold:  # 기본값: 2.0
        anomalous_metrics.append(metric)
```

### Step 2: Anomalous Subgraph 추출

```python
# 이상 메트릭들과 연결된 메트릭 포함
subgraph = anomalous_metrics + neighbors
```

### Step 3: Personalized PageRank

```python
# 전역적 영향력 계산
pagerank_scores = personalized_pagerank(
    graph=subgraph,
    anomaly_scores=z_scores
)

# 근본 원인 순위화
root_causes = sorted(pagerank_scores, reverse=True)[:top_k]
```

---

## 📊 실행 예시

### 콘솔 출력

```
======================================================================
MicroRCA: DB 서버 성능 문제 근본 원인 분석
Label 기반 RCA (label==1 시점 분석)
======================================================================

[경로 정보]
CSV 파일: data/was_linux_nonPeak_merged_2025-05-27_10-51-17-069178_0900.csv
출력 폴더: outputs_microrca

============================================================
1. 데이터 로드 및 전처리
============================================================
✓ 원본 데이터: 5000행 × 150열
✓ 서버: was-server-01
✓ 기간: 2024-01-01 00:00:00 ~ 2024-01-03 23:55:00
✓ 이상: 285개 (5.70%)  ← label==1 개수

============================================================
3. MicroRCA 모델 구축
============================================================
✓ 학습 데이터: 1000개 (label==0만 사용)
✓ 제외된 이상: 285개 (label==1)

Attributed Graph 구축 중...
  - 메트릭 노드: 15개
  - 리소스 노드: 4개 (CPU, Memory, Network, Disk)
  - 유의한 엣지: 48개 (threshold=0.3)

======================================================================
4. 이상 그룹 분석 (label==1 시점)
======================================================================
전체 이상 시점 (label==1): 285개
그룹 개수: 12개 (max_gap=3)
Z-score 임계값: 2.0

──────────────────────────────────────────────────────────────────────
그룹 #1/12 분석 중...
  이상 시점: 18개

[그룹 #1]
  이상 시점: 18개 (label==1)
  타겟 메트릭: CPU_Usage
  타겟 메트릭: CPU_Usage (Z=4.52)

======================================================================
MicroRCA 근본 원인 분석
======================================================================
타겟 메트릭: CPU_Usage
이상 시점: 18개 (label==1)

Anomalous Subgraph 추출 (Label 기반):
  - 이상 시점 (label==1): 18개
  - 이상 메트릭: 5개
  - Subgraph 크기: 12개

  상위 이상 메트릭 (Z-score):
    CPU_Usage                               : Z=4.52
    Memory_Available                        : Z=3.87
    Disk_IO_Write                           : Z=3.21
    Network_Bytes_Sent                      : Z=2.45
    Process_Count                           : Z=2.12

Anomaly Scores:
  CPU_Usage                               : 0.4523
  Memory_Available                        : 0.3891
  Disk_IO_Write                           : 0.3214
  Network_Bytes_Sent                      : 0.2456
  Process_Count                           : 0.2123

PageRank 근본 원인 (Top 5):
  1. Memory_Available                     : 0.1856  ← 근본 원인 1위!
  2. Disk_IO_Write                        : 0.1623
  3. CPU_Usage                            : 0.1445
  4. Process_Count                        : 0.1234
  5. Network_Bytes_Sent                   : 0.1089

  ✓ 완료: anomaly_group_001_microrca.png
```

---

## 📈 결과 해석

### 1. Z-score vs PageRank 차이

| 순위 | Z-score 기준 | PageRank 기준 | 의미 |
|------|-------------|--------------|-----|
| 1위 | CPU_Usage (4.52) | **Memory_Available** (0.1856) | 메모리가 근본 원인 |
| 2위 | Memory_Available (3.87) | Disk_IO_Write (0.1623) | Disk도 영향 |
| 3위 | Disk_IO_Write (3.21) | CPU_Usage (0.1445) | CPU는 증상 |

**핵심 인사이트:**
- **Z-score**: 해당 시점에서 얼마나 이상한가?
- **PageRank**: 전체 그래프에서 얼마나 영향력이 있는가?
- **Memory_Available**이 Z-score는 2위지만, 전역 영향력은 1위
  → **메모리 부족이 CPU 과부하의 근본 원인!**

### 2. Label 기반 분석의 장점

#### ✅ Before (Z-score만 사용)
```
CPU_Usage가 높네요. CPU가 문제입니다.
```

#### ✅ After (MicroRCA + Label)
```
label==1 시점 분석 결과:
- CPU_Usage는 증상 (Z=4.52, PageRank=0.1445)
- Memory_Available이 근본 원인 (Z=3.87, PageRank=0.1856)
- 메모리 부족 → Disk Swap → CPU 과부하 순으로 전파
```

---

## ⚙️ 파라미터 조정

### 1. Z-score 임계값 (z_threshold)

```python
# 민감도 높임 (더 많은 이상 메트릭 탐지)
results, groups = analyze_all_anomaly_groups(
    ...,
    z_threshold=1.5  # 기본값: 2.0
)

# 민감도 낮춤 (명확한 이상만)
z_threshold=3.0
```

**권장 값:**
- `1.5`: 민감한 탐지 (거짓 양성 증가 가능)
- `2.0`: **균형잡힌 탐지 (기본값, 권장)**
- `3.0`: 보수적 탐지 (명확한 이상만)

### 2. 그래프 임계값 (correlation_threshold)

```python
microrca.learn_structure(
    train_data,
    threshold=0.3  # 기본값
)
```

**권장 값:**
- `0.2`: Dense graph (많은 엣지)
- `0.3`: **균형잡힌 그래프 (기본값, 권장)**
- `0.5`: Sparse graph (적은 엣지)

### 3. PageRank 파라미터

```python
microrca = MicroRCA(
    alpha=0.55,          # 이상 엣지 가중치 (논문 실험값)
    teleport_prob=0.15   # PageRank 텔레포트 확률
)
```

---

## 📂 출력 파일 구조

```
outputs_microrca/
├── anomaly_groups/
│   ├── anomaly_group_001_microrca.png  ← 그룹 1 상세 분석
│   │   [그래프 구성]
│   │   1. 타겟 메트릭 시계열
│   │   2. 근본 원인 Top 3 시계열
│   │   3. 이상 메트릭 히트맵 (Z-score)
│   │   4. PageRank 순위 막대 그래프
│   │
│   ├── anomaly_group_002_microrca.png
│   ├── ...
│   └── anomaly_group_012_microrca.png
│
├── microrca_summary.txt                 ← TXT 요약
│   [내용]
│   그룹별:
│   - 시작/종료 시간
│   - 지속 시간
│   - 타겟 메트릭 (Z-score)
│   - 근본 원인 Top 5 (PageRank)
│   - 이상 메트릭 개수
│
└── microrca_summary.xlsx                ← Excel 요약
    [시트: MicroRCA분석]
    그룹 | 시작시간 | 타겟변수 | Z-score | 근본원인1 | PageRank1 | ...
```

---

## 🔍 디버깅 가이드

### 문제 1: "이상 메트릭 0개"

```
⚠️ Z-score 임계값(2.0) 초과 메트릭 없음
→ 타겟 메트릭 CPU_Usage 강제 추가
```

**원인:**
- label==1 시점의 이상이 Z-score 2.0 미만
- 정상 데이터 통계가 부정확

**해결책:**
```python
# z_threshold 낮추기
z_threshold=1.5
```

### 문제 2: "PageRank 점수가 모두 비슷함"

**원인:**
- 그래프가 너무 dense (모든 메트릭이 연결됨)
- 차별성이 낮음

**해결책:**
```python
# correlation_threshold 높이기
microrca.learn_structure(data, threshold=0.5)
```

### 문제 3: "근본 원인이 타겟 메트릭과 같음"

**원인:**
- Subgraph가 너무 작음
- 연결된 메트릭이 부족

**해결책:**
```python
# 더 많은 메트릭 선택
selected_data, _ = select_important_metrics(data, n_metrics=20)

# correlation_threshold 낮추기
threshold=0.2
```

---

## 🎓 Label 기반 분석 요약

### 핵심 개념

```
┌─────────────────────────────────────────┐
│  CSV 데이터                              │
│                                         │
│  label==0 ───→ 정상 데이터              │
│              └→ Attributed Graph 학습   │
│                                         │
│  label==1 ───→ 이상 데이터              │
│              ├→ 그룹 분류               │
│              ├→ Anomalous Subgraph      │
│              ├→ PageRank 계산           │
│              └→ 근본 원인 식별          │
└─────────────────────────────────────────┘
```

### 왜 Label을 사용하는가?

1. ✅ **명확한 분석 대상**
   - label==1 시점만 분석
   - 불필요한 정상 구간 제외

2. ✅ **정확한 정상 기준선**
   - label==0 데이터로만 통계 계산
   - 이상 데이터의 오염 방지

3. ✅ **효율적 분석**
   - 이상 그룹별로 분석
   - 관련 없는 시점 스킵

4. ✅ **검증 가능**
   - 실제 라벨과 비교
   - 정확도 측정 가능

---

## 💡 실전 팁

### 1. 최적 파라미터 찾기

```python
# 실험 1: Z-score 임계값 스윕
for z in [1.5, 2.0, 2.5, 3.0]:
    results, _ = analyze_all_anomaly_groups(..., z_threshold=z)
    # 결과 비교

# 실험 2: 메트릭 개수 스윕
for n in [10, 15, 20, 25]:
    selected_data, _ = select_important_metrics(data, n_metrics=n)
    # 결과 비교
```

### 2. 결과 신뢰도 체크

```python
# PageRank 점수 분포 확인
if max(pagerank_scores) < 0.12:
    print("⚠️ 모든 점수가 낮음 → 신뢰도 낮음")
    print("  → z_threshold 낮추거나 n_metrics 늘리기")

# 이상 메트릭 개수 확인
if len(anomalous_metrics) < 3:
    print("⚠️ 이상 메트릭이 너무 적음")
    print("  → z_threshold 낮추기")
```

### 3. 시계열 패턴 분석

```python
# 그래프에서 확인:
# - 타겟 메트릭과 근본 원인의 시간 차이
# - 선행 지표 (leading indicator) 식별
# - 전파 패턴 (propagation pattern) 파악
```

---

## 🚀 다음 단계

1. **MicroRCA 결과 분석**
   - PageRank 상위 메트릭 집중 조사
   - 리소스 그룹별 패턴 확인

2. **Granger RCA와 비교**
   - 두 방법의 결과 대조
   - 일치/불일치 원인 분석

3. **자동화된 대응**
   - 근본 원인별 자동 액션
   - 알람 규칙 최적화

---

## 📚 참고 자료

### MicroRCA 논문
- **제목**: MicroRCA: Root Cause Localization of Performance Issues in Microservices
- **성능**: Precision@1 89%, MAP 97%

### 구현 파일
- `analyze_with_microrca.py`: 전체 구현
- `MICRORCA_VS_GRANGER.md`: 비교 문서

---

**Label 기반 MicroRCA로 더 정확한 근본 원인을 찾아보세요! 🎯**
