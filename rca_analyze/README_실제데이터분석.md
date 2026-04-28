# 실제 DB 서버 데이터 RCA 분석 가이드

## 📊 분석 결과 요약

### 기본 정보
- **서버**: gitlab
- **분석 기간**: 2025-04-25 ~ 2025-05-08 (13일)
- **총 데이터**: 18,476개 (1분 단위)
- **이상 탐지**: 461개 (2.50%)
- **이상 그룹**: 205개

### 주요 발견

#### 1. 이상 발생 패턴
- **최다 발생 시간**: 16시 (108건)
- **최다 발생 요일**: 월요일 (82건)
- **특징**: 업무 시간대에 집중

#### 2. 핵심 성능 메트릭 (변동성 상위 15개)
1. _pagingspacein (페이징 입력)
2. _pagingspaceout (페이징 출력)
3. _filesystemout (파일시스템 출력)
4. disk__writerate (디스크 쓰기)
5. net__readrate (네트워크 읽기)
6. _diskreadwrite (디스크 읽기/쓰기)
7. _filesystemin (파일시스템 입력)
8. disk__readrate (디스크 읽기)
9. _blockqueue (블록 큐)
10. _wait (대기 시간)

#### 3. 강한 인과관계 (Granger Causality)
1. **net__readrate → net__writerate** (10.00) - 네트워크 읽기가 쓰기를 유발
2. **disk__iops → _filesystemout** (9.42) - Disk IOPS가 파일시스템 출력 유발
3. **disk__readrate → _filesystemout** (9.30) - 디스크 읽기가 파일시스템 출력 유발
4. **_filesystemin → _filesystemout** (9.18) - 파일시스템 입출력 연쇄
5. **_diskiops → _filesystemout** (9.11) - 디스크 IOPS → 파일시스템

---

## 🔍 주요 이상 사례 분석

### 사례 #1: 네트워크 읽기 급증 (2025-04-26 01:50)
- **타겟**: net__readrate (네트워크 읽기)
- **Z-score**: 48,656 (극단적 이상)
- **특징**: 순간적 네트워크 트래픽 폭증

### 사례 #2: 네트워크 쓰기 급증 (2025-04-26 02:00)
- **타겟**: net__writerate (네트워크 쓰기)
- **근본 원인**: net__readrate (lag=10분)
- **RCA 점수**: 218.05
- **해석**: 10분 전 네트워크 읽기 급증이 쓰기 증가를 유발

### 사례 #3: CPU 부하 (2025-04-26 03:00~03:04)
- **타겟**: _topbusy (CPU busy)
- **근본 원인**: disk__writerate (디스크 쓰기, lag=1분)
- **RCA 점수**: 0.80
- **지속**: 5분
- **해석**: 디스크 쓰기 증가 → CPU 부하 증가

### 사례 #5: 디스크 쓰기 급증 (2025-04-26 05:00~05:02)
- **타겟**: disk__writerate
- **근본 원인**: _pagingspacein (페이징, lag=1분)
- **RCA 점수**: 0.64
- **해석**: 메모리 부족으로 페이징 발생 → 디스크 쓰기 증가

---

## 📈 시각화 결과

### 1. Granger Causality Matrix
- **파일**: `granger_causality_matrix.png`
- **설명**: 변수 간 시간 지연 인과관계
- **읽는 법**: 행 → 열 (행이 원인, 열이 결과)
- **색상**: 붉을수록 강한 인과관계

### 2. 시계열 + 이상 표시
- **파일**: `timeseries_with_anomalies.png`
- **설명**: 상위 4개 메트릭의 시계열
- **빨간 점**: 이상 탐지된 시점

### 3. 이상 분포
- **파일**: `anomaly_distribution.png`
- **설명**: 시간대별/요일별 이상 빈도

---

## 💡 실무 인사이트

### 1. 네트워크 병목
**문제**: 네트워크 읽기/쓰기가 서로 강하게 연관
**원인**: 대용량 데이터 전송 또는 동기화 작업
**권장 조치**:
- 네트워크 대역폭 모니터링 강화
- 대용량 전송 작업 시간대 분산
- 네트워크 버퍼 튜닝

