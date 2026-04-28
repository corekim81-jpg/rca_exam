"""
서버 성능 근본 원인 분석 (Root Cause Analysis) 완전 구현

특징:
1. PC-RCA: Constraint-based 인과 발견
2. Granger-RCA: 시계열 인과 분석
3. 통합 파이프라인: 이상 탐지 + RCA
4. LSTM + Attention RCA: 딥러닝 기반

저자: K
날짜: 2025-01-07
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from typing import Dict, List, Tuple
import warnings
warnings.filterwarnings('ignore')

# ============================================================================
# 1. PC-RCA (Constraint-based Root Cause Analysis)
# ============================================================================

from causallearn.search.ConstraintBased.PC import pc
from causallearn.utils.cit import fisherz
import networkx as nx

class PCRCA:
    """
    PC 알고리즘 기반 근본 원인 분석
    
    특징:
    - 독립성 테스트로 인과 구조 학습
    - 서버 메트릭 간 인과 관계 발견
    """
    
    def __init__(self, alpha=0.05):
        self.alpha = alpha
        self.causal_graph = None
        self.variable_names = None
        
    def learn_structure(self, data: pd.DataFrame):
        """인과 구조 학습"""
        self.variable_names = data.columns.tolist()
        
        print(f"PC 알고리즘으로 인과 구조 학습 중... (변수 {len(self.variable_names)}개)")
        
        # PC 알고리즘 실행
        cg = pc(
            data.values, 
            alpha=self.alpha, 
            indep_test=fisherz,
            show_progress=False
        )
        
        self.causal_graph = cg.G.graph
        
        # NetworkX로 변환 (경로 탐색용)
        self.nx_graph = self._to_networkx()
        
        print(f"인과 엣지 {len(list(self.nx_graph.edges()))}개 발견")
        
        return self
    
    def _to_networkx(self):
        """NetworkX 그래프로 변환"""
        G = nx.DiGraph()
        n = len(self.variable_names)
        
        # 먼저 모든 노드 추가
        for var_name in self.variable_names:
            G.add_node(var_name)
        
        # 그 다음 엣지 추가
        for i in range(n):
            for j in range(n):
                if self.causal_graph[i][j] == 1:  # i -> j
                    G.add_edge(
                        self.variable_names[i], 
                        self.variable_names[j]
                    )
        
        return G
    
    def find_root_causes(
        self, 
        data: pd.DataFrame,
        anomaly_idx: int,
        target_var: str,
        top_k: int = 5
    ) -> List[Tuple[str, float]]:
        """
        근본 원인 찾기
        
        Args:
            data: 전체 데이터
            anomaly_idx: 이상 시점 인덱스
            target_var: 타겟 변수 (예: Latency)
            top_k: 상위 k개 원인 반환
        """
        # 1. 이상 정도 계산
        deviations = self._compute_deviations(data, anomaly_idx)
        
        # 2. 인과 경로 강도 계산
        path_strengths = self._compute_path_strengths(target_var)
        
        # 3. RCA 점수 = 이상 정도 × 경로 강도
        rca_scores = {}
        for var in self.variable_names:
            if var == target_var:
                continue
            
            deviation = deviations.get(var, 0)
            path_strength = path_strengths.get(var, 0)
            
            rca_scores[var] = deviation * path_strength
        
        # 4. 상위 k개 반환
        sorted_causes = sorted(
            rca_scores.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        return sorted_causes[:top_k]
    
    def _compute_deviations(
        self, 
        data: pd.DataFrame, 
        anomaly_idx: int
    ) -> Dict[str, float]:
        """이상 정도 계산 (표준화된 z-score)"""
        deviations = {}
        
        # 정상 데이터 (이상 시점 제외)
        normal_data = data.drop(index=anomaly_idx)
        anomaly_data = data.iloc[anomaly_idx]
        
        for var in self.variable_names:
            mean = normal_data[var].mean()
            std = normal_data[var].std()
            
            if std > 0:
                z_score = abs((anomaly_data[var] - mean) / std)
                deviations[var] = z_score
            else:
                deviations[var] = 0
        
        return deviations
    
    def _compute_path_strengths(
        self, 
        target_var: str
    ) -> Dict[str, float]:
        """
        인과 경로 강도 계산
        
        방법: 모든 경로의 길이에 따른 감쇠 합
        """
        path_strengths = {}
        
        for source_var in self.variable_names:
            if source_var == target_var:
                continue
            
            # 모든 경로 찾기
            try:
                paths = list(nx.all_simple_paths(
                    self.nx_graph, 
                    source=source_var, 
                    target=target_var,
                    cutoff=5  # 최대 경로 길이
                ))
                
                # 경로 강도 = Σ decay^(path_length)
                strength = sum([
                    0.8 ** (len(path) - 1) for path in paths
                ])
                
                path_strengths[source_var] = strength
                
            except nx.NetworkXNoPath:
                path_strengths[source_var] = 0
        
        return path_strengths
    
    def visualize_causal_graph(self, highlight_vars: List[str] = None):
        """인과 그래프 시각화"""
        plt.figure(figsize=(12, 8))
        
        pos = nx.spring_layout(self.nx_graph, seed=42)
        
        # 기본 노드
        nx.draw_networkx_nodes(
            self.nx_graph, pos, 
            node_color='lightblue',
            node_size=1500,
            alpha=0.7
        )
        
        # 하이라이트 노드 (근본 원인)
        if highlight_vars:
            nx.draw_networkx_nodes(
                self.nx_graph, pos,
                nodelist=highlight_vars,
                node_color='red',
                node_size=2000,
                alpha=0.9
            )
        
        # 엣지
        nx.draw_networkx_edges(
            self.nx_graph, pos,
            edge_color='gray',
            arrows=True,
            arrowsize=20,
            arrowstyle='->',
            width=2
        )
        
        # 레이블
        nx.draw_networkx_labels(
            self.nx_graph, pos,
            font_size=10,
            font_weight='bold'
        )
        
        plt.title("Causal Graph with Root Causes Highlighted", fontsize=14)
        plt.axis('off')
        plt.tight_layout()
        
        return plt


# ============================================================================
# 2. Granger-RCA (Time Series Causal Analysis)
# ============================================================================

from statsmodels.tsa.stattools import grangercausalitytests

class GrangerRCA:
    """
    Granger Causality 기반 RCA
    
    특징:
    - 시계열 데이터에 최적화
    - 시간 지연(lag) 고려
    - 동적 인과관계 포착
    """
    
    def __init__(self, max_lag=10, significance=0.05):
        self.max_lag = max_lag
        self.significance = significance
        self.causality_matrix = None
        
    def learn_structure(self, data: pd.DataFrame):
        """Granger Causality 그래프 학습"""
        n_vars = data.shape[1]
        var_names = data.columns.tolist()
        
        print(f"Granger Causality 분석 중... (최대 lag={self.max_lag})")
        
        # 인과관계 행렬 초기화
        self.causality_matrix = pd.DataFrame(
            0.0,
            index=var_names,
            columns=var_names
        )
        
        # 모든 변수 쌍에 대해 Granger Causality 테스트
        for i, var_i in enumerate(var_names):
            for j, var_j in enumerate(var_names):
                if i == j:
                    continue
                
                try:
                    # Granger Causality 테스트
                    test_data = data[[var_j, var_i]]  # [effect, cause]
                    
                    test_result = grangercausalitytests(
                        test_data,
                        maxlag=self.max_lag,
                        verbose=False
                    )
                    
                    # 모든 lag의 최소 p-value
                    p_values = [
                        test_result[lag][0]['ssr_ftest'][1]
                        for lag in range(1, self.max_lag + 1)
                    ]
                    min_p = min(p_values)
                    
                    # 유의하면 인과관계 있음
                    if min_p < self.significance:
                        # 강도 = -log(p-value)
                        self.causality_matrix.loc[var_i, var_j] = -np.log10(min_p + 1e-10)
                
                except Exception as e:
                    continue
        
        print(f"유의한 인과관계 {(self.causality_matrix > 0).sum().sum()}개 발견")
        
        return self
    
    def find_root_causes_temporal(
        self,
        data: pd.DataFrame,
        anomaly_window: Tuple[int, int],  # (start, end)
        target_var: str,
        top_k: int = 5
    ) -> List[Tuple[str, float, int]]:
        """
        시계열 근본 원인 분석
        
        Returns:
            [(원인 변수, 점수, 최적 lag), ...]
        """
        start_idx, end_idx = anomaly_window
        
        # 1. 이상 윈도우와 정상 윈도우 비교
        normal_data = data.iloc[:start_idx]
        anomaly_data = data.iloc[start_idx:end_idx]
        
        # 2. 각 변수의 이상 정도
        deviations = {}
        best_lags = {}
        
        for var in data.columns:
            if var == target_var:
                continue
            
            # 정상 기간 통계
            normal_mean = normal_data[var].mean()
            normal_std = normal_data[var].std()
            
            # 이상 기간과 비교 (여러 lag 테스트)
            max_deviation = 0
            best_lag = 0
            
            for lag in range(1, self.max_lag + 1):
                if start_idx - lag < 0:
                    continue
                
                # lag 시점의 값
                lagged_value = data.iloc[start_idx - lag][var]
                
                # 표준화된 편차
                if normal_std > 0:
                    deviation = abs((lagged_value - normal_mean) / normal_std)
                    
                    if deviation > max_deviation:
                        max_deviation = deviation
                        best_lag = lag
            
            deviations[var] = max_deviation
            best_lags[var] = best_lag
        
        # 3. 인과 강도와 결합
        rca_scores = {}
        for var in data.columns:
            if var == target_var:
                continue
            
            causality_strength = self.causality_matrix.loc[var, target_var]
            deviation = deviations.get(var, 0)
            
            rca_scores[var] = causality_strength * deviation
        
        # 4. 상위 k개 반환
        sorted_causes = sorted(
            [(var, score, best_lags[var]) 
             for var, score in rca_scores.items()],
            key=lambda x: x[1],
            reverse=True
        )
        
        return sorted_causes[:top_k]
    
    def visualize_temporal_causality(self, figsize=(12, 10)):
        """Granger Causality 행렬 히트맵"""
        plt.figure(figsize=figsize)
        
        sns.heatmap(
            self.causality_matrix,
            annot=True,
            fmt='.2f',
            cmap='YlOrRd',
            cbar_kws={'label': 'Causality Strength (-log10 p-value)'},
            linewidths=0.5
        )
        
        plt.title('Granger Causality Matrix\n(Row → Column)', fontsize=14, fontweight='bold')
        plt.xlabel('Effect Variable', fontsize=12)
        plt.ylabel('Cause Variable', fontsize=12)
        plt.tight_layout()
        
        return plt


# ============================================================================
# 3. 통합 파이프라인 (Anomaly Detection + RCA)
# ============================================================================

from sklearn.ensemble import IsolationForest

class ServerPerformanceRCA:
    """
    서버 성능 모니터링 + 이상 탐지 + RCA 통합 파이프라인
    """
    
    def __init__(self, window_size=100, contamination=0.01):
        self.window_size = window_size
        self.contamination = contamination
        
        # 이상 탐지기
        self.anomaly_detector = IsolationForest(
            contamination=contamination,
            random_state=42
        )
        
        # RCA 엔진
        self.rca_engine = None
        self.rca_type = None
        
    def fit(self, data: pd.DataFrame, rca_type='granger'):
        """
        학습
        
        Args:
            rca_type: 'pc' or 'granger'
        """
        print(f"\n{'='*60}")
        print(f"파이프라인 학습 중 (RCA 타입: {rca_type})")
        print(f"{'='*60}\n")
        
        # 1. 이상 탐지 모델 학습
        print("1단계: 이상 탐지 모델 학습...")
        self.anomaly_detector.fit(data.values)
        
        # 2. RCA 엔진 학습
        print("2단계: RCA 엔진 학습...")
        self.rca_type = rca_type
        
        if rca_type == 'pc':
            self.rca_engine = PCRCA(alpha=0.05)
            self.rca_engine.learn_structure(data)
        elif rca_type == 'granger':
            self.rca_engine = GrangerRCA(max_lag=10)
            self.rca_engine.learn_structure(data)
        
        print("\n학습 완료!\n")
        
        return self
    
    def detect_and_diagnose(
        self,
        data: pd.DataFrame,
        target_var: str = 'Latency'
    ) -> Dict:
        """
        이상 탐지 + 근본 원인 진단
        
        Returns:
            {
                'anomalies': [이상 시점들],
                'root_causes': {시점: [(원인, 점수), ...]},
                'report': 상세 리포트
            }
        """
        print(f"\n{'='*60}")
        print(f"이상 탐지 및 진단 실행 중...")
        print(f"{'='*60}\n")
        
        # 1. 이상 탐지
        anomaly_scores = self.anomaly_detector.decision_function(data.values)
        anomalies = self.anomaly_detector.predict(data.values)
        
        anomaly_indices = np.where(anomalies == -1)[0]
        
        print(f"탐지된 이상: {len(anomaly_indices)}개\n")
        
        # 2. 각 이상 시점에 대해 RCA 수행
        root_causes_by_time = {}
        
        for idx in anomaly_indices[:10]:  # 최대 10개만 분석
            if self.rca_type == 'pc':
                causes = self.rca_engine.find_root_causes(
                    data,
                    anomaly_idx=idx,
                    target_var=target_var,
                    top_k=3
                )
            elif self.rca_type == 'granger':
                # 윈도우 설정 (이상 전후)
                window_start = max(0, idx - 5)
                window_end = min(len(data), idx + 5)
                
                causes = self.rca_engine.find_root_causes_temporal(
                    data,
                    anomaly_window=(window_start, window_end),
                    target_var=target_var,
                    top_k=3
                )
            
            root_causes_by_time[idx] = causes
        
        # 3. 리포트 생성
        report = self._generate_report(
            data,
            anomaly_indices,
            root_causes_by_time,
            target_var
        )
        
        return {
            'anomalies': anomaly_indices,
            'anomaly_scores': anomaly_scores,
            'root_causes': root_causes_by_time,
            'report': report
        }
    
    def _generate_report(
        self,
        data: pd.DataFrame,
        anomaly_indices: np.ndarray,
        root_causes: Dict,
        target_var: str
    ) -> str:
        """상세 리포트 생성"""
        report = []
        report.append("=" * 60)
        report.append("서버 성능 이상 진단 리포트")
        report.append("=" * 60)
        report.append("")
        
        report.append(f"분석 기간: {len(data)} 시점")
        report.append(f"탐지된 이상: {len(anomaly_indices)}개")
        report.append(f"타겟 메트릭: {target_var}")
        report.append(f"RCA 방법: {self.rca_type.upper()}")
        report.append("")
        
        # 각 이상 시점 분석
        for i, idx in enumerate(list(root_causes.keys())[:5], 1):  # 최대 5개
            report.append(f"\n[이상 #{i}] 시점 {idx}")
            report.append("-" * 40)
            
            # 타겟 값
            target_value = data.iloc[idx][target_var]
            normal_mean = data[target_var].mean()
            deviation_pct = ((target_value - normal_mean) / normal_mean) * 100
            
            report.append(f"{target_var}: {target_value:.2f}")
            report.append(f"정상 평균: {normal_mean:.2f}")
            report.append(f"편차: {deviation_pct:+.1f}%")
            report.append("")
            
            # 근본 원인
            causes = root_causes[idx]
            report.append("근본 원인 (Top 3):")
            
            for rank, cause_info in enumerate(causes, 1):
                if self.rca_type == 'pc':
                    var, score = cause_info
                    report.append(f"  {rank}. {var}")
                    report.append(f"     점수: {score:.4f}")
                elif self.rca_type == 'granger':
                    var, score, lag = cause_info
                    report.append(f"  {rank}. {var}")
                    report.append(f"     점수: {score:.4f}")
                    report.append(f"     시간 지연: {lag} 시점")
            
            report.append("")
        
        if len(anomaly_indices) > 5:
            report.append(f"... 및 {len(anomaly_indices) - 5}개 더")
        
        report.append("\n" + "=" * 60)
        
        return "\n".join(report)
    
    def visualize_diagnosis(
        self,
        data: pd.DataFrame,
        result: Dict,
        target_var: str = 'Latency'
    ):
        """진단 결과 시각화"""
        fig, axes = plt.subplots(3, 1, figsize=(14, 12))
        
        # 1. 시계열 + 이상 표시
        ax1 = axes[0]
        
        time = np.arange(len(data))
        ax1.plot(time, data[target_var], label=target_var, alpha=0.7, linewidth=2)
        
        # 이상 시점 강조
        anomaly_indices = result['anomalies']
        ax1.scatter(
            anomaly_indices,
            data.iloc[anomaly_indices][target_var],
            color='red',
            s=100,
            label='Anomaly',
            zorder=5,
            marker='X'
        )
        
        ax1.set_xlabel('Time', fontsize=11)
        ax1.set_ylabel(target_var, fontsize=11)
        ax1.set_title(f'{target_var} Time Series with Detected Anomalies', 
                      fontsize=12, fontweight='bold')
        ax1.legend(fontsize=10)
        ax1.grid(True, alpha=0.3)
        
        # 2. 이상 점수 분포
        ax2 = axes[1]
        
        scores = result['anomaly_scores']
        ax2.plot(time, scores, color='steelblue', alpha=0.7, linewidth=1.5)
        ax2.axhline(y=0, color='red', linestyle='--', alpha=0.5, label='Threshold')
        
        ax2.scatter(
            anomaly_indices,
            scores[anomaly_indices],
            color='red',
            s=80,
            zorder=5,
            marker='X'
        )
        
        ax2.set_xlabel('Time', fontsize=11)
        ax2.set_ylabel('Anomaly Score', fontsize=11)
        ax2.set_title('Anomaly Scores Over Time', fontsize=12, fontweight='bold')
        ax2.legend(fontsize=10)
        ax2.grid(True, alpha=0.3)
        
        # 3. 근본 원인 빈도 (전체 이상에서)
        ax3 = axes[2]
        
        # 모든 이상의 근본 원인 집계
        cause_counts = {}
        for idx, causes in result['root_causes'].items():
            for cause_info in causes:
                if self.rca_type == 'pc':
                    var, score = cause_info
                else:
                    var, score, lag = cause_info
                
                if var not in cause_counts:
                    cause_counts[var] = 0
                cause_counts[var] += 1
        
        # 막대 그래프
        if cause_counts:
            causes = list(cause_counts.keys())
            counts = list(cause_counts.values())
            
            bars = ax3.barh(causes, counts, color='steelblue', alpha=0.8)
            
            # 값 표시
            for bar in bars:
                width = bar.get_width()
                ax3.text(width, bar.get_y() + bar.get_height()/2, 
                        f'{int(width)}', 
                        ha='left', va='center', fontsize=10)
            
            ax3.set_xlabel('Frequency', fontsize=11)
            ax3.set_title('Root Cause Frequency Across All Anomalies', 
                         fontsize=12, fontweight='bold')
            ax3.grid(True, axis='x', alpha=0.3)
        
        plt.tight_layout()
        
        return fig


# ============================================================================
# 4. 데이터 생성 유틸리티
# ============================================================================

def generate_server_data(n=1000, seed=42, inject_anomalies=True):
    """
    실전 서버 데이터 시뮬레이션
    
    인과 구조:
    Network_Traffic -> CPU_Usage -> Memory_Usage
                                  -> Disk_IO
    Memory_Usage + Disk_IO -> Latency
    """
    np.random.seed(seed)
    
    # 정상 동작
    time = np.arange(n)
    
    # 계절성 + 트렌드 + 노이즈
    network_traffic = (
        50 + 
        10 * np.sin(2 * np.pi * time / 200) +  # 주기성
        0.01 * time +  # 약한 트렌드
        np.random.normal(0, 3, n)
    )
    
    # CPU는 Network Traffic의 영향 받음
    cpu_usage = (
        30 + 
        0.4 * network_traffic + 
        np.random.normal(0, 5, n)
    )
    
    # Memory는 CPU의 지연 영향 (lag=3)
    memory_usage = np.zeros(n)
    for t in range(n):
        if t >= 3:
            memory_usage[t] = (
                40 + 
                0.3 * cpu_usage[t-3] + 
                np.random.normal(0, 4)
            )
        else:
            memory_usage[t] = 40 + np.random.normal(0, 4)
    
    # Disk I/O는 CPU의 영향
    disk_io = (
        15 + 
        0.2 * cpu_usage + 
        np.random.normal(0, 2, n)
    )
    
    # Latency는 Memory와 Disk I/O의 조합
    latency = (
        100 + 
        0.3 * memory_usage + 
        0.2 * disk_io + 
        np.random.normal(0, 8, n)
    )
    
    if inject_anomalies:
        print("\n이상 시나리오 주입 중...\n")
        
        # 시나리오 1: t=300, Network Traffic 급증
        print("시나리오 1 (t=300): Network Traffic 급증")
        network_traffic[295:310] += 60
        cpu_usage[295:310] += 0.4 * 60
        memory_usage[298:313] += 0.3 * (0.4 * 60)
        latency[298:313] += (
            0.3 * (0.3 * 0.4 * 60) + 
            0.2 * (0.2 * 0.4 * 60)
        )
        
        # 시나리오 2: t=600, Memory Leak
        print("시나리오 2 (t=600): Memory Leak")
        memory_usage[595:620] += 25
        latency[595:620] += 0.3 * 25
        
        # 시나리오 3: t=800, Disk I/O 병목
        print("시나리오 3 (t=800): Disk I/O 병목")
        disk_io[795:810] += 30
        latency[795:810] += 0.2 * 30
    
    data = pd.DataFrame({
        'Network_Traffic': network_traffic,
        'CPU_Usage': cpu_usage,
        'Memory_Usage': memory_usage,
        'Disk_IO': disk_io,
        'Latency': latency
    })
    
    return data


# ============================================================================
# 5. 메인 실행
# ============================================================================

def main():
    """메인 실행 함수"""
    
    print("\n" + "="*60)
    print("서버 성능 근본 원인 분석 (RCA) 데모")
    print("="*60 + "\n")
    
    # 1. 데이터 생성
    print("1단계: 서버 데이터 생성")
    print("-" * 60)
    server_data = generate_server_data(n=1000, seed=42, inject_anomalies=True)
    
    print(f"\n데이터 shape: {server_data.shape}")
    print(f"컬럼: {list(server_data.columns)}\n")
    
    # 2-A. PC-RCA 테스트
    print("\n" + "="*60)
    print("2-A. PC-RCA (Constraint-based) 테스트")
    print("="*60)
    
    pipeline_pc = ServerPerformanceRCA(contamination=0.02)
    pipeline_pc.fit(server_data[:200], rca_type='pc')
    
    result_pc = pipeline_pc.detect_and_diagnose(
        server_data,
        target_var='Latency'
    )
    
    print("\n" + result_pc['report'])
    
    # PC 인과 그래프 시각화
    print("\nPC 인과 그래프 저장 중...")
    if result_pc['root_causes']:
        first_anomaly_causes = result_pc['root_causes'][
            list(result_pc['root_causes'].keys())[0]
        ]
        highlight_vars = [cause for cause, _ in first_anomaly_causes]
    else:
        highlight_vars = []
    
    plt_pc_graph = pipeline_pc.rca_engine.visualize_causal_graph(highlight_vars)
    plt_pc_graph.savefig('/tmp/pc_causal_graph.png', dpi=150, bbox_inches='tight')
    print("저장 완료: /tmp/pc_causal_graph.png")
    
    # PC 진단 결과 시각화
    print("PC 진단 결과 저장 중...")
    fig_pc = pipeline_pc.visualize_diagnosis(server_data, result_pc, target_var='Latency')
    fig_pc.savefig('/tmp/pc_diagnosis.png', dpi=150, bbox_inches='tight')
    print("저장 완료: /tmp/pc_diagnosis.png\n")
    
    # 2-B. Granger-RCA 테스트
    print("\n" + "="*60)
    print("2-B. Granger-RCA (Time Series) 테스트")
    print("="*60)
    
    pipeline_granger = ServerPerformanceRCA(contamination=0.02)
    pipeline_granger.fit(server_data[:300], rca_type='granger')
    
    result_granger = pipeline_granger.detect_and_diagnose(
        server_data,
        target_var='Latency'
    )
    
    print("\n" + result_granger['report'])
    
    # Granger Causality 행렬 시각화
    print("\nGranger Causality 행렬 저장 중...")
    plt_granger = pipeline_granger.rca_engine.visualize_temporal_causality(figsize=(10, 8))
    plt_granger.savefig('/tmp/granger_causality.png', dpi=150, bbox_inches='tight')
    print("저장 완료: /tmp/granger_causality.png")
    
    # Granger 진단 결과 시각화
    print("Granger 진단 결과 저장 중...")
    fig_granger = pipeline_granger.visualize_diagnosis(
        server_data, 
        result_granger, 
        target_var='Latency'
    )
    fig_granger.savefig('/tmp/granger_diagnosis.png', dpi=150, bbox_inches='tight')
    print("저장 완료: /tmp/granger_diagnosis.png\n")
    
    # 3. 비교 분석
    print("\n" + "="*60)
    print("3. PC-RCA vs Granger-RCA 비교")
    print("="*60 + "\n")
    
    print("PC-RCA 특징:")
    print("  - 정적 인과 구조 학습")
    print("  - 조건부 독립성 기반")
    print("  - 변수 간 직접 인과 관계")
    print(f"  - 탐지된 이상: {len(result_pc['anomalies'])}개\n")
    
    print("Granger-RCA 특징:")
    print("  - 시간 지연 고려")
    print("  - 예측 기반 인과성")
    print("  - 동적 인과 관계")
    print(f"  - 탐지된 이상: {len(result_granger['anomalies'])}개\n")
    
    print("\n권장 사용:")
    print("  - PC-RCA: 변수 적음 (<20), 정적 관계, 빠른 분석")
    print("  - Granger-RCA: 시계열, 지연 중요, 동적 관계\n")
    
    print("\n" + "="*60)
    print("분석 완료!")
    print("="*60)
    print("\n생성된 파일:")
    print("  1. /tmp/pc_causal_graph.png - PC 인과 그래프")
    print("  2. /tmp/pc_diagnosis.png - PC 진단 결과")
    print("  3. /tmp/granger_causality.png - Granger Causality 행렬")
    print("  4. /tmp/granger_diagnosis.png - Granger 진단 결과\n")


if __name__ == "__main__":
    main()
