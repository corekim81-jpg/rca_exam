#!/usr/bin/env python3
"""
MicroRCA: Root Cause Localization for DB Server Performance Issues
(Label 기반 근본 원인 분석)

CSV 파일의 label==1로 표시된 이상 시점에 대해 MicroRCA 적용
- label==0: 정상 데이터 (모델 학습용)
- label==1: 이상 데이터 (RCA 분석 대상)

Granger RCA를 MicroRCA 논문 방식으로 변환
"""

import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.patches import Rectangle
from scipy.stats import pearsonr

warnings.filterwarnings('ignore')

# 한글 폰트 설정 (Windows)
plt.rcParams['font.family'] = 'Malgun Gothic'
plt.rcParams['axes.unicode_minus'] = False

# openpyxl 사용 가능 여부 확인
try:
    import openpyxl
    EXCEL_AVAILABLE = True
    print("✓ openpyxl 사용 가능 - Excel 파일 생성됨")
except ImportError:
    EXCEL_AVAILABLE = False
    print("⚠️ openpyxl 없음 - Excel 생성 건너뜀 (TXT만 생성)")


# ============================================================
# MicroRCA 클래스
# ============================================================
class MicroRCA:
    """
    MicroRCA: Attributed Graph 기반 근본 원인 분석
    
    논문 구현:
    1. Attributed Graph Construction (서비스/호스트 노드)
    2. Anomalous Subgraph Extraction
    3. Faulty Services Localization (Personalized PageRank)
    """
    
    def __init__(self, alpha=0.55, teleport_prob=0.15):
        """
        Parameters:
        -----------
        alpha : float
            이상 엣지 가중치 (anomaly detection confidence)
        teleport_prob : float
            PageRank teleportation probability
        """
        self.alpha = alpha
        self.teleport_prob = teleport_prob
        
        # 그래프 구조
        self.graph = None
        self.metrics = None
        self.resource_groups = None
        
        # 상관관계 행렬
        self.correlation_matrix = None
        
    def learn_structure(self, data, threshold=0.3):
        """
        Attributed Graph 구축
        
        메트릭을 서비스 노드로, 리소스 타입을 호스트 노드로 간주
        """
        self.metrics = data.columns.tolist()
        
        # 리소스 그룹 정의 (메트릭 이름 기반)
        self.resource_groups = self._categorize_metrics(self.metrics)
        
        print(f"\nAttributed Graph 구축 중...")
        print(f"  - 메트릭 노드: {len(self.metrics)}개")
        print(f"  - 리소스 노드: {len(self.resource_groups)}개")
        
        # 메트릭 간 상관관계 계산 (서비스 간 통신 경로 모방)
        self.correlation_matrix = self._compute_correlation_matrix(data, threshold)
        
        n_edges = (np.abs(self.correlation_matrix) > threshold).sum().sum()
        print(f"  - 유의한 엣지: {n_edges}개 (threshold={threshold})")
        
        return self
    
    def _categorize_metrics(self, metrics):
        """메트릭을 리소스 그룹으로 분류"""
        groups = {
            'CPU': [],
            'Memory': [],
            'Network': [],
            'Disk': [],
            'Process': [],
            'Other': []
        }
        
        for metric in metrics:
            metric_lower = metric.lower()
            
            if 'cpu' in metric_lower or 'processor' in metric_lower:
                groups['CPU'].append(metric)
            elif 'mem' in metric_lower or 'ram' in metric_lower:
                groups['Memory'].append(metric)
            elif 'net' in metric_lower or 'network' in metric_lower or 'recv' in metric_lower or 'sent' in metric_lower:
                groups['Network'].append(metric)
            elif 'disk' in metric_lower or 'io' in metric_lower or 'read' in metric_lower or 'write' in metric_lower:
                groups['Disk'].append(metric)
            elif 'proc' in metric_lower or 'thread' in metric_lower:
                groups['Process'].append(metric)
            else:
                groups['Other'].append(metric)
        
        # 빈 그룹 제거
        groups = {k: v for k, v in groups.items() if len(v) > 0}
        
        return groups
    
    def _compute_correlation_matrix(self, data, threshold):
        """
        메트릭 간 피어슨 상관계수 계산
        (서비스 간 응답 시간 상관관계 모방)
        """
        n = len(self.metrics)
        corr_matrix = pd.DataFrame(
            0.0,
            index=self.metrics,
            columns=self.metrics
        )
        
        for i, metric1 in enumerate(self.metrics):
            for j, metric2 in enumerate(self.metrics):
                if i == j:
                    continue
                
                try:
                    # 유효한 데이터만 사용
                    valid_mask = (~data[metric1].isna()) & (~data[metric2].isna())
                    
                    if valid_mask.sum() < 10:
                        continue
                    
                    corr, p_value = pearsonr(
                        data.loc[valid_mask, metric1],
                        data.loc[valid_mask, metric2]
                    )
                    
                    # 유의한 상관관계만 저장
                    if p_value < 0.05 and abs(corr) > threshold:
                        corr_matrix.loc[metric1, metric2] = corr
                
                except Exception:
                    continue
        
        return corr_matrix
    
    def extract_anomalous_subgraph(self, data, anomaly_indices, target_metric, z_threshold=2.0):
        """
        Anomalous Subgraph 추출 (Label 기반)
        
        label==1인 시점의 메트릭들을 분석하여 이상 메트릭 식별
        
        1. label==1 시점의 데이터 추출
        2. 정상 구간 (label==0) 통계 계산
        3. Z-score 기반 이상 메트릭 식별
        4. rt_a (평균 이상 응답 시간) 계산
        """
        # label==1 (이상) 구간 데이터
        anomaly_data = data.iloc[anomaly_indices]
        
        # label==0 (정상) 구간 통계 - 이상 직전 100개 정상 데이터
        normal_start = max(0, min(anomaly_indices) - 100)
        normal_end = min(anomaly_indices)
        
        # 정상 구간이 너무 짧으면 전체 데이터에서 추출
        if normal_end - normal_start < 50:
            # 전체 데이터에서 이상 제외
            normal_mask = np.ones(len(data), dtype=bool)
            normal_mask[anomaly_indices] = False
            normal_data = data[normal_mask].iloc[:500]
        else:
            normal_data = data.iloc[normal_start:normal_end]
        
        # 정상 통계 (평균, 표준편차)
        normal_stats = {
            metric: {
                'mean': normal_data[metric].mean(),
                'std': normal_data[metric].std()
            }
            for metric in self.metrics
        }
        
        # label==1 시점에서 이상한 메트릭 찾기
        anomalous_metrics = []
        rt_a = {}  # 평균 이상 값 (논문의 rt_a)
        z_scores_dict = {}
        
        for metric in self.metrics:
            mean = normal_stats[metric]['mean']
            std = normal_stats[metric]['std']
            
            if std == 0 or np.isnan(std):
                continue
            
            # label==1 구간의 Z-score 계산
            z_scores = (anomaly_data[metric] - mean) / std
            mean_z = z_scores.abs().mean()
            max_z = z_scores.abs().max()
            
            # Z-score 임계값 초과하면 이상 메트릭으로 판단
            if mean_z > z_threshold or max_z > z_threshold * 1.5:
                anomalous_metrics.append(metric)
                rt_a[metric] = anomaly_data[metric].mean()
                z_scores_dict[metric] = mean_z
        
        # 이상 메트릭이 없으면 타겟 메트릭만 추가
        if len(anomalous_metrics) == 0:
            print(f"  ⚠️ Z-score 임계값({z_threshold}) 초과 메트릭 없음")
            print(f"  → 타겟 메트릭 {target_metric} 강제 추가")
            anomalous_metrics.append(target_metric)
            rt_a[target_metric] = anomaly_data[target_metric].mean()
            
            # 타겟 메트릭의 Z-score
            mean = normal_stats[target_metric]['mean']
            std = normal_stats[target_metric]['std']
            if std > 0:
                z = (anomaly_data[target_metric] - mean) / std
                z_scores_dict[target_metric] = z.abs().mean()
        
        # Anomalous Subgraph 구성: 이상 메트릭 + 연결된 메트릭
        subgraph_metrics = set(anomalous_metrics)
        
        for anomalous_metric in anomalous_metrics:
            # 상관관계가 있는 이웃 메트릭 추가
            neighbors = self.correlation_matrix.loc[anomalous_metric]
            neighbors = neighbors[neighbors.abs() > 0].index.tolist()
            subgraph_metrics.update(neighbors)
        
        subgraph_metrics = list(subgraph_metrics)
        
        print(f"\nAnomalous Subgraph 추출 (Label 기반):")
        print(f"  - 이상 시점 (label==1): {len(anomaly_indices)}개")
        print(f"  - 이상 메트릭: {len(anomalous_metrics)}개")
        print(f"  - Subgraph 크기: {len(subgraph_metrics)}개")
        
        # Top 5 이상 메트릭 출력
        if z_scores_dict:
            print(f"\n  상위 이상 메트릭 (Z-score):")
            for metric in sorted(z_scores_dict, key=z_scores_dict.get, reverse=True)[:5]:
                print(f"    {metric:40s}: Z={z_scores_dict[metric]:.2f}")
        
        return {
            'anomalous_metrics': anomalous_metrics,
            'subgraph_metrics': subgraph_metrics,
            'rt_a': rt_a,
            'normal_stats': normal_stats,
            'z_scores': z_scores_dict
        }
    
    def compute_edge_weights(self, subgraph_info, data, anomaly_indices):
        """
        엣지 가중치 계산 (MicroRCA 논문의 w_a, w_n, w_h)
        
        1. w_a: 이상 엣지 가중치 (α)
        2. w_n: 정상-이상 메트릭 간 상관계수
        3. w_h: 메트릭-리소스 간 상관계수
        """
        anomalous_metrics = subgraph_info['anomalous_metrics']
        subgraph_metrics = subgraph_info['subgraph_metrics']
        rt_a = subgraph_info['rt_a']
        
        # 가중치 행렬
        weights = pd.DataFrame(
            0.0,
            index=subgraph_metrics,
            columns=subgraph_metrics
        )
        
        anomaly_data = data.iloc[anomaly_indices]
        
        for metric1 in subgraph_metrics:
            for metric2 in subgraph_metrics:
                if metric1 == metric2:
                    continue
                
                # 1. 둘 다 이상 메트릭 → α
                if metric1 in anomalous_metrics and metric2 in anomalous_metrics:
                    weights.loc[metric1, metric2] = self.alpha
                
                # 2. metric1 정상, metric2 이상 → 상관계수
                elif metric1 not in anomalous_metrics and metric2 in anomalous_metrics:
                    corr = self.correlation_matrix.loc[metric1, metric2]
                    weights.loc[metric1, metric2] = abs(corr)
                
                # 3. metric1 이상, metric2 정상 → 상관계수
                elif metric1 in anomalous_metrics and metric2 not in anomalous_metrics:
                    corr = self.correlation_matrix.loc[metric1, metric2]
                    weights.loc[metric1, metric2] = abs(corr)
        
        # 리소스 노드와의 가중치 (w_h) 계산
        resource_weights = {}
        
        for metric in anomalous_metrics:
            if metric not in rt_a:
                continue
            
            # 해당 메트릭이 속한 리소스 그룹 찾기
            metric_group = None
            for group_name, group_metrics in self.resource_groups.items():
                if metric in group_metrics:
                    metric_group = group_name
                    break
            
            if metric_group:
                # 같은 리소스 그룹의 다른 메트릭들과 상관계수 계산
                group_corrs = []
                for other_metric in self.resource_groups[metric_group]:
                    if other_metric != metric and other_metric in subgraph_metrics:
                        corr = abs(self.correlation_matrix.loc[metric, other_metric])
                        if corr > 0:
                            group_corrs.append(corr)
                
                if group_corrs:
                    # 평균 진입 가중치와 최대 상관계수의 곱
                    in_weights = weights[metric]
                    avg_in_weight = in_weights[in_weights > 0].mean()
                    
                    if not np.isnan(avg_in_weight):
                        resource_weights[metric] = avg_in_weight * max(group_corrs)
        
        return weights, resource_weights
    
    def compute_anomaly_scores(self, subgraph_info, weights, resource_weights, data, anomaly_indices):
        """
        Anomaly Score (AS) 계산
        
        AS(metric) = w̄(metric) × max(corr(rt_a, resource))
        """
        anomalous_metrics = subgraph_info['anomalous_metrics']
        rt_a = subgraph_info['rt_a']
        
        anomaly_scores = {}
        
        for metric in anomalous_metrics:
            # 평균 가중치
            out_weights = weights.loc[metric]
            avg_weight = out_weights[out_weights > 0].mean()
            
            if np.isnan(avg_weight):
                avg_weight = 0.1
            
            # 리소스와의 상관계수
            resource_corr = resource_weights.get(metric, 0.5)
            
            # Anomaly Score
            as_score = avg_weight * resource_corr
            
            anomaly_scores[metric] = as_score
        
        return anomaly_scores
    
    def personalized_pagerank(self, weights, anomaly_scores, max_iter=100, tol=1e-6):
        """
        Personalized PageRank로 근본 원인 순위화
        
        v = (1 - c) * P * v + c * u
        
        c: teleportation probability
        P: transition probability matrix
        u: preference vector (anomaly scores)
        """
        metrics = weights.index.tolist()
        n = len(metrics)
        
        # Transition probability matrix P
        P = weights.values.copy()
        
        # Row normalization
        row_sums = P.sum(axis=1)
        for i in range(n):
            if row_sums[i] > 0:
                P[i, :] = P[i, :] / row_sums[i]
        
        # Preference vector u (normalized anomaly scores)
        u = np.zeros(n)
        for i, metric in enumerate(metrics):
            u[i] = anomaly_scores.get(metric, 0)
        
        u_sum = u.sum()
        if u_sum > 0:
            u = u / u_sum
        else:
            u = np.ones(n) / n
        
        # PageRank iteration
        v = u.copy()
        
        for iteration in range(max_iter):
            v_new = (1 - self.teleport_prob) * P.T.dot(v) + self.teleport_prob * u
            
            # Convergence check
            if np.abs(v_new - v).sum() < tol:
                break
            
            v = v_new
        
        # 결과를 딕셔너리로 변환
        pagerank_scores = {
            metric: score
            for metric, score in zip(metrics, v)
        }
        
        return pagerank_scores
    
    def find_root_causes(self, data, anomaly_indices, target_metric, top_k=5, z_threshold=2.0):
        """
        근본 원인 찾기 (전체 파이프라인)
        
        label==1 시점의 데이터를 분석하여 근본 원인 식별
        
        1. Anomalous Subgraph 추출 (label 기반)
        2. Edge Weights 계산
        3. Anomaly Scores 계산
        4. Personalized PageRank 실행
        5. 상위 k개 반환
        
        Parameters:
        -----------
        data : DataFrame
            메트릭 데이터
        anomaly_indices : list
            label==1인 시점의 인덱스 리스트
        target_metric : str
            타겟 메트릭 (가장 이상한 메트릭)
        top_k : int
            상위 k개 근본 원인 반환
        z_threshold : float
            이상 메트릭 판단 Z-score 임계값
        """
        print(f"\n{'='*70}")
        print(f"MicroRCA 근본 원인 분석")
        print(f"{'='*70}")
        print(f"타겟 메트릭: {target_metric}")
        print(f"이상 시점: {len(anomaly_indices)}개 (label==1)")
        
        # 1. Subgraph 추출 (Label 기반)
        subgraph_info = self.extract_anomalous_subgraph(
            data, anomaly_indices, target_metric, z_threshold
        )
        
        if len(subgraph_info['anomalous_metrics']) == 0:
            print("  ⚠️ 이상 메트릭이 없습니다.")
            return []
        
        # 2. Edge Weights 계산
        weights, resource_weights = self.compute_edge_weights(
            subgraph_info, data, anomaly_indices
        )
        
        # 3. Anomaly Scores 계산
        anomaly_scores = self.compute_anomaly_scores(
            subgraph_info, weights, resource_weights, data, anomaly_indices
        )
        
        print(f"\nAnomaly Scores:")
        for metric, score in sorted(anomaly_scores.items(), key=lambda x: x[1], reverse=True)[:5]:
            print(f"  {metric:40s}: {score:.4f}")
        
        # 4. Personalized PageRank
        if len(weights) > 1:
            pagerank_scores = self.personalized_pagerank(weights, anomaly_scores)
        else:
            pagerank_scores = anomaly_scores
        
        # 5. 순위화 (타겟 메트릭 제외)
        ranked_causes = sorted(
            [(metric, score) for metric, score in pagerank_scores.items() if metric != target_metric],
            key=lambda x: x[1],
            reverse=True
        )[:top_k]
        
        print(f"\nPageRank 근본 원인 (Top {top_k}):")
        for i, (metric, score) in enumerate(ranked_causes, 1):
            print(f"  {i}. {metric:40s}: {score:.4f}")
        
        print(f"{'='*70}\n")
        
        return ranked_causes, subgraph_info


