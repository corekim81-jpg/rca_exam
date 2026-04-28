# auto_instrument_all.py
import subprocess
import json
import os

# 로컬에서 실행할 서비스 설정
services = [
    {
        "name": "service-a",
        "script": "app_a.py",
        "port": 5000
    },
    {
        "name": "service-b",
        "script": "app_b.py",
        "port": 8080
    },
    {
        "name": "service-c",
        "script": "app_c.py",
        "port": 3000
    }
]

def start_service_with_tracing(service_info):
    """서비스를 OpenTelemetry 계측과 함께 실행"""
    env = os.environ.copy()
    env.update({
        "OTEL_SERVICE_NAME": service_info["name"],
        "OTEL_TRACES_EXPORTER": "otlp",
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
        "OTEL_PYTHON_LOGGING_AUTO_INSTRUMENTATION_ENABLED": "true"
    })
    
    cmd = ["opentelemetry-instrument", "python", service_info["script"]]
    
    print(f"🚀 시작: {service_info['name']} (포트 {service_info['port']})")
    
    # 백그라운드에서 실행
    process = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    return process

# 모든 서비스 자동 시작
print("=" * 60)
print("OpenTelemetry 자동 계측으로 모든 서비스 시작")
print("=" * 60)

processes = []
for service in services:
    process = start_service_with_tracing(service)
    processes.append(process)

print("\n✅ 모든 서비스가 계측과 함께 시작되었습니다!")


print("\n프로그램 종료. Press any key...")
input()  # Windows에서 창이 바로 닫히지 않게

# print("Ctrl+C로 종료하세요.")

# # 프로세스 대기
# try:
#     for process in processes:
#         process.wait()
# except KeyboardInterrupt:
#     print("\n\n종료 중...")
#     for process in processes:
#         process.terminate()



# # your_app.py
# import os
# import sys

# # ⭐ 환경변수를 코드에서 직접 설정
# os.environ['OTEL_SERVICE_NAME'] = 'my-service'
# os.environ['OTEL_TRACES_EXPORTER'] = 'console'

# # OpenTelemetry 설정
# from opentelemetry import trace
# from opentelemetry.sdk.trace import TracerProvider
# from opentelemetry.sdk.resources import Resource
# from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
# from opentelemetry.instrumentation.requests import RequestsInstrumentor

# # 서비스 설정
# resource = Resource(attributes={"service.name": "my-service"})
# provider = TracerProvider(resource=resource)
# provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
# trace.set_tracer_provider(provider)

# # requests 자동 계측
# RequestsInstrumentor().instrument()

# print("✅ OpenTelemetry 설정 완료!")
# print("=" * 60)

# # 이제 메인 애플리케이션 코드
# import requests

# try:
#     response = requests.get('http://192.168.0.42:5000/')
#     print(f"✅ 응답 상태: {response.status_code}")
# except Exception as e:
#     print(f"❌ 오류: {e}")

# print("\n프로그램 종료. Press any key...")
# input()  # Windows에서 창이 바로 닫히지 않게