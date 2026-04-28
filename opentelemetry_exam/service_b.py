# service_b.py
from flask import Flask, jsonify
import time
import random
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.instrumentation.flask import FlaskInstrumentor

# ===== OpenTelemetry 설정 =====
print("=" * 60)
print("🔧 Service B - OpenTelemetry 설정 중...")
print("=" * 60)

# 서비스 리소스 정의
resource = Resource(attributes={
    "service.name": "service-b",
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

print("✅ OpenTelemetry 설정 완료!")
print("   - Service Name: service-b")
print("   - Tracer: 활성화됨")
print("   - Instrumentation: Flask")
print("=" * 60 + "\n")

# ===== Flask 엔드포인트 =====

@app.route('/')
def home():
    """Service B 홈 엔드포인트"""
    print("\n" + "=" * 60)
    print("🟢 [Service B] GET / 호출됨")
    print("=" * 60)
    
    # 수동 Span 생성
    with tracer.start_as_current_span("service-b-home-processing") as span:
        span.set_attribute("custom.attribute", "home endpoint")
        span.add_event("Processing started")
        
        # 시뮬레이션: 일부 처리 시간
        processing_time = random.uniform(0.1, 0.3)
        time.sleep(processing_time)
        
        span.set_attribute("processing.time_seconds", processing_time)
        span.add_event("Processing completed", {
            "duration": processing_time
        })
        
        result = {
            "service": "B",
            "port": 8080,
            "status": "running",
            "message": "Hello from Service B!",
            "processing_time": f"{processing_time:.3f}s"
        }
        
        return jsonify(result)

@app.route('/data')
def get_data():
    """데이터 반환 엔드포인트"""
    print("\n" + "=" * 60)
    print("🟢 [Service B] GET /data 호출됨")
    print("=" * 60)
    
    with tracer.start_as_current_span("fetch-data") as span:
        span.set_attribute("data.type", "sample")
        
        # 데이터 생성 시뮬레이션
        with tracer.start_as_current_span("generate-data") as child_span:
            child_span.add_event("Generating sample data")
            time.sleep(0.1)
            
            data = {
                "items": ["item1", "item2", "item3"],
                "count": 3,
                "timestamp": time.time()
            }
            
            child_span.set_attribute("data.item_count", 3)
        
        return jsonify({
            "service": "B",
            "data": data,
            "status": "success"
        })

@app.route('/health')
def health():
    """헬스체크 엔드포인트"""
    print("💚 [Service B] Health check")
    return jsonify({"status": "healthy", "service": "B"})

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("🚀 Service B 시작")
    print("=" * 60)
    print("   포트: 8080")
    print("   엔드포인트:")
    print("      - GET  http://localhost:8080/")
    print("      - GET  http://localhost:8080/data")
    print("      - GET  http://localhost:8080/health")
    print("=" * 60 + "\n")
    
    app.run(host='0.0.0.0', port=8080, debug=False)