# ============================================================
# Timezone 제거 헬퍼 함수
# ============================================================
def remove_timezone(dt):
    """Timestamp에서 timezone 제거 (Excel 호환)"""
    if dt is None:
        return None
    
    if hasattr(dt, 'tz_localize'):
        if dt.tzinfo is not None:
            return dt.tz_localize(None)
        return dt
    
    if hasattr(dt, 'replace') and dt.tzinfo is not None:
        return dt.replace(tzinfo=None)
    
    return dt


# ============================================================
# 이상 그룹 분석 함수들
# ============================================================
def group_consecutive_anomalies(anomaly_indices, max_gap=3):
    """연속된 이상을 그룹으로 묶기"""
    if len(anomaly_indices) == 0:
        return []
    
    groups = []
    current_group = [anomaly_indices[0]]
    
    for i in range(1, len(anomaly_indices)):
        gap = anomaly_indices[i] - anomaly_indices[i-1]
        
        if gap <= max_gap:
            current_group.append(anomaly_indices[i])
        else:
            groups.append(current_group)
            current_group = [anomaly_indices[i]]
    
    groups.append(current_group)
    
    return groups


def create_microrca_visualization(
    group_idx, group_indices, data, datetime_series,
    target_var, causes, subgraph_info, window_start, window_end
):
    """MicroRCA 결과 시각화"""
    fig = plt.figure(figsize=(18, 14))
    gs = fig.add_gridspec(5, 2, hspace=0.35, wspace=0.3)
    
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    
    window_data = data.iloc[window_start:window_end]
    window_time = datetime_series.iloc[window_start:window_end]
    
    normal_stats = subgraph_info['normal_stats']
    anomalous_metrics = subgraph_info['anomalous_metrics']
    
    # 1. 타겟 변수 시계열
    ax1 = fig.add_subplot(gs[0, :])
    
    ax1.plot(window_time, window_data[target_var], 
             linewidth=2, label=target_var, color='#2E86AB')
    
    mean = normal_stats[target_var]['mean']
    std = normal_stats[target_var]['std']
    
    ax1.axhline(mean, color='green', linestyle='--', alpha=0.5, label='정상 평균')
    ax1.axhline(mean + 2*std, color='orange', linestyle=':', alpha=0.5, label='±2σ')
    ax1.axhline(mean - 2*std, color='orange', linestyle=':', alpha=0.5)
    
    anomaly_time = datetime_series.iloc[group_indices]
    anomaly_values = data.iloc[group_indices][target_var]
    ax1.scatter(anomaly_time, anomaly_values, 
                color='red', s=100, zorder=5, label='이상 시점', marker='x')
    
    ax1.axvspan(
        datetime_series.iloc[start_idx],
        datetime_series.iloc[end_idx],
        alpha=0.2, color='red', label='이상 구간'
    )
    
    ax1.set_title(
        f'[MicroRCA] 이상 그룹 #{group_idx}: {target_var}\n'
        f'{datetime_series.iloc[start_idx]} ~ {datetime_series.iloc[end_idx]}',
        fontsize=14, fontweight='bold', pad=10
    )
    ax1.set_ylabel(target_var, fontsize=11)
    ax1.legend(loc='upper left', fontsize=9)
    ax1.grid(True, alpha=0.3)
    
    # 2-4. 상위 3개 근본 원인 시계열
    top_causes = causes[:3] if len(causes) >= 3 else causes
    
    for idx, (cause_var, score) in enumerate(top_causes, 1):
        ax = fig.add_subplot(gs[idx, 0])
        
        ax.plot(window_time, window_data[cause_var],
                linewidth=2, label=cause_var, color='#A23B72')
        
        mean = normal_stats[cause_var]['mean']
        std = normal_stats[cause_var]['std']
        
        ax.axhline(mean, color='green', linestyle='--', alpha=0.5)
        ax.axhline(mean + 2*std, color='orange', linestyle=':', alpha=0.5)
        ax.axhline(mean - 2*std, color='orange', linestyle=':', alpha=0.5)
        
        ax.axvspan(
            datetime_series.iloc[start_idx],
            datetime_series.iloc[end_idx],
            alpha=0.2, color='red'
        )
        
        ax.set_title(
            f'근본 원인 #{idx}: {cause_var}\n'
            f'PageRank Score = {score:.4f}',
            fontsize=12, fontweight='bold'
        )
        ax.set_ylabel(cause_var, fontsize=10)
        ax.legend(loc='upper left', fontsize=8)
        ax.grid(True, alpha=0.3)
    
    # 5. 이상 메트릭 히트맵
    ax_heatmap = fig.add_subplot(gs[1:4, 1])
    
    if len(anomalous_metrics) > 1:
        # 이상 메트릭들의 Z-score 계산
        z_scores = []
        
        for metric in anomalous_metrics[:10]:  # 최대 10개
            mean = normal_stats[metric]['mean']
            std = normal_stats[metric]['std']
            
            if std > 0:
                z = (window_data[metric] - mean) / std
                z_scores.append(z.values)
        
        if z_scores:
            z_scores = np.array(z_scores)
            
            sns.heatmap(
                z_scores,
                ax=ax_heatmap,
                cmap='RdYlBu_r',
                center=0,
                vmin=-3, vmax=3,
                cbar_kws={'label': 'Z-score'},
                yticklabels=anomalous_metrics[:10],
                xticklabels=False
            )
            
            # 이상 구간 표시
            ax_heatmap.axvline(
                x=start_idx - window_start,
                color='red', linewidth=2, alpha=0.7
            )
            ax_heatmap.axvline(
                x=end_idx - window_start,
                color='red', linewidth=2, alpha=0.7
            )
            
            ax_heatmap.set_title(
                f'이상 메트릭 히트맵 (Z-score)\n{len(anomalous_metrics)}개 메트릭',
                fontsize=12, fontweight='bold'
            )
            ax_heatmap.set_ylabel('메트릭', fontsize=10)
    
    # 6. PageRank 점수 막대 그래프
    ax_bar = fig.add_subplot(gs[4, :])
    
    if causes:
        cause_names = [var[:30] for var, _ in causes]
        scores = [score for _, score in causes]
        
        colors = plt.cm.Reds(np.linspace(0.4, 0.8, len(causes)))
        
        bars = ax_bar.barh(cause_names, scores, color=colors, edgecolor='black')
        
        # 점수 표시
        for bar, score in zip(bars, scores):
            width = bar.get_width()
            ax_bar.text(
                width, bar.get_y() + bar.get_height()/2,
                f' {score:.4f}',
                ha='left', va='center', fontsize=9
            )
        
        ax_bar.set_xlabel('PageRank Score', fontsize=11, fontweight='bold')
        ax_bar.set_title('근본 원인 순위 (Personalized PageRank)', fontsize=12, fontweight='bold')
        ax_bar.grid(axis='x', alpha=0.3)
        ax_bar.invert_yaxis()
    
    plt.tight_layout()
    
    return fig


