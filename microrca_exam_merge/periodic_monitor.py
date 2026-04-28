# periodic_monitor.py
import time
from datetime import datetime

# from correct_anomaly_detector import CorrectAnomalyDetector
# from ml_anomaly_detector import MLAnomalyDetector
from lstm_anomaly_detector import LSTMAnomalyDetector

print("=" * 60)
print("🔄 주기적 이상 탐지 모니터링")
print("=" * 60)
print("설정:")
print("  - 분석 주기: 30초")
print("  - 시간 윈도우: 최근 5분")
print("  - 임계값: 2 표준편차")
print("=" * 60)

# 통계기반
# detector = CorrectAnomalyDetector(baseline_file="baseline.json", sigma_threshold=2.0)



# # IsolateForest
# print("IsolateForest traning..")
# detector = MLAnomalyDetector()
# # 정상 기간 데이터로 학습
# detector.train(
#     trace_file="microraca_traces.json",  # 정상 기간의 trace
#     training_days=7,  # 최근 7일 데이터 사용
# )
# print("IsolateForest end.")

# LSTMAnomalyDetector
print("LSTMAnomalyDetector traning..")
detector = LSTMAnomalyDetector(seq_length=2)
detector.train(training_days=7, epochs=50)
print("LSTMAnomalyDetector end.")


iteration = 0
total_anomalies = 0
total_normal = 0

# sub_dir = "microrca"

try:
    while True:
        iteration += 1

        print(f"\n\n{'#' * 60}")
        print(f"# 반복 #{iteration}")
        print(f"{'#' * 60}")

        # 통계 기반
        # results = detector.run_analysis("microraca_traces.json", window_minutes=5)

        # IsolateForest
        # results = detector.run_analysis(
        #     trace_file="microraca_traces.json", window_minutes=5
        # )
        
        # LSTMAnomalyDetector
        results = detector.run_analysis(window_minutes=5) # 60

        # ⭐ 결과에 따라 다른 처리
        if results["status"] == "normal":
            # 정상 - Skip
            total_normal += 1
            print("\n💚 정상 상태 - 다음 분석까지 대기")

        elif results["status"] == "anomaly":
            # 이상 - 알람/로그
            total_anomalies += 1
            print("\n🚨 이상 탐지 - 알람 발송 필요!")

            # 여기서 실제 알람 발송
            # send_alert(results["anomalies"])

        elif results["status"] == "insufficient_data":
            # 데이터 부족
            print("\n⏳ 데이터 수집 대기 중...")

        # 통계 출력
        print(f"\n📊 누적 통계:")
        print(f"   총 분석 횟수: {iteration}")
        print(f"   정상: {total_normal}회")
        print(f"   이상: {total_anomalies}회")
        if iteration > 0:
            print(f"   이상 비율: {total_anomalies/iteration*100:.1f}%")

        print(f"\n⏰ 30초 후 다음 분석...")
        time.sleep(30)

except KeyboardInterrupt:
    print("\n\n" + "=" * 60)
    print("✅ 모니터링 종료")
    print("=" * 60)
    print(f"최종 통계:")
    print(f"  총 분석: {iteration}회")
    print(f"  정상: {total_normal}회")
    print(f"  이상: {total_anomalies}회")
# ```

# ### 3. 실행 예시
# ```
# # 실행 결과 예시

# ============================================================
# 🔍 이상 탐지 분석 - 2026-01-17 10:30:00
# ============================================================

# 📊 분석 데이터:
#    최근 5분간 trace: 47개
#    분석 대상 엣지: 3개

# 📈 분석 결과:
#    정상: 3개
#    이상: 0개

# ✅ 모든 서비스 정상 동작 중

# 💚 정상 상태 - 다음 분석까지 대기

# ⏰ 30초 후 다음 분석...

# ############################################################
# # 반복 #2
# ############################################################

# ============================================================
# 🔍 이상 탐지 분석 - 2026-01-17 10:30:30
# ============================================================

# 📊 분석 데이터:
#    최근 5분간 trace: 52개
#    분석 대상 엣지: 3개

# 📈 분석 결과:
#    정상: 2개
#    이상: 1개

# 🚨 이상 탐지됨!
# ============================================================

# [1] service-a -> localhost:8080
#     심각도: high
#     이유: 레이턴시 이상 (Z=3.45)
#     현재 레이턴시: 1250.34ms
#     베이스라인: 180.25ms
#     차이: +1070.09ms
#     현재 에러율: 5.2%
#     베이스라인 에러율: 1.0%

# 🚨 이상 탐지 - 알람 발송 필요!
