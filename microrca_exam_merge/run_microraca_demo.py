# run_microraca_demo.py
import subprocess
import sys
import threading
import time


def run_service(script, name):
    """서비스 실행"""
    process = subprocess.Popen(
        [sys.executable, script],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
    )
    print(f"✅ {name} 시작")
    return process


print("=" * 60)
print("🎬 MicroRCA 전체 데모")
print("=" * 60)


sub_dir = "microrca_exam"

# services = [
#     {"name": "service-a", "script": f"{sub_dir}\\app_a.py", "port": 5000},
#     {"name": "service-b", "script": f"{sub_dir}\\app_b.py", "port": 8080},
#     {"name": "service-c", "script": f"{sub_dir}\\app_c.py", "port": 3000},
# ]

# 1. 서비스 시작
print("\n[1] 서비스 시작 중...")
service_b = run_service(f"{sub_dir}\\service_b_microraca.py", "Service B")
time.sleep(2)
service_a = run_service(f"{sub_dir}\\service_a_microraca.py", "Service A")
time.sleep(3)

# 2. 트래픽 생성
print("\n[2] 테스트 트래픽 생성 중...")
subprocess.run([sys.executable, "generate_traffic.py"])

# 3. 분석 실행
print("\n[3] MicroRCA 분석 실행...")
subprocess.run([sys.executable, "microraca_analyzer.py"])

# 4. 종료
print("\n[4] 서비스 종료 중...")
service_a.terminate()
service_b.terminate()

print("\n✅ 데모 완료!")
