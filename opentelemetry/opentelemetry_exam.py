# from flask import Flask, jsonify
# from opentelemetry import trace
# from opentelemetry.sdk.trace import TracerProvider
# from opentelemetry.sdk.trace.export import BatchSpanProcessor
# from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
# from opentelemetry.sdk.resources import Resource
# from opentelemetry.instrumentation.flask import FlaskInstrumentor
# from opentelemetry.instrumentation.requests import RequestsInstrumentor
# import requests

# # 서비스 리소스 정의 (서비스명 설정)
# resource = Resource(attributes={
#     "service.name": "user-service",  # 서비스명
#     "service.namespace": "production",
#     "service.instance.id": "instance-1"
# })

# # TracerProvider 설정
# provider = TracerProvider(resource=resource)
# trace.set_tracer_provider(provider)

# # Exporter 설정 (OTLP - OpenTelemetry Collector로 전송)
# otlp_exporter = OTLPSpanExporter(
#     endpoint="localhost:4317",  # OTLP Collector 주소
#     insecure=True
# )

# # Span Processor 추가
# provider.add_span_processor(BatchSpanProcessor(otlp_exporter))

# # Flask 애플리케이션
# app = Flask(__name__)

# # 자동 계측 활성화 - 이것만으로 Flask 요청이 자동 추적됨
# FlaskInstrumentor().instrument_app(app)
# RequestsInstrumentor().instrument()  # requests 라이브러리 호출도 자동 추적

# @app.route('/users')
# def get_users():
#     # 다른 서비스 호출 (자동으로 추적됨)
#     response = requests.get('http://localhost:5001/orders')

#     return jsonify({
#         "users": ["user1", "user2"],
#         "orders": response.json() if response.status_code == 200 else []
#     })

# @app.route('/health')
# def health():
#     return jsonify({"status": "healthy"})

# if __name__ == '__main__':
#     app.run(port=5000)


# # test_opentelemetry.py
# from opentelemetry import trace
# from opentelemetry.sdk.trace import TracerProvider
# from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
# from opentelemetry.sdk.resources import Resource

# # 서비스 설정
# resource = Resource(attributes={
#     "service.name": "test-service"
# })

# # TracerProvider 설정
# provider = TracerProvider(resource=resource)
# trace.set_tracer_provider(provider)

# # 콘솔에 출력하는 Exporter (테스트용)
# console_exporter = ConsoleSpanExporter()
# provider.add_span_processor(SimpleSpanProcessor(console_exporter))

# # Tracer 생성
# tracer = trace.get_tracer(__name__)

# # 테스트 Span 생성
# with tracer.start_as_current_span("test-operation"):
#     print("OpenTelemetry 테스트 성공!")
#     with tracer.start_as_current_span("child-operation"):
#         print("중첩된 Span도 작동!")

# print("\n설치 완료!")

import requests
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.instrumentation.requests import RequestsInstrumentor

# OpenTelemetry 설정
resource = Resource(attributes={"service.name": "my-local-service"})
provider = TracerProvider(resource=resource)
provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)

RequestsInstrumentor().instrument()

try:
    # MLflow 루트 페이지 (HTML)
    response = requests.get('http://192.168.0.42:5000/')
    
    print(f"✅ 연결 성공! 상태 코드: {response.status_code}")
    print(f"Content-Type: {response.headers.get('Content-Type')}")
    print(f"응답 내용 (처음 500자):\n{response.text[:500]}")
    
    # JSON이 아니라 HTML이므로 .json() 호출하면 안 됨!
    # print(response.json())  # ❌ 이게 에러 원인
    
except Exception as e:
    print(f"❌ 오류: {e}")