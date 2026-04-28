# service_a.py
from flask import Flask, jsonify
import requests
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
import json

# ===== OpenTelemetry 설정 =====
print("=" * 60)
print("🔧 Service A - OpenTelemetry 설정 중...")
print("=" * 60)

# 서비스 리소스 정의
resource = Resource(attributes={
    "service.name": "service-a",
    "service.version": "1.0.0",
    "deployment.environment": "development"
})

# TracerProvider 생성
provider = TracerProvider(resource=resource)

# 콘솔 Exporter 추가
console_exporter = ConsoleSpanExporter()
provider.add_span_processor(SimpleSpanProcessor(console_exporter))

# 전역 TracerProvider 설정
trace.set_tracer_provider(provider)

# Tracer 가져오기
tracer = trace.get_tracer(__name__)

# Flask 앱 생성
app = Flask(__name__)

# Flask 자동 계측
FlaskInstrumentor().instrument_app(app)

# requests 자동 계측
RequestsInstrumentor().instrument()

print("✅ OpenTelemetry 설정 완료!")
print("   - Service Name: service-a")
print("   - Tracer: 활성화됨")
print("   - Instrumentation: Flask + Requests")
print("=" * 60 + "\n")

# ===== Flask 엔드포인트 =====

@app.route('/')
def home():
    """Service A 홈 엔드포인트"""
    print("\n" + "=" * 60)
    print("🔵 [Service A] GET / 호출됨")
    print("=" * 60)
    
    # 수동 Span 생성 예제
    with tracer.start_as_current_span("service-a-home-processing") as span:
        span.set_attribute("custom.attribute", "home endpoint")
        span.add_event("Processing home request")
        
        result = {
            "service": "A",
            "port": 5000,
            "status": "running",
            "message": "Hello from Service A!"
        }
        
        span.add_event("Response ready", {
            "response.status": "success"
        })
        
        return jsonify(result)

@app.route('/call-b')
def call_b():
    """Service B를 호출하는 엔드포인트"""
    print("\n" + "=" * 60)
    print("🔵 [Service A] GET /call-b 호출됨")
    print("🔗 Service B 호출 시작...")
    print("=" * 60)
    
    with tracer.start_as_current_span("call-service-b") as span:
        span.set_attribute("target.service", "service-b")
        span.set_attribute("target.url", "http://localhost:8080/")
        
        try:
            # Service B 호출 (자동으로 추적됨)
            response = requests.get('http://localhost:8080/', timeout=5)
            
            span.set_attribute("http.response.status_code", response.status_code)
            span.add_event("Service B 응답 받음", {
                "status_code": response.status_code
            })
            
            print(f"✅ Service B 응답: {response.status_code}")
            
            return jsonify({
                "service": "A",
                "action": "called Service B",
                "service_b_response": response.json(),
                "status": "success"
            })
            
        except Exception as e:
            span.record_exception(e)
            span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
            
            print(f"❌ Service B 호출 실패: {e}")
            
            return jsonify({
                "service": "A",
                "action": "called Service B",
                "error": str(e),
                "status": "failed"
            }), 500

@app.route('/health')
def health():
    """헬스체크 엔드포인트"""
    print("💚 [Service A] Health check")
    return jsonify({"status": "healthy", "service": "A"})

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("🚀 Service A 시작")
    print("=" * 60)
    print("   포트: 5000")
    print("   엔드포인트:")
    print("      - GET  http://localhost:5000/")
    print("      - GET  http://localhost:5000/call-b")
    print("      - GET  http://localhost:5000/health")
    print("=" * 60 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=False)