def analyze_single_anomaly_group(
    group_idx, group_indices, data, datetime_series,
    microrca, output_dir, context_window=50, z_threshold=2.0
):
    """
    단일 이상 그룹 분석 (MicroRCA)
    
    label==1로 표시된 이상 그룹에 대해 MicroRCA 적용
    """
    
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    
    # 타겟 메트릭 선택 (label==1 시점에서 가장 이상한 메트릭)
    target_metric = select_target_metric(data, group_indices)
    
    print(f"\n[그룹 #{group_idx}]")
    print(f"  이상 시점: {len(group_indices)}개 (label==1)")
    print(f"  타겟 메트릭: {target_metric}")
    
    # MicroRCA 분석 (label 기반)
    causes, subgraph_info = microrca.find_root_causes(
        data=data,
        anomaly_indices=group_indices,
        target_metric=target_metric,
        top_k=5,
        z_threshold=z_threshold
    )
    
    # 시각화
    window_start = max(0, start_idx - context_window)
    window_end = min(len(data), end_idx + context_window)
    
    fig = create_microrca_visualization(
        group_idx=group_idx,
        group_indices=group_indices,
        data=data,
        datetime_series=datetime_series,
        target_var=target_metric,
        causes=causes,
        subgraph_info=subgraph_info,
        window_start=window_start,
        window_end=window_end
    )
    
    # 저장
    output_file = f'anomaly_group_{group_idx:03d}_microrca.png'
    output_path = output_dir / output_file
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    
    # 결과 정리
    normal_stats = subgraph_info['normal_stats']
    mean = normal_stats[target_metric]['mean']
    std = normal_stats[target_metric]['std']
    
    anomaly_value = data.iloc[start_idx][target_metric]
    z_score = (anomaly_value - mean) / std if std > 0 else 0
    
    duration = (datetime_series.iloc[end_idx] - datetime_series.iloc[start_idx]).total_seconds() / 60
    
    result = {
        'group_idx': group_idx,
        'start_time': datetime_series.iloc[start_idx],
        'end_time': datetime_series.iloc[end_idx],
        'duration': duration,
        'target_var': target_metric,
        'target_z_score': z_score,
        'causes': [(var, score) for var, score in causes],
        'n_anomalous_metrics': len(subgraph_info['anomalous_metrics']),
        'output_file': output_file
    }
    
    return result


