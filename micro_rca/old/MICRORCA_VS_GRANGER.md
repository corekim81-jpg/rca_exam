# MicroRCA vs Granger RCA 비교

## 📊 개요

Granger RCA를 MicroRCA 논문의 방법론으로 변환했습니다.

---

## 🔄 주요 변경사항

### 1. 분석 방법론

| 항목 | Granger RCA | MicroRCA |
|------|-------------|----------|
| **기반 이론** | Granger Causality (시계열 인과관계) | Attributed Graph + PageRank |
| **그래프 구조** | 단방향 인과 그래프 | 양방향 상관관계 그래프 + 리소스 노드 |
| **가중치** | -log10(p-value) | 피어슨 상관계수 |
| **순위화** | 단순 점수 합산 | Personalized PageRank |

### 2. 핵심 알고리즘

#### Granger RCA
```python
# 시계열 인과관계 테스트
gc_result = grangercausalitytests(data, maxlag=10)
rca_score = max_deviation × granger_strength
```

#### MicroRCA
```python
# 1. Attributed Graph 구축
correlation_matrix = compute_pearson_correlation(data)

# 2. Edge Weights 계산
w_a = α  # 이상 엣지
w_n = corr(rt(i,j), rt_a(j))  # 정상-이상
w_h = max(corr(rt_a, resource)) × avg(w_in)  # 메트릭-리소스

# 3. Anomaly Score
AS(metric) = w̄(metric) × max(corr(rt_a, resource))

# 4. Personalized PageRank
v = (1 - c) × P × v + c × u
```

---

## 🎯 MicroRCA의 장점

### 1. **리소스 그룹 고려**
- CPU, Memory, Network, Disk 등을 별도 노드로 모델링
- 같은 리소스 그룹 내 메트릭 간 관계 파악

### 2. **양방향 관계**
- Granger: A → B (시간 지연 인과관계만)
- MicroRCA: A ↔ B (상관관계 양방향)

### 3. **전역적 순위화**
- PageRank 알고리즘으로 그래프 전체 구조 고려
- 간접적 영향력까지 반영

### 4. **Subgraph 추출**
- 이상과 관련된 메트릭만 선택적으로 분석
- 계산 효율성 향상

---

## 📈 구현 세부사항

### 1. Attributed Graph 구축

```python
class MicroRCA:
    def learn_structure(self, data, threshold=0.3):
        # 메트릭 노드
        self.metrics = data.columns.tolist()
        
        # 리소스 노드 (메트릭 이름 기반 분류)
        self.resource_groups = {
            'CPU': [...],
            'Memory': [...],
            'Network': [...],
            'Disk': [...]
        }
        
        # 메트릭 간 상관관계 (피어슨)
        self.correlation_matrix = compute_correlation(data)
```

### 2. Anomalous Subgraph 추출

```python
def extract_anomalous_subgraph(self, data, anomaly_indices):
    # 1. 이상 메트릭 식별 (Z-score > 2)
    anomalous_metrics = find_anomalous(data, anomaly_indices)
    
    # 2. 평균 이상 값 (rt_a) 계산
    rt_a = {metric: anomaly_data[metric].mean() 
            for metric in anomalous_metrics}
    
    # 3. 연결된 메트릭 추가
    subgraph_metrics = get_neighbors(anomalous_metrics)
    
    return subgraph_metrics, rt_a
```

### 3. Edge Weights 계산

```python
def compute_edge_weights(self, subgraph_info):
    weights = pd.DataFrame(0.0, ...)
    
    for metric1 in subgraph_metrics:
        for metric2 in subgraph_metrics:
            # Case 1: 둘 다 이상 → α (0.55)
            if both_anomalous:
                weights[metric1, metric2] = self.alpha
            
            # Case 2: 정상 ↔ 이상 → 상관계수
            elif one_anomalous:
                weights[metric1, metric2] = abs(correlation)
    
    return weights
```

### 4. Personalized PageRank

```python
def personalized_pagerank(self, weights, anomaly_scores):
    # Preference vector (normalized anomaly scores)
    u = normalize(anomaly_scores)
    
    # Iterative computation
    v = u.copy()
    for iteration in range(max_iter):
        v_new = (1 - c) × P.T @ v + c × u
        
        if converged:
            break
    
    return v  # PageRank scores
```

---

## 🔧 하이퍼파라미터

### MicroRCA 파라미터

| 파라미터 | 기본값 | 설명 |
|----------|--------|------|
| `alpha` | 0.55 | 이상 엣지 가중치 (논문 실험값) |
| `teleport_prob` | 0.15 | PageRank 텔레포트 확률 |
| `correlation_threshold` | 0.3 | 상관관계 임계값 |
| `max_iter` | 100 | PageRank 최대 반복 횟수 |

