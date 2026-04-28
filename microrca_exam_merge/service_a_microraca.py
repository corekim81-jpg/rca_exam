# service_a_microraca.py
from flask import Flask, jsonify
import requests
import time
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from microraca_exporter import MicroRCAExporter

# OpenTelemetry 설정
resource = Resource(attributes={"service.name": "service-a"})
provider = TracerProvider(resource=resource)

# 콘솔 출력
provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

# MicroRCA Exporter
microraca_exporter = MicroRCAExporter("microraca_traces.json")
provider.add_span_processor(BatchSpanProcessor(microraca_exporter))

trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)

app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)
RequestsInstrumentor().instrument()

print("=" * 60)
print("🚀 Service A (MicroRCA 추적)")
print("   📁 데이터: microraca_traces.json")
print("=" * 60 + "\n")

@app.route('/')
def home():
    return jsonify({"service": "A", "status": "ok"})

@app.route('/call-b')
def call_b():
    """Service B 호출"""
    try:
        response = requests.get('http://localhost:8080/')
        return jsonify({
            "service": "A",
            "called": "B",
            "response": response.json()
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/slow')
def slow():
    """느린 엔드포인트 시뮬레이션"""
    time.sleep(2)  # 2초 지연
    return jsonify({"service": "A", "type": "slow", "delay": "2s"})

@app.route('/error')
def error():
    """에러 시뮬레이션"""
    return jsonify({"error": "simulated error"}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)