def select_target_metric(data, anomaly_indices):
    """
    가장 이상한 메트릭 선택 (Label 기반)
    
    label==1 시점의 데이터를 정상 데이터와 비교하여
    Z-score가 가장 큰 메트릭을 타겟으로 선택
    """
    # label==1 (이상) 시점 데이터
    anomaly_data = data.iloc[anomaly_indices]
    
    # label==0 (정상) 시점 통계
    normal_start = max(0, min(anomaly_indices) - 100)
    normal_end = min(anomaly_indices)
    
    # 정상 구간이 너무 짧으면 전체에서 이상 제외
    if normal_end - normal_start < 50:
        normal_mask = np.ones(len(data), dtype=bool)
        normal_mask[anomaly_indices] = False
        normal_data = data[normal_mask].iloc[:500]
    else:
        normal_data = data.iloc[normal_start:normal_end]
    
    max_z_score = 0
    target_metric = data.columns[0]
    
    for col in data.columns:
        mean = normal_data[col].mean()
        std = normal_data[col].std()
        
        if std == 0 or np.isnan(std):
            continue
        
        # label==1 구간의 평균 Z-score
        z = (anomaly_data[col] - mean) / std
        mean_z = z.abs().mean()
        
        if mean_z > max_z_score:
            max_z_score = mean_z
            target_metric = col
    
    print(f"  타겟 메트릭: {target_metric} (Z={max_z_score:.2f})")
    
    return target_metric


