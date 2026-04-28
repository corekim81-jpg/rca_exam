"""
서버 성능 RCA 간단한 사용 예제

자신의 데이터로 빠르게 시작하기
"""

import pandas as pd
import numpy as np
from server_rca_complete import ServerPerformanceRCA, generate_server_data

# =============================================================================
# 예제 1: 제공된 시뮬레이션 데이터로 테스트
# =============================================================================

def example1_quick_start():
    """빠른 시작 - 시뮬레이션 데이터"""
    print("\n" + "="*60)
    print("예제 1: 시뮬레이션 데이터로 빠른 테스트")
    print("="*60 + "\n")
    
    # 데이터 생성
    data = generate_server_data(n=500, seed=123, inject_anomalies=True)
    
    # 파이프라인 생성 및 학습
    pipeline = ServerPerformanceRCA(contamination=0.02)
    pipeline.fit(data[:200], rca_type='granger')
    
    # 진단
    result = pipeline.detect_and_diagnose(data, target_var='Latency')
    
    # 결과 출력
    print(result['report'])
    
    # 시각화 저장
    fig = pipeline.visualize_diagnosis(data, result)
    fig.savefig('/tmp/example1_result.png', dpi=150, bbox_inches='tight')
    print("\n결과 저장: /tmp/example1_result.png")


# =============================================================================
# 예제 2: CSV 파일 불러오기
# =============================================================================

def example2_load_csv():
    """CSV 파일에서 데이터 로드"""
    print("\n" + "="*60)
    print("예제 2: CSV 파일 불러오기")
    print("="*60 + "\n")
    
    # 예제 CSV 생성 (실제로는 자신의 파일 사용)
    sample_data = generate_server_data(n=300, seed=456)
    sample_data.to_csv('/tmp/sample_metrics.csv', index=False)
    print("샘플 CSV 생성: /tmp/sample_metrics.csv\n")
    
    # CSV 로드
    data = pd.read_csv('/tmp/sample_metrics.csv')
    print(f"데이터 shape: {data.shape}")
    print(f"컬럼: {list(data.columns)}\n")
    
    # 분석
    pipeline = ServerPerformanceRCA(contamination=0.015)
    pipeline.fit(data[:150], rca_type='pc')
    
    result = pipeline.detect_and_diagnose(data, target_var='Latency')
    
    # 이상 시점만 출력
    print(f"탐지된 이상: {len(result['anomalies'])}개")
    print(f"이상 시점: {list(result['anomalies'][:5])}...")


# =============================================================================
# 예제 3: 실시간 모니터링 시뮬레이션
# =============================================================================

def example3_realtime_monitoring():
    """실시간 모니터링 시뮬레이션"""
    print("\n" + "="*60)
    print("예제 3: 실시간 모니터링 시뮬레이션")
    print("="*60 + "\n")
    
    # 초기 학습 데이터
    training_data = generate_server_data(n=500, seed=789, inject_anomalies=False)
    
    # 모델 학습
    pipeline = ServerPerformanceRCA(contamination=0.01)
    pipeline.fit(training_data, rca_type='granger')
    print("모델 학습 완료\n")
    
    # 새로운 데이터 스트리밍 시뮬레이션
    print("실시간 모니터링 시작...\n")
    
    streaming_data = generate_server_data(n=100, seed=999, inject_anomalies=True)
    
    for i in range(0, len(streaming_data), 10):
        batch = streaming_data.iloc[i:i+10]
        
        # 배치 단위 진단
        result = pipeline.detect_and_diagnose(
            pd.concat([training_data, batch]), 
            target_var='Latency'
        )
        
        # 최근 이상만 확인
        recent_anomalies = [
            idx for idx in result['anomalies'] 
            if idx >= len(training_data) + i
        ]
        
        if recent_anomalies:
            print(f"[시점 {i}~{i+10}] 이상 감지!")
            for anomaly_idx in recent_anomalies:
                if anomaly_idx in result['root_causes']:
                    causes = result['root_causes'][anomaly_idx][:2]
                    print(f"  시점 {anomaly_idx}:")
                    for var, score, lag in causes:
                        print(f"    - {var}: {score:.2f} (lag={lag})")
        else:
            print(f"[시점 {i}~{i+10}] 정상")
    
    print("\n모니터링 종료")


# =============================================================================
# 예제 4: 커스텀 메트릭으로 분석
# =============================================================================

