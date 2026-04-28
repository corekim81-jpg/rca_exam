# 서버 성능 근본 원인 분석 (RCA) 실무 적용 가이드

## 📋 목차
1. [개요](#개요)
2. [실행 방법](#실행-방법)
3. [실무 시나리오별 적용](#실무-시나리오별-적용)
4. [커스터마이징 가이드](#커스터마이징-가이드)
5. [문제 해결](#문제-해결)

---

## 🎯 개요

### 제공된 구현체
- **PC-RCA**: Constraint-based 인과 발견 (정적 구조)
- **Granger-RCA**: 시계열 인과 분석 (동적 구조 + 시간 지연)
- **통합 파이프라인**: 이상 탐지 + 근본 원인 분석

### 핵심 기능
1. 자동 이상 탐지 (Isolation Forest)
2. 인과 구조 학습 (PC 알고리즘 / Granger Causality)
3. 근본 원인 점수 계산
4. 시각화 및 리포트 생성

---

## 🚀 실행 방법

### 기본 실행
```bash
python server_rca_complete.py
```

### 자신의 데이터로 실행

```python
import pandas as pd
from server_rca_complete import ServerPerformanceRCA

# 1. 데이터 로드
# 컬럼: [메트릭1, 메트릭2, ..., 타겟메트릭]
data = pd.read_csv('your_server_metrics.csv')

# 2. 파이프라인 생성
pipeline = ServerPerformanceRCA(
    contamination=0.01  # 이상 비율 (1%)
)

# 3. 학습 (정상 데이터로)
pipeline.fit(
    data[:1000],  # 정상 구간
    rca_type='granger'  # 'pc' 또는 'granger'
)

# 4. 진단 실행
result = pipeline.detect_and_diagnose(
    data,
    target_var='Response_Time'  # 분석할 타겟 변수
)

# 5. 결과 확인
print(result['report'])

# 6. 시각화
fig = pipeline.visualize_diagnosis(data, result)
fig.savefig('diagnosis_result.png')
```

---

## 💼 실무 시나리오별 적용

### 시나리오 1: 웹 서버 레이턴시 급증

**데이터 예시:**
```
timestamp, requests_per_sec, cpu_usage, memory_usage, disk_io, db_query_time, response_time
```

**적용 코드:**
```python
import pandas as pd
from server_rca_complete import ServerPerformanceRCA

# 데이터 로드
data = pd.read_csv('web_server_metrics.csv')
data = data[['requests_per_sec', 'cpu_usage', 'memory_usage', 
             'disk_io', 'db_query_time', 'response_time']]

# Granger-RCA 사용 (시간 지연 고려)
pipeline = ServerPerformanceRCA(contamination=0.02)
pipeline.fit(data[:5000], rca_type='granger')

# 분석
result = pipeline.detect_and_diagnose(data, target_var='response_time')

# 각 이상에 대한 근본 원인 확인
for anomaly_idx, causes in result['root_causes'].items():
    print(f"\n시점 {anomaly_idx}:")
    for i, (var, score, lag) in enumerate(causes, 1):
        print(f"  {i}. {var}: {score:.4f} (lag={lag}초)")
```

**해석:**
- lag 값이 중요: "5초 전에 CPU 급증 → 현재 레이턴시 급증"
- score가 높을수록 주요 원인

---

### 시나리오 2: 데이터베이스 성능 저하

**데이터 예시:**
```
timestamp, active_connections, buffer_pool_usage, lock_waits, 
disk_read_io, disk_write_io, query_latency
```

**적용 코드:**
```python
# PC-RCA 사용 (정적 관계 파악)
pipeline = ServerPerformanceRCA(contamination=0.015)
pipeline.fit(db_data[:3000], rca_type='pc')

result = pipeline.detect_and_diagnose(db_data, target_var='query_latency')

# 인과 그래프 시각화
root_causes = result['root_causes'][list(result['root_causes'].keys())[0]]
highlight_vars = [var for var, _ in root_causes]

plt = pipeline.rca_engine.visualize_causal_graph(highlight_vars)
plt.savefig('db_causal_graph.png')
```

**활용 팁:**
- Lock waits → Query latency 경로 확인
- Buffer pool → Disk I/O 관계 파악

---

### 시나리오 3: 마이크로서비스 장애 추적

**서비스 구조:**
```
API Gateway → Auth Service → User Service → Database
                          → Order Service → Payment Service
```

**데이터 예시:**
```python
# 각 서비스의 메트릭
data = pd.DataFrame({
    'api_gateway_latency': ...,
    'auth_service_latency': ...,
    'user_service_latency': ...,
    'order_service_latency': ...,
    'payment_service_latency': ...,
    'db_query_time': ...,
    'end_to_end_latency': ...  # 타겟
})
```

**분석 전략:**
```python
# 1. Granger-RCA로 시간적 인과관계 파악
grca = GrangerRCA(max_lag=15, significance=0.05)
grca.learn_structure(data[:1000])

# 2. Causality 행렬 확인
print(grca.causality_matrix)

# 3. 특정 이상 시점 분석
causes = grca.find_root_causes_temporal(
    data,
    anomaly_window=(500, 510),
    target_var='end_to_end_latency'
)

print("서비스 체인 근본 원인:")
for service, score, lag in causes:
    print(f"{service} (lag={lag}ms): {score:.4f}")
```

**결과 해석 예:**
```
payment_service_latency (lag=3): 2.5432
db_query_time (lag=5): 1.8921
order_service_latency (lag=2): 0.9234
```
→ 3ms 전 Payment Service 지연 → 현재 전체 레이턴시 급증

---

### 시나리오 4: 클라우드 인프라 이상 탐지

**AWS CloudWatch 메트릭:**
```python
data = pd.DataFrame({
    'NetworkIn': ...,
    'NetworkOut': ...,
    'CPUUtilization': ...,
    'DiskReadOps': ...,
    'DiskWriteOps': ...,
    'StatusCheckFailed': ...,
    'TargetResponseTime': ...  # 타겟
})

# PC-RCA로 직접적 인과관계 파악
pipeline = ServerPerformanceRCA(contamination=0.01)
pipeline.fit(data, rca_type='pc')

result = pipeline.detect_and_diagnose(data, target_var='TargetResponseTime')
print(result['report'])
```

---

## 🔧 커스터마이징 가이드

### 1. 이상 탐지 임계값 조정

```python
# contamination: 이상 비율 (0.01 = 1%)
pipeline = ServerPerformanceRCA(
    contamination=0.005  # 엄격하게 (0.5%)
)

# 또는
pipeline = ServerPerformanceRCA(
    contamination=0.05  # 느슨하게 (5%)
)
```

**권장 값:**
- 정상 운영: 0.01 ~ 0.02
- 초기 학습: 0.05 (false positive 허용)
- 프로덕션: 0.005 ~ 0.01 (엄격)

---

### 2. Granger Causality lag 조정

```python
from server_rca_complete import GrangerRCA

# max_lag: 고려할 최대 시간 지연
grca = GrangerRCA(
    max_lag=20,  # 20 시점까지 (예: 20초)
    significance=0.01  # p-value 임계값 (엄격)
)
```

**권장 lag 설정:**
- 실시간 모니터링: 5 ~ 10
- 배치 분석: 20 ~ 50
- 일간 데이터: 24 (시간 단위)

---

### 3. PC 알고리즘 alpha 조정

```python
from server_rca_complete import PCRCA

# alpha: 독립성 테스트 유의수준
rca = PCRCA(alpha=0.01)  # 엄격 (false edge 줄임)
# 또는
rca = PCRCA(alpha=0.1)   # 느슨 (edge 많이 발견)
```

---

### 4. 자신만의 이상 탐지기 사용

```python
from sklearn.ensemble import IsolationForest
from sklearn.covariance import EllipticEnvelope

# Isolation Forest 대신 다른 방법 사용
class CustomRCA(ServerPerformanceRCA):
    def fit(self, data, rca_type='granger'):
        # 자신의 이상 탐지 모델
        self.anomaly_detector = EllipticEnvelope(contamination=0.01)
        self.anomaly_detector.fit(data.values)
        
        # RCA 엔진은 동일
        if rca_type == 'granger':
            self.rca_engine = GrangerRCA(max_lag=10)
            self.rca_engine.learn_structure(data)
        
        return self
```

---

### 5. 근본 원인 점수 계산 커스터마이징

현재 공식:
```
RCA_Score = Deviation × Path_Strength
```

커스터마이징 예:
```python
# server_rca_complete.py의 find_root_causes 메서드 수정

def custom_rca_score(self, data, anomaly_idx, target_var):
    deviations = self._compute_deviations(data, anomaly_idx)
    path_strengths = self._compute_path_strengths(target_var)
    
    # 커스텀 공식
    rca_scores = {}
    for var in self.variable_names:
        if var == target_var:
            continue
        
        deviation = deviations.get(var, 0)
        path_strength = path_strengths.get(var, 0)
        
        # 예: 지수 가중
        rca_scores[var] = (deviation ** 1.5) * path_strength
        
        # 또는: 변화율 고려
        # change_rate = abs(data.iloc[anomaly_idx][var] - data.iloc[anomaly_idx-1][var])
        # rca_scores[var] = deviation * path_strength * (1 + change_rate)
    
    return rca_scores
```

---

## 🔍 문제 해결

### 문제 1: "인과 엣지가 너무 적게 발견됨"

**원인:**
- alpha 값이 너무 작음 (너무 엄격)
- 데이터 샘플 수 부족
- 변수 간 실제로 인과관계 약함

**해결:**
```python
# 1. alpha 증가
rca = PCRCA(alpha=0.1)  # 기본 0.05에서 증가

# 2. 더 많은 데이터로 학습
pipeline.fit(data[:5000], rca_type='pc')  # 1000 → 5000

# 3. Granger-RCA로 전환
pipeline.fit(data, rca_type='granger')  # 시간 관계가 더 잘 포착됨
```

---

### 문제 2: "False Positive가 너무 많음"

**원인:**
- contamination 값이 너무 큼
- 데이터 노이즈 심함

**해결:**
```python
# 1. contamination 감소
pipeline = ServerPerformanceRCA(contamination=0.005)

# 2. 데이터 전처리 강화
from scipy.signal import savgol_filter

data_smoothed = data.copy()
for col in data.columns:
    data_smoothed[col] = savgol_filter(data[col], window_length=11, polyorder=2)

pipeline.fit(data_smoothed, rca_type='granger')

# 3. 앙상블 이상 탐지
from sklearn.ensemble import IsolationForest
from sklearn.svm import OneClassSVM

# 두 모델 결과 AND 조합
iso = IsolationForest(contamination=0.01).fit(data.values)
svm = OneClassSVM(nu=0.01).fit(data.values)

anomalies_iso = iso.predict(data.values)
anomalies_svm = svm.predict(data.values)

# 둘 다 이상으로 판단한 것만
anomalies = (anomalies_iso == -1) & (anomalies_svm == -1)
```

---

### 문제 3: "시간이 너무 오래 걸림"

**원인:**
- 데이터 크기가 너무 큼
- Granger Causality의 max_lag이 너무 큼

**해결:**
```python
# 1. 샘플링
data_sampled = data[::10]  # 10개당 1개만 사용

# 2. max_lag 감소
grca = GrangerRCA(max_lag=5)  # 10 → 5

# 3. 변수 선택 (중요한 것만)
important_vars = ['CPU_Usage', 'Memory_Usage', 'Latency']
data_reduced = data[important_vars]

# 4. 병렬 처리 (Granger 테스트)
import joblib
from joblib import Parallel, delayed

# Granger 테스트를 병렬로
# (server_rca_complete.py의 GrangerRCA.learn_structure 수정 필요)
```

---

### 문제 4: "근본 원인이 항상 동일함"

**원인:**
- 인과 구조가 단순함
- 한 변수가 지배적

**해결:**
```python
# 1. 더 많은 메트릭 추가
# 예: CPU만 보지 말고 CPU_User, CPU_System, CPU_IOWait 분리

# 2. Top-K 증가
causes = pipeline.rca_engine.find_root_causes(
    data, 
    anomaly_idx=idx,
    target_var='Latency',
    top_k=10  # 3 → 10
)

# 3. 인과 경로 다양화 (decay 조정)
# _compute_path_strengths에서
strength = sum([
    0.9 ** (len(path) - 1) for path in paths  # 0.8 → 0.9 (긴 경로도 중요하게)
])
```

---

## 📊 성능 벤치마크

**테스트 환경:**
- CPU: Intel i7-10700
- RAM: 16GB
- 데이터: 1000 샘플 × 5 변수

| 방법 | 학습 시간 | 분석 시간 (10개 이상) |
|-----|----------|-------------------|
| PC-RCA | ~2초 | ~0.5초 |
| Granger-RCA (lag=10) | ~15초 | ~1초 |
| Granger-RCA (lag=20) | ~30초 | ~2초 |

**확장성:**
- 1000 샘플: 빠름
- 10000 샘플: PC(빠름), Granger(느림)
- 100000 샘플: 샘플링 권장

---

## 🎓 추가 학습 자료

### 이론 논문
1. Pearl, J. (2009). *Causality: Models, Reasoning, and Inference*
2. Spirtes, P., et al. (2000). *Causation, Prediction, and Search*
3. Granger, C. W. (1969). "Investigating Causal Relations by Econometric Models"

### 실무 적용 사례
- Microsoft: MicroCause (OSDI'18)
- Alibaba: HotSpot (INFOCOM'18)
- Google: Causal Analysis for Cloud Systems

---

## 📞 문의 및 기여

버그 리포트나 기능 개선 제안은 이슈로 등록해주세요!

**주요 개선 계획:**
- [ ] LSTM + Attention RCA 추가
- [ ] 실시간 스트리밍 분석
- [ ] 대시보드 UI
- [ ] 자동 알림 시스템

---

**작성:** K  
**최종 수정:** 2025-01-07