def analyze_all_anomaly_groups(
    data, anomaly_indices, datetime_series, microrca,
    output_dir, max_gap=3, context_window=50, z_threshold=2.0
):
    """
    모든 이상 그룹 분석 (MicroRCA)
    
    CSV의 label==1 시점들을 그룹화하여 각 그룹마다 MicroRCA 적용
    
    Parameters:
    -----------
    data : DataFrame
        메트릭 데이터
    anomaly_indices : list
        label==1인 시점의 인덱스 리스트
    datetime_series : Series
        시간 정보
    microrca : MicroRCA
        학습된 MicroRCA 모델
    output_dir : Path
        출력 디렉토리
    max_gap : int
        연속된 이상으로 간주할 최대 간격
    context_window : int
        시각화 시 전후 윈도우 크기
    z_threshold : float
        이상 메트릭 판단 Z-score 임계값
    """
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # label==1 시점들을 연속된 그룹으로 묶기
    groups = group_consecutive_anomalies(anomaly_indices, max_gap)
    
    print(f"\n{'='*70}")
    print(f"이상 그룹별 MicroRCA 분석 (Label 기반)")
    print(f"{'='*70}")
    print(f"전체 이상 시점 (label==1): {len(anomaly_indices)}개")
    print(f"그룹 개수: {len(groups)}개 (max_gap={max_gap})")
    print(f"Z-score 임계값: {z_threshold}")
    
    results = []
    
    for i, group in enumerate(groups, 1):
        print(f"\n{'─'*70}")
        print(f"그룹 #{i}/{len(groups)} 분석 중...")
        print(f"  이상 시점: {len(group)}개")
        
        try:
            result = analyze_single_anomaly_group(
                group_idx=i,
                group_indices=group,
                data=data,
                datetime_series=datetime_series,
                microrca=microrca,
                output_dir=output_dir,
                context_window=context_window,
                z_threshold=z_threshold
            )
            
            if result:
                results.append(result)
                print(f"  ✓ 완료: {result['output_file']}")
        
        except Exception as e:
            print(f"  ✗ 실패: {e}")
            import traceback
            traceback.print_exc()
            continue
    
    print(f"\n{'='*70}")
    print(f"분석 완료: {len(results)}/{len(groups)}개 그룹")
    print(f"결과 저장: {output_dir.resolve()}/")
    print("="*70)
    
    # 요약 리포트
    create_summary_files(results, groups, datetime_series, output_dir)
    
    return results, groups


