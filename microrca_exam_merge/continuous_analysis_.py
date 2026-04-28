# continuous_analysis.py
import os
import subprocess
import sys
import time


def analyze():
    """분석 실행"""
    print("\n" + "=" * 60)
    print(f"🔍 분석 실행 - {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    subprocess.run([sys.executable, "microraca_analyzer.py"])


print("=" * 60)
print("🔄 실시간 MicroRCA 분석 (30초마다)")
print("=" * 60)

# 서비스가 이미 실행 중이라고 가정
print("\n⚠️  Service A (5000), B (8080)가 실행 중이어야 합니다!")
print("Press Ctrl+C to stop\n")

try:
    while True:
        # 30초마다 분석
        analyze()

        print("\n⏳ 30초 대기 중...")
        time.sleep(30)

except KeyboardInterrupt:
    print("\n\n✅ 분석 중지")
