# microraca_analyzer.py
import json
import numpy as np
from collections import defaultdict
import networkx as nx

class MicroRCAAnalyzer:
    """MicroRCA 기반 근본 원인 분석"""
    
    def __init__(self, trace_file):
        with open(trace_file, 'r', encoding='utf-8') as f:
            self.data = json.load(f)
        
        self.traces = self.data.get("traces", [])
        self.service_graph = self.data.get("service_graph", {})
        self.edges = self.service_graph.get("edges", [])
        
    def detect_anomalies(self):
        """이상 탐지"""
        print("\n" + "=" * 60)
        print("🔍 이상 탐지 분석")
        print("=" * 60)
        
        anomalies = []
        
        for edge in self.edges:
            source = edge["source"]
            target = edge["target"]
            avg_latency = edge["avg_latency_ms"]
            error_rate = edge["error_rate"]
            latencies = edge["latencies"]
            
            # 이상 조건
            is_slow = avg_latency > 500  # 500ms 이상
            is_error_prone = error_rate > 0.1  # 에러율 10% 이상
            
            # 레이턴시 분산 계산
            if len(latencies) > 1:
                std_latency = np.std(latencies)
                is_unstable = std_latency > 200  # 표준편차 200ms 이상
            else:
                is_unstable = False
                std_latency = 0
            
            if is_slow or is_error_prone or is_unstable:
                anomaly = {
                    "edge": f"{source} -> {target}",
                    "avg_latency_ms": avg_latency,
                    "error_rate": error_rate,
                    "std_latency": std_latency,
                    "call_count": edge["call_count"],
                    "issues": []
                }
                
                if is_slow:
                    anomaly["issues"].append("HIGH_LATENCY")
                if is_error_prone:
                    anomaly["issues"].append("HIGH_ERROR_RATE")
                if is_unstable:
                    anomaly["issues"].append("UNSTABLE")
                
                anomalies.append(anomaly)
        
        return anomalies
    
    def build_attributed_graph(self, anomalies):
        """이상이 있는 엣지에 속성 부여한 그래프 생성"""
        G = nx.DiGraph()
        
        # 모든 엣지 추가
        for edge in self.edges:
            source = edge["source"]
            target = edge["target"]
            
            # 기본 가중치
            weight = edge["avg_latency_ms"] / 1000  # 초 단위
            
            # 이상이 있는 엣지는 가중치 증가
            for anomaly in anomalies:
                if anomaly["edge"] == f"{source} -> {target}":
                    weight *= (1 + anomaly["error_rate"] * 10)  # 에러율 반영
                    break
            
            G.add_edge(source, target, weight=weight)
        
        return G
    
    def personalized_pagerank(self, G, anomaly_nodes):
        """Personalized PageRank로 근본 원인 찾기"""
        if len(anomaly_nodes) == 0:
            return {}
        
        # 이상 노드에 초기 확률 집중
        personalization = {node: 1.0 / len(anomaly_nodes) if node in anomaly_nodes else 0.0 
                          for node in G.nodes()}
        
        try:
            scores = nx.pagerank(G, personalization=personalization, weight='weight')
            return scores
        except:
            # 그래프가 비어있거나 문제가 있으면 빈 딕셔너리 반환
            return {}
    
    def analyze(self):
        """전체 분석 실행"""
        print("\n" + "=" * 60)
        print("🎯 MicroRCA 근본 원인 분석")
        print("=" * 60)
        
        # 1. 이상 탐지
        anomalies = self.detect_anomalies()
        
        if not anomalies:
            print("\n✅ 이상이 발견되지 않았습니다!")
            return
        
        print(f"\n⚠️  {len(anomalies)}개의 이상 발견:")
        for i, anomaly in enumerate(anomalies, 1):
            print(f"\n[{i}] {anomaly['edge']}")
            print(f"    문제: {', '.join(anomaly['issues'])}")
            print(f"    평균 레이턴시: {anomaly['avg_latency_ms']:.2f}ms")
            print(f"    에러율: {anomaly['error_rate']*100:.1f}%")
            print(f"    호출 횟수: {anomaly['call_count']}")
        
        # 2. 그래프 구축
        G = self.build_attributed_graph(anomalies)
        
        # 3. 이상이 있는 노드 추출
        anomaly_nodes = set()
        for anomaly in anomalies:
            edge_parts = anomaly["edge"].split(" -> ")
            if len(edge_parts) == 2:
                anomaly_nodes.add(edge_parts[0])
                anomaly_nodes.add(edge_parts[1])
        
        # 4. PageRank 분석
        scores = self.personalized_pagerank(G, anomaly_nodes)
        
        if not scores:
            print("\n⚠️  PageRank 분석을 수행할 수 없습니다.")
            return
        
        # 5. 근본 원인 순위
        print("\n" + "=" * 60)
        print("🔴 근본 원인 순위 (PageRank 점수)")
        print("=" * 60)
        
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        
        for i, (service, score) in enumerate(sorted_scores[:5], 1):
            print(f"\n[{i}] {service}")
            print(f"    PageRank 점수: {score:.6f}")
            
            # 해당 서비스와 관련된 이상 찾기
            related_anomalies = [a for a in anomalies if service in a["edge"]]
            if related_anomalies:
                print(f"    관련 이상:")
                for anomaly in related_anomalies:
                    print(f"      - {anomaly['edge']}: {', '.join(anomaly['issues'])}")
        
        print("\n" + "=" * 60)
        print(f"💡 결론: '{sorted_scores[0][0]}'이(가) 근본 원인일 가능성이 가장 높습니다.")
        print("=" * 60)
        
        return {
            "anomalies": anomalies,
            "root_cause_ranking": sorted_scores,
            "top_root_cause": sorted_scores[0][0] if sorted_scores else None
        }

# 사용 예제
if __name__ == "__main__":
    analyzer = MicroRCAAnalyzer("microraca_traces.json")
    results = analyzer.analyze()