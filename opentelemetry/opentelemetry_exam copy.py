import requests
import json
from datetime import datetime
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult, BatchSpanProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.instrumentation.requests import RequestsInstrumentor

# 커스텀 JSON 파일 Exporter
class JSONFileSpanExporter(SpanExporter):
    """Span 데이터를 JSON 파일로 저장"""
    
    def __init__(self, filename="trace_logs.json"):
        self.filename = filename
        self.spans = []
    
    def export(self, spans):
        """Span을 파일에 저장"""
        for span in spans:
            span_data = {
                "trace_id": format(span.context.trace_id, '032x'),
                "span_id": format(span.context.span_id, '016x'),
                "parent_span_id": format(span.parent.span_id, '016x') if span.parent else None,
                "service_name": span.resource.attributes.get("service.name"),
                "operation_name": span.name,
                "start_time": span.start_time / 1_000_000,  # 나노초 -> 밀리초
                "end_time": span.end_time / 1_000_000,
                "duration_ms": (span.end_time - span.start_time) / 1_000_000,
                "status": span.status.status_code.name,
                "attributes": dict(span.attributes) if span.attributes else {},
                "events": [
                    {
                        "name": event.name,
                        "timestamp": event.timestamp,
                        "attributes": dict(event.attributes) if event.attributes else {}
                    }
                    for event in span.events
                ] if span.events else []
            }
            self.spans.append(span_data)
        
        # 파일에 저장
        with open(self.filename, 'w', encoding='utf-8') as f:
            json.dump(self.spans, f, indent=2, ensure_ascii=False)
        
        print(f"✅ {len(self.spans)}개의 Span이 {self.filename}에 저장되었습니다.")
        return SpanExportResult.SUCCESS
    
    def shutdown(self):
        """종료 시 최종 저장"""
        pass

# OpenTelemetry 설정
resource = Resource(attributes={"service.name": "mlflow-client"})
provider = TracerProvider(resource=resource)

# JSON 파일 Exporter 추가
json_exporter = JSONFileSpanExporter("mlflow_trace_logs.json")
provider.add_span_processor(BatchSpanProcessor(json_exporter))

trace.set_tracer_provider(provider)
RequestsInstrumentor().instrument()

# 여러 요청 테스트
mlflow_url = "http://192.168.0.42:5000"

print("🔍 MLflow API 호출 시작...")

# 1. 메인 페이지
try:
    response = requests.get(f"{mlflow_url}/")
    print(f"✅ 메인 페이지: {response.status_code}")
except Exception as e:
    print(f"❌ 메인 페이지 오류: {e}")

# 2. 실험 조회
try:
    response = requests.post(
        f"{mlflow_url}/api/2.0/mlflow/experiments/search",
        json={"max_results": 10}
    )
    print(f"✅ 실험 조회: {response.status_code}")
except Exception as e:
    print(f"❌ 실험 조회 오류: {e}")

# 3. Run 조회
try:
    response = requests.post(
        f"{mlflow_url}/api/2.0/mlflow/runs/search",
        json={"experiment_ids": ["0"], "max_results": 5}
    )
    print(f"✅ Run 조회: {response.status_code}")
except Exception as e:
    print(f"❌ Run 조회 오류: {e}")

# 종료 시 자동 저장됨
print("\n📁 trace log 파일 생성 완료!")