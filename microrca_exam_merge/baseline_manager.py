# baseline_manager.py
import json
from datetime import datetime
import numpy as np
from collections import defaultdict

class BaselineManager:
    """정상 상태 베이스라인 생성 및 관리"""
    
    def __init__(self, baseline_file="baseline.json"):
        self.baseline_file = baseline_file
    
    def create_baseline(self, trace_file="microraca_traces.json"):
        """
        정상 상태의 trace 데이터로 베이스라인 생성
        
        Args:
            trace_file: trace 데이터 파일
        """
        print("=" * 60)
        print("📊 베이스라인 생성")
        print("=" * 60)
        
        # 1. Trace 데이터 로드
        try:
            with open(trace_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            print(f"❌ {trace_file} 파일이 없습니다!")
            print("\n먼저 다음을 실행하세요:")
            print("1. python service_a_microraca.py")
            print("2. python service_b_microraca.py")
            print("3. python generate_traffic.py")
            return None
        except json.JSONDecodeError:
            print(f"❌ {trace_file} 파일 형식 오류!")
            return None
        
        traces = data.get("traces", [])
        
        if len(traces) < 10:
            print(f"⚠️  데이터 부족 (최소 10개 필요, 현재 {len(traces)}개)")
            print("더 많은 트래픽을 생성한 후 다시 시도하세요.")
            return None
        
        print(f"\n📈 총 trace: {len(traces)}개")
        
        # 2. 엣지별 통계 계산
        edge_stats = defaultdict(lambda: {
            "latencies": [],
            "errors": 0,
            "total": 0
        })
        
        for trace in traces:
            source = trace["source_service"]
            target = trace["target_service"]
            
            if target == "unknown":
                continue
            
            edge_key = f"{source}->{target}"
            edge_stats[edge_key]["latencies"].append(trace["duration_ms"])
            edge_stats[edge_key]["total"] += 1
            
            if trace["is_error"]:
                edge_stats[edge_key]["errors"] += 1
        
        # 3. 베이스라인 생성
        baseline = {}
        
        for edge_key, stats in edge_stats.items():
            if stats["total"] < 5:  # 최소 5개 샘플 필요
                print(f"⚠️  {edge_key}: 데이터 부족 ({stats['total']}개)")
                continue
            
            latencies = stats["latencies"]
            
            baseline[edge_key] = {
                "avg_latency": float(np.mean(latencies)),
                "std_latency": float(np.std(latencies)),
                "min_latency": float(np.min(latencies)),
                "max_latency": float(np.max(latencies)),
                "p50_latency": float(np.percentile(latencies, 50)),
                "p95_latency": float(np.percentile(latencies, 95)),
                "p99_latency": float(np.percentile(latencies, 99)),
                "error_rate": stats["errors"] / stats["total"],
                "sample_count": stats["total"],
                "created_at": datetime.now().isoformat()
            }
        
        if not baseline:
            print("❌ 베이스라인 생성 실패 (유효한 데이터 없음)")
            return None
        
        # 4. 파일 저장
        with open(self.baseline_file, 'w', encoding='utf-8') as f:
            json.dump(baseline, f, indent=2, ensure_ascii=False)
        
        # 5. 결과 출력
        print(f"\n✅ 베이스라인 생성 완료!")
        print(f"   파일: {self.baseline_file}")
        print(f"   엣지 수: {len(baseline)}개")
        print(f"\n📊 베이스라인 상세:")
        
        for edge_key, stats in baseline.items():
            print(f"\n   {edge_key}:")
            print(f"      평균 레이턴시: {stats['avg_latency']:.2f}ms")
            print(f"      표준편차: {stats['std_latency']:.2f}ms")
            print(f"      P95: {stats['p95_latency']:.2f}ms")
            print(f"      에러율: {stats['error_rate']*100:.1f}%")
            print(f"      샘플 수: {stats['sample_count']}개")
        
        return baseline
    
    def load_baseline(self):
        """기존 베이스라인 로드"""
        try:
            with open(self.baseline_file, 'r', encoding='utf-8') as f:
                baseline = json.load(f)
            
            print(f"✅ 베이스라인 로드: {self.baseline_file}")
            print(f"   엣지 수: {len(baseline)}개")
            
            return baseline
        except FileNotFoundError:
            print(f"⚠️  {self.baseline_file} 파일이 없습니다.")
            return None
    
    def show_baseline(self):
        """베이스라인 내용 표시"""
        baseline = self.load_baseline()
        
        if not baseline:
            print("베이스라인이 없습니다.")
            return
        
        print("\n" + "=" * 60)
        print("📊 현재 베이스라인")
        print("=" * 60)
        
        for edge_key, stats in baseline.items():
            print(f"\n{edge_key}:")
            print(f"   평균: {stats['avg_latency']:.2f}ms")
            print(f"   표준편차: {stats['std_latency']:.2f}ms")
            print(f"   P95: {stats['p95_latency']:.2f}ms")
            print(f"   에러율: {stats['error_rate']*100:.1f}%")
            print(f"   생성 시간: {stats['created_at']}")


# CLI 실행
if __name__ == "__main__":
    import sys
    
    manager = BaselineManager()
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "create":
            # 베이스라인 생성
            trace_file = sys.argv[2] if len(sys.argv) > 2 else "microraca_traces.json"
            manager.create_baseline(trace_file)
        
        elif command == "show":
            # 베이스라인 표시
            manager.show_baseline()
        
        else:
            print("사용법:")
            print("  python baseline_manager.py create [trace_file]")
            print("  python baseline_manager.py show")
    
    else:
        # 기본: 생성
        manager.create_baseline()