def example4_custom_metrics():
    """커스텀 메트릭으로 분석"""
    print("\n" + "="*60)
    print("예제 4: 커스텀 웹 서버 메트릭 분석")
    print("="*60 + "\n")
    
    # 웹 서버 메트릭 시뮬레이션
    n = 400
    np.random.seed(111)
    
    # 커스텀 메트릭 생성
    requests = np.random.poisson(100, n) + np.random.randn(n) * 10
    cpu = 20 + 0.5 * requests + np.random.randn(n) * 5
    memory = 30 + 0.3 * cpu + np.random.randn(n) * 4
    db_time = 50 + 0.2 * requests + np.random.randn(n) * 10
    response_time = 100 + 0.4 * db_time + 0.2 * memory + np.random.randn(n) * 15
    
    # 이상 주입: 데이터베이스 슬로우쿼리
    db_time[200:220] += 100
    response_time[200:220] += 0.4 * 100
    
    data = pd.DataFrame({
        'Requests_Per_Sec': requests,
        'CPU_Percentage': cpu,
        'Memory_MB': memory,
        'DB_Query_Time_ms': db_time,
        'Response_Time_ms': response_time
    })
    
    print("웹 서버 메트릭:")
    print(data.head())
    print()
    
    # 분석
    pipeline = ServerPerformanceRCA(contamination=0.03)
    pipeline.fit(data[:150], rca_type='granger')
    
    result = pipeline.detect_and_diagnose(data, target_var='Response_Time_ms')
    
    # 주요 이상만 출력
    print("\n주요 이상 3개:\n")
    for i, (idx, causes) in enumerate(list(result['root_causes'].items())[:3], 1):
        print(f"{i}. 시점 {idx} - Response_Time: {data.iloc[idx]['Response_Time_ms']:.1f}ms")
        for rank, (var, score, lag) in enumerate(causes[:2], 1):
            print(f"   {rank}) {var}: {score:.3f} (lag={lag})")
        print()


# =============================================================================
# 예제 5: 두 방법 비교
# =============================================================================

def example5_compare_methods():
    """PC-RCA vs Granger-RCA 비교"""
    print("\n" + "="*60)
    print("예제 5: PC-RCA vs Granger-RCA 비교")
    print("="*60 + "\n")
    
    data = generate_server_data(n=400, seed=222, inject_anomalies=True)
    
    # PC-RCA
    print("1. PC-RCA 실행...")
    pipeline_pc = ServerPerformanceRCA(contamination=0.02)
    pipeline_pc.fit(data[:150], rca_type='pc')
    result_pc = pipeline_pc.detect_and_diagnose(data, target_var='Latency')
    
    print(f"   탐지된 이상: {len(result_pc['anomalies'])}개\n")
    
    # Granger-RCA
    print("2. Granger-RCA 실행...")
    pipeline_gr = ServerPerformanceRCA(contamination=0.02)
    pipeline_gr.fit(data[:150], rca_type='granger')
    result_gr = pipeline_gr.detect_and_diagnose(data, target_var='Latency')
    
    print(f"   탐지된 이상: {len(result_gr['anomalies'])}개\n")
    
    # 첫 번째 이상 비교
    if result_pc['root_causes'] and result_gr['root_causes']:
        pc_idx = list(result_pc['root_causes'].keys())[0]
        gr_idx = list(result_gr['root_causes'].keys())[0]
        
        print(f"첫 번째 이상 비교 (PC: idx={pc_idx}, Granger: idx={gr_idx}):\n")
        
        print("PC-RCA 근본 원인:")
        for var, score in result_pc['root_causes'][pc_idx][:3]:
            print(f"  - {var}: {score:.4f}")
        
        print("\nGranger-RCA 근본 원인:")
        for var, score, lag in result_gr['root_causes'][gr_idx][:3]:
            print(f"  - {var}: {score:.4f} (lag={lag})")


# =============================================================================
# 메인 실행
# =============================================================================

if __name__ == "__main__":
    import sys
    
    examples = {
        '1': ('빠른 시작', example1_quick_start),
        '2': ('CSV 로드', example2_load_csv),
        '3': ('실시간 모니터링', example3_realtime_monitoring),
        '4': ('커스텀 메트릭', example4_custom_metrics),
        '5': ('방법 비교', example5_compare_methods),
    }
    
    print("\n" + "="*60)
    print("서버 성능 RCA 사용 예제")
    print("="*60)
    print("\n사용 가능한 예제:")
    for key, (name, _) in examples.items():
        print(f"  {key}. {name}")
    print(f"  all. 모든 예제 실행")
    print()
    
    if len(sys.argv) > 1:
        choice = sys.argv[1]
    else:
        choice = input("실행할 예제 번호 (기본=1): ").strip() or '1'
    
    if choice == 'all':
        for key, (name, func) in examples.items():
            func()
    elif choice in examples:
        _, func = examples[choice]
        func()
    else:
        print(f"잘못된 선택: {choice}")
        print("사용법: python example_usage.py [1-5|all]")
    
    print("\n" + "="*60)
    print("예제 실행 완료!")
    print("="*60 + "\n")