def create_summary_files(results, groups, datetime_series, output_dir):
    """요약 파일 생성 (TXT + Excel)"""
    
    # TXT 리포트
    report_path = output_dir / 'microrca_summary.txt'
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("="*70 + "\n")
        f.write("MicroRCA 분석 요약 리포트\n")
        f.write("="*70 + "\n\n")
        
        f.write(f"총 이상 그룹: {len(groups)}개\n")
        f.write(f"분석 성공: {len(results)}개\n\n")
        
        for result in results:
            f.write(f"그룹 #{result['group_idx']}\n")
            f.write("-"*70 + "\n")
            f.write(f"  시작: {result['start_time']}\n")
            f.write(f"  종료: {result['end_time']}\n")
            f.write(f"  지속: {result['duration']:.1f}분\n")
            f.write(f"  타겟: {result['target_var']} (Z={result['target_z_score']:.2f})\n")
            f.write(f"  이상 메트릭: {result['n_anomalous_metrics']}개\n")
            f.write(f"  그래프: {result['output_file']}\n")
            
            f.write(f"\n  근본 원인 (PageRank):\n")
            if result['causes']:
                for i, (var, score) in enumerate(result['causes'], 1):
                    f.write(f"    {i}. {var:40s} 점수={score:.4f}\n")
            else:
                f.write("    없음\n")
            
            f.write("\n")
    
    print(f"✓ TXT 리포트: {report_path.name}")
    
    # Excel 요약
    if EXCEL_AVAILABLE and results:
        try:
            excel_path = output_dir / 'microrca_summary.xlsx'
            
            summary_data = []
            for result in results:
                start_time_no_tz = remove_timezone(result['start_time'])
                end_time_no_tz = remove_timezone(result['end_time'])
                
                summary_data.append({
                    '그룹': result['group_idx'],
                    '시작시간': start_time_no_tz,
                    '종료시간': end_time_no_tz,
                    '지속(분)': round(result['duration'], 1),
                    '타겟변수': result['target_var'],
                    'Z-score': round(result['target_z_score'], 2),
                    '이상메트릭수': result['n_anomalous_metrics'],
                    '근본원인1': result['causes'][0][0] if len(result['causes']) > 0 else '',
                    'PageRank1': round(result['causes'][0][1], 4) if len(result['causes']) > 0 else 0,
                    '근본원인2': result['causes'][1][0] if len(result['causes']) > 1 else '',
                    'PageRank2': round(result['causes'][1][1], 4) if len(result['causes']) > 1 else 0,
                    '그래프파일': result['output_file']
                })
            
            df = pd.DataFrame(summary_data)
            
            with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='MicroRCA분석', index=False)
                
                worksheet = writer.sheets['MicroRCA분석']
                worksheet.auto_filter.ref = worksheet.dimensions
            
            print(f"✓ Excel 요약: {excel_path.name}")
        except Exception as e:
            print(f"⚠️ Excel 생성 실패: {e}")


