# # run_all_services.py
# import os
# import subprocess
# import sys
# import time

# sub_dir = "opentelemetry_exam"

# services = [
#     {"name": "service-a", "script": f"{sub_dir}\\app_a.py", "port": 5000},
#     {"name": "service-b", "script": f"{sub_dir}\\app_b.py", "port": 8080},
#     {"name": "service-c", "script": f"{sub_dir}\\app_c.py", "port": 3000},
# ]


# def start_service_with_tracing(service_info):
#     """서비스를 OpenTelemetry 계측과 함께 실행"""
#     env = os.environ.copy()
#     env.update(
#         {
#             "OTEL_SERVICE_NAME": service_info["name"],
#             "OTEL_TRACES_EXPORTER": "console",
#             "OTEL_METRICS_EXPORTER": "none",
#             "OTEL_LOGS_EXPORTER": "none",
#              # ⭐ 버퍼링 없애기
#             "PYTHONUNBUFFERED": "1"
#         }
#     )

#     cmd = ["opentelemetry-instrument", "python", service_info["script"]]

#     log_file = f"traces_{service_info['name']}.log"

#     print(f"🚀 시작: {service_info['name']} (포트 {service_info['port']})")
#     print(f"   📁 로그: {log_file}")

#     # log_handle = open(log_file, "w", encoding="utf-8", buffering=1)
#     # ⭐ 버퍼링 없이 열기
#     log_handle = open(log_file, 'w', encoding='utf-8', buffering=1)

#     process = subprocess.Popen(
#         cmd, env=env, stdout=log_handle, stderr=subprocess.STDOUT, 
#         # ⭐ 버퍼 크기 0 (즉시 쓰기)
#         bufsize=0
#     )

#     return process, log_handle


# print("=" * 60)
# print("🚀 OpenTelemetry 자동 계측으로 모든 서비스 시작")
# print("=" * 60)

# # 필수 패키지 확인
# print("\n📦 패키지 확인 중...")
# try:
#     import flask

#     print("✅ Flask 설치됨")
# except ImportError:
#     print("❌ Flask 미설치. 설치 중...")
#     subprocess.run([sys.executable, "-m", "pip", "install", "flask"])

# try:
#     result = subprocess.run(
#         ["opentelemetry-instrument", "--version"], capture_output=True, text=True
#     )
#     print("✅ opentelemetry-instrument 설치됨")
# except:
#     print("❌ opentelemetry 미설치. 설치 중...")
#     subprocess.run(
#         [
#             sys.executable,
#             "-m",
#             "pip",
#             "install",
#             "opentelemetry-distro",
#             "opentelemetry-exporter-otlp",
#         ]
#     )
#     subprocess.run(["opentelemetry-bootstrap", "-a", "install"])

# print("\n" + "=" * 60)
# processes = []
# log_handles = []

# for service in services:
#     process, log_handle = start_service_with_tracing(service)
#     processes.append(process)
#     log_handles.append(log_handle)
#     time.sleep(2)  # 서비스가 시작될 시간

# print("\n✅ 모든 서비스 시작 완료!")
# print("\n📊 생성된 로그 파일:")
# for service in services:
#     print(f"   - traces_{service['name']}.log")

# print("\n🧪 테스트 명령:")
# print("   curl http://localhost:5000/")
# print("   curl http://localhost:5000/call-b")
# print("   curl http://localhost:8080/call-c")

# print("\n⏸️  Press Enter to stop all services...")

# try:
#     input()
# except KeyboardInterrupt:
#     pass

# print("\n🛑 종료 중...")
# for process in processes:
#     process.terminate()
#     process.wait(timeout=5)

# for log_handle in log_handles:
#     log_handle.close()

# print("✅ 모든 서비스 종료됨")



# run_all_services_realtime.py
import subprocess
import os
import time
import sys

sub_dir = "opentelemetry_exam"

services = [
    {"name": "service-a", "script": f"{sub_dir}\\app_a.py", "port": 5000},
    {"name": "service-b", "script": f"{sub_dir}\\app_b.py", "port": 8080},
    {"name": "service-c", "script": f"{sub_dir}\\app_c.py", "port": 3000},
]

# services = [
#     {"name": "service-a", "script": "app_a.py", "port": 5000},
#     {"name": "service-b", "script": "app_b.py", "port": 8080},
#     {"name": "service-c", "script": "app_c.py", "port": 3000}
# ]

def start_service_with_tracing(service_info):
    """서비스를 OpenTelemetry 계측과 함께 실행"""
    env = os.environ.copy()
    env.update({
        "OTEL_SERVICE_NAME": service_info["name"],
        "OTEL_TRACES_EXPORTER": "console",
        "OTEL_METRICS_EXPORTER": "none",
        "OTEL_LOGS_EXPORTER": "none",
        # ⭐ 버퍼링 없애기
        "PYTHONUNBUFFERED": "1"
    })
    
    cmd = ["opentelemetry-instrument", "python", "-u", service_info["script"]]
    #                                           ^^^^
    #                                    unbuffered output
    
    log_file = f"traces_{service_info['name']}.log"
    
    print(f"🚀 시작: {service_info['name']} (포트 {service_info['port']})")
    print(f"   📁 로그: {log_file}")
    
    # ⭐ 버퍼링 없이 열기
    log_handle = open(log_file, 'w', encoding='utf-8', buffering=1)
    
    process = subprocess.Popen(
        cmd,
        env=env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        # ⭐ 버퍼 크기 0 (즉시 쓰기)
        bufsize=0
    )
    
    return process, log_handle

print("=" * 60)
print("🚀 OpenTelemetry 자동 계측으로 모든 서비스 시작")
print("=" * 60)

processes = []
log_handles = []

for service in services:
    process, log_handle = start_service_with_tracing(service)
    processes.append(process)
    log_handles.append(log_handle)
    time.sleep(2)

print("\n✅ 모든 서비스 시작 완료!")
print("\n📊 로그 실시간 확인:")
for service in services:
    print(f"   PowerShell: Get-Content traces_{service['name']}.log -Wait")
    print(f"   또는: type traces_{service['name']}.log")

print("\n🌐 브라우저로 접속:")
print("   http://localhost:5000/")
print("   http://localhost:8080/")
print("   http://localhost:3000/")

print("\n⏸️  Press Enter to stop all services...")

try:
    input()
except KeyboardInterrupt:
    pass

print("\n🛑 종료 중...")
for process in processes:
    process.terminate()

# ⭐ flush 후 닫기
for log_handle in log_handles:
    log_handle.flush()
    log_handle.close()

print("✅ 모든 서비스 종료됨")


