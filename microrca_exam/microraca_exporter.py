# microraca_exporter.py
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
import json
import time
from datetime import datetime
from collections import defaultdict

class MicroRCAExporter(SpanExporter):
    """MicroRCA 분석을 위한 Trace Exporter"""
    
    def __init__(self, filename="microraca_traces.json"):
        self.filename = filename
        self.traces = []
        self.service_graph = defaultdict(lambda: {
            "call_count": 0,
            "total_latency": 0,
            "error_count": 0,
            "latencies": []
        })
    
    def export(self, spans):
        for span in spans:
            trace_id = format(span.context.trace_id, '032x')
            span_id = format(span.context.span_id, '016x')
            parent_span_id = format(span.parent.span_id, '016x') if span.parent else None
            
            # 서비스 정보
            source_service = span.resource.attributes.get("service.name", "unknown")
            
            # HTTP 정보 추출
            attrs = dict(span.attributes) if span.attributes else {}
            http_url = attrs.get("http.url", "")
            http_method = attrs.get("http.method", "")
            http_status = attrs.get("http.status_code", 0)
            
            # 대상 서비스 추출
            target_service = "unknown"
            if http_url:
                import urllib.parse
                parsed = urllib.parse.urlparse(http_url)
                target_service = f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname or "unknown"
            
            # 레이턴시 계산
            start_time = span.start_time / 1_000_000  # 나노초 -> 밀리초
            end_time = span.end_time / 1_000_000
            duration = end_time - start_time
            
            # 에러 여부
            is_error = span.status.status_code.name == "ERROR"
            
            # Trace 데이터 저장
            trace_data = {
                "timestamp": datetime.now().isoformat(),
                "trace_id": trace_id,
                "span_id": span_id,
                "parent_span_id": parent_span_id,
                "source_service": source_service,
                "target_service": target_service,
                "operation": span.name,
                "start_time_ms": start_time,
                "end_time_ms": end_time,
                "duration_ms": duration,
                "http_method": http_method,
                "http_url": http_url,
                "http_status_code": http_status,
                "is_error": is_error,
                "status": span.status.status_code.name
            }
            
            self.traces.append(trace_data)
            
            # 서비스 그래프 업데이트 (엣지)
            if target_service != "unknown":
                edge_key = f"{source_service}->{target_service}"
                self.service_graph[edge_key]["call_count"] += 1
                self.service_graph[edge_key]["total_latency"] += duration
                self.service_graph[edge_key]["latencies"].append(duration)
                if is_error:
                    self.service_graph[edge_key]["error_count"] += 1
        
        # 파일 저장
        self._save_to_file()
        
        return SpanExportResult.SUCCESS
    
    def _save_to_file(self):
        """MicroRCA 형식으로 저장"""
        # 서비스 그래프 계산
        edges = []
        for edge_key, stats in self.service_graph.items():
            source, target = edge_key.split("->")
            avg_latency = stats["total_latency"] / stats["call_count"] if stats["call_count"] > 0 else 0
            
            edges.append({
                "source": source,
                "target": target,
                "call_count": stats["call_count"],
                "avg_latency_ms": avg_latency,
                "total_latency_ms": stats["total_latency"],
                "error_count": stats["error_count"],
                "error_rate": stats["error_count"] / stats["call_count"] if stats["call_count"] > 0 else 0,
                "latencies": stats["latencies"]
            })
        
        # MicroRCA 형식 데이터
        output = {
            "traces": self.traces,
            "service_graph": {
                "nodes": list(set([e["source"] for e in edges] + [e["target"] for e in edges])),
                "edges": edges
            },
            "metadata": {
                "total_traces": len(self.traces),
                "total_edges": len(edges),
                "collection_time": datetime.now().isoformat()
            }
        }
        
        with open(self.filename, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
    
    def shutdown(self):
        pass