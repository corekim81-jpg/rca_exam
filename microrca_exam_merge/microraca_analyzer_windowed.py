# microraca_analyzer_windowed.py
import json
import numpy as np
from collections import defaultdict
import networkx as nx
from datetime import datetime, timedelta

class WindowedMicroRCAAnalyzer:
    """시간 윈도우 기반 MicroRCA 분석"""
    
    def __init__(self, trace_file, window_minutes=5):
        with open(trace_file, 'r', encoding='utf-8') as f:
            self.data = json.load(f)
        
        self.window_minutes = window_minutes
        self.all_traces = self.data.get("traces", [])
        
        # ⭐ 최근 N분간의 trace만 필터링
        self.traces = self._filter_recent_traces()
        
    def _filter_recent_traces(self):
        """최근 N분간의 trace만 반환"""
        if not self.all_traces:
            return []
        
        now = datetime.now()
        cutoff_time = now - timedelta(minutes=self.window_minutes)
        
        recent_traces = []
        for trace in self.all_traces:
            try:
                trace_time = datetime.fromisoformat(trace["timestamp"])
                if trace_time >= cutoff_time:
                    recent_traces.append(trace)
            except:
                # timestamp 파싱 실패 시 포함
                recent_traces.append(trace)
        
        print(f"\n📊 데이터 필터링:")
        print(f"   전체 trace: {len(self.all_traces)}개")
        print(f"   최근 {self.window_minutes}분: {len(recent_traces)}개")
        
        return recent_traces
    
    def build_service_graph(self):
        """최근 trace로 서비스 그래프 구축"""
        service_graph = defaultdict(lambda: {
            "call_count": 0,
            "total_latency": 0,
            "error_count": 0,
            "latencies": []
        })
        
        for trace in self.traces:
            source = trace["source_service"]
            target = trace["target_service"]
            
            if target == "unknown":
                continue
            
            edge_key = f"{source}->{target}"
            service_graph[edge_key]["call_count"] += 1
            service_graph[edge_key]["total_latency"] += trace["duration_ms"]
            service_graph[edge_key]["latencies"].append(trace["duration_ms"])
            
            if trace["is_error"]:
                service_graph[edge_key]["error_count"] += 1
        
        return service_graph
    
    def detect_anomalies_with_baseline(self, baseline=None):
        """베이스라인 대비 이상 탐지"""
        service_graph = self.build_service_graph()
        anomalies = []
        
        for edge_key, stats in service_graph.items():
            if stats["call_count"] == 0:
                continue
            
            avg_latency = stats["total_latency"] / stats["call_count"]
            error_rate = stats["error_count"] / stats["call_count"]
            
            # ⭐ 베이스라인이 있으면 비교
            if baseline and edge_key in baseline:
                baseline_latency = baseline[edge_key]["avg_latency"]
                baseline_error_rate = baseline[edge_key]["error_rate"]
                
                # 베이스라인 대비 X배 이상 차이나면 이상
                latency_increase = avg_latency / baseline_latency if baseline_latency > 0 else 1
                error_increase = error_rate - baseline_error_rate
                
                is_anomaly = (latency_increase > 2.0 or  # 2배 이상 느려짐
                            error_increase > 0.1)        # 에러율 10% 증가
            else:
                # 베이스라인 없으면 절대값 기준
                is_anomaly = (avg_latency > 500 or  # 500ms 이상
                            error_rate > 0.1)       # 에러율 10% 이상
            
            if is_anomaly:
                source, target = edge_key.split("->")
                anomaly = {
                    "edge": f"{source} -> {target}",
                    "avg_latency_ms": avg_latency,
                    "error_rate": error_rate,
                    "call_count": stats["call_count"]
                }
                
                if baseline and edge_key in baseline:
                    anomaly["baseline_latency"] = baseline[edge_key]["avg_latency"]
                    anomaly["latency_increase"] = latency_increase
                
                anomalies.append(anomaly)
        
        return anomalies
    
    def analyze(self, baseline=None):
        """분석 실행"""
        if len(self.traces) < 5:
            print(f"\n⚠️  데이터 부족 (최소 5개 필요, 현재 {len(self.traces)}개)")
            return None
        
        print("\n" + "=" * 60)
        print("🎯 시간 윈도우 기반 MicroRCA 분석")
        print("=" * 60)
        
        anomalies = self.detect_anomalies_with_baseline(baseline)
        
        if not anomalies:
            print("\n✅ 최근 데이터에서 이상이 발견되지 않았습니다!")
            return {"status": "normal", "anomalies": []}
        
        print(f"\n⚠️  {len(anomalies)}개의 이상 발견:")
        for i, anomaly in enumerate(anomalies, 1):
            print(f"\n[{i}] {anomaly['edge']}")
            print(f"    평균 레이턴시: {anomaly['avg_latency_ms']:.2f}ms")
            if "baseline_latency" in anomaly:
                print(f"    베이스라인: {anomaly['baseline_latency']:.2f}ms")
                print(f"    증가율: {anomaly['latency_increase']:.2f}x")
            print(f"    에러율: {anomaly['error_rate']*100:.1f}%")
        
        return {"status": "anomaly", "anomalies": anomalies}


# 사용 예제
if __name__ == "__main__":
    # 최근 5분간 데이터만 분석
    analyzer = WindowedMicroRCAAnalyzer("microraca_data.json", window_minutes=5)
    results = analyzer.analyze()