# ============================================================
# 데이터 처리 함수들
# ============================================================
def load_and_prepare_data(csv_path):
    """CSV 데이터 로드 및 전처리"""
    print("\n" + "="*60)
    print("1. 데이터 로드 및 전처리")
    print("="*60)
    
    df = pd.read_csv(csv_path)
    print(f"✓ 원본 데이터: {len(df)}행 × {len(df.columns)}열")
    print(f"✓ 서버: {df['_agentname'].iloc[0]}")
    print(f"✓ 기간: {df['date'].min()} ~ {df['date'].max()}")
    print(f"✓ 이상: {df['label'].sum()}개 ({df['label'].sum()/len(df)*100:.2f}%)")
    
    df['datetime'] = pd.to_datetime(df['date'])
    df = df.sort_values('datetime').reset_index(drop=True)
    
    anomaly_indices = df[df['label'] == 1].index.tolist()
    
    exclude_cols = ['date', '_agentname', 'label', 'datetime']
    metric_cols = [col for col in df.columns if col not in exclude_cols]
    
    data = df[metric_cols].copy()
    data = data.replace([np.inf, -np.inf], np.nan)
    data = data.fillna(method='ffill').fillna(0)
    
    constant_cols = data.columns[data.std() == 0].tolist()
    if constant_cols:
        print(f"✓ 상수 컬럼 제거: {len(constant_cols)}개")
        data = data.drop(columns=constant_cols)
    
    print(f"✓ 최종 메트릭: {len(data.columns)}개")
    
    return data, anomaly_indices, df['datetime']


