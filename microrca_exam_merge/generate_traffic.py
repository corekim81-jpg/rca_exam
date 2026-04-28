# generate_traffic.py
import requests
import time
import random

print("=" * 60)
print("🚦 테스트 트래픽 생성")
print("=" * 60)

endpoints = [
    ("정상 - Service A", "http://localhost:5000/"),
    ("정상 - Service B", "http://localhost:8080/"),
    ("A가 B 호출", "http://localhost:5000/call-b"),
    ("느린 요청", "http://localhost:5000/slow"),
    ("에러 발생", "http://localhost:5000/error"),
    ("불안정한 B", "http://localhost:8080/unstable"),
]

print("\n🔄 100개의 요청 생성 중...\n")

for i in range(100):
    # 랜덤하게 엔드포인트 선택
    name, url = random.choice(endpoints)
    
    try:
        response = requests.get(url, timeout=5)
        status = "✅" if response.status_code == 200 else "⚠️"
        print(f"{status} [{i+1:3d}/100] {name}: {response.status_code}")
    except Exception as e:
        print(f"❌ [{i+1:3d}/100] {name}: {e}")
    
    time.sleep(random.uniform(0.1, 0.5))

print("\n" + "=" * 60)
print("✅ 트래픽 생성 완료!")
print("📁 microraca_traces.json 확인")
print("=" * 60)