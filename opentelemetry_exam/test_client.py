# test_client.py
import time

import requests

print("=" * 60)
print("🧪 서비스 테스트 클라이언트")
print("=" * 60)

time.sleep(2)  # 서비스 시작 대기

tests = [
    ("Service A 홈", "http://localhost:5000/"),
    ("Service B 홈", "http://localhost:8080/"),
    ("Service A가 B 호출", "http://localhost:5000/call-b"),
    ("Service B 데이터", "http://localhost:8080/data"),
]

for test_name, url in tests:
    print(f"\n{'='*60}")
    print(f"📡 테스트: {test_name}")
    print(f"   URL: {url}")
    print("=" * 60)

    try:
        response = requests.get(url, timeout=5)
        print(f"✅ 상태 코드: {response.status_code}")
        print(f"📄 응답:")
        import json

        print(json.dumps(response.json(), indent=2, ensure_ascii=False))

    except Exception as e:
        print(f"❌ 오류: {e}")

    time.sleep(1)

print("\n" + "=" * 60)
print("✅ 테스트 완료!")
print("📁 각 서비스의 콘솔에서 trace 로그를 확인하세요.")
print("=" * 60)
