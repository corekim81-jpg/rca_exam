# PC-RCA + Label 기반 버전 변경 사항

## 📋 요약

`analyze_with_groups_fixed.py` (Granger-RCA)를 `analyze_with_groups_pcrca_label.py` (PC-RCA)로 변경했습니다.

**핵심**: Label 컬럼 기반 이상 탐지는 **그대로 유지**하고, 알고리즘만 PC-RCA로 교체했습니다.

---

## 🔄 주요 변경 사항

### 1. 알고리즘 교체

| 항목 | Granger-RCA (원본) | PC-RCA (변경) |
|------|-------------------|---------------|
| **클래스명** | `GrangerRCA` | `PC_RCA` |
| **알고리즘** | Granger Causality Test | PC Algorithm |
| **Import** | `statsmodels.tsa.stattools` | `causallearn.search.ConstraintBased.PC` |
| **학습 메서드** | `learn_structure()` | `learn_structure()` (동일) |
| **인과 발견** | `find_root_causes_temporal()` | `find_root_causes_temporal()` (인터페이스 동일) |

### 2. 이상 탐지 방식 (변경 없음! ✅)

```python
# 두 버전 모두 동일하게 label=1 사용
anomaly_indices = df[df['label'] == 1].index.tolist()
```

### 3. 출력 차이

**Granger-RCA 출력:**
```
근본 원인:
  1. cpu__user (점수=125.3, lag=2분)
  2. disk__busy (점수=98.7, lag=1분)
```

**PC-RCA 출력:**
```
근본 원인:
  1. cpu__user (점수=1.0)
  2. disk__busy (점수=1.0)
```

**차이점**:
- PC-RCA는 **lag 정보가 없음** (동시적 인과관계만)
- 점수는 모두 1.0 (존재/부재만 표시)

---

## 🚀 실행 방법

### 1. 파일 배치
```
프로젝트_루트/
├── db_linux_nonPeak_merged_2025-05-27_10-51-17-056518_0900.csv
└── analyze_with_groups_pcrca_label.py
```

### 2. 실행
```bash
python analyze_with_groups_pcrca_label.py
```

### 3. 결과 확인
```
outputs_pcrca_label/
├── anomaly_group_001.png
├── anomaly_group_002.png
├── ...
├── anomaly_groups_summary.txt
└── anomaly_groups_summary.xlsx
```

---

## 📊 코드 비교

### Granger-RCA 버전 (원본)

```python
class GrangerRCA:
    def learn_structure(self, data):
        # Granger Causality Test 실행
        gc_result = grangercausalitytests(...)
        # p-value 기반 인과 강도 계산
        strength = -np.log10(min_p_value)
```

### PC-RCA 버전 (변경)

```python
class PC_RCA:
    def learn_structure(self, data):
        # PC 알고리즘 실행
        cg = pc(data_array, alpha=self.alpha, ...)
        # adjacency matrix 추출
        self.graph = cg.G.graph
```

---

## ⚙️ 파라미터 조정

### 메인 함수에서 설정 가능

```python
def main():
    # 1. 메트릭 개수
    selected_data, _ = select_important_metrics(data, n_metrics=15)
    
    # 2. PC 알고리즘 엄격도
    pcrca = run_pc_analysis(selected_data, anomaly_indices, alpha=0.05)
    #   alpha=0.01 → 엄격 (확실한 관계만)
    #   alpha=0.10 → 완화 (약한 관계도 포함)
    
    # 3. 그룹 묶기 간격
    results = analyze_all_groups(..., max_gap=3)
```

---

## 🔍 기술 세부사항

### 1. GeneralGraph 처리

PC 알고리즘의 `GeneralGraph` 객체에서 numpy 배열 추출:

```python
# PC 알고리즘 실행
cg = pc(data_array, alpha=self.alpha, ...)

# adjacency matrix 추출 (중요!)
self.graph = cg.G.graph  # numpy array
```

### 2. 인과 관계 읽기

```python
# graph[i, j] 값의 의미:
#   1: i -> j (인과 관계 있음)
#  -1: j -> i (역방향)
#   0: 관계 없음

if self.graph[i, target_idx] == 1:
    # i는 target의 근본 원인
    causes.append((var_names[i], 1.0, 0))
```

### 3. Label 컬럼 활용

```python
# 1. CSV 로드
df = pd.read_csv(csv_path)

# 2. label=1인 시점 추출
anomaly_indices = df[df['label'] == 1].index.tolist()

# 3. 메트릭 데이터만 분리
data = df[metric_cols]

# 4. 분석 수행
pcrca.learn_structure(data)
```

---

## ⚠️ 주의사항

### 1. causal-learn 필수

```bash
pip install causal-learn
```

### 2. 계산 시간

PC 알고리즘은 변수가 많으면 느릴 수 있습니다:
- 15개 변수: 약 1-2분
- 30개 변수: 약 5-10분

변수를 줄이면 더 빠릅니다:
```python
select_important_metrics(data, n_metrics=10)  # 15 → 10
```

### 3. Lag 정보 없음

PC-RCA는 동시적 인과관계만 찾으므로:
- "몇 분 전부터 영향?"을 알 수 없음
- 시간 순서가 중요하면 Granger-RCA 사용 권장

---

## 🆚 Granger vs PC 선택 가이드

| 상황 | 추천 |
|------|------|
| 시간 순서 중요 | **Granger-RCA** |
| Lag 정보 필요 | **Granger-RCA** |
| 복잡한 구조 파악 | **PC-RCA** |
| 동시적 관계 분석 | **PC-RCA** |
| 빠른 실행 | **Granger-RCA** |
| 일반적 인과관계 | **PC-RCA** |

**최고 추천**: 둘 다 실행해서 결과 비교! 🎯

---

## ✅ 테스트 체크리스트

실행 전 확인:
- [ ] CSV 파일에 `label` 컬럼 있음
- [ ] `causal-learn` 설치됨
- [ ] Python 3.7 이상
- [ ] 메모리 충분 (최소 2GB)

실행:
```bash
python analyze_with_groups_pcrca_label.py
```

성공 확인:
```bash
ls outputs_pcrca_label/
# PNG 파일들, TXT, Excel 확인
```

---

## 📞 문제 해결

### 1. causal-learn 설치 오류
```bash
pip uninstall causal-learn
pip install causal-learn
```

### 2. GeneralGraph 에러
→ 이미 수정됨: `cg.G.graph` 사용

### 3. 메모리 부족
→ 변수 개수 줄이기:
```python
select_important_metrics(data, n_metrics=10)
```

### 4. 실행 시간 너무 길 때
→ Alpha 값 높이기:
```python
run_pc_analysis(data, anomaly_indices, alpha=0.10)
```

---

## 🎯 핵심 요약

| 항목 | 내용 |
|------|------|
| **파일명** | `analyze_with_groups_pcrca_label.py` |
| **알고리즘** | PC-RCA (constraint-based) |
| **이상 탐지** | Label 컬럼 (label=1) ✅ |
| **입력** | CSV with label column |
| **출력** | PNG + TXT + Excel |
| **변경점** | 알고리즘만 교체, 나머지 동일 |

**완료!** Label 기반 이상 탐지는 그대로 유지하면서 PC-RCA로 분석합니다! 🚀
