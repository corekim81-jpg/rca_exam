# correct_anomaly_detector.py
import json
import numpy as np
from datetime import datetime
from collections import defaultdict


class CorrectAnomalyDetector:
    """올바른 이상 탐지: 베이스라인 대비 통계적 검증"""
    
    def __init__(self, baseline_file="baseline.json", sigma_threshold=2.0):
        """
        Args:
            baseline_file: 정상 상태 베이스라인 파일
            sigma_threshold: 표준편차 몇 배 이상이면 이상으로 판단할지 (기본 2.0)
        """
        self.sigma_threshold = sigma_threshold
        self.baseline = self._load_baseline(baseline_file)
    
    def _load_baseline(self, filename):
        """베이스라인 로드"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            print("⚠️  베이스라인 파일 없음. 절대값 기준으로 판단합니다.")
            return {}
    
    def analyze_recent_traces(self, trace_file, window_minutes=5):
        """최근 N분 trace 분석"""
        with open(trace_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        traces = data.get("traces", [])
        
        # 최근 데이터만 필터링
        from datetime import datetime, timedelta
        cutoff = datetime.now() - timedelta(minutes=window_minutes)
        
        recent_traces = []
        for trace in traces:
            try:
                trace_time = datetime.fromisoformat(trace["timestamp"])
                if trace_time >= cutoff:
                    recent_traces.append(trace)
            except:
                recent_traces.append(trace)
        
        # 서비스별 메트릭 계산
        metrics = defaultdict(lambda: {
            "latencies": [],
            "errors": 0,
            "total": 0
        })
        
        for trace in recent_traces:
            source = trace["source_service"]
            target = trace["target_service"]
            
            if target == "unknown":
                continue
            
            edge_key = f"{source}->{target}"
            metrics[edge_key]["latencies"].append(trace["duration_ms"])
            metrics[edge_key]["total"] += 1
            
            if trace["is_error"]:
                metrics[edge_key]["errors"] += 1
        
        return metrics, len(recent_traces)
    
    def detect_anomalies(self, current_metrics):
        """
        이상 탐지
        Returns:
            anomalies: 이상 목록 (빈 리스트면 정상)
            normal_count: 정상 엣지 개수
        """
        anomalies = []
        normal_count = 0
        
        for edge_key, stats in current_metrics.items():
            if stats["total"] == 0:
                continue
            
            # 현재 메트릭 계산
            current_avg_latency = np.mean(stats["latencies"])
            current_error_rate = stats["errors"] / stats["total"]
            
            # 베이스라인과 비교
            if edge_key in self.baseline:
                baseline = self.baseline[edge_key]
                baseline_mean = baseline["avg_latency"]
                baseline_std = baseline.get("std_latency", 0)
                baseline_error_rate = baseline["error_rate"]
                
                is_anomaly = False
                reasons = []
                
                # 1. 레이턴시 검사 (Z-score)
                if baseline_std > 0:
                    z_score = (current_avg_latency - baseline_mean) / baseline_std
                    
                    if abs(z_score) > self.sigma_threshold:
                        is_anomaly = True
                        reasons.append(f"레이턴시 이상 (Z={z_score:.2f})")
                
                # 2. 에러율 검사 (절대 차이)
                error_diff = current_error_rate - baseline_error_rate
                if error_diff > 0.1:  # 10% 이상 증가
                    is_anomaly = True
                    reasons.append(f"에러율 증가 (+{error_diff*100:.1f}%)")
                
                if is_anomaly:
                    anomalies.append({
                        "edge": edge_key,
                        "current_latency": current_avg_latency,
                        "baseline_latency": baseline_mean,
                        "latency_diff": current_avg_latency - baseline_mean,
                        "current_error_rate": current_error_rate,
                        "baseline_error_rate": baseline_error_rate,
                        "reasons": reasons,
                        "severity": "high" if abs(z_score) > 3 else "medium" if abs(z_score) > self.sigma_threshold else "low"
                    })
                else:
                    normal_count += 1
            
            else:
                # 베이스라인 없으면 절대값 기준
                if current_avg_latency > 1000 or current_error_rate > 0.2:
                    anomalies.append({
                        "edge": edge_key,
                        "current_latency": current_avg_latency,
                        "baseline_latency": None,
                        "current_error_rate": current_error_rate,
                        "reasons": ["베이스라인 없음, 절대값 기준 이상"]
                    })
                else:
                    normal_count += 1
        
        return anomalies, normal_count
    
    def run_analysis(self, trace_file, window_minutes=5):
        """전체 분석 실행"""
        print("\n" + "=" * 60)
        print(f"🔍 이상 탐지 분석 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)
        
        # 최근 데이터 분석
        current_metrics, trace_count = self.analyze_recent_traces(trace_file, window_minutes)
        
        print(f"\n📊 분석 데이터:")
        print(f"   최근 {window_minutes}분간 trace: {trace_count}개")
        print(f"   분석 대상 엣지: {len(current_metrics)}개")
        
        if trace_count < 5:
            print(f"\n⚠️  데이터 부족 (최소 5개 필요)")
            return {"status": "insufficient_data"}
        
        # 이상 탐지
        anomalies, normal_count = self.detect_anomalies(current_metrics)
        
        # 결과 출력
        print(f"\n📈 분석 결과:")
        print(f"   정상: {normal_count}개")
        print(f"   이상: {len(anomalies)}개")
        
        if len(anomalies) == 0:
            # ⭐ 이상 없으면 Skip
            print("\n✅ 모든 서비스 정상 동작 중")
            return {"status": "normal", "normal_count": normal_count}
        
        # ⭐ 이상 있으면 상세 출력
        print(f"\n🚨 이상 탐지됨!")
        print("=" * 60)
        
        for i, anomaly in enumerate(anomalies, 1):
            print(f"\n[{i}] {anomaly['edge']}")
            print(f"    심각도: {anomaly.get('severity', 'unknown')}")
            print(f"    이유: {', '.join(anomaly['reasons'])}")
            print(f"    현재 레이턴시: {anomaly['current_latency']:.2f}ms")
            
            if anomaly['baseline_latency'] is not None:
                print(f"    베이스라인: {anomaly['baseline_latency']:.2f}ms")
                print(f"    차이: +{anomaly['latency_diff']:.2f}ms")
            
            print(f"    현재 에러율: {anomaly['current_error_rate']*100:.1f}%")
            if 'baseline_error_rate' in anomaly:
                print(f"    베이스라인 에러율: {anomaly['baseline_error_rate']*100:.1f}%")
        
        return {
            "status": "anomaly",
            "anomalies": anomalies,
            "normal_count": normal_count
        }


# 사용 예제
if __name__ == "__main__":
    detector = CorrectAnomalyDetector(
        baseline_file="baseline.json",
        sigma_threshold=2.0  # 2 표준편차
    )
    
    results = detector.run_analysis("microraca_traces.json", window_minutes=5)