### Granger RCA 파라미터

| 파라미터 | 기본값 | 설명 |
|----------|--------|------|
| `max_lag` | 10 | 최대 시간 지연 |
| `significance` | 0.05 | 유의수준 |

---

## 📊 결과 차이

### 1. 근본 원인 순위

**Granger RCA:**
```
근본 원인:
1. CPU_Usage          점수=8.234, lag=5분
2. Memory_Available   점수=6.891, lag=3분
3. Network_Bytes_In   점수=5.456, lag=7분
```

**MicroRCA:**
```
근본 원인 (PageRank):
1. CPU_Usage          PageRank=0.1823
2. Disk_IO_Write      PageRank=0.1456
3. Memory_Available   PageRank=0.1234
```

### 2. 추가 정보

**MicroRCA는 추가로 제공:**
- 이상 메트릭 개수
- Anomalous Subgraph 크기
- 리소스 그룹별 분류
- 전역적 영향력 점수

---

## 🚀 사용 방법

### 실행

```bash
python analyze_with_microrca.py
```

### 출력 파일

```
outputs_microrca/
├── anomaly_groups/
│   ├── anomaly_group_001_microrca.png  # 그래프
│   ├── anomaly_group_002_microrca.png
│   └── ...
├── microrca_summary.txt                 # TXT 요약
└── microrca_summary.xlsx                # Excel 요약
```

---

## 📋 결과 해석 가이드

### 1. PageRank 점수 의미

- **0.15 이상**: 매우 강한 근본 원인
- **0.10 ~ 0.15**: 강한 근본 원인
- **0.05 ~ 0.10**: 중간 근본 원인
- **0.05 미만**: 약한 영향

### 2. Anomaly Score vs PageRank

- **Anomaly Score**: 해당 메트릭 자체의 이상 정도
- **PageRank**: 전체 그래프에서의 영향력

### 3. 시각화 요소

**그래프 구성:**
1. 타겟 메트릭 시계열
2. 근본 원인 Top 3 시계열
3. 이상 메트릭 히트맵 (Z-score)
4. PageRank 순위 막대 그래프

---

## 💡 언제 어떤 방법을 사용할까?

### Granger RCA 추천

- ✅ **시간적 선후 관계**가 중요한 경우
- ✅ **인과 방향**을 명확히 알고 싶을 때
- ✅ 단순하고 해석 가능한 결과 필요
- ✅ 작은 데이터셋 (<100 메트릭)

### MicroRCA 추천

- ✅ **복잡한 의존성** 구조 분석
- ✅ **전역적 영향력** 파악 필요
- ✅ 리소스 그룹별 분석 필요
- ✅ 대규모 메트릭 (100+ 메트릭)
- ✅ 마이크로서비스/분산 시스템

---

## 🔬 성능 비교

### 논문 실험 결과 (MicroRCA)

| 지표 | 값 |
|------|-----|
| Precision@1 | 89% |
| Precision@3 | 100% |
| MAP | 97% |

### 계산 복잡도

| 방법 | 시간 복잡도 | 메모리 |
|------|-------------|--------|
| Granger RCA | O(n² × L × T) | O(n²) |
| MicroRCA | O(n² + k × I) | O(n²) |

*n: 메트릭 수, L: max_lag, T: 데이터 길이, k: subgraph 크기, I: PageRank 반복*

---

## 📚 추가 자료

### MicroRCA 논문
- **제목**: MicroRCA: Root Cause Localization of Performance Issues in Microservices
- **저자**: Li Wu et al.
- **주요 기여**:
  1. Attributed Graph (서비스 + 호스트)
  2. 응답 시간 ↔ 리소스 상관관계
  3. Personalized PageRank

### 구현 참고
- `MicroRCA` 클래스: 핵심 알고리즘
- `analyze_single_anomaly_group()`: 단일 그룹 분석
- `create_microrca_visualization()`: 시각화

---

## ⚙️ 튜닝 가이드

### alpha 값 조정

```python
# 이상 감지 정확도가 높을 때
microrca = MicroRCA(alpha=0.7)

# 거짓 경보가 많을 때
microrca = MicroRCA(alpha=0.3)
```

### correlation_threshold 조정

```python
# 더 많은 엣지 (dense graph)
microrca.learn_structure(data, threshold=0.2)

# 더 적은 엣지 (sparse graph)
microrca.learn_structure(data, threshold=0.5)
```

---

## 🎓 결론

**MicroRCA는 복잡한 의존성 구조에서 더 효과적이며, 
전역적 영향력을 고려한 근본 원인 분석을 제공합니다.**

두 방법을 함께 사용하면 상호 보완적인 인사이트를 얻을 수 있습니다! 🚀