### 2. 디스크 I/O 압력
**문제**: disk__iops → _filesystemout 강한 인과관계
**원인**: 디스크 I/O 증가가 파일시스템 성능 저하 유발
**권장 조치**:
- SSD 전환 고려
- 파일시스템 캐시 최적화
- I/O 스케줄러 튜닝

### 3. 메모리 부족 신호
**문제**: _pagingspacein 높은 변동성
**원인**: 메모리 부족으로 스왑 발생
**권장 조치**:
- 메모리 증설 검토
- 메모리 사용량 모니터링
- OOM Killer 로그 확인

### 4. 시간대별 패턴
**문제**: 16시에 이상 집중 (108건)
**원인**: 특정 배치 작업 또는 피크 트래픽
**권장 조치**:
- 16시 전후 cron job 확인
- 피크 시간대 리소스 할당 증가
- 작업 스케줄 재조정

---

## 🛠 코드 사용법

### 기본 실행
```bash
python3 analyze_db_server.py
```

### 커스터마이징

#### 1. 메트릭 개수 변경
```python
# 15개 → 20개로 변경
selected_data, selected_cols = select_important_metrics(data, n_metrics=20)
```

#### 2. Lag 조정
```python
# lag=10 → lag=15로 변경 (더 긴 시간 지연 고려)
grca = run_granger_analysis(selected_data, anomaly_indices, max_lag=15)
```

#### 3. 특정 메트릭만 분석
```python
# 원하는 메트릭 직접 선택
selected_cols = ['_user', '_sys', '_wait', '_memoryused', 'disk__busy']
selected_data = data[selected_cols]
```

#### 4. 다른 CSV 파일 사용
```python
# 파일 경로만 변경
csv_path = '/path/to/your/data.csv'
```

---

## 📋 필요한 CSV 형식

### 필수 컬럼
- `date`: 날짜 시간 (ISO 8601 형식)
- `_agentname`: 서버 이름
- `label`: 0=정상, 1=이상
- 나머지: 성능 메트릭 (숫자)

### 예시
```csv
date,_agentname,_user,_sys,_wait,_idle,_memoryused,disk__busy,net__readrate,label
2025-04-25 18:00:00+09:00,server1,5.2,2.1,0.3,92.4,1900,15.3,2500,0
2025-04-25 18:01:00+09:00,server1,45.8,8.2,1.5,44.5,1950,85.2,8500,1
```

---

## 🔧 문제 해결

### Q1: "인과관계를 발견하지 못했습니다"
**해결**: 
- 학습 데이터를 늘리기 (1000 → 2000)
- Granger significance를 완화 (0.05 → 0.1)
- 메트릭 선택 개수 줄이기 (15 → 10)

### Q2: 실행 시간이 너무 오래 걸림
**해결**:
- 메트릭 개수 줄이기
- max_lag 줄이기 (10 → 5)
- 데이터 샘플링 (data[::2] 2분마다)

### Q3: 메모리 부족
**해결**:
- 데이터를 시간대별로 분할 분석
- 학습 데이터 크기 줄이기
- 청크 단위 처리

---

## 📚 다음 단계

### 1. 실시간 모니터링
```python
# 실시간 데이터에 적용
while True:
    new_data = fetch_latest_metrics()
    result = grca.detect_and_diagnose(new_data, target_var='latency')
    if result['anomalies']:
        alert(result['root_causes'])
    time.sleep(60)
```

### 2. 임계값 알람
```python
# RCA 점수 기반 알람
for var, score in root_causes:
    if score > threshold:
        send_alert(f"{var} 근본 원인 의심: {score:.2f}")
```

### 3. 자동 대응
```python
# 근본 원인에 따른 자동 조치
if top_cause == 'disk__writerate':
    execute_cleanup_script()
elif top_cause == '_memoryused':
    restart_memory_intensive_services()
```

---

## 📞 추가 지원

더 자세한 설명이 필요하시면:
1. Granger-RCA 수식 설명
2. 특정 메트릭 분석
3. 커스텀 시각화
4. 자동화 스크립트

언제든지 질문해주세요! 😊
