# auto_instrument_with_monitor.py
import subprocess
import json
import os
import time
import threading

services = [
    {
        "name": "service-a",
        "script": "opentelemetry\\opentelemetry_exam_script.py",
        "port": 5000
    }
]

def monitor_output(process, service_name, log_file):
    """프로세스 출력을 실시간으로 파일에 저장"""
    with open(log_file, 'w', encoding='utf-8') as f:
        for line in iter(process.stdout.readline, b''):
            if line:
                decoded = line.decode('utf-8', errors='ignore')
                f.write(decoded)
                f.flush()
                print(f"[{service_name}] {decoded.strip()}")

def start_service_with_tracing(service_info):
    """서비스를 OpenTelemetry 계측과 함께 실행"""
    env = os.environ.copy()
    env.update({
        "OTEL_SERVICE_NAME": service_info["name"],
        "OTEL_TRACES_EXPORTER": "console",
        "OTEL_PYTHON_LOGGING_AUTO_INSTRUMENTATION_ENABLED": "true"
    })
    
    cmd = ["opentelemetry-instrument", "python", service_info["script"]]
    
    log_file = f"traces_{service_info['name']}.log"
    
    print(f"🚀 시작: {service_info['name']} (포트 {service_info['port']})")
    print(f"   📁 로그 파일: {log_file}")
    
    # 프로세스 시작
    process = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT
    )
    
    # 출력 모니터링 스레드 시작
    monitor_thread = threading.Thread(
        target=monitor_output,
        args=(process, service_info['name'], log_file)
    )
    monitor_thread.daemon = True
    monitor_thread.start()
    
    return process

# 메인
print("=" * 60)
print("OpenTelemetry 자동 계측으로 모든 서비스 시작")
print("=" * 60)

processes = []
for service in services:
    process = start_service_with_tracing(service)
    processes.append(process)

print("\n✅ 모든 서비스가 계측과 함께 시작되었습니다!")
print("📁 실시간 로그가 파일에 저장되고 화면에도 출력됩니다.")
print("\nCtrl+C로 종료하세요.")

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\n\n종료 중...")
    for process in processes:
        process.terminate()