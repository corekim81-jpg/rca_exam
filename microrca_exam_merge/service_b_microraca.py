# service_b_microraca.py
from flask import Flask, jsonify
import time
import random
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from microraca_exporter import MicroRCAExporter

# OpenTelemetry 설정
resource = Resource(attributes={"service.name": "service-b"})
provider = TracerProvider(resource=resource)

provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

microraca_exporter = MicroRCAExporter("microraca_traces.json")
provider.add_span_processor(BatchSpanProcessor(microraca_exporter))

trace.set_tracer_provider(provider)

app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)

print("=" * 60)
print("🚀 Service B (MicroRCA 추적)")
print("   📁 데이터: microraca_traces.json")
print("=" * 60 + "\n")

@app.route('/')
def home():
    # 랜덤 지연 (정상 동작)
    time.sleep(random.uniform(0.05, 0.15))
    return jsonify({"service": "B", "status": "ok"})

@app.route('/unstable')
def unstable():
    """불안정한 엔드포인트 (간헐적 에러)"""
    if random.random() < 0.3:  # 30% 확률로 에러
        return jsonify({"error": "random failure"}), 500
    
    # 랜덤 지연
    time.sleep(random.uniform(0.5, 2.0))
    return jsonify({"service": "B", "status": "ok"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=False)