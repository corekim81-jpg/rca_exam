# app_a_instrumented.py
from flask import Flask, jsonify
import requests

# ⭐ OpenTelemetry 설정 추가
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor

# OpenTelemetry 설정
resource = Resource(attributes={"service.name": "service-a"})
provider = TracerProvider(resource=resource)
provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)

# Flask 앱 생성\
app = Flask(__name__)

# ⭐ Flask 계측 - 이제 모든 HTTP 요청이 추적됨!
FlaskInstrumentor().instrument_app(app)
RequestsInstrumentor().instrument()

print("✅ OpenTelemetry 설정 완료!")
print("📊 모든 HTTP 요청이 추적됩니다.")

@app.route('/')
def home():
    print("🔵 / 엔드포인트 호출됨!")
    return jsonify({"service": "A", "status": "running"})

@app.route('/call-b')
def call_b():
    print("🔵 /call-b 엔드포인트 호출됨!")
    try:
        response = requests.get('http://localhost:8080/')
        return jsonify({
            "service": "A",
            "called": "B",
            "b_response": response.json()
        })
    except Exception as e:
        return jsonify({"error": str(e)})

if __name__ == '__main__':
    print("🚀 Service A 시작 (포트 5000)")
    print("🌐 테스트: http://localhost:5000/")
    app.run(host='0.0.0.0', port=5000, debug=False)