def select_important_metrics(data, n_metrics=15):
    """중요 메트릭 선택"""
    print("\n" + "="*60)
    print("2. 핵심 메트릭 선택")
    print("="*60)
    
    cv = data.std() / (data.mean().abs() + 1e-10)
    cv = cv.sort_values(ascending=False)
    
    selected = cv.head(n_metrics).index.tolist()
    
    print(f"✓ 변동성 기반 상위 {n_metrics}개 선택")
    
    return data[selected], selected


# ============================================================
# 메인 실행
# ============================================================
def main():
    """메인 실행 함수"""
    print("\n" + "="*70)
    print("MicroRCA: DB 서버 성능 문제 근본 원인 분석")
    print("Label 기반 RCA (label==1 시점 분석)")
    print("="*70)
    
    # 경로 설정
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parent
    
    csv_path = project_root / 'data' / 'db_linux_nonPeak_merged_2025-05-27_10-51-17-056518_0900.csv'
    # csv_path = project_root / 'data' / 'was_linux_nonPeak_merged_2025-05-27_10-51-17-069178_0900.csv'
    
    output_dir = script_dir / 'outputs_microrca'
    output_dir.mkdir(exist_ok=True)
    
    print(f"\n[경로 정보]")
    print(f"CSV 파일: {csv_path}")
    print(f"출력 폴더: {output_dir}")
    
    if not csv_path.exists():
        print(f"\n[ERROR] CSV 파일을 찾을 수 없습니다!")
        return
    
    # 분석 실행
    data, anomaly_indices, datetime_series = load_and_prepare_data(csv_path)
    selected_data, selected_cols = select_important_metrics(data, n_metrics=15)
    
    # MicroRCA 초기화 및 학습
    print("\n" + "="*60)
    print("3. MicroRCA 모델 구축")
    print("="*60)
    
    # label==0 (정상) 데이터로만 학습
    normal_mask = np.ones(len(selected_data), dtype=bool)
    normal_mask[anomaly_indices] = False
    train_data = selected_data[normal_mask].iloc[:1000]
    
    print(f"✓ 학습 데이터: {len(train_data)}개 (label==0만 사용)")
    print(f"✓ 제외된 이상: {len(anomaly_indices)}개 (label==1)")
    
    microrca = MicroRCA(alpha=0.55, teleport_prob=0.15)
    microrca.learn_structure(train_data, threshold=0.3)
    
    # label==1 시점들을 그룹별로 분석
    print(f"\n{'='*70}")
    print(f"4. 이상 그룹 분석 (label==1 시점)")
    print(f"{'='*70}")
    
    results, groups = analyze_all_anomaly_groups(
        data=selected_data,
        anomaly_indices=anomaly_indices,
        datetime_series=datetime_series,
        microrca=microrca,
        output_dir=output_dir / 'anomaly_groups',
        max_gap=3,
        context_window=50,
        z_threshold=2.0  # Z-score 임계값
    )
    
    print("\n" + "="*70)
    print("모든 분석 완료!")
    print("="*70)
    print(f"\n[분석 결과]")
    print(f"  - 전체 이상 시점 (label==1): {len(anomaly_indices)}개")
    print(f"  - 이상 그룹: {len(groups)}개")
    print(f"  - 분석 성공: {len(results)}개")
    print(f"\n[출력 파일]")
    print(f"  - 저장 위치: {output_dir.resolve()}")
    print(f"  - 이상 그룹 그래프: anomaly_groups/ 폴더")
    print(f"  - TXT 요약: microrca_summary.txt")
    if EXCEL_AVAILABLE:
        print(f"  - Excel 요약: microrca_summary.xlsx")
    print("="*70 + "\n")
    
    return selected_data, anomaly_indices, microrca, results


if __name__ == "__main__":
    try:
        data, anomaly_indices, microrca, results = main()
        print("\n✅ 실행 성공!")
    except Exception as e:
        print(f"\n[ERROR] 실행 중 오류:")
        print(f"  {e}")
        import traceback
        traceback